"""
«Sotuvchi naqd berdim» → pattachiga Telegram harakatli xabar → tasdiqlash/rad etish.

Sotuvchi: Ali (A-024, A sektor). Mas'ul pattachi: Javlon (`collector`).
Begona pattachi: `collector_b` (B sektor).
"""

from datetime import timedelta

import pytest
from django.test import override_settings

from apps.audit.constants import AuditAction, AuditOutcome
from apps.audit.models import AuditLog
from apps.billing.services import generate_charges_for_date
from apps.cash.models import CashDeclaration
from apps.cashbox import selectors
from apps.collectors.models import CollectorAssignment
from apps.notifications.delivery import _telegram_payload, cash_decision_keyboard
from apps.notifications.models import Notification
from apps.payments.models import Payment
from apps.reports.analytics import finance
from apps.reports.scope import build_admin_scope
from apps.roles.selectors import build_access_context
from core.dates import business_today

pytestmark = pytest.mark.django_db
SELLER = "/api/v1/seller/cash-declarations/"
COLLECTOR = "/api/v1/collector/cash-confirmations"
MINI_APP = "https://boyterak.example/app"


@pytest.fixture
def charged(contract):
    for offset in range(2, -1, -1):
        generate_charges_for_date(business_today() - timedelta(days=offset))
    return contract


def _declare(miniapp_client, seller, amount=5_000_000, key="tap-1"):
    client = miniapp_client(seller, telegram_user_id=900_001)
    return client.post(SELLER, {"amount_tiyin": amount, "idempotency_key": key}, format="json")


def _as_collector(miniapp_client, user, tg=900_002):
    return miniapp_client(user, telegram_user_id=tg)


def test_declaration_notifies_only_assigned_collector(miniapp_client, seller, collector, collector_b, charged):
    response = _declare(miniapp_client, seller)
    assert response.status_code == 201, response.content
    declaration = CashDeclaration.objects.get()
    assert declaration.collector == collector and declaration.status == "WAITING_COLLECTOR_CONFIRMATION"

    note = Notification.objects.get(recipient=collector)
    assert note.title == "Sotuvchi naqd pul berganini bildirdi."
    for part in ("Sotuvchi: Ali Valiyev", "Joy: A-024", "Sektor: A sektor", "Summa: 50 000 so'm", "Vaqt: ",
                 "Iltimos, pulni haqiqatda olgan bo'lsangiz tasdiqlang yoki bekor qiling."):
        assert part in note.body
    assert note.link == {"screen": "cash_confirmation", "public_id": str(declaration.public_id), "actions": "cash_decision"}
    assert not Notification.objects.filter(recipient=collector_b).exists()

    # Takroriy bosish (bir xil idempotency kaliti) — ikkinchi e'lon ham, ikkinchi xabar ham yo'q.
    assert _declare(miniapp_client, seller).status_code == 201
    assert CashDeclaration.objects.count() == 1
    assert Notification.objects.filter(recipient=collector).count() == 1


@override_settings(TELEGRAM_MINI_APP_URL=MINI_APP)
def test_telegram_message_has_three_action_buttons(miniapp_client, seller, collector, charged):
    _declare(miniapp_client, seller)
    declaration = CashDeclaration.objects.get()
    collector.telegram_user_id = 555
    note = Notification.objects.get(recipient=collector)
    payload = _telegram_payload(note)
    keyboard = payload["reply_markup"]["inline_keyboard"]
    hex_id = declaration.public_id.hex

    assert [[button["text"] for button in row] for row in keyboard] == [
        ["📱 ILOVADA KO'RISH"], ["❌ BEKOR QILISH", "✅ TASDIQLASH"],
    ]
    # Mini App deep link — pattachining e'lon tafsiloti sahifasi.
    assert keyboard[0][0]["web_app"]["url"] == f"{MINI_APP}/collector/cash-confirmations/{declaration.public_id}"
    assert keyboard[1][0]["callback_data"] == f"v1:c.cfr:{hex_id}:0:"
    assert keyboard[1][1]["callback_data"] == f"v1:c.cfa:{hex_id}:0:"
    assert all(len(b.get("callback_data", "").encode()) <= 64 for row in keyboard for b in row)
    assert "Sotuvchi: Ali Valiyev" in payload["text"]


