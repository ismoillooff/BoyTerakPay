"""
QR to'lov oqimi — F-8 va F-9 invariantlari.

  F-9: to'lovni FAQAT provayder tasdiqlaydi. Brauzer redirect'i,
       pattachining bosishi yoki QR mazmuni tasdiqlash EMAS.
  F-8: webhook idempotent — bir hodisa o'n marta kelsa ham effekt bir marta.
"""

import hashlib
import hmac
import json
from datetime import timedelta

import pytest
from django.utils import timezone

from apps.billing.constants import DailyChargeStatus
from apps.billing.models import DailyCharge
from apps.billing.services import generate_charges_for_date
from apps.payments.constants import PaymentProvider, PaymentStatus
from apps.payments.models import Payment, ProviderTransaction
from apps.qr_payments import services
from apps.qr_payments.constants import PaymentSessionStatus
from apps.qr_payments.models import PaymentSession, hash_token
from apps.tenants.models import Tenant
from core.dates import business_today
from core.exceptions import NotFoundError

pytestmark = pytest.mark.django_db

TODAY = business_today()
WEBHOOK_URL = "/api/v1/webhooks/payments/MOCK/"


@pytest.fixture
def charged(contract):
    generate_charges_for_date(TODAY)
    return contract


@pytest.fixture
def session(seller, charged, collector, place_a024):
    return services.create_session(
        collector=collector,
        tenant=Tenant.objects.get(user=seller),
        market_place=place_a024,
        amount_tiyin=5_000_000,
    )


def signed_post(api_client, payload: dict, *, secret="test-webhook-secret"):
    body = json.dumps(payload).encode()
    signature = hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()
    return api_client.post(
        WEBHOOK_URL, data=body, content_type="application/json",
        HTTP_X_SIGNATURE=signature,
    )


def prepared(session_obj, api_client):
    """Sessiyaga kutilayotgan to'lovni biriktiradi (sotuvchi provayderni tanladi)."""
    services.attach_pending_payment(session_obj, provider=PaymentProvider.MOCK)
    session_obj.refresh_from_db()
    return session_obj


# ---------------------------------------------------------------- yaratish
def test_token_is_never_stored_in_plain_text(session):
    session_obj, token = session
    assert token
    assert session_obj.token_hash == hash_token(token)
    assert token not in json.dumps(
        list(PaymentSession.objects.values("token_hash", "amount_tiyin"))
    )


def test_session_resolves_by_token(session):
    session_obj, token = session
    assert services.resolve_token(token).id == session_obj.id


def test_unknown_token_is_not_found(session):
    with pytest.raises(NotFoundError):
        services.resolve_token("nonexistent-token")


def test_expired_session_is_closed_lazily(session):
    session_obj, token = session
    PaymentSession.objects.filter(pk=session_obj.pk).update(
        expires_at=timezone.now() - timedelta(seconds=1)
    )

    resolved = services.resolve_token(token)

    assert resolved.status == PaymentSessionStatus.EXPIRED
    assert resolved.is_open is False


def test_public_endpoint_hides_internal_ids(api_client, session):
    _, token = session
    body = api_client.get(f"/api/v1/qr/{token}/").json()

    assert body["market_place_code"] == "A-024"
    assert body["amount_tiyin"] == 5_000_000
    assert "tenant_id" not in body
    assert "contract" not in body


def test_cancelled_session_cannot_be_paid(session):
    session_obj, _ = session
    services.cancel_session(session_obj, actor=session_obj.collector)
    session_obj.refresh_from_db()

    assert session_obj.status == PaymentSessionStatus.CANCELLED
    assert session_obj.is_open is False


# ---------------------------------------------------------------- webhook
def test_webhook_confirms_payment_and_closes_charge(api_client, session, charged):
    session_obj, _ = session
    prepared(session_obj, api_client)

    response = signed_post(
        api_client,
        {
            "event_id": "evt-1",
            "session": str(session_obj.public_id),
            "status": "SUCCEEDED",
            "amount_tiyin": 5_000_000,
        },
    )

    assert response.status_code == 200
    session_obj.refresh_from_db()
    assert session_obj.status == PaymentSessionStatus.PAID
    assert session_obj.payment.status == PaymentStatus.CONFIRMED
    assert DailyCharge.objects.get(contract=charged).status == DailyChargeStatus.PAID


def test_webhook_is_idempotent(api_client, session, charged):
    """F-8: takroriy hodisa ikkinchi marta pul yozmaydi."""
    session_obj, _ = session
    prepared(session_obj, api_client)
    payload = {
        "event_id": "evt-2",
        "session": str(session_obj.public_id),
        "status": "SUCCEEDED",
        "amount_tiyin": 5_000_000,
    }

    signed_post(api_client, payload)
    second = signed_post(api_client, payload)

    assert second.json()["duplicate"] is True
    assert ProviderTransaction.objects.count() == 1
    assert Payment.objects.filter(status=PaymentStatus.CONFIRMED).count() == 1


def test_webhook_without_signature_is_rejected(api_client, session):
    session_obj, _ = session
    prepared(session_obj, api_client)

    response = api_client.post(
        WEBHOOK_URL,
        data=json.dumps({"event_id": "x", "session": str(session_obj.public_id)}),
        content_type="application/json",
    )

    assert response.status_code == 401
    assert Payment.objects.filter(status=PaymentStatus.CONFIRMED).count() == 0


def test_webhook_with_wrong_signature_is_rejected(api_client, session):
    session_obj, _ = session
    prepared(session_obj, api_client)

    response = signed_post(
        api_client,
        {"event_id": "x", "session": str(session_obj.public_id), "status": "SUCCEEDED"},
        secret="wrong-secret",
    )

    assert response.status_code == 401


def test_webhook_rejects_amount_mismatch(api_client, session, charged):
    """Provayder yuborgan summa serverdagi summadan farq qilsa — tasdiqlanmaydi."""
    session_obj, _ = session
    prepared(session_obj, api_client)

    response = signed_post(
        api_client,
        {
            "event_id": "evt-3",
            "session": str(session_obj.public_id),
            "status": "SUCCEEDED",
            "amount_tiyin": 1,
        },
    )

    assert response.status_code == 400
    session_obj.refresh_from_db()
    assert session_obj.status == PaymentSessionStatus.PENDING
    assert DailyCharge.objects.get(contract=charged).status == DailyChargeStatus.UNPAID


def test_failed_webhook_marks_payment_failed(api_client, session, charged):
    session_obj, _ = session
    prepared(session_obj, api_client)

    signed_post(
        api_client,
        {
            "event_id": "evt-4",
            "session": str(session_obj.public_id),
            "status": "CANCELLED",
        },
    )

    session_obj.refresh_from_db()
    assert session_obj.payment.status == PaymentStatus.FAILED
    assert session_obj.status == PaymentSessionStatus.PENDING
    assert DailyCharge.objects.get(contract=charged).status == DailyChargeStatus.UNPAID


def test_paid_session_is_not_reusable(api_client, session, charged):
    """15-bo'lim: QR bir martalik."""
    session_obj, token = session
    prepared(session_obj, api_client)
    signed_post(
        api_client,
        {
            "event_id": "evt-5",
            "session": str(session_obj.public_id),
            "status": "SUCCEEDED",
            "amount_tiyin": 5_000_000,
        },
    )

    resolved = services.resolve_token(token)
    assert resolved.is_open is False
    response = api_client.post(f"/api/v1/qr/{token}/intent/", {"provider": "MOCK"})
    assert response.status_code == 409
