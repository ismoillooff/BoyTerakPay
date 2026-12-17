"""
Bot 2.0 uchun qo'shilgan backend imkoniyatlari:

  * naqd e'loni detail endpointi (bildirishnoma chuqur havolasi uchun);
  * qarzdorlar/marshrut uchun IXTIYORIY sahifalash (Mini App shartnomasi o'zgarmaydi);
  * sotuvchi online to'lovi uchun idempotency kaliti;
  * bildirishnoma yetkazishda «🤖 Botda ko'rish» callback tugmasi.
"""

import pytest

from apps.cash import services as cash_services
from apps.cash.constants import CashDeclarationSource
from apps.payments.models import Payment
from apps.tenants.models import Tenant

pytestmark = pytest.mark.django_db


@pytest.fixture
def declaration(seller, collector, place_a024):
    tenant = Tenant.objects.get(user=seller)
    return cash_services.declare_cash(
        tenant=tenant, collector=collector, amount_tiyin=5_000_000,
        declared_by=seller, source=CashDeclarationSource.SELLER, market_place=place_a024,
    )


def test_collector_sees_own_declaration_detail(miniapp_client, collector, declaration):
    client = miniapp_client(collector, telegram_user_id=700)
    response = client.get(f"/api/v1/collector/cash-confirmations/{declaration.public_id}/")
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "WAITING_COLLECTOR_CONFIRMATION"
    assert body["amount_tiyin"] == 5_000_000


def test_other_collector_gets_404_for_declaration(miniapp_client, collector_b, declaration):
    client = miniapp_client(collector_b, telegram_user_id=701)
    response = client.get(f"/api/v1/collector/cash-confirmations/{declaration.public_id}/")
    assert response.status_code == 404


def test_debtors_full_response_unchanged_without_page(miniapp_client, collector, seller):
    client = miniapp_client(collector, telegram_user_id=702)
    body = client.get("/api/v1/collector/debtors/").json()
    assert set(body) == {"total_tiyin", "count", "buckets", "results"}


def test_debtors_and_route_opt_in_pagination(miniapp_client, collector, seller, second_seller):
    client = miniapp_client(collector, telegram_user_id=703)
    route = client.get("/api/v1/collector/route/", {"page": 1, "page_size": 1}).json()
    assert route["total"] == 2 and len(route["results"]) == 1
    assert route["num_pages"] == 2 and route["page"] == 1
    assert "current_index" in route
    second = client.get("/api/v1/collector/route/", {"page": 2, "page_size": 1}).json()
    assert second["results"][0]["market_place_code"] != route["results"][0]["market_place_code"]
    debtors = client.get("/api/v1/collector/debtors/", {"page": 1, "page_size": 1}).json()
    assert {"count", "buckets", "total_tiyin", "num_pages"} <= set(debtors)


def test_seller_payment_create_is_idempotent_with_key(miniapp_client, seller):
    client = miniapp_client(seller, telegram_user_id=704)
    payload = {"amount_tiyin": 5_000_000, "provider": "CLICK", "idempotency_key": "bot:s.pay:abc"}
    first = client.post("/api/v1/seller/payments/create/", payload, format="json")
    second = client.post("/api/v1/seller/payments/create/", payload, format="json")
    assert first.status_code == 201 and second.status_code == 200
    assert first.json()["payment_id"] == second.json()["payment_id"]
    assert second.json()["checkout_url"] == first.json()["checkout_url"]
    assert Payment.objects.filter(tenant__user=seller).count() == 1


def test_seller_payment_without_key_keeps_old_behaviour(miniapp_client, seller):
    client = miniapp_client(seller, telegram_user_id=705)
    payload = {"amount_tiyin": 5_000_000, "provider": "CLICK"}
    client.post("/api/v1/seller/payments/create/", payload, format="json")
    client.post("/api/v1/seller/payments/create/", payload, format="json")
    assert Payment.objects.filter(tenant__user=seller).count() == 2


def test_idempotent_replay_never_confirms_payment(miniapp_client, seller):
    client = miniapp_client(seller, telegram_user_id=706)
    payload = {"amount_tiyin": 5_000_000, "provider": "CLICK", "idempotency_key": "k1"}
    client.post("/api/v1/seller/payments/create/", payload, format="json")
    replay = client.post("/api/v1/seller/payments/create/", payload, format="json").json()
    assert replay["status"] == "PENDING" and replay["display_status"] == "PENDING"


def test_notification_delivery_has_bot_deep_link(seller):
    from apps.notifications.delivery import _telegram_payload, bot_deep_link
    from apps.notifications.models import Notification

    seller.telegram_user_id = 800
    seller.save()
    notification = Notification(
        recipient=seller, kind="PAYMENT", title="To'lov", body="ok",
        link={"screen": "payment", "public_id": "12345678-1234-1234-1234-123456789abc"},
    )
    rows = _telegram_payload(notification)["reply_markup"]["inline_keyboard"]
    assert rows[0][0]["callback_data"] == "dl:payment:12345678123412341234123456789abc"
    assert "web_app" in rows[1][0]
    assert bot_deep_link({"screen": "reconciliation"}) == ""
    assert bot_deep_link({"screen": "payment", "public_id": "../../x"}) == ""
    assert bot_deep_link(None) == ""
    assert len(bot_deep_link({"screen": "cashier_handovers"}).encode()) <= 64
