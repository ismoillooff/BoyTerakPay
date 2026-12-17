"""
Hisoblanma hayot sikli: yaratish, bekor qilish, ozod qilish, holat hosilasi.

Asosiy qoida: moliyaviy yozuv QAYTA YOZILMAYDI.
"""

from datetime import date

import pytest

from apps.audit.constants import AuditAction
from apps.audit.models import AuditLog
from apps.billing import services
from apps.billing.constants import ChargeSource, DailyChargeStatus
from apps.billing.exceptions import ChargeAlreadyExists, ChargeNotCancellable
from apps.billing.models import DailyCharge
from apps.billing.services import generate_charges_for_date
from core.exceptions import ValidationError

pytestmark = pytest.mark.django_db

DAY = date(2026, 6, 15)


# ---------------------------------------------------------------- qo'lda yaratish
def test_manual_charge_requires_reason(contract, finance_admin):
    with pytest.raises(ValidationError):
        services.create_manual_charge(
            contract=contract, billing_date=DAY, actor=finance_admin, reason="   "
        )


def test_manual_charge_uses_effective_rate_when_amount_omitted(contract, finance_admin):
    charge = services.create_manual_charge(
        contract=contract, billing_date=DAY, actor=finance_admin,
        reason="Scheduler ishlamay qolgan kun",
    )

    assert charge.payable_amount_tiyin == 5_000_000
    assert charge.source == ChargeSource.ADMIN_MANUAL
    assert charge.created_by_id == finance_admin.id
    assert charge.manual_reason == "Scheduler ishlamay qolgan kun"


def test_manual_charge_supports_discount(contract, finance_admin):
    charge = services.create_manual_charge(
        contract=contract, billing_date=DAY, actor=finance_admin,
        reason="Bayram chegirmasi", amount_tiyin=5_000_000, discount_tiyin=1_000_000,
    )

    assert charge.original_amount_tiyin == 5_000_000
    assert charge.discount_amount_tiyin == 1_000_000
    assert charge.payable_amount_tiyin == 4_000_000


def test_manual_charge_rejects_discount_over_amount(contract, finance_admin):
    with pytest.raises(ValidationError):
        services.create_manual_charge(
            contract=contract, billing_date=DAY, actor=finance_admin,
            reason="Test", amount_tiyin=1_000_000, discount_tiyin=2_000_000,
        )


def test_manual_charge_blocked_when_active_charge_exists(contract, finance_admin):
    generate_charges_for_date(DAY)

    with pytest.raises(ChargeAlreadyExists):
        services.create_manual_charge(
            contract=contract, billing_date=DAY, actor=finance_admin, reason="Takror"
        )


def test_manual_charge_is_audited(contract, finance_admin):
    services.create_manual_charge(
        contract=contract, billing_date=DAY, actor=finance_admin, reason="Sabab"
    )

    entry = AuditLog.objects.get(action=AuditAction.DAILY_CHARGE_MANUAL_CREATED)
    assert entry.actor_user_id == finance_admin.id
    assert entry.metadata["reason"] == "Sabab"


# ---------------------------------------------------------------- bekor qilish
def test_cancel_requires_reason(contract, finance_admin):
    generate_charges_for_date(DAY)
    charge = DailyCharge.objects.get()

    with pytest.raises(ValidationError):
        services.cancel_charge(charge=charge, actor=finance_admin, reason="")


def test_cancel_keeps_the_record(contract, finance_admin):
    """Destruktiv o'chirish YO'Q — yozuv qoladi (F-3 invarianti)."""
    generate_charges_for_date(DAY)
    charge = DailyCharge.objects.get()

    services.cancel_charge(charge=charge, actor=finance_admin, reason="Xato stavka")

    charge.refresh_from_db()
    assert DailyCharge.objects.count() == 1
    assert charge.status == DailyChargeStatus.CANCELLED
    assert charge.cancelled_by_id == finance_admin.id
    assert charge.cancelled_at is not None
    assert charge.cancel_reason == "Xato stavka"


def test_cancel_twice_is_rejected(contract, finance_admin):
    generate_charges_for_date(DAY)
    charge = DailyCharge.objects.get()
    services.cancel_charge(charge=charge, actor=finance_admin, reason="Xato")

    with pytest.raises(ChargeNotCancellable):
        services.cancel_charge(charge=charge, actor=finance_admin, reason="Yana")


