"""
Solishtirish buyrug'i testlari (§47).

ASOSIY TEKSHIRUV: buyruq HECH QACHON moliyaviy holatni o'zgartirmaydi.
"""

from __future__ import annotations

import json
from datetime import timedelta
from io import StringIO

import pytest
from django.core.management import call_command
from django.core.management.base import CommandError
from django.utils import timezone

from apps.payments.constants import PaymentStatus, ProviderTransactionStatus
from apps.payments.models import ProviderTransaction

pytestmark = pytest.mark.django_db


def _run(**kwargs) -> dict:
    out = StringIO()
    exit_code = 0
    try:
        call_command("reconcile_payments", stdout=out, as_json=True, no_audit=True, **kwargs)
    except SystemExit as exc:
        exit_code = exc.code
    payload = json.loads(out.getvalue())
    payload["exit_code"] = exit_code
    return payload


def test_clean_state_reports_nothing(payme_settings, pending_payment):
    report = _run(provider="payme")
    assert report["findings"] == []
    assert report["exit_code"] == 0


def test_detects_provider_paid_but_local_pending(payme_settings, pending_payment):
    """Provayder o'tkazgan, bizda kutilmoqda — JIDDIY nomuvofiqlik."""
    ProviderTransaction.objects.create(
        payment=pending_payment,
        provider="PAYME",
        provider_event_id="x" * 24,
        status=ProviderTransactionStatus.SUCCEEDED,
        amount_tiyin=pending_payment.amount_tiyin,
        provider_state=2,
    )
    report = _run(provider="payme")
    codes = [f["code"] for f in report["findings"]]
    assert "PROVIDER_PAID_LOCAL_PENDING" in codes
    assert report["exit_code"] == 1

    # HECH NARSA o'zgarmagan.
    pending_payment.refresh_from_db()
    assert pending_payment.status == PaymentStatus.PENDING


def test_detects_amount_mismatch(payme_settings, pending_payment):
    ProviderTransaction.objects.create(
        payment=pending_payment,
        provider="PAYME",
        provider_event_id="y" * 24,
        status=ProviderTransactionStatus.CREATED,
        amount_tiyin=999,
        provider_state=1,
    )
    report = _run(provider="payme")
    assert "AMOUNT_MISMATCH" in [f["code"] for f in report["findings"]]
    assert report["exit_code"] == 1


def test_detects_local_paid_but_provider_cancelled(
    payme_settings, pending_payment, charges
):
    from apps.payments import services

    services.confirm_payment(pending_payment)
    ProviderTransaction.objects.create(
        payment=pending_payment,
        provider="PAYME",
        provider_event_id="z" * 24,
        status=ProviderTransactionStatus.CANCELLED,
        amount_tiyin=pending_payment.amount_tiyin,
        provider_state=-2,
    )
    report = _run(provider="payme")
    assert "LOCAL_PAID_PROVIDER_CANCELLED" in [f["code"] for f in report["findings"]]
    assert report["exit_code"] == 1

    pending_payment.refresh_from_db()
    assert pending_payment.status == PaymentStatus.CONFIRMED  # o'zgarmagan


def test_detects_stale_pending(payme_settings, pending_payment, settings):
    settings.PAYMENT_PENDING_ALERT_MINUTES = 1
    from apps.payments.models import Payment

    Payment.objects.filter(pk=pending_payment.pk).update(
        created_at=timezone.now() - timedelta(hours=2)
    )
    report = _run()
    assert "PENDING_STALE" in [f["code"] for f in report["findings"]]
    # PENDING_STALE jiddiy emas — chiqish kodi 0.
    assert report["exit_code"] == 0


def test_stale_pending_is_not_hidden_by_default_date_window(
    payme_settings, pending_payment, settings
):
    """Scheduler kecha/bugun oynasidan eski intentni ham topadi."""
    from apps.payments.models import Payment

    settings.PAYMENT_PENDING_ALERT_MINUTES = 1
    Payment.objects.filter(pk=pending_payment.pk).update(
        provider="PAYME",
        created_at=timezone.now() - timedelta(days=30),
        business_date=timezone.localdate() - timedelta(days=30),
    )
    report = _run(provider="payme")
    codes = [f["code"] for f in report["findings"]]
    assert "PENDING_STALE" in codes


def test_detects_actionable_missing_provider_transaction(
    payme_settings, pending_payment, settings
):
    from apps.payments.models import Payment

    settings.PAYMENT_PENDING_ALERT_MINUTES = 1
    Payment.objects.filter(pk=pending_payment.pk).update(
        provider="PAYME", created_at=timezone.now() - timedelta(hours=2)
    )
    report = _run(provider="payme")
    assert "MISSING_PROVIDER_TRANSACTION" in [
        f["code"] for f in report["findings"]
    ]


