"""
JONLI E2E (122, 123-bo'limlar): haqiqiy bot kodi + haqiqiy backend (izolyatsiyalangan
test bazasi). Faqat `E2E_API_ROOT` berilganda ishlaydi:

    E2E_API_ROOT=http://127.0.0.1:<port>/api/v1 E2E_INTERNAL_TOKEN=... pytest tests/test_live_e2e.py

Seed: 9001 — sotuvchi (A-024, 10 kun x 50 000), 9002 — pattachi, 9003 — kassir.
"""

from __future__ import annotations

import asyncio
import hashlib
import os

import httpx
import pytest

from bot.callbacks import Nav
from tests.fakes import MockedSession, button, buttons, callback_update, message_update

API = os.environ.get("E2E_API_ROOT", "")
pytestmark = pytest.mark.skipif(not API, reason="E2E_API_ROOT berilmagan")

SELLER, COLLECTOR, CASHIER = 9001, 9002, 9003
CLICK_SECRET = "test-click-secret-not-a-real-secret"
CLICK_SERVICE = "12345"


class Live:
    def __init__(self) -> None:
        from aiogram import Bot
        from aiogram.client.default import DefaultBotProperties
        from aiogram.enums import ParseMode
        from aiogram.fsm.storage.memory import MemoryStorage

        from bot.api import BackendClient
        from bot.services.pending import PendingStore
        from tests.conftest import shared_dispatcher

        self.client = BackendClient()
        self.session = MockedSession()
        self.bot = Bot("123456:TEST-BOT-TOKEN-NOT-REAL-000000", session=self.session,
                       default=DefaultBotProperties(parse_mode=ParseMode.HTML))
        self.pending = PendingStore(900)
        self.dp = shared_dispatcher()
        self.dp.fsm.storage = MemoryStorage()

    async def feed(self, update):
        await self.dp.feed_update(self.bot, update, backend=self.client, pending=self.pending)
        return self.session.last_view()

    async def click(self, user: int, data: str):
        return await self.feed(callback_update(data, user_id=user))

    async def press(self, user: int, view, part: str):
        return await self.click(user, button(view, part).callback_data)

    async def say(self, user: int, text: str):
        return await self.feed(message_update(text, user_id=user))

    async def api(self, user: int):
        session = await self.client.bot_session(user)
        return self.client.as_user(session["access_token"])


async def seller_debt(live: Live) -> int:
    return int((await (await live.api(SELLER)).get("/seller/debt/"))["summary"]["total_due_tiyin"])