@override_settings(TELEGRAM_MINI_APP_URL="")
def test_view_button_falls_back_to_bot_screen_without_mini_app_url():
    keyboard = cash_decision_keyboard({"screen": "cash_confirmation", "public_id": "a" * 32, "actions": "cash_decision"})
    assert keyboard[0][0] == {"text": "📱 ILOVADA KO'RISH", "callback_data": f"dl:cash_confirmation:{'a' * 32}"}
    # Noto'g'ri ID yoki boshqa ekran — harakatli klaviatura qurilmaydi.
    assert cash_decision_keyboard({"screen": "cash_confirmation", "public_id": "../x", "actions": "cash_decision"}) is None
    assert cash_decision_keyboard({"screen": "payment", "public_id": "a" * 32, "actions": "cash_decision"}) is None


def test_confirm_creates_single_payment_raises_collector_cash_and_notifies_seller(
    miniapp_client, seller, collector, charged, market
):
    _declare(miniapp_client, seller)
    declaration = CashDeclaration.objects.get()
    client = _as_collector(miniapp_client, collector)

    first = client.post(f"{COLLECTOR}/{declaration.public_id}/confirm/")
    second = client.post(f"{COLLECTOR}/{declaration.public_id}/confirm/")

    assert first.status_code == 200 and first.json()["status"] == "COLLECTOR_CONFIRMED"
    assert second.status_code == 200  # takroriy bosish — xato emas, lekin yangi to'lov yo'q
    assert Payment.objects.filter(cash_declaration=declaration).count() == 1
    assert selectors.collector_cash_balance(collector.id, market_ids=[market.id]).in_hand_tiyin == 5_000_000
    assert Notification.objects.filter(recipient=seller, title="Naqd to'lovingiz tasdiqlandi").count() == 1
    assert AuditLog.objects.filter(action=AuditAction.CASH_CONFIRMED, outcome=AuditOutcome.SUCCESS).count() == 1
    # Tasdiqlangan e'lon keyin rad etilmaydi.
    assert client.post(f"{COLLECTOR}/{declaration.public_id}/reject/", {"reason": "NOT_RECEIVED"}).status_code == 409


def test_other_collector_cannot_confirm_or_reject(miniapp_client, seller, collector, collector_b, charged):
    _declare(miniapp_client, seller)
    declaration = CashDeclaration.objects.get()
    stranger = _as_collector(miniapp_client, collector_b, tg=900_003)
    assert stranger.post(f"{COLLECTOR}/{declaration.public_id}/confirm/").status_code == 404
    assert stranger.post(f"{COLLECTOR}/{declaration.public_id}/reject/", {"reason": "NOT_RECEIVED"}).status_code == 404
    declaration.refresh_from_db()
    assert declaration.status == "WAITING_COLLECTOR_CONFIRMATION"
    assert not Payment.objects.exists()


def test_reject_marks_dispute_notifies_seller_and_audits(miniapp_client, seller, collector, charged):
    _declare(miniapp_client, seller)
    declaration = CashDeclaration.objects.get()
    client = _as_collector(miniapp_client, collector)

    response = client.post(f"{COLLECTOR}/{declaration.public_id}/reject/", {"reason": "NOT_RECEIVED"})
    assert response.status_code == 200
    # Sotuvchi «berdim», pattachi «olmadim» — admin hal qiladigan NIZO.
    assert response.json()["status"] == "DISPUTED"
    assert Notification.objects.filter(
        recipient=seller, title="Naqd to'lovingiz pattachi tomonidan tasdiqlanmadi").count() == 1
    log = AuditLog.objects.get(action=AuditAction.CASH_DISPUTED)
    assert log.outcome == AuditOutcome.FAILURE and log.metadata["reason"] == "NOT_RECEIVED"
    assert not Payment.objects.exists()
    # Qayta bosish — holat o'zgarmaydi.
    assert client.post(f"{COLLECTOR}/{declaration.public_id}/reject/", {"reason": "NOT_RECEIVED"}).status_code == 409
    assert client.post(f"{COLLECTOR}/{declaration.public_id}/confirm/").status_code == 409


