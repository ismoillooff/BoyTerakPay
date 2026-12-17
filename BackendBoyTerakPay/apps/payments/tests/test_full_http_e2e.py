"""Critical online flow over real TCP sockets against an isolated test DB."""

from __future__ import annotations

import json
from urllib.parse import urlencode
from urllib.request import Request, urlopen

import pytest
from django.conf import settings

from apps.notifications.constants import TelegramDeliveryStatus
from apps.notifications.models import Notification
from apps.payments.constants import PaymentStatus
from apps.payments.models import Payment, PaymentAllocation, ProviderTransaction
from apps.payments.tests.conftest import click_complete_payload, click_prepare_payload
from apps.qr_payments.constants import PaymentSessionStatus
from apps.qr_payments.services import create_session
from apps.users.constants import TelegramLinkStatus, UserStatus
from core.tokens import AUDIENCE_MINIAPP, issue_token

pytestmark = pytest.mark.django_db(transaction=True)


def _token(user):
    user.telegram_user_id = 88001
    user.telegram_link_status = TelegramLinkStatus.LINKED
    user.status = UserStatus.ACTIVE
    user.save()
    return issue_token(
        user_id=user.id,
        audience=AUDIENCE_MINIAPP,
        ttl_seconds=settings.JWT_MINIAPP_ACCESS_TTL_SECONDS,
    )


def _json(server, method, path, *, body=None, token=None):
    headers = {"Content-Type": "application/json", "User-Agent": "BoyTerakPay-HTTP-E2E/1.0"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    request = Request(
        f"{server.url}{path}", method=method, headers=headers,
        data=None if body is None else json.dumps(body).encode(),
    )
    with urlopen(request, timeout=5) as response:
        return response.status, json.loads(response.read())


def _form(server, path, body):
    request = Request(
        f"{server.url}{path}", method="POST",
        headers={
            "Content-Type": "application/x-www-form-urlencoded",
            "User-Agent": "BoyTerakPay-HTTP-E2E/1.0",
        },
        data=urlencode(body).encode(),
    )
    with urlopen(request, timeout=5) as response:
        return response.status, json.loads(response.read())


def test_real_http_seller_click_callback_fifo_and_trace(
    live_server, seller, charges, click_settings
):
    token = _token(seller)
    status, created = _json(
        live_server, "POST", "/api/v1/seller/payments/create/",
        token=token, body={"amount_tiyin": 5_000_000, "provider": "CLICK"},
    )
    assert status == 201
    payment = Payment.objects.get(public_id=created["payment_id"])

    status, prepared = _form(
        live_server, "/api/v1/payments/click/prepare/",
        click_prepare_payload(payment),
    )
    assert status == 200 and prepared["error"] == 0
    status, completed = _form(
        live_server, "/api/v1/payments/click/complete/",
        click_complete_payload(payment, prepared["merchant_prepare_id"]),
    )
    assert status == 200 and completed["error"] == 0

    payment.refresh_from_db()
    allocations = list(PaymentAllocation.objects.filter(payment=payment))
    assert payment.status == PaymentStatus.CONFIRMED
    assert len(allocations) == 1
    assert allocations[0].daily_charge_id == charges[0].id
    assert sum(row.amount_tiyin for row in allocations) == payment.amount_tiyin
    assert ProviderTransaction.objects.filter(payment=payment, status="SUCCEEDED").count() == 1
    notification = Notification.objects.get(recipient=seller)
    assert notification.telegram_status == TelegramDeliveryStatus.PENDING

    status, receipt = _json(
        live_server, "GET", f"/api/v1/seller/payments/{payment.public_id}/", token=token
    )
    assert status == 200
    assert receipt["display_status"] == "PAID"
    assert receipt["allocated_tiyin"] == payment.amount_tiyin


def test_real_http_qr_resolve_intent_callback_and_single_use(
    live_server, seller, collector, contract, charges, click_settings
):
    session, qr_token = create_session(
        collector=collector,
        tenant=contract.tenant,
        market_place=contract.market_place,
        amount_tiyin=5_000_000,
    )

    status, card = _json(live_server, "GET", f"/api/v1/qr/{qr_token}/")
    assert status == 200
    assert card["is_open"] is True
    assert "tenant_id" not in card

    status, intent = _json(
        live_server,
        "POST",
        f"/api/v1/qr/{qr_token}/intent/",
        body={"provider": "CLICK"},
    )
    assert status == 201
    payment = Payment.objects.get(public_id=intent["reference"])

    status, prepared = _form(
        live_server,
        "/api/v1/payments/click/prepare/",
        click_prepare_payload(payment),
    )
    assert status == 200 and prepared["error"] == 0
    status, completed = _form(
        live_server,
        "/api/v1/payments/click/complete/",
        click_complete_payload(payment, prepared["merchant_prepare_id"]),
    )
    assert status == 200 and completed["error"] == 0

    session.refresh_from_db()
    payment.refresh_from_db()
    assert session.status == PaymentSessionStatus.PAID
    assert payment.status == PaymentStatus.CONFIRMED
    assert PaymentAllocation.objects.filter(payment=payment).count() == 1
    assert Notification.objects.filter(recipient=seller).exists()
    assert Notification.objects.filter(recipient=collector).exists()

    status, used = _json(live_server, "GET", f"/api/v1/qr/{qr_token}/")
    assert status == 200 and used["is_open"] is False