async def test_financial_cash_chain_end_to_end():
    live = Live()

    # ---------------- SELLER: /start -> menu -> qarz -> naqd e'loni
    view = await live.say(SELLER, "/start")
    assert "Sotuvchi kabineti" in view.text
    debt_before = await seller_debt(live)
    assert debt_before == 10 * 5_000_000
    view = await live.click(SELLER, Nav(s="s.debt").pack())
    assert "500 000" in view.text
    view = await live.click(SELLER, Nav(s="s.cash").pack())
    view = await live.press(SELLER, view, "Bugungi")
    view = await live.press(SELLER, view, "Naqd berdim")
    assert "TO'LOV</b> sifatida tasdiqlanmadi" in view.text
    assert await seller_debt(live) == debt_before  # e'lon qarzni kamaytirmaydi

    # ---------------- COLLECTOR: /start -> naqd tasdiqlar -> e'lon -> tasdiq (2x bosish)
    view = await live.say(COLLECTOR, "/start")
    assert "Pattachi paneli" in view.text
    view = await live.click(COLLECTOR, Nav(s="c.cf").pack())
    assert "Ali Valiyev" in view.text
    view = await live.press(COLLECTOR, view, "1. 👁")
    view = await live.press(COLLECTOR, view, "Tasdiqlash")
    yes = button(view, "Ha, tasdiqlayman").callback_data
    await asyncio.gather(live.click(COLLECTOR, yes), live.click(COLLECTOR, yes))
    view = await live.click(COLLECTOR, yes)
    assert "tasdiqlandi" in view.text or "qayta tasdiqlanmadi" in view.text
    assert await seller_debt(live) == debt_before - 5_000_000  # BIR marta kamaydi

    # ---------------- COLLECTOR: kassa -> pul topshirish
    view = await live.click(COLLECTOR, Nav(s="c.box").pack())
    assert "Topshirish mumkin: <b>50 000" in view.text
    view = await live.press(COLLECTOR, view, "Pul topshirish")
    view = await live.press(COLLECTOR, view, "Hammasi")
    yes = button(view, "Topshirish").callback_data
    view = await live.click(COLLECTOR, yes)
    await live.click(COLLECTOR, yes)
    assert "kassir tasdig'i kutilmoqda" in view.text

    # ---------------- CASHIER: pending -> qabul (2x bosish)
    view = await live.say(CASHIER, "/start")
    assert "Kassir paneli" in view.text
    view = await live.click(CASHIER, Nav(s="k.hol", f="P").pack())
    assert "Javlon Pattachi" in view.text
    view = await live.press(CASHIER, view, "1. 👁")
    view = await live.press(CASHIER, view, "Qabul qilish")
    yes = button(view, "Ha, qabul qildim").callback_data
    await asyncio.gather(live.click(CASHIER, yes), live.click(CASHIER, yes))
    box = await (await live.api(CASHIER)).get("/cashier/cashbox/")
    assert box["confirmed_handovers_count"] == 1          # aynan BITTA CashboxEntry
    assert box["count"] == 1 and box["balance_tiyin"] == 5_000_000

    # Qarz ikki marta kamaymadi.
    assert await seller_debt(live) == debt_before - 5_000_000

    # ---------------- rol chegarasi jonli backendda
    view = await live.click(SELLER, Nav(s="k.home").pack())
    assert "ruxsatingiz yo'q" in view.text
    foreign = await live.click(CASHIER, Nav(s="c.shop", i="0" * 32).pack())
    assert "ruxsatingiz yo'q" in foreign.text


def _click_sign(*parts: str) -> str:
    return hashlib.md5("".join(parts).encode()).hexdigest()  # noqa: S324


async def test_online_payment_end_to_end_backend_authoritative():
    live = Live()
    view = await live.click(SELLER, Nav(s="s.pay").pack())
    assert "Click" in [b.text for b in buttons(view)]
    view = await live.press(SELLER, view, "Click")
    view = await live.press(SELLER, view, "Bugungi")
    view = await live.press(SELLER, view, "yaratish")
    url = button(view, "Click orqali to'lash").url
    assert url.startswith("https://my.click.uz/")
    assert "Kutilmoqda" in view.text
    payments = (await (await live.api(SELLER)).get("/seller/payments/"))["results"]
    payment = next(p for p in payments if p["provider"] == "CLICK" and p["status"] == "PENDING")
    assert payment["status"] == "PENDING"

    # Bot o'zi hech qachon tasdiqlamaydi — refresh hali ham PENDING.
    view = await live.press(SELLER, view, "Holatni tekshirish")
    assert "Kutilmoqda" in view.text

    # Provayder (Click SHOP API) — imzolangan prepare + complete: backend authoritative.
    pid, amount, sign_time = payment["payment_id"], f"{payment['amount_tiyin'] // 100}.00", "2026-09-19 10:00:00"
    trans = str(990000 + int(hashlib.md5(pid.encode()).hexdigest()[:5], 16))  # noqa: S324
    async with httpx.AsyncClient(base_url=API) as http:
        prepare = await http.post("/payments/click/prepare/", data={
            "click_trans_id": trans, "service_id": CLICK_SERVICE, "click_paydoc_id": "1",
            "merchant_trans_id": pid, "amount": amount, "action": "0", "error": "0",
            "error_note": "", "sign_time": sign_time,
            "sign_string": _click_sign(trans, CLICK_SERVICE, CLICK_SECRET, pid, amount, "0", sign_time),
        })
        prepare_id = str(prepare.json()["merchant_prepare_id"])
        complete = await http.post("/payments/click/complete/", data={
            "click_trans_id": trans, "service_id": CLICK_SERVICE, "click_paydoc_id": "1",
            "merchant_trans_id": pid, "merchant_prepare_id": prepare_id, "amount": amount,
            "action": "1", "error": "0", "error_note": "", "sign_time": sign_time,
            "sign_string": _click_sign(trans, CLICK_SERVICE, CLICK_SECRET, pid, prepare_id,
                                       amount, "1", sign_time),
        })
        assert complete.json()["error"] == 0, complete.text

    view = await live.press(SELLER, view, "Holatni tekshirish")
    assert "To'langan" in view.text
    detail = await (await live.api(SELLER)).get(f"/seller/payments/{pid}/")
    assert detail["status"] == "CONFIRMED" and detail["allocated_tiyin"] == payment["amount_tiyin"]


