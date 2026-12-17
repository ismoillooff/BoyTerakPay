"""Kassadan bankka topshirish (admin)."""

import uuid

import pytest

from apps.audit.constants import AuditAction
from apps.audit.models import AuditLog
from apps.cashbox.constants import CashboxEntryType
from apps.cashbox.models import CashboxEntry
from core.dates import business_today

pytestmark = pytest.mark.django_db


def _fund(market, amount):
    CashboxEntry.objects.create(
        market=market, entry_type=CashboxEntryType.ADJUSTMENT, amount_tiyin=amount,
        business_date=business_today(), note="boshlang'ich", idempotency_key=uuid.uuid4().hex,
    )


def payload(market, **extra):
    return {
        "market_id": market.id, "amount_tiyin": 1_000_000, "document_reference": "INK-77",
        "reason": "Kunlik inkassatsiya", "confirmation": market.code,
        "idempotency_key": uuid.uuid4().hex, **extra,
    }


def test_deposit_creates_negative_entry(authed_client, finance_admin, market):
    _fund(market, 5_000_000)
    response = authed_client(finance_admin).post("/api/v1/admin/cashbox/deposits/", payload(market), format="json")

    assert response.status_code == 201
    assert response.json()["entry_type"] == "DEPOSIT"
    assert response.json()["amount_tiyin"] == -1_000_000
    assert AuditLog.objects.filter(action=AuditAction.CASHBOX_DEPOSITED).exists()


def test_deposit_cannot_exceed_balance(authed_client, finance_admin, market):
    _fund(market, 500_000)
    response = authed_client(finance_admin).post("/api/v1/admin/cashbox/deposits/", payload(market), format="json")
    assert response.status_code == 409


def test_deposit_requires_document_and_confirmation(authed_client, finance_admin, market):
    _fund(market, 5_000_000)
    client = authed_client(finance_admin)
    assert client.post("/api/v1/admin/cashbox/deposits/", payload(market, document_reference=""), format="json").status_code == 400
    assert client.post("/api/v1/admin/cashbox/deposits/", payload(market, confirmation="XX"), format="json").status_code == 400


def test_deposit_is_idempotent(authed_client, finance_admin, market):
    _fund(market, 5_000_000)
    client = authed_client(finance_admin)
    body = payload(market)
    first = client.post("/api/v1/admin/cashbox/deposits/", body, format="json").json()
    second = client.post("/api/v1/admin/cashbox/deposits/", body, format="json").json()
    assert first["public_id"] == second["public_id"]
    assert CashboxEntry.objects.filter(entry_type=CashboxEntryType.DEPOSIT).count() == 1


def test_deposit_requires_adjust_permission(authed_client, market_admin, market):
    response = authed_client(market_admin).post("/api/v1/admin/cashbox/deposits/", payload(market), format="json")
    assert response.status_code == 403