def test_missing_collector_is_rejected_with_admin_alert(miniapp_client, seller, collector, charged, market_admin):
    CollectorAssignment.objects.all().update(status="REVOKED")
    response = _declare(miniapp_client, seller)

    assert response.status_code == 400
    assert response.json()["error"]["code"] == "collector_not_assigned"
    assert "Sizga pattachi biriktirilmagan" in response.json()["error"]["message"]
    assert not CashDeclaration.objects.exists()
    assert AuditLog.objects.filter(action=AuditAction.CASH_DECLARED, outcome=AuditOutcome.FAILURE).exists()
    assert Notification.objects.filter(recipient=market_admin, title="Savdo joyiga pattachi biriktirilmagan").exists()
    access = build_access_context(market_admin)
    alerts = finance.attention(build_admin_scope(access), access)["results"]
    assert "places_without_collector" in {a["key"] for a in alerts}


# ---------------------------------------------------------------- takroriy «Naqd berdim»
def test_second_declaration_blocked_while_pending_but_same_key_is_idempotent(miniapp_client, seller, collector, charged):
    first = _declare(miniapp_client, seller, key="k-1")
    assert first.status_code == 201
    # O'sha tugma qayta bosildi (o'sha kalit) — o'sha e'lon qaytadi.
    again = _declare(miniapp_client, seller, key="k-1")
    assert again.status_code == 201 and again.json()["public_id"] == first.json()["public_id"]
    # Yangi so'rov (boshqa kalit) — kutilayotgan bor ekan, rad etiladi.
    blocked = _declare(miniapp_client, seller, key="k-2")
    assert blocked.status_code == 409
    assert blocked.json()["error"]["code"] == "cash_declaration_pending"
    assert "pattachi tomonidan ko'rib chiqilmoqda" in blocked.json()["error"]["message"]
    assert CashDeclaration.objects.count() == 1


def test_new_declaration_allowed_after_resolution_and_list_has_summary(miniapp_client, seller, collector, charged):
    _declare(miniapp_client, seller, key="k-1")
    declaration = CashDeclaration.objects.get()
    listing = miniapp_client(seller, telegram_user_id=900_001).get(SELLER).json()
    assert listing["summary"]["pending_count"] == 1
    assert listing["summary"]["pending_amount_tiyin"] == 5_000_000
    row = listing["results"][0]
    assert row["state"] == "pending" and row["collector_name"] == collector.full_name

    _as_collector(miniapp_client, collector).post(f"{COLLECTOR}/{declaration.public_id}/reject/", {"reason": "WRONG_AMOUNT", "note": "Kam edi"})
    listing = miniapp_client(seller, telegram_user_id=900_001).get(SELLER).json()
    assert listing["summary"]["pending_count"] == 0
    row = listing["results"][0]
    assert row["state"] == "rejected"
    assert row["rejection_reason_label"] == "Noto'g'ri summa" and row["rejection_note"] == "Kam edi"
    assert _declare(miniapp_client, seller, key="k-2").status_code == 201


def test_additional_declaration_allowed_only_with_explicit_flag(miniapp_client, seller, collector, charged):
    assert _declare(miniapp_client, seller, key="k-1").status_code == 201
    client = miniapp_client(seller, telegram_user_id=900_001)
    # Belgisiz — rad etiladi.
    assert client.post(SELLER, {"amount_tiyin": 2_000_000, "idempotency_key": "k-2"}, format="json").status_code == 409
    # Sotuvchi «Naqd to'ladim» ni ongli bosdi — qo'shimcha so'rov qabul qilinadi.
    extra = client.post(SELLER, {"amount_tiyin": 2_000_000, "idempotency_key": "k-3", "additional": True}, format="json")
    assert extra.status_code == 201
    # O'sha tugma ikki marta bosildi — ikkinchi so'rov yaratilmaydi.
    again = client.post(SELLER, {"amount_tiyin": 2_000_000, "idempotency_key": "k-3", "additional": True}, format="json")
    assert again.json()["public_id"] == extra.json()["public_id"]
    assert CashDeclaration.objects.count() == 2
    assert Notification.objects.filter(recipient=collector, title="Sotuvchi naqd pul berganini bildirdi.").count() == 2


