"""Pattachi oqimlari (121-bo'lim: collector sellers/debtors/cash/QR/handover/issues)."""

from __future__ import annotations

from bot.callbacks import Nav
from tests.conftest import UUIDRE, paginated, shop_row
from tests.fakes import UID, button, buttons, hexid


def labels(view):
    return [b.text for b in buttons(view)]


async def test_dashboard(collector_env):
    view = await collector_env.click(Nav(s="c.home").pack())
    for part in ("Bugungi reja", "5 000 000", "Bugun yig'ildi", "Qoldi", "60%",
                 "To'laganlar", "Qarzdorlar: <b>40</b>", "Qo'ldagi pul", "Topshirish kutilmoqda"):
        assert part in view.text
    assert {"👥 Sotuvchilar", "📊 Qarzdorlar", "💰 Yig'im", "💵 Tasdiqlar", "📲 QR",
            "🗺 Marshrut", "🏦 Kassa", "📤 Pul topshirish", "🔄 Yangilash"} <= set(labels(view))


async def test_sellers_filters_search_pagination(collector_env):
    env = collector_env
    env.backend.route("GET", "/collector/shops/", {**paginated([shop_row()] * 6), "count": 130})
    view = await env.click(Nav(s="c.shops").pack())
    assert "1/22" in labels(view)
    view = await env.press(view, "Qarzdor")
    call = env.backend.find("GET", "^/collector/shops/$")[-1]
    assert call.params["status"] == "unpaid" and call.params["page_size"] == "6"
    view = await env.press(view, "Qidirish")
    view = await env.say("A-02")
    assert env.backend.find("GET", "^/collector/shops/$")[-1].params["search"] == "A-02"
    assert "Qidiruv: <b>A-02</b>" in view.text
    view = await env.press(view, "Qidiruvni tozalash")
    assert "search" not in env.backend.find("GET", "^/collector/shops/$")[-1].params


async def test_shop_card_contact_visit(collector_env):
    env = collector_env
    view = await env.click(Nav(s="c.shop", i=hexid("place"), p=2, f="s.unpaid").pack())
    assert "Ali Valiyev" in view.text and "+998 90 *** ** 67" in view.text
    assert {"💵 Naqd qabul", "📲 QR to'lov", "📞 Aloqa", "⚠️ Muammo"} <= set(labels(view))
    back = Nav.unpack(button(view, "Orqaga").callback_data)
    assert (back.s, back.p, back.f) == ("c.shops", 2, "unpaid")
    phone = await env.press(view, "Aloqa")
    assert "+998 90 123 45 67" in phone.text
    view = await env.press(view, "Tashrif natijasi")
    view = await env.press(view, "To'ladi")
    assert env.backend.find("POST", "/visit/$")[0].body == {"result": "PAID"}


async def test_revoked_assignment_returns_backend_404(collector_env):
    collector_env.backend.fail("GET", f"/collector/shops/{UUIDRE}/", 404, "not_found")
    view = await collector_env.click(Nav(s="c.shop", i=hexid("place2")).pack())
    assert "topilmadi yoki sizga tegishli emas" in view.text


async def test_debtors_buckets(collector_env):
    env = collector_env
    view = await env.click(Nav(s="c.dbt").pack())
    assert "Soni: <b>2</b>" in view.text
    view = await env.press(view, "7+ kun")
    call = env.backend.find("GET", "/collector/debtors/")[-1]
    assert call.params["age"] == "7+" and call.params["page"] == "1"
    view = await env.press(view, "1. A-024")
    back = Nav.unpack(button(view, "Orqaga").callback_data)
    assert back.s == "c.dbt" and back.f == "7+"


async def test_route_next(collector_env):
    view = await collector_env.click(Nav(s="c.route").pack())
    assert "1/2 bajarildi" in view.text
    assert "▶️ Keyingi: A-025" in labels(view)


async def test_cash_collect_confirm_and_idempotency(collector_env):
    env = collector_env
    view = await env.click(Nav(s="c.col", i=hexid("place")).pack())
    view = await env.press(view, "Jami qarz")
    assert "haqiqatdan qabul qilganingizni tasdiqlaysizmi" in view.text
    yes = button(view, "Ha, qabul qildim").callback_data
    view = await env.click(yes)
    await env.click(yes)
    posts = env.backend.find("POST", "/collector/cash-payments/")
    assert len(posts) == 1
    assert posts[0].body["preset"] == "total" and posts[0].body["market_place"] == UID["place"]
    assert "Naqd qabul qilindi" in view.text


