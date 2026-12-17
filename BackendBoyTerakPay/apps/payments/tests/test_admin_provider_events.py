"""Provayder hodisalari va hisoblash yugurishlari — admin ko'rinishi (faqat o'qish)."""

from __future__ import annotations

import pytest

from apps.billing.services import generate_charges_for_date
from apps.payments.constants import WebhookProcessingStatus
from apps.payments.models import PaymentWebhookEvent, ProviderTransaction

pytestmark = pytest.mark.django_db


def test_provider_transactions_hide_raw_payload(authed_client, finance_admin, pending_payment):
    ProviderTransaction.objects.create(
        payment=pending_payment, provider="PAYME", provider_event_id="tx-1",
        status="CREATED", amount_tiyin=pending_payment.amount_tiyin,
        raw_payload={"secret": "maxfiy"},
    )
    body = authed_client(finance_admin).get("/api/v1/admin/payments/provider-events/").json()

    row = body["results"][0]
    assert row["provider_event_id"] == "tx-1"
    assert row["amount_matches"] is True
    assert "raw_payload" not in row


def test_provider_events_require_payment_view(authed_client, seller):
    assert authed_client(seller).get("/api/v1/admin/payments/provider-events/").status_code == 403


def test_unlinked_webhooks_hidden_from_market_scope(authed_client, finance_admin):
    """To'lovsiz (rad etilgan) callback bozorga bog'lanmaydi — bozor admini ko'rmaydi."""
    PaymentWebhookEvent.objects.create(
        provider="CLICK", operation="prepare", processing_status=WebhookProcessingStatus.REJECTED,
    )
    body = authed_client(finance_admin).get(
        "/api/v1/admin/payments/provider-events/?kind=webhooks"
    ).json()
    assert body["count"] == 0


def test_unknown_kind_is_validation_error(authed_client, finance_admin):
    response = authed_client(finance_admin).get("/api/v1/admin/payments/provider-events/?kind=x")
    assert response.status_code == 400


def test_billing_runs_listed(authed_client, finance_admin, contract):
    from datetime import date

    generate_charges_for_date(date(2026, 6, 15))
    body = authed_client(finance_admin).get("/api/v1/billing/runs/").json()

    assert body["count"] >= 1
    run = body["results"][0]
    assert run["billing_date"] == "2026-06-15"
    assert run["charges_created"] == 1


def test_billing_runs_require_health_permission(authed_client, cashier):
    assert authed_client(cashier).get("/api/v1/billing/runs/").status_code == 403