def test_summary_separates_pending_from_recently_confirmed(miniapp_client, seller, collector, charged):
    """Tasdiqlangan so'rov «kutilmoqda» ro'yxatiga tushmaydi — alohida `recent_resolved` da."""
    _declare(miniapp_client, seller, amount=100_000, key="old")
    old = CashDeclaration.objects.get()
    _declare(miniapp_client, seller, amount=200_000, key="new").status_code  # 409 — kutilayotgan bor
    client = miniapp_client(seller, telegram_user_id=900_001)
    client.post(SELLER, {"amount_tiyin": 300_000, "idempotency_key": "extra", "additional": True}, format="json")
    confirmed = CashDeclaration.objects.get(idempotency_key="extra")
    _as_collector(miniapp_client, collector).post(f"{COLLECTOR}/{confirmed.public_id}/confirm/")

    listing = miniapp_client(seller, telegram_user_id=900_001).get(SELLER)
    assert listing.status_code == 200, listing.content
    summary = listing.json()["summary"]
    assert summary["pending_count"] == 1
    assert [row["public_id"] for row in summary["pending"]] == [str(old.public_id)]
    assert [(row["public_id"], row["state"]) for row in summary["recent_resolved"]] == [
        (str(confirmed.public_id), "confirmed"),
    ]


def test_seller_can_cancel_own_pending_declaration_only(miniapp_client, seller, collector, charged):
    _declare(miniapp_client, seller)
    declaration = CashDeclaration.objects.get()
    client = miniapp_client(seller, telegram_user_id=900_001)

    first = client.post(f"{SELLER}{declaration.public_id}/cancel/")
    again = client.post(f"{SELLER}{declaration.public_id}/cancel/")
    assert first.status_code == 200 and first.json()["state"] == "cancelled"
    assert again.status_code == 200  # idempotent
    assert AuditLog.objects.filter(action=AuditAction.CASH_DECLARATION_CANCELLED).count() == 1
    assert not Payment.objects.exists()
    # Pattachi endi tasdiqlay olmaydi; yangi so'rov yuborish mumkin.
    assert _as_collector(miniapp_client, collector).post(
        f"{COLLECTOR}/{declaration.public_id}/confirm/").status_code == 409
    assert _declare(miniapp_client, seller, key="tap-2").status_code == 201

    # Tasdiqlangan so'rovni sotuvchi bekor qila olmaydi.
    fresh = CashDeclaration.objects.get(idempotency_key="tap-2")
    _as_collector(miniapp_client, collector).post(f"{COLLECTOR}/{fresh.public_id}/confirm/")
    client = miniapp_client(seller, telegram_user_id=900_001)
    assert client.post(f"{SELLER}{fresh.public_id}/cancel/").status_code == 409


def test_cancel_foreign_declaration_is_404(miniapp_client, seller, collector, collector_b, charged):
    _declare(miniapp_client, seller)
    declaration = CashDeclaration.objects.get()
    stranger = miniapp_client(collector_b, telegram_user_id=900_009)
    assert stranger.post(f"{SELLER}{declaration.public_id}/cancel/").status_code in (403, 404)
    assert CashDeclaration.objects.get().status == "WAITING_COLLECTOR_CONFIRMATION"


def test_cancel_all_pending(miniapp_client, seller, collector, charged):
    client = miniapp_client(seller, telegram_user_id=900_001)
    _declare(miniapp_client, seller, key="a")
    for key in ("b", "c"):
        client.post(SELLER, {"amount_tiyin": 100_000, "idempotency_key": key, "additional": True}, format="json")
    confirmed = CashDeclaration.objects.get(idempotency_key="c")
    _as_collector(miniapp_client, collector).post(f"{COLLECTOR}/{confirmed.public_id}/confirm/")

    client = miniapp_client(seller, telegram_user_id=900_001)
    response = client.post(f"{SELLER}cancel-pending/", {}, format="json")
    assert response.status_code == 200
    assert response.json()["cancelled"] == 2 and response.json()["summary"]["pending_count"] == 0
    assert CashDeclaration.objects.get(idempotency_key="c").status == "COLLECTOR_CONFIRMED"
