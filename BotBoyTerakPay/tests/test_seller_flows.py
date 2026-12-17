"""Sotuvchi oqimlari: bosh sahifa, qarz, to'lov, naqd e'loni, savdo joyi, murojaat."""

from __future__ import annotations

from bot.callbacks import Nav
from tests.conftest import UUIDRE, paginated
from tests.fakes import UID, button, buttons, hexid


async def test_home_dashboard_numbers_come_from_backend(env):
    view = await env.click(Nav(s="s.home").pack())
    text = view.text
    assert "A-024" in text and "A sektor" in text
    assert "50 000" in text          # bugungi
    assert "700 000" in text         # oldingi qarz
    assert "750 000" in text         # jami
    assert "QARZDOR" in text
    labels = [b.text for b in buttons(view)]
    assert {"💳 To'lash", "💵 Naqd berdim", "📊 Qarzdorlik", "📅 Hisoblanmalar",
            "🔄 Yangilash", "🏠 Asosiy menu"} <= set(labels)


async def test_no_debt_state(env):
    env.backend.route("GET", "/seller/dashboard/", {
        "has_active_shop": True, "as_of": "2026-09-19", "selected_contract": UID["contract"],
        "shops": [{}], "shop": {"market_place_code": "A-024"},
        "today": {"status": "PAID", "has_charge": True},
        "debt": {"today_due_tiyin": 0, "previous_debt_tiyin": 0, "total_due_tiyin": 0,
                 "available_credit_tiyin": 1_000_000}})
    view = await env.click(Nav(s="s.home").pack())
    assert "TO'LANGAN" in view.text and "10 000" in view.text


async def test_no_active_shop(env):
    env.backend.route("GET", "/seller/dashboard/", {"has_active_shop": False, "shops": []})
    view = await env.click(Nav(s="s.home").pack())
    assert "Faol savdo joyi topilmadi" in view.text


async def test_debt_and_history_pagination(env):
    view = await env.click(Nav(s="s.debt").pack())
    assert "Eng eski qarz sanasi" in view.text and "5 sentabr 2026" in view.text
    view = await env.press(view, "Qarzdorlik tarixi")
    assert "1/3" in [b.text for b in buttons(view)]  # 15 kun / 6
    view = await env.press(view, "▶️")
    assert "2/3" in [b.text for b in buttons(view)]


async def test_payments_history_uses_backend_pagination(env):
    rows = [{"payment_id": UID["payment"], "provider": "CLICK", "amount_tiyin": i * 100_000,
             "status": "CONFIRMED", "display_status": "PAID", "created_at": "2026-09-19T09:30:00Z",
             "paid_at": None, "expires_at": None, "method": "ONLINE", "market_place_code": "A-024"}
            for i in range(1, 7)]
    env.backend.route("GET", "/seller/payments/", {**paginated(rows), "count": 55})
    view = await env.click(Nav(s="s.pays", p=2).pack())
    call = env.backend.find("GET", "^/seller/payments/$")[-1]
    assert call.params == {"page": "2", "page_size": "6"}
    assert "2/10" in [b.text for b in buttons(view)]
    view = await env.press(view, "7.")          # 2-sahifadagi birinchi element
    assert "To'lov tafsiloti" in view.text
    back = Nav.unpack(button(view, "Orqaga").callback_data)
    assert back.s == "s.pays" and back.p == 2


async def test_online_payment_flow_never_marks_paid_itself(env):
    view = await env.click(Nav(s="s.pay").pack())
    assert "Click" in [b.text for b in buttons(view)]
    assert "Payme — hozircha ulanmagan" in view.text
    view = await env.press(view, "Click")
    view = await env.press(view, "Bugungi")
    assert "To'lovni tasdiqlang" in view.text and "50 000" in view.text
    confirm = button(view, "yaratish").callback_data
    view = await env.click(confirm)
    post = env.backend.find("POST", "/seller/payments/create/")
    assert len(post) == 1
    body = post[0].body
    assert body["amount_tiyin"] == 5_000_000 and body["provider"] == "CLICK"
    assert body["idempotency_key"].startswith("bot:s.pay:")
    assert "Kutilmoqda" in view.text
    assert button(view, "Click orqali to'lash").url.startswith("https://my.click.uz/")

    # Takroriy bosish — backendga ikkinchi POST yo'q.
    view = await env.click(confirm)
    assert len(env.backend.find("POST", "/seller/payments/create/")) == 1
    assert "yangi to'lov yaratilmadi" in view.text

    # Holat backenddan: provayder callback'i tasdiqlagach PAID.
    env.backend.route("GET", f"/seller/payments/{UUIDRE}/", {
        "payment_id": UID["payment"], "provider": "CLICK", "amount_tiyin": 5_000_000,
        "status": "CONFIRMED", "display_status": "PAID", "created_at": "2026-09-19T09:30:00Z",
        "method": "ONLINE", "allocations": [], "debt_after": 70_000_000})
    view = await env.press(view, "Holatni tekshirish")
    assert "To'langan" in view.text
    assert not any("to'lash" in b.text for b in buttons(view))