def test_paid_charge_cannot_be_cancelled(contract, finance_admin):
    generate_charges_for_date(DAY)
    charge = DailyCharge.objects.get()
    charge.status = DailyChargeStatus.PAID
    charge.save(update_fields=["status"])

    with pytest.raises(ChargeNotCancellable):
        services.cancel_charge(charge=charge, actor=finance_admin, reason="Xato")


def test_cancel_is_audited(contract, finance_admin):
    generate_charges_for_date(DAY)
    services.cancel_charge(
        charge=DailyCharge.objects.get(), actor=finance_admin, reason="Sabab"
    )

    entry = AuditLog.objects.get(action=AuditAction.DAILY_CHARGE_CANCELLED)
    assert entry.before["status"] == DailyChargeStatus.UNPAID
    assert entry.after["status"] == DailyChargeStatus.CANCELLED


def test_database_rejects_cancelled_without_reason(contract):
    """CHECK constraint: bekor qilingan yozuvda sabab MAJBURIY."""
    from django.db import IntegrityError, transaction
    from django.utils import timezone

    generate_charges_for_date(DAY)
    charge = DailyCharge.objects.get()

    with pytest.raises(IntegrityError), transaction.atomic():
        DailyCharge.objects.filter(pk=charge.pk).update(
            status=DailyChargeStatus.CANCELLED,
            cancelled_at=timezone.now(),
            cancel_reason="",
        )


# ---------------------------------------------------------------- ozod qilish
def test_exempt_requires_reason(contract, finance_admin):
    generate_charges_for_date(DAY)

    with pytest.raises(ValidationError):
        services.exempt_charge(
            charge=DailyCharge.objects.get(), actor=finance_admin, reason=""
        )


def test_exempt_marks_and_audits(contract, finance_admin):
    generate_charges_for_date(DAY)
    charge = services.exempt_charge(
        charge=DailyCharge.objects.get(), actor=finance_admin, reason="Bayram"
    )

    assert charge.status == DailyChargeStatus.EXEMPT
    assert charge.exempted_by_id == finance_admin.id
    assert AuditLog.objects.filter(action=AuditAction.DAILY_CHARGE_EXEMPTED).exists()


def test_cancelled_charge_cannot_be_exempted(contract, finance_admin):
    generate_charges_for_date(DAY)
    charge = DailyCharge.objects.get()
    services.cancel_charge(charge=charge, actor=finance_admin, reason="Xato")

    with pytest.raises(ChargeNotCancellable):
        services.exempt_charge(charge=charge, actor=finance_admin, reason="Bayram")


# ---------------------------------------------------------------- holat hosilasi
@pytest.mark.parametrize(
    "paid,expected",
    [
        (0, DailyChargeStatus.UNPAID),
        (-100, DailyChargeStatus.UNPAID),
        (1, DailyChargeStatus.PARTIAL),
        (2_500_000, DailyChargeStatus.PARTIAL),
        (4_999_999, DailyChargeStatus.PARTIAL),
        (5_000_000, DailyChargeStatus.PAID),
        (9_999_999, DailyChargeStatus.PAID),  # ortiqcha to'lov ham PAID
    ],
)
def test_status_is_derived_from_paid_amount(contract, paid, expected):
    generate_charges_for_date(DAY)
    charge = DailyCharge.objects.get()

    assert services.recalculate_status(charge, paid) == expected


@pytest.mark.parametrize(
    "status", [DailyChargeStatus.CANCELLED, DailyChargeStatus.EXEMPT]
)
def test_explicit_statuses_are_not_overridden_by_payment(contract, status):
    """
    10-talab: EXEMPT va CANCELLED aniq biznes qarorlari.

    To'lov kelgani ularni o'zgartirmaydi — aks holda bekor qilingan
    hisoblanma to'lov tufayli «tirilib» ketardi.
    """
    generate_charges_for_date(DAY)
    charge = DailyCharge.objects.get()
    charge.status = status

    assert services.recalculate_status(charge, 5_000_000) == status


# ---------------------------------------------------------------- arifmetika
def test_database_enforces_payable_arithmetic(contract):
    """payable = original − discount DB darajasida ham majburiy."""
    from django.db import IntegrityError, transaction

    generate_charges_for_date(DAY)

    with pytest.raises(IntegrityError), transaction.atomic():
        DailyCharge.objects.filter(pk=DailyCharge.objects.get().pk).update(
            payable_amount_tiyin=999
        )
