"""/start, onboarding, rol menyulari va inline xavfsizlik (121-bo'lim)."""

from __future__ import annotations

import asyncio

from aiogram.methods import AnswerCallbackQuery, EditMessageText, SendMessage
from aiogram.types import Contact, ReplyKeyboardMarkup

from bot.callbacks import Nav
from tests.conftest import Env
from tests.fakes import USER_ID, button, buttons, hexid, message_update


def texts(view) -> list[str]:
    return [b.text for b in buttons(view)]


# ================================================================= /start
async def test_start_unknown_user_asks_contact(env):
    env.backend.route("POST", "/internal/bot/start/", {"state": "NEED_CONTACT"})
    view = await env.say("/start")
    assert isinstance(view.reply_markup, ReplyKeyboardMarkup)
    assert view.reply_markup.keyboard[0][0].request_contact


async def test_start_linked_seller_gets_inline_menu(env):
    view = await env.say("/start")
    assert "Sotuvchi kabineti" in view.text
    labels = texts(view)
    for expected in ("💳 To'lov qilish", "📊 Qarzdorlik", "💰 To'lovlarim", "📅 Hisoblanmalar",
                     "🏪 Savdo joyim", "💵 Naqd berdim", "💬 Murojaatlar",
                     "🔔 Bildirishnomalar", "👤 Profil", "📱 Mini App"):
        assert expected in labels
    mini = button(view, "Mini App")
    assert mini.web_app.url == "https://miniapp.test/app/seller"


async def test_start_collector_and_cashier_menus():
    collector = Env(("collector",))
    view = await collector.say("/start")
    assert "Pattachi paneli" in view.text
    assert {"👥 Sotuvchilar", "📊 Qarzdorlar", "💵 Naqd tasdiqlar", "📲 QR to'lov",
            "🏦 Kassa", "📤 Pul topshirish", "🗺 Marshrut"} <= set(texts(view))

    cashier = Env(("cashier",))
    view = await cashier.say("/start")
    assert "Kassir paneli" in view.text
    assert {"📥 Kutilayotganlar", "✅ Tasdiqlanganlar", "⚠️ Nizolar", "🏦 Kassa"} <= set(texts(view))


async def test_multi_role_user_chooses_role():
    multi = Env(("seller", "collector"))
    view = await multi.say("/start")
    assert "bir nechta vazifa" in view.text
    view = await multi.press(view, "Pattachi")
    assert "Pattachi paneli" in view.text
    assert "🔀 Rolni almashtirish" in texts(view)


async def test_blocked_user_gets_no_operational_menu(env):
    env.backend.route("POST", "/internal/bot/start/", {"state": "BLOCKED", "status": "SUSPENDED"})
    view = await env.say("/start")
    assert "faol emas" in view.text
    assert view.reply_markup is None

    # Eski menyu tugmasi bilan kirishga urinish ham to'xtatiladi.
    env.backend.route("POST", "/internal/bot/session/", {"state": "BLOCKED"})
    before = len(env.backend.calls)
    view = await env.click(Nav(s="s.home").pack())
    assert "faol emas" in view.text and view.reply_markup is None
    assert not env.backend.find("GET", "/seller/dashboard/")[before:]


async def test_foreign_contact_rejected_without_backend_call(env):
    update = message_update(contact=Contact(phone_number="+998900000000", first_name="X",
                                            user_id=USER_ID + 1))
    await env.feed(update)
    assert not env.backend.find("POST", "/internal/bot/link-contact/")
    assert "o'zingizning" in env.session.last_view().text


async def test_own_contact_links_and_opens_menu(env):
    env.backend.route("POST", "/internal/bot/link-contact/", {
        "state": "LINKED", "user": {"full_name": "Ali"}, "panels": ["seller"], "seller": None})
    update = message_update(contact=Contact(phone_number="+998901234567", first_name="Ali",
                                            user_id=USER_ID))
    view = await env.feed(update)
    call = env.backend.find("POST", "/internal/bot/link-contact/")[0]
    assert call.body["contact_user_id"] == USER_ID
    assert "Sotuvchi kabineti" in view.text