async def test_payment_custom_amount_input(env):
    view = await env.click(Nav(s="s.paym", f="CLICK").pack())
    assert "summasini so'mda yozing" in view.text
    view = await env.say("abc")
    assert "faqat raqam" in view.text
    view = await env.say("150 000")
    assert "To'lovni tasdiqlang" in view.text and "150 000" in view.text


async def test_disabled_provider_is_rejected(env):
    view = await env.click(Nav(s="s.payp", f="PAYME").pack())
    assert "hozircha ulanmagan" in view.text


async def test_no_providers_shows_reason(env):
    env.backend.route("GET", "/seller/payments/providers/", {
        "providers": [], "online_available": False, "min_amount_tiyin": 100_000})
    view = await env.click(Nav(s="s.pay").pack())
    assert "Online to'lov hozircha ulanmagan" in view.text
    assert not any(b.text in ("Click", "Payme") for b in buttons(view))


async def test_backend_business_error_is_shown(env):
    env.backend.fail("POST", "/seller/payments/create/", 400, "validation_error",
                     "Eng kam to'lov summasi 1000 so'm.")
    view = await env.click(Nav(s="s.paym", f="CLICK").pack())
    view = await env.say("5")
    view = await env.press(view, "yaratish")
    assert "Eng kam to'lov summasi" in view.text


async def test_cash_declaration_keeps_invariant(env):
    view = await env.click(Nav(s="s.cash").pack())
    assert "Vali Pattachi" in view.text and "TO'LOV emas" in view.text
    view = await env.press(view, "Boshqa summa")
    view = await env.say("500000")
    assert "500 000" in view.text and "Vali Pattachi" in view.text and "A-024" in view.text
    view = await env.press(view, "Naqd berdim")
    post = env.backend.find("POST", "/seller/cash-declarations/")
    assert len(post) == 1 and post[0].body["amount_tiyin"] == 50_000_000
    assert post[0].body["idempotency_key"]
    assert "Bu hali <b>TO'LOV</b> sifatida tasdiqlanmadi" in view.text
    assert "Pattachi tasdiqlagandan keyin to'lov hisoblanadi" in view.text


async def test_cash_without_collector(env):
    env.backend.route("GET", "/seller/dashboard/", {
        "has_active_shop": True, "selected_contract": UID["contract"], "shops": [{}],
        "shop": {"market_place_code": "A-024", "collector": None},
        "today": {}, "debt": {"total_due_tiyin": 1}})
    view = await env.click(Nav(s="s.cash").pack())
    assert "pattachi biriktirilmagan" in view.text
    assert not any("Jami qarz" in b.text for b in buttons(view))


async def test_multi_shop_selection(env):
    shop2 = {"contract_public_id": UID["contract2"], "market_place_code": "B-018",
             "sector_name": "B", "market_name": "Boyterak"}
    shop1 = {"contract_public_id": UID["contract"], "market_place_code": "A-024",
             "sector_name": "A", "market_name": "Boyterak"}
    env.backend.route("GET", "/seller/shops/", {"results": [shop1, shop2]})
    view = await env.click(Nav(s="s.shops").pack())
    assert "B-018" in [b.text for b in buttons(view)]
    view = await env.press(view, "B-018")
    view = await env.press(view, "Shu joyni tanlash")
    assert "Bosh sahifa" in view.text
    dash = env.backend.find("GET", "/seller/dashboard/")[-1]
    assert dash.params["contract"] == UID["contract2"]