async def test_cash_collect_custom_amount(collector_env):
    env = collector_env
    view = await env.click(Nav(s="c.colm", i=hexid("place")).pack())
    view = await env.say("250000")
    view = await env.press(view, "Ha, qabul qildim")
    body = env.backend.find("POST", "/collector/cash-payments/")[0].body
    assert body["preset"] == "custom" and body["amount_tiyin"] == 25_000_000


async def test_qr_session_flow(collector_env):
    env = collector_env
    view = await env.click(Nav(s="c.qr", i=hexid("place")).pack())
    assert "📷 Scanner / Mini App" in labels(view)
    view = await env.press(view, "Bugungi")
    view = await env.press(view, "Ha, yaratish")
    post = env.backend.find("POST", "/collector/payment-sessions/")
    assert len(post) == 1 and post[0].body["preset"] == "today"
    assert button(view, "To'lov sahifasini ochish").url == "https://boyterak.test/qr/tok123"
    # Holat faqat backenddan; QR havolasi yangilashda saqlanadi.
    env.backend.route("GET", f"/collector/payment-sessions/{UUIDRE}/", {
        "public_id": UID["session"], "status": "PAID", "amount_tiyin": 75_000_000,
        "market_place_code": "A-024", "tenant_name": "Ali", "expires_at": None,
        "payment": {"public_id": UID["payment"], "amount_tiyin": 75_000_000,
                    "confirmed_at": "2026-09-19T09:55:00Z", "provider": "CLICK"}})
    view = await env.press(view, "Holatni tekshirish")
    assert "To'landi" in view.text and "tasdiqlandi" in view.text


async def test_qr_disabled_when_online_not_available(collector_env):
    env = collector_env
    env.backend.route("GET", "/collector/dashboard/", {"online_payment_available": False})
    view = await env.click(Nav(s="c.qr", i=hexid("place")).pack())
    assert "Online to'lov hozircha ulanmagan" in view.text
    assert not env.backend.find("POST", "/collector/payment-sessions/")


async def test_cash_confirmation_confirm_duplicate_safe(collector_env):
    env = collector_env
    view = await env.click(Nav(s="c.cf").pack())
    assert "Ali Valiyev" in view.text and "500 000" in view.text
    view = await env.press(view, "1. 👁")
    view = await env.press(view, "Tasdiqlash")
    assert "haqiqatdan qabul qilganingizni tasdiqlaysizmi" in view.text
    yes = button(view, "Ha, tasdiqlayman").callback_data
    view = await env.click(yes)
    view2 = await env.click(yes)
    assert len(env.backend.find("POST", "/confirm/$")) == 1
    assert "to'lov yaratildi" in view.text
    assert "qayta tasdiqlanmadi" in view2.text


async def test_cash_confirmation_reject(collector_env):
    env = collector_env
    view = await env.click(Nav(s="c.cfr", i=hexid("declaration")).pack())
    view = await env.press(view, "Pulni olmadim")
    view = await env.press(view, "Ha, bekor qilish")
    assert env.backend.find("POST", "/reject/$")[0].body == {"reason": "NOT_RECEIVED"}
    assert "Bekor qilindi" in view.text


async def test_already_resolved_declaration_hides_actions(collector_env):
    env = collector_env
    env.backend.route("GET", f"/collector/cash-confirmations/{UUIDRE}/", {
        "public_id": UID["declaration"], "status": "COLLECTOR_CONFIRMED", "amount_tiyin": 1,
        "tenant_name": "Ali"})
    view = await env.click(Nav(s="c.cfa", i=hexid("declaration")).pack())
    assert "Tasdiqlash" not in labels(view)
    assert not env.backend.find("POST", "/confirm/$")


async def test_cashbox_and_handover(collector_env):
    env = collector_env
    view = await env.click(Nav(s="c.box").pack())
    assert "Topshirish mumkin: <b>1 500 000" in view.text
    view = await env.press(view, "Pul topshirish")
    view = await env.press(view, "Hammasi")
    assert "1 500 000" in view.text and "Boyterak" in view.text
    yes = button(view, "Topshirish").callback_data
    view = await env.click(yes)
    await env.click(yes)
    posts = env.backend.find("POST", "/collector/handovers/")
    assert len(posts) == 1
    assert posts[0].body["amount_tiyin"] == 150_000_000
    assert posts[0].body["market"] == UID["market"]
    assert "HO-20260919-0001" in view.text and "kassir tasdig'i kutilmoqda" in view.text