async def _collector_cash_notification(live: Live) -> dict:
    """Pattachining eng so'nggi «naqd e'loni» bildirishnomasi."""
    api = await live.api(COLLECTOR)
    rows = (await api.get("/collector/notifications/"))["results"]
    for row in rows:
        link = row.get("link") or {}
        if link.get("actions") == "cash_decision":
            return row
    raise AssertionError(f"cash_decision bildirishnomasi topilmadi: {rows}")


async def test_cash_declaration_reject_flow_end_to_end():
    """«BEKOR QILISH» oqimi: e'lon nizoga o'tadi, PUL YARATILMAYDI.

    Tasdiqlash oqimidan ALOHIDA test, chunki bu yerda tekshiriladigan narsa
    teskari: hech qanday to'lov paydo bo'lmasligi va sotuvchining qarzi
    o'zgarmasligi kerak. Oqim aynan Telegram xabaridagi tugmadan boshlanadi
    (`v1:c.cfr:<hex>:0:`) — pattachi menyudan emas, xabardan bosadi.
    """
    live = Live()
    debt_before = await seller_debt(live)

    # ---------------- SELLER: yana bir «naqd berdim»
    await live.say(SELLER, "/start")
    view = await live.click(SELLER, Nav(s="s.cash").pack())
    view = await live.press(SELLER, view, "Bugungi")
    view = await live.press(SELLER, view, "Naqd berdim")
    assert "TO'LOV</b> sifatida tasdiqlanmadi" in view.text
    assert await seller_debt(live) == debt_before

    # ---------------- Pattachiga ketgan xabar HARAKATLI bo'lishi kerak
    notification = await _collector_cash_notification(live)
    link = notification["link"]
    assert link["screen"] == "cash_confirmation"
    assert link["actions"] == "cash_decision"
    declaration_id = link["public_id"]
    # Telegram tugmalari shu `public_id` dan quriladi (delivery.cash_decision_keyboard):
    #   [📱 ILOVADA KO'RISH] / [❌ BEKOR QILISH] [✅ TASDIQLASH]
    hex_id = declaration_id.replace("-", "")
    assert len(hex_id) == 32

    # ---------------- COLLECTOR: xabardagi «❌ BEKOR QILISH» tugmasi
    await live.say(COLLECTOR, "/start")
    view = await live.click(COLLECTOR, f"v1:c.cfr:{hex_id}:0:")
    assert "Sababni tanlang" in view.text
    view = await live.press(COLLECTOR, view, "Pulni olmadim")
    assert "To'lov yaratilmaydi" in view.text
    yes = button(view, "Ha, bekor qilish").callback_data

    # Ikki marta bosish — ikkinchisi holatni buzmasligi kerak.
    await asyncio.gather(live.click(COLLECTOR, yes), live.click(COLLECTOR, yes))
    view = await live.click(COLLECTOR, yes)

    # ---------------- Natija: nizo, to'lov YO'Q, qarz o'zgarmagan
    api = await live.api(COLLECTOR)
    row = await api.get(f"/collector/cash-confirmations/{declaration_id}/")
    assert row["status"] == "DISPUTED", row
    assert row.get("rejection_reason") == "NOT_RECEIVED", row
    assert await seller_debt(live) == debt_before, "bekor qilish qarzni o'zgartirmasligi kerak"

    # Pattachining qo'lidagi naqd ham oshmagan.
    balance = await api.get("/collector/cash-balance/")
    assert balance["in_hand_tiyin"] == 0, balance

    # ---------------- Endi uni TASDIQLAB ham bo'lmaydi (nizoni admin hal qiladi)
    view = await live.click(COLLECTOR, f"v1:c.cfa:{hex_id}:0:")
    assert "Tasdiqlandi — to'lov yaratildi" not in view.text
    assert await seller_debt(live) == debt_before
