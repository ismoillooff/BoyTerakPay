"""
Sotuvchi va admin to'lov API testlari (§9, §10, §11, §44, §45, §56).

ASOSIY TEKSHIRUV: frontend yuborgan `tenant_id` ga ISHONILMAYDI va
frontend hech qanday yo'l bilan to'lovni PAID qila olmaydi.
"""

from __future__ import annotations

import pytest

from apps.payments.constants import PaymentStatus
from apps.payments.models import Payment

pytestmark = pytest.mark.django_db

CREATE = "/api/v1/seller/payments/create/"


# ---------------------------------------------------------------- yaratish
def test_seller_creates_payme_payment(miniapp_client, seller, payme_settings, contract):
    client = miniapp_client(seller)
    response = client.post(CREATE, {
        "market_place_id": contract.market_place_id,
        "amount_tiyin": 5_000_000,
        "provider": "PAYME",
    }, format="json")

    assert response.status_code == 201
    body = response.json()
    assert body["provider"] == "PAYME"
    assert body["amount_tiyin"] == 5_000_000
    assert body["status"] == PaymentStatus.PENDING
    assert body["display_status"] == "PENDING"
    assert body["checkout_url"].startswith("https://test.paycom.uz/")
    assert body["expires_at"]

    payment = Payment.objects.get(public_id=body["payment_id"])
    assert payment.tenant.user_id == seller.id
    assert payment.status == PaymentStatus.PENDING


def test_seller_creates_click_payment(miniapp_client, seller, click_settings, contract):
    client = miniapp_client(seller)
    response = client.post(CREATE, {
        "market_place_id": contract.market_place_id,
        "amount_tiyin": 5_000_000,
        "provider": "CLICK",
    }, format="json")
    assert response.status_code == 201
    assert response.json()["checkout_url"].startswith(
        "https://my.click.uz/services/pay/"
    )


def test_response_never_contains_secret(
    miniapp_client, seller, payme_settings, click_settings, contract
):
    client = miniapp_client(seller)
    for provider in ("PAYME", "CLICK"):
        response = client.post(CREATE, {
            "market_place_id": contract.market_place_id,
            "amount_tiyin": 5_000_000,
            "provider": provider,
        }, format="json")
        text = response.content.decode()
        assert payme_settings.PAYME_TEST_KEY not in text
        assert click_settings.CLICK_SECRET_KEY not in text


# ---------------------------------------------------------------- egalik
def test_foreign_market_place_is_rejected(
    miniapp_client, seller, second_seller, payme_settings, other_place
):
    """
    Begona savdo joyi ID si berilsa 404.

    So'rovdagi ID egalikni KENGAYTIRA olmaydi (§9).
    """
    client = miniapp_client(seller)
    response = client.post(CREATE, {
        "market_place_id": other_place.id,
        "amount_tiyin": 5_000_000,
        "provider": "PAYME",
    }, format="json")
    assert response.status_code == 404


def test_tenant_id_in_body_is_ignored(
    miniapp_client, seller, second_seller, payme_settings, contract
):
    """Tanadagi `tenant_id` E'TIBORGA OLINMAYDI — server o'zi aniqlaydi."""
    from apps.tenants.models import Tenant

    foreign_tenant = Tenant.objects.get(user=second_seller)
    client = miniapp_client(seller)
    response = client.post(CREATE, {
        "market_place_id": contract.market_place_id,
        "amount_tiyin": 5_000_000,
        "provider": "PAYME",
        "tenant_id": foreign_tenant.id,
        "status": "CONFIRMED",
    }, format="json")

    assert response.status_code == 201
    payment = Payment.objects.get(public_id=response.json()["payment_id"])
    assert payment.tenant_id != foreign_tenant.id
    assert payment.tenant.user_id == seller.id
    # Tanadagi `status` ham e'tiborga olinmaydi (F-9).
    assert payment.status == PaymentStatus.PENDING


def test_collector_cannot_create_seller_payment(
    miniapp_client, collector, payme_settings
):
    client = miniapp_client(collector, telegram_user_id=200_001)
    response = client.post(CREATE, {
        "amount_tiyin": 5_000_000, "provider": "PAYME",
    }, format="json")
    assert response.status_code == 403


def test_anonymous_cannot_create_payment(api_client, payme_settings):
    response = api_client.post(CREATE, {
        "amount_tiyin": 5_000_000, "provider": "PAYME",
    }, format="json")
    assert response.status_code in (401, 403)


# ---------------------------------------------------------------- validatsiya
def test_amount_below_minimum_is_rejected(
    miniapp_client, seller, payme_settings, contract, settings
):
    settings.PAYMENT_MIN_AMOUNT_TIYIN = 100_000
    client = miniapp_client(seller)
    response = client.post(CREATE, {
        "market_place_id": contract.market_place_id,
        "amount_tiyin": 500,
        "provider": "PAYME",
    }, format="json")
    assert response.status_code == 400
    assert response.json()["error"]["code"] == "validation_error"