async def test_rebind_state_shown_without_menu(env):
    env.backend.route("POST", "/internal/bot/link-contact/", {"state": "REBIND_BLOCKED"})
    update = message_update(contact=Contact(phone_number="+998901234567", first_name="Ali",
                                            user_id=USER_ID))
    await env.feed(update)
    assert "boshqa Telegram profiliga ulangan" in env.session.last_view().text


# ================================================================= navigatsiya
async def test_callback_is_acked_before_backend_and_message_is_edited(env):
    view = await env.click(Nav(s="s.debt").pack())
    first_request = env.session.requests[0]
    assert isinstance(first_request, AnswerCallbackQuery)
    assert isinstance(view, EditMessageText)  # yangi xabar emas — tahrirlash
    assert "Qarzdorlik" in view.text and "750 000" in view.text
    assert {"◀️ Orqaga", "🔄 Yangilash", "🏠 Bosh menu"} <= set(texts(view))


async def test_back_home_refresh(env):
    view = await env.click(Nav(s="s.debt").pack())
    view = await env.press(view, "Yangilash")
    assert "Qarzdorlik" in view.text
    view = await env.press(view, "Orqaga")
    assert "Bosh sahifa" in view.text
    view = await env.press(view, "Asosiy menu")
    assert "Sotuvchi kabineti" in view.text


async def test_every_callback_revalidates_session(env):
    await env.click(Nav(s="s.home").pack())
    await env.click(Nav(s="s.debt").pack())
    assert len(env.backend.find("POST", "/internal/bot/session/")) == 2
    call = env.backend.find("GET", "/seller/debt/")[0]
    assert call.headers["authorization"] == "Bearer bot-jwt-token"


async def test_role_gate_blocks_other_role_screens(env):
    view = await env.click(Nav(s="c.home").pack())
    assert "ruxsatingiz yo'q" in view.text
    assert not env.backend.find("GET", "/collector/")


async def test_role_change_applies_on_next_callback(env):
    await env.click(Nav(s="s.home").pack())
    env.set_panels("collector")  # admin rolni o'zgartirdi
    view = await env.click(Nav(s="s.home").pack())
    assert "ruxsatingiz yo'q" in view.text


async def test_backend_403_404_and_unavailable(env):
    env.backend.fail("GET", "/seller/debt/", 403, "permission_denied")
    view = await env.click(Nav(s="s.debt").pack())
    assert "ruxsatingiz yo'q" in view.text

    env.backend.fail("GET", "/seller/payments/[0-9a-f-]{36}/", 404, "not_found")
    view = await env.click(Nav(s="s.payd", i=hexid("payment")).pack())
    assert "topilmadi yoki sizga tegishli emas" in view.text

    env.backend.fail("GET", "/seller/dashboard/", 503, "down")
    view = await env.click(Nav(s="s.home").pack())
    assert "imkoni bo'lmadi" in view.text
    retry = button(view, "Qayta urinish")
    assert Nav.unpack(retry.callback_data).s == "s.home"
    assert "Traceback" not in view.text


async def test_session_endpoint_down_shows_retry(env):
    env.backend.fail("POST", "/internal/bot/session/", 502, "bad_gateway")
    view = await env.click(Nav(s="s.debt").pack())
    assert "imkoni bo'lmadi" in view.text
    assert Nav.unpack(button(view, "Qayta urinish").callback_data).s == "s.debt"


async def test_unexpected_payload_never_leaks_traceback(env):
    env.backend.route("GET", "/seller/debt/", {"summary": "not-a-dict"})
    view = await env.click(Nav(s="s.debt").pack())
    assert "imkoni bo'lmadi" in view.text
    assert "Error" not in view.text


