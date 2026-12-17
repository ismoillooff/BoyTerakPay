"""
Provayder summasi mos kelmasa (soxtalashtirish signali) audit izi qoladi.

Click `_prepare`/`_complete` va Payme `CreateTransaction` summani atomic blok
ichida tekshiradi; xato protokol javobiga aylantiriladi (HTTP 200), lekin
tranzaksiya rollback bo'ladi. `audit.record_denied` yozuvni rollbackdan keyin
saqlaydi (release gate G-M1).
"""

from __future__ import annotations

import pytest
from django.utils import timezone

from apps.audit.models import AuditLog
from apps.payments.constants import PaymentStatus
from apps.payments.models import ProviderTransaction
from apps.payments.providers.click import ClickError
from apps.payments.providers.payme import PaymeErrorCode
from apps.payments.tests.conftest import click_prepare_payload, payme_account, payme_call

pytestmark = pytest.mark.django_db


def _mismatch_rows(payment):
    return list(AuditLog.objects.filter(
        entity_type="Payment", entity_id=str(payment.id), outcome="FAILURE",
        metadata__reason="amount_mismatch",
    ))


def test_click_wrong_amount_is_audited(client, click_settings, pending_payment):
    response = client.post(
        "/api/v1/payments/click/prepare/",
        data=click_prepare_payload(pending_payment, amount="40000.00"),
    )
    assert response.json()["error"] == ClickError.INCORRECT_AMOUNT
    assert not ProviderTransaction.objects.exists()

    rows = _mismatch_rows(pending_payment)
    assert len(rows) == 1
    assert rows[0].metadata["provider"] == "CLICK"
    assert rows[0].metadata["reported_tiyin"] == 4_000_000
    assert rows[0].metadata["channel"] == "provider"
    # Faqat summa faktlari — imzo, secret yoki xom payload auditga tushmaydi.
    assert set(rows[0].metadata) == {
        "provider", "reason", "expected_tiyin", "reported_tiyin", "channel",
    }
    pending_payment.refresh_from_db()
    assert pending_payment.status == PaymentStatus.PENDING


def test_payme_wrong_amount_is_audited(client, payme_settings, pending_payment):
    response = payme_call(client, "CreateTransaction", {
        "id": "e" * 24, "time": int(timezone.now().timestamp() * 1000), "amount": 999,
        "account": payme_account(pending_payment),
    })
    assert response.json()["error"]["code"] == PaymeErrorCode.INVALID_AMOUNT
    assert not ProviderTransaction.objects.exists()

    rows = _mismatch_rows(pending_payment)
    assert len(rows) == 1
    assert rows[0].metadata["provider"] == "PAYME"
    assert rows[0].metadata["reported_tiyin"] == 999