def test_detects_confirmed_without_successful_provider_row(
    payme_settings, pending_payment, charges
):
    from apps.payments import services
    from apps.payments.models import Payment

    Payment.objects.filter(pk=pending_payment.pk).update(provider="PAYME")
    pending_payment.refresh_from_db()
    services.confirm_payment(pending_payment)
    report = _run(provider="payme")
    assert "LOCAL_CONFIRMED_PROVIDER_NOT_SUCCEEDED" in [
        f["code"] for f in report["findings"]
    ]
    assert report["exit_code"] == 1


def test_detects_duplicate_non_empty_provider_reference(
    payme_settings, pending_payment
):
    for event_id in ("u" * 24, "v" * 24):
        ProviderTransaction.objects.create(
            payment=pending_payment,
            provider="PAYME",
            provider_event_id=event_id,
            provider_reference="same-provider-reference",
            status=ProviderTransactionStatus.CREATED,
            amount_tiyin=pending_payment.amount_tiyin,
            provider_state=1,
        )
    report = _run(provider="payme")
    assert "DUPLICATE_PROVIDER_REFERENCE" in [
        f["code"] for f in report["findings"]
    ]
    assert report["exit_code"] == 1


def test_detects_click_prepare_without_complete(click_settings, pending_payment):
    row = ProviderTransaction.objects.create(
        payment=pending_payment,
        provider="CLICK",
        provider_event_id="900001",
        status=ProviderTransactionStatus.CREATED,
        amount_tiyin=pending_payment.amount_tiyin,
        provider_state=0,
    )
    stale_at = timezone.now() - timedelta(hours=30)
    ProviderTransaction.objects.filter(pk=row.pk).update(received_at=stale_at)

    # Oraliq ANIQ beriladi: sukut bo'yicha oyna «kecha va bugun» bo'lgani
    # uchun 30 soat oldingi yozuv sutkaning qaysi qismida test ishga
    # tushganiga qarab oynadan chiqib ketardi. Test soatga bog'liq
    # bo'lmasligi kerak.
    report = _run(
        provider="click",
        date_from=timezone.localtime(stale_at).date().isoformat(),
        date_to=timezone.localdate().isoformat(),
    )
    assert "PREPARE_WITHOUT_COMPLETE" in [f["code"] for f in report["findings"]]


def test_detects_double_allocation(payme_settings, pending_payment, charges):
    """F-1 buzilishi — eng jiddiy holat."""
    from apps.payments import services
    from apps.payments.models import PaymentAllocation

    services.confirm_payment(pending_payment)
    # Sun'iy ravishda ortiqcha taqsimot qo'shamiz.
    PaymentAllocation.objects.create(
        payment=pending_payment,
        daily_charge=charges[1],
        amount_tiyin=5_000_000,
        billing_date_snapshot=charges[1].billing_date,
    )
    ProviderTransaction.objects.create(
        payment=pending_payment, provider="PAYME",
        provider_event_id="d" * 24,
        status=ProviderTransactionStatus.SUCCEEDED,
        amount_tiyin=pending_payment.amount_tiyin, provider_state=2,
    )
    report = _run(provider="payme")
    assert "DOUBLE_ALLOCATION" in [f["code"] for f in report["findings"]]
    assert report["exit_code"] == 1


def test_command_is_read_only(payme_settings, pending_payment, charges):
    """Buyruq ishlaganidan keyin bironta ham yozuv o'zgarmasligi kerak."""
    from apps.payments.models import CreditEntry, Payment, PaymentAllocation

    ProviderTransaction.objects.create(
        payment=pending_payment, provider="PAYME",
        provider_event_id="r" * 24,
        status=ProviderTransactionStatus.SUCCEEDED,
        amount_tiyin=pending_payment.amount_tiyin, provider_state=2,
    )
    before = (
        list(Payment.objects.values_list("id", "status", "amount_tiyin")),
        list(PaymentAllocation.objects.values_list("id", "amount_tiyin")),
        list(CreditEntry.objects.values_list("id", "amount_tiyin")),
        list(ProviderTransaction.objects.values_list("id", "status")),
    )
    _run(provider="payme")
    after = (
        list(Payment.objects.values_list("id", "status", "amount_tiyin")),
        list(PaymentAllocation.objects.values_list("id", "amount_tiyin")),
        list(CreditEntry.objects.values_list("id", "amount_tiyin")),
        list(ProviderTransaction.objects.values_list("id", "status")),
    )
    assert before == after


def test_mismatch_is_audited(payme_settings, pending_payment):
    from apps.audit.models import AuditLog

    ProviderTransaction.objects.create(
        payment=pending_payment, provider="PAYME",
        provider_event_id="a" * 24,
        status=ProviderTransactionStatus.SUCCEEDED,
        amount_tiyin=pending_payment.amount_tiyin, provider_state=2,
    )
    out = StringIO()
    try:
        call_command("reconcile_payments", provider="payme", as_json=True, stdout=out)
    except SystemExit:
        pass
    assert AuditLog.objects.filter(
        action="PAYMENT_RECONCILIATION_MISMATCH"
    ).exists()