async def test_stale_selected_contract_is_reset(env):
    await env.dp.fsm.storage.update_data(
        key=_key(env), data={"s_contract": UID["contract2"]})
    calls = []

    def dashboard(request, body):
        calls.append(dict(request.url.params))
        if request.url.params.get("contract"):
            import httpx

            return httpx.Response(404, json={"error": {"code": "not_found", "message": "x"}})
        return {"has_active_shop": False, "shops": []}

    env.backend.route("GET", "/seller/dashboard/", dashboard)
    view = await env.click(Nav(s="s.home").pack())
    assert len(calls) == 2 and "Faol savdo joyi" in view.text


def _key(env):
    from aiogram.fsm.storage.base import StorageKey

    from tests.fakes import USER_ID

    return StorageKey(bot_id=env.bot.id, chat_id=USER_ID, user_id=USER_ID)


async def test_shop_and_contract(env):
    view = await env.click(Nav(s="s.shops").pack())
    assert "Joy kodi" in view.text and "Vali Pattachi" in view.text
    view = await env.press(view, "Shartnoma")
    assert "Tarif tarixi" in view.text and "50 000" in view.text


async def test_charges_filters_and_calendar(env):
    view = await env.click(Nav(s="s.chg", f="unpaid").pack())
    assert env.backend.find("GET", "/seller/charges/")[-1].params["status"] == "UNPAID"
    view = await env.press(view, "Oylik kalendar")
    assert "Sentabr 2026" in view.text or "sentabr" in view.text.lower()
    view = await env.press(view, "◀️")
    assert env.backend.find("GET", "/seller/calendar/")[-1].params["month"] == "8"


async def test_support_ticket_flow(env):
    view = await env.click(Nav(s="s.sup").pack())
    view = await env.press(view, "Yangi murojaat")
    view = await env.press(view, "To'lov bo'yicha")
    view = await env.say("Click orqali to'lov o'tmadi, yordam bering")
    assert "Murojaatni tasdiqlang" in view.text
    view = await env.press(view, "Yuborish")
    post = env.backend.find("POST", "^/seller/support/$")[0].body
    assert post["category"] == "PAYMENT" and post["attach_shop"] is True
    assert "T-00012" in view.text
    view = await env.press(view, "Ko'rish")
    assert "Click orqali to'lov o'tmadi" in view.text
    view = await env.press(view, "Javob yozish")
    view = await env.say("Rahmat")
    assert env.backend.find("POST", "/messages/$")[0].body == {"body": "Rahmat"}
    assert "Javob yuborildi" in view.text


async def test_profile_masks_phone(env):
    view = await env.click(Nav(s="s.prof").pack())
    assert "+998 90 *** ** 67" in view.text and "901234567" not in view.text


async def test_notifications_read_and_deep_link():
    from tests.conftest import Env

    multi = Env(("seller", "collector"))
    view = await multi.click(Nav(s="s.ntf").pack())
    assert "O'qilmagan: <b>1</b>" in view.text
    view = await multi.press(view, "🔵 1")
    assert multi.backend.find("POST", "/seller/notifications/.+/read/")
    view = await multi.press(view, "Ochish")          # CASH -> pattachi tasdig'i
    assert "Naqd e'loni" in view.text
    view = await multi.click(Nav(s="s.ntfa").pack())
    assert multi.backend.find("POST", "/seller/notifications/read-all/")


async def test_long_names_and_many_rows_fit_telegram_limit(env):
    long = "Абдурахмонов " * 30
    rows = [{"payment_id": UID["payment"], "provider": "CLICK", "amount_tiyin": 999_999_999_999,
             "status": "PENDING", "display_status": "PENDING", "created_at": "2026-09-19T09:30:00Z",
             "method": "ONLINE", "market_place_code": long} for _ in range(6)]
    env.backend.route("GET", "/seller/payments/", {**paginated(rows), "count": 5000})
    view = await env.click(Nav(s="s.pays").pack())
    assert len(view.text) <= 4096
    assert "834/834" not in view.text and "1/834" in [b.text for b in buttons(view)]
    env.backend.route("GET", f"/seller/support/{UUIDRE}/", {
        "public_id": UID["ticket"], "reference": "T-1", "subject": long, "status": "ANSWERED",
        "is_open": True, "messages": [{"author_role": "STAFF", "author_label": long,
                                       "body": "x" * 4000, "created_at": None}] * 20})
    view = await env.click(Nav(s="s.tkt", i=hexid("ticket")).pack())
    assert len(view.text) <= 4096