def test_amount_above_maximum_is_rejected(
    miniapp_client, seller, payme_settings, contract, settings
):
    settings.PAYMENT_MAX_AMOUNT_TIYIN = 10_000_000
    client = miniapp_client(seller)
    response = client.post(CREATE, {
        "market_place_id": contract.market_place_id,
        "amount_tiyin": 99_000_000,
        "provider": "PAYME",
    }, format="json")
    assert response.status_code == 400


def test_zero_amount_is_rejected(miniapp_client, seller, payme_settings, contract):
    client = miniapp_client(seller)
    response = client.post(CREATE, {
        "market_place_id": contract.market_place_id,
        "amount_tiyin": 0,
        "provider": "PAYME",
    }, format="json")
    assert response.status_code == 400


def test_disabled_provider_is_rejected(miniapp_client, seller, settings, contract):
    settings.PAYME_ENABLED = False
    settings.CLICK_ENABLED = False
    client = miniapp_client(seller)
    response = client.post(CREATE, {
        "market_place_id": contract.market_place_id,
        "amount_tiyin": 5_000_000,
        "provider": "PAYME",
    }, format="json")
    assert response.status_code == 400
    assert not Payment.objects.exists()


def test_cash_is_not_an_online_provider(miniapp_client, seller, payme_settings, contract):
    client = miniapp_client(seller)
    response = client.post(CREATE, {
        "market_place_id": contract.market_place_id,
        "amount_tiyin": 5_000_000,
        "provider": "CASH",
    }, format="json")
    assert response.status_code == 400


def test_suspended_seller_cannot_create_payment(
    miniapp_client, seller, payme_settings, contract
):
    from apps.users.constants import UserStatus

    client = miniapp_client(seller)
    seller.status = UserStatus.SUSPENDED
    seller.save(update_fields=["status"])
    response = client.post(CREATE, {
        "market_place_id": contract.market_place_id,
        "amount_tiyin": 5_000_000,
        "provider": "PAYME",
    }, format="json")
    assert response.status_code in (401, 403)


# ---------------------------------------------------------------- holat
def test_seller_sees_real_status_not_redirect_claim(
    miniapp_client, seller, payme_settings, contract, charges
):
    """
    Natija sahifasi HAQIQIY holatni backenddan oladi.

    Provayder tasdig'igacha u PENDING bo'lib qoladi (F-9, §62).
    """
    client = miniapp_client(seller)
    created = client.post(CREATE, {
        "market_place_id": contract.market_place_id,
        "amount_tiyin": 5_000_000,
        "provider": "PAYME",
    }, format="json").json()

    detail = client.get(f"/api/v1/seller/payments/{created['payment_id']}/").json()
    assert detail["status"] == PaymentStatus.PENDING
    assert detail["display_status"] == "PENDING"
    assert detail["allocations"] == []


def test_seller_cannot_read_foreign_payment(
    miniapp_client, seller, second_seller, payme_settings, contract
):
    from apps.payments import services
    from apps.payments.constants import PaymentMethod, PaymentSource
    from apps.tenants.models import Tenant

    foreign = services.create_payment(
        tenant=Tenant.objects.get(user=second_seller),
        amount_tiyin=3_000_000,
        method=PaymentMethod.ONLINE,
        source=PaymentSource.SELLER_ONLINE,
    )
    client = miniapp_client(seller)
    response = client.get(f"/api/v1/seller/payments/{foreign.public_id}/")
    assert response.status_code == 404


def test_providers_endpoint_lists_only_configured(
    miniapp_client, seller, payme_settings, settings
):
    settings.CLICK_ENABLED = False
    # MOCK testlarda yoqilgan — bu yerda uni o'chirib, faqat haqiqiy
    # provayderlar ro'yxatga tushishini tekshiramiz.
    settings.PAYMENT_MOCK_PROVIDER_ENABLED = False
    client = miniapp_client(seller)
    body = client.get("/api/v1/seller/payments/providers/").json()
    assert body["providers"] == ["PAYME"]
    assert body["online_available"] is True
    assert body["min_amount_tiyin"] > 0


def test_no_provider_configured_means_online_unavailable(
    miniapp_client, seller, settings
):
    """Hech bir provayder sozlanmagan bo'lsa tugma KO'RSATILMAYDI."""
    settings.PAYME_ENABLED = False
    settings.CLICK_ENABLED = False
    settings.PAYMENT_MOCK_PROVIDER_ENABLED = False
    client = miniapp_client(seller)
    body = client.get("/api/v1/seller/payments/providers/").json()
    assert body["providers"] == []
    assert body["online_available"] is False