def test_human_readable_report_marks_critical_findings(
    payme_settings, pending_payment
):
    ProviderTransaction.objects.create(
        payment=pending_payment,
        provider="PAYME",
        provider_event_id="h" * 24,
        status=ProviderTransactionStatus.SUCCEEDED,
        amount_tiyin=pending_payment.amount_tiyin,
        provider_state=2,
    )
    out = StringIO()
    with pytest.raises(SystemExit):
        call_command(
            "reconcile_payments", provider="payme", no_audit=True, stdout=out
        )
    rendered = out.getvalue()
    assert "PROVIDER_PAID_LOCAL_PENDING" in rendered
    assert "ARALASHUV KERAK" in rendered
    assert "read-only" in rendered


def test_human_readable_clean_single_date_report(
    payme_settings, pending_payment
):
    out = StringIO()
    day = timezone.localdate().isoformat()
    call_command(
        "reconcile_payments",
        provider="payme",
        date=day,
        no_audit=True,
        stdout=out,
    )
    assert day in out.getvalue()
    assert "Nomuvofiqlik topilmadi" in out.getvalue()


def test_reconciliation_rejects_invalid_date_ranges(payme_settings):
    with pytest.raises(CommandError, match="formati noto'g'ri"):
        call_command("reconcile_payments", date="not-a-date")
    with pytest.raises(CommandError, match="oldin bo'lolmaydi"):
        call_command(
            "reconcile_payments",
            date_from="2026-09-02",
            date_to="2026-09-01",
        )


def test_detects_allocation_gap(payme_settings, pending_payment):
    from apps.payments.models import Payment

    now = timezone.now()
    Payment.objects.filter(pk=pending_payment.pk).update(
        provider="PAYME",
        status=PaymentStatus.CONFIRMED,
        confirmed_at=now,
        paid_at=now,
    )
    ProviderTransaction.objects.create(
        payment=pending_payment,
        provider="PAYME",
        provider_event_id="g" * 24,
        status=ProviderTransactionStatus.SUCCEEDED,
        amount_tiyin=pending_payment.amount_tiyin,
        provider_state=2,
    )
    report = _run(provider="payme")
    assert "ALLOCATION_GAP" in [f["code"] for f in report["findings"]]


# ---------------------------------------------------------------- tuzatish
def test_correction_requires_reason(finance_admin, pending_payment):
    from django.core.management.base import CommandError

    with pytest.raises(CommandError, match="Sabab"):
        call_command(
            "apply_payment_correction",
            payment=str(pending_payment.public_id),
            action="confirm", reason="qisqa", actor=finance_admin.phone_normalized,
            yes=True,
        )


def test_correction_requires_permission(seller, pending_payment):
    """Faol, lekin PAYMENT_REVERSE ruxsati yo'q foydalanuvchi rad etiladi."""
    from django.core.management.base import CommandError

    from apps.users.constants import UserStatus

    seller.status = UserStatus.ACTIVE
    seller.save(update_fields=["status"])

    with pytest.raises(CommandError, match="ruxsati yo'q"):
        call_command(
            "apply_payment_correction",
            payment=str(pending_payment.public_id),
            action="confirm",
            reason="Payme CheckTransaction state=2, callback yetib kelmagan",
            actor=seller.phone_normalized, yes=True,
        )


def test_correction_confirms_with_audit(finance_admin, pending_payment, charges):
    from apps.audit.models import AuditLog

    call_command(
        "apply_payment_correction",
        payment=str(pending_payment.public_id),
        action="confirm",
        reason="Payme CheckTransaction state=2, callback yetib kelmagan",
        actor=finance_admin.phone_normalized, yes=True, stdout=StringIO(),
    )
    pending_payment.refresh_from_db()
    assert pending_payment.status == PaymentStatus.CONFIRMED
    entry = AuditLog.objects.get(action="PAYMENT_CORRECTION_APPLIED")
    assert entry.actor_user_id == finance_admin.id
    assert entry.metadata["action"] == "confirm"
    assert "callback" in entry.metadata["reason"]


def test_correction_rejects_suspended_actor(finance_admin, pending_payment):
    from django.core.management.base import CommandError

    from apps.users.constants import UserStatus

    finance_admin.status = UserStatus.SUSPENDED
    finance_admin.save(update_fields=["status"])

    with pytest.raises(CommandError, match="faol emas"):
        call_command(
            "apply_payment_correction",
            payment=str(pending_payment.public_id),
            action="confirm",
            reason="Payme CheckTransaction state=2, callback yetib kelmagan",
            actor=finance_admin.phone_normalized, yes=True,
        )
    pending_payment.refresh_from_db()
    assert pending_payment.status == PaymentStatus.PENDING