async def test_handover_insufficient_cash_error(collector_env):
    env = collector_env
    env.backend.fail("POST", "/collector/handovers/", 409, "insufficient_cash",
                     "Topshirish uchun yetarli naqd yo'q.")
    view = await env.click(Nav(s="c.hom", i=hexid("market")).pack())
    view = await env.say("99999999")
    view = await env.press(view, "Topshirish")
    assert "yetarli naqd yo'q" in view.text


async def test_history_and_detail(collector_env):
    env = collector_env
    view = await env.click(Nav(s="c.hist").pack())
    assert env.backend.find("GET", "/collector/collections/")[-1].params["period"] == "today"
    view = await env.press(view, "1. 👁")
    assert "Qaysi kunlarga yozildi" in view.text


async def test_issue_flow(collector_env):
    env = collector_env
    view = await env.click(Nav(s="c.iss").pack())
    view = await env.press(view, "Savdo joyi bo'yicha")
    view = await env.press(view, "1. A-024")        # tanlash rejimi
    assert "Kategoriyani tanlang" in view.text
    view = await env.press(view, "Savdo joyi yopiq")
    view = await env.say("Ertalabdan yopiq")
    view = await env.press(view, "Yuborish")
    body = env.backend.find("POST", "/collector/issues/")[0].body
    assert body["category"] == "SHOP_CLOSED" and body["market_place"] == UID["place"]
    assert body["description"] == "Ertalabdan yopiq" and body["idempotency_key"]
    assert "Muammo yuborildi" in view.text


async def test_collection_and_day_close(collector_env):
    env = collector_env
    view = await env.click(Nav(s="c.coll").pack())
    assert "Naqdni topshiring" in view.text
    view = await env.press(view, "Kunni yakunlash")
    view = await env.press(view, "Ha, yakunlash")
    assert len(env.backend.find("POST", "/collector/day-close/")) == 1


async def test_performance_profile_notifications(collector_env):
    env = collector_env
    assert "Natijalar" in (await env.click(Nav(s="c.perf").pack())).text
    assert "A sektor" in (await env.click(Nav(s="c.prof").pack())).text
    view = await env.click(Nav(s="c.ntf").pack())
    view = await env.press(view, "🔵 1")
    view = await env.press(view, "Ochish")
    assert "Naqd e'loni" in view.text


# ---------------------------------------------------------------- bildirishnoma tugmalari
# Backend (`notifications.delivery.cash_decision_keyboard`) aynan shu satrlarni yuboradi.
async def test_notification_confirm_button_runs_two_step_confirm_once(collector_env):
    env = collector_env
    view = await env.click(f"v1:c.cfa:{hexid('declaration')}:0:")
    assert "haqiqatdan qabul qilganingizni tasdiqlaysizmi" in view.text
    yes = button(view, "Ha, tasdiqlayman").callback_data
    done = await env.click(yes)
    again = await env.click(yes)
    assert len(env.backend.find("POST", "/confirm/$")) == 1
    assert "Tasdiqlandi" in done.text
    assert "qayta tasdiqlanmadi" in again.text


async def test_notification_decline_button_asks_reason(collector_env):
    env = collector_env
    view = await env.click(f"v1:c.cfr:{hexid('declaration')}:0:")
    assert "Sababni tanlang" in view.text
    assert {"Pulni olmadim", "Noto'g'ri summa", "Noto'g'ri pattachi", "Boshqa"} <= set(labels(view))
    view = await env.press(view, "Pulni olmadim")
    view = await env.press(view, "Ha, bekor qilish")
    assert env.backend.find("POST", "/reject/$")[0].body == {"reason": "NOT_RECEIVED"}
    assert "Bekor qilindi" in view.text


async def test_notification_button_for_foreign_declaration_is_refused(collector_env):
    env = collector_env
    env.backend.fail("GET", f"/collector/cash-confirmations/{UUIDRE}/", 404, "not_found")
    view = await env.click(f"v1:c.cfa:{hexid('declaration')}:0:")
    assert "topilmadi" in view.text
    assert not env.backend.find("POST", "/confirm/$")