# ---------------------------------------------------------------- admin
def test_admin_can_list_payments(authed_client, finance_admin, pending_payment):
    client = authed_client(finance_admin)
    response = client.get("/api/v1/admin/payments/")
    assert response.status_code == 200
    rows = response.json()["results"]
    assert len(rows) == 1
    assert rows[0]["public_id"] == str(pending_payment.public_id)
    assert rows[0]["status"] == PaymentStatus.PENDING


def test_admin_filters_by_provider(
    authed_client, finance_admin, pending_payment, payme_settings, client, charges
):
    from apps.payments.tests.conftest import payme_account, payme_call

    payme_call(client, "CreateTransaction", {
        "id": "a" * 24, "time": 1, "amount": 5_000_000,
        "account": payme_account(pending_payment),
    })
    admin = authed_client(finance_admin)
    assert len(admin.get("/api/v1/admin/payments/?provider=PAYME").json()["results"]) == 1
    assert len(admin.get("/api/v1/admin/payments/?provider=CLICK").json()["results"]) == 0
    assert len(admin.get("/api/v1/admin/payments/?status=PENDING").json()["results"]) == 1
    assert len(admin.get("/api/v1/admin/payments/?status=CONFIRMED").json()["results"]) == 0


def test_admin_detail_shows_allocations_and_timeline(
    authed_client, finance_admin, pending_payment, charges
):
    from apps.payments import services

    services.confirm_payment(pending_payment)
    client = authed_client(finance_admin)
    body = client.get(f"/api/v1/admin/payments/{pending_payment.public_id}/").json()

    assert body["status"] == PaymentStatus.CONFIRMED
    assert body["allocated_tiyin"] == 5_000_000
    assert len(body["allocations"]) == 1
    assert body["allocations"][0]["charge_status"] == "PAID"
    actions = [entry["action"] for entry in body["audit_timeline"]]
    assert "PAYMENT_CREATED" in actions
    assert "PAYMENT_CONFIRMED" in actions


def test_admin_detail_traces_webhook_notification_and_conservation(
    authed_client, finance_admin, pending_payment, charges
):
    from apps.notifications.constants import NotificationKind
    from apps.notifications.models import Notification
    from apps.notifications.services import notify
    from apps.payments import services
    from apps.payments.constants import WebhookProcessingStatus
    from apps.payments.models import PaymentWebhookEvent

    services.confirm_payment(pending_payment)
    PaymentWebhookEvent.objects.create(
        provider="PAYME",
        operation="PerformTransaction",
        event_identifier="trace-event",
        payment=pending_payment,
        processing_status=WebhookProcessingStatus.ACCEPTED,
        response_code=0,
        request_hash="a" * 64,
    )
    notify(
        recipient=pending_payment.tenant.user,
        kind=NotificationKind.PAYMENT,
        title="To'lov",
        link={"screen": "payment", "public_id": str(pending_payment.public_id)},
        dedupe_key=f"trace:{pending_payment.public_id}",
    )

    body = authed_client(finance_admin).get(
        f"/api/v1/admin/payments/{pending_payment.public_id}/"
    ).json()
    assert body["webhook_events"][0]["operation"] == "PerformTransaction"
    assert body["notifications"][0]["kind"] == NotificationKind.PAYMENT
    assert body["conservation"]["balanced"] is True
    assert "request_hash" not in body["webhook_events"][0]
    assert Notification.objects.count() == 1


def test_admin_health_never_returns_secret_values(
    authed_client, finance_admin, payme_settings, click_settings
):
    client = authed_client(finance_admin)
    response = client.get("/api/v1/admin/payments/health/")
    assert response.status_code == 200
    text = response.content.decode()
    assert payme_settings.PAYME_TEST_KEY not in text
    assert click_settings.CLICK_SECRET_KEY not in text

    body = response.json()
    assert {p["provider"] for p in body["providers"]} >= {"PAYME", "CLICK"}
    assert all("configured" in p for p in body["providers"])
    assert "signature_failures_24h" in body
    assert set(body["payment_status_counts"]) == {
        "PENDING", "FAILED", "CONFIRMED", "REVERSED"
    }
    assert "provider_mismatch_count" in body
    assert "allocation_mismatch_count" in body


def test_seller_cannot_open_admin_payments(miniapp_client, seller):
    client = miniapp_client(seller)
    assert client.get("/api/v1/admin/payments/").status_code in (401, 403)


def test_there_is_no_mark_as_paid_endpoint(authed_client, finance_admin, pending_payment):
    """
    «Mark as paid» tugmasi YO'Q va bo'lmaydi (§46).

    Har qanday yozuv usuli 405 yoki 404 berishi kerak.
    """
    client = authed_client(finance_admin)
    url = f"/api/v1/admin/payments/{pending_payment.public_id}/"
    for method in (client.post, client.put, client.patch, client.delete):
        assert method(url, {}, format="json").status_code in (403, 404, 405)
    pending_payment.refresh_from_db()
    assert pending_payment.status == PaymentStatus.PENDING