async def test_stale_callbacks(env):
    view = await env.click("v0:old:format")
    assert "eskirgan" in view.text
    view = await env.click(Nav(s="s.unknown").pack())
    assert "eskirgan" in view.text
    view = await env.click(Nav(s="s.cashx", i="deadbeef").pack())  # yo'q amal kaliti
    assert "eskirgan" in view.text
    assert not env.backend.find("POST", "/seller/cash-declarations/")


async def test_malicious_id_is_not_sent_to_backend(env):
    view = await env.click(Nav(s="s.payd", i="..%2F..%2Fadmin").pack())
    assert "topilmadi" in view.text
    assert not env.backend.find("GET", "/seller/payments/.+")


async def test_callback_data_never_contains_amounts_or_phones(env):
    """Bir nechta ekranning barcha tugmalari: <=64 bayt, ID faqat hex/token."""
    seen = []
    for code in ("s.menu", "s.home", "s.debt", "s.pay", "s.payp", "s.cash", "s.pays"):
        view = await env.click(Nav(s=code, f="CLICK" if code == "s.payp" else "").pack())
        seen.extend(b.callback_data for b in buttons(view) if b.callback_data)
    assert seen
    for data in seen:
        assert len(data.encode()) <= 64
        nav = Nav.unpack(data)
        assert "998" not in data  # telefon yo'q
        assert nav.i == "" or len(nav.i) in (8, 32)
        assert "5000000" not in data and "75000000" not in data  # summa yo'q


async def test_text_menu_command_and_random_text(env):
    view = await env.say("salom")
    assert "Sotuvchi kabineti" in view.text
    view = await env.say("/menu")
    assert "Sotuvchi kabineti" in view.text


async def test_noop_is_only_acked(env):
    await env.click(Nav(s="noop").pack())
    assert all(isinstance(r, AnswerCallbackQuery) for r in env.session.requests)
    assert not env.backend.calls


async def test_edit_failure_falls_back_to_new_message(env):
    from aiogram.exceptions import TelegramBadRequest

    original = env.session.make_request

    async def failing(bot, method, timeout=None):
        if isinstance(method, EditMessageText):
            raise TelegramBadRequest(method=method, message="message can't be edited")
        return await original(bot, method, timeout)

    env.session.make_request = failing
    view = await env.click(Nav(s="s.debt").pack())
    assert isinstance(view, SendMessage) and "Qarzdorlik" in view.text


async def test_deep_link_from_backend_notification(env):
    view = await env.click(f"dl:payment:{hexid('payment')}")
    assert "To'lov tafsiloti" in view.text
    assert isinstance(view, SendMessage)  # bildirishnoma xabari tahrirlanmaydi


async def test_deep_link_for_other_role_goes_home(env):
    view = await env.click(f"dl:cashier_handover:{hexid('handover')}")
    assert "Sotuvchi kabineti" in view.text
    assert not env.backend.find("GET", "/cashier/")


async def test_parallel_double_click_single_effect(env):
    view = await env.click(Nav(s="s.cash").pack())
    view = await env.press(view, "Jami qarz")
    yes = button(view, "Naqd berdim").callback_data
    from tests.fakes import callback_update

    await asyncio.gather(
        env.dp.feed_update(env.bot, callback_update(yes), backend=env.client, pending=env.pending),
        env.dp.feed_update(env.bot, callback_update(yes), backend=env.client, pending=env.pending),
    )
    assert len(env.backend.find("POST", "/seller/cash-declarations/")) == 1


async def test_group_chat_is_ignored(env):
    import datetime as dt

    from aiogram.types import Chat, Message, Update

    update = Update(update_id=99_000, message=Message(
        message_id=1, date=dt.datetime.now(), chat=Chat(id=-100500, type="group"),
        from_user=__import__("tests.fakes", fromlist=["tg_user"]).tg_user(), text="/start"))
    await env.dp.feed_update(env.bot, update, backend=env.client, pending=env.pending)
    assert not env.session.requests and not env.backend.calls
