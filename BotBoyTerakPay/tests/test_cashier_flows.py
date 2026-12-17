"""Kassir oqimlari: pending, qabul, nizo, kassa, tarix."""

from __future__ import annotations

from bot.callbacks import Nav
from tests.conftest import UUIDRE
from tests.fakes import UID, button, buttons, hexid


def labels(view):
    return [b.text for b in buttons(view)]


async def test_home(cashier_env):
    view = await cashier_env.click(Nav(s="k.home").pack())
    for part in ("Bugun qabul qilindi", "Kutilmoqda: <b>1</b>", "Nizolar", "9 000 000"):
        assert part in view.text
    assert {"📥 Pending", "🏦 Kassa", "📜 Tarix", "⚠️ Nizolar", "🔄 Yangilash"} <= set(labels(view))


async def test_pending_confirm_is_single_effect(cashier_env):
    env = cashier_env
    view = await env.click(Nav(s="k.hol", f="P").pack())
    assert env.backend.find("GET", "^/cashier/handovers/$")[-1].params["status"] == "PENDING"
    view = await env.press(view, "1. 👁")
    assert "Vali Pattachi" in view.text and "HO-20260919-0001" in view.text
    view = await env.press(view, "Qabul qilish")
    assert "Vali Pattachi</b> tomonidan topshirilgan" in view.text
    assert "2 500 000" in view.text
    yes = button(view, "Ha, qabul qildim").callback_data
    view = await env.click(yes)
    dup = await env.click(yes)
    posts = env.backend.find("POST", "/confirm/$")
    assert len(posts) == 1
    assert posts[0].body["counted_amount_tiyin"] == 250_000_000
    assert posts[0].body["idempotency_key"].startswith("bot:k.ho:")
    assert "kassaga kirim yozildi" in view.text
    assert "qayta yozilmadi" in dup.text


async def test_dispute_flow_with_counted_amount_and_note(cashier_env):
    env = cashier_env
    view = await env.click(Nav(s="k.hdr", i=hexid("handover")).pack())
    assert {"Summa mos emas", "Pul to'liq emas", "Ma'lumot noto'g'ri", "Boshqa"} <= set(labels(view))
    view = await env.press(view, "Summa mos emas")
    assert "sanalgan summani" in view.text
    view = await env.say("2400000")
    assert "Izoh yozing" in view.text
    view = await env.say("100 ming kam")
    assert "Nizoni tasdiqlang" in view.text and "Kassaga pul yozilmaydi" not in view.text
    view = await env.press(view, "Nizoni yuborish")
    body = env.backend.find("POST", "/dispute/$")[0].body
    assert body == {"counted_amount_tiyin": 240_000_000, "reason": "AMOUNT_MISMATCH",
                    "note": "100 ming kam"}
    assert "Kassaga pul yozilmadi" in view.text
    assert not env.backend.find("POST", "/confirm/$")


async def test_dispute_skip_note(cashier_env):
    env = cashier_env
    view = await env.click(Nav(s="k.hdc", i=hexid("handover"), f="INCOMPLETE_CASH").pack())
    view = await env.say("0")
    view = await env.press(view, "Izohsiz")
    view = await env.press(view, "Nizoni yuborish")
    body = env.backend.find("POST", "/dispute/$")[0].body
    assert body["counted_amount_tiyin"] == 0 and body["note"] == ""


async def test_other_reason_requires_note(cashier_env):
    env = cashier_env
    view = await env.click(Nav(s="k.hdc", i=hexid("handover"), f="OTHER").pack())
    view = await env.press(view, "E'lon qilingan")
    assert "majburiy" in view.text and "Izohsiz" not in " ".join(labels(view))


async def test_confirmed_handover_has_no_actions(cashier_env):
    env = cashier_env
    env.backend.route("GET", f"/cashier/handovers/{UUIDRE}/", {
        "public_id": UID["handover"], "status": "CONFIRMED", "amount_tiyin": 1,
        "collector_name": "Vali", "reference": "HO-1"})
    view = await env.click(Nav(s="k.hoa", i=hexid("handover")).pack())
    assert "Qabul qilish" not in labels(view)
    assert not env.backend.find("POST", "/confirm/$")


async def test_cashbox_ledger_read_only(cashier_env):
    env = cashier_env
    view = await env.click(Nav(s="k.box").pack())
    assert "Joriy qoldiq" in view.text and "Topshiriq" in view.text
    assert "o'zgartirib bo'lmaydi" in view.text
    assert not [c for c in env.backend.calls if c.method == "POST" and "cashbox" in c.path]


async def test_history_notifications_profile(cashier_env):
    env = cashier_env
    assert "Topshirishlar tarixi" in (await env.click(Nav(s="k.hist").pack())).text
    assert "Bildirishnomalar" in (await env.click(Nav(s="k.ntf").pack())).text
    assert "Kassir" in (await env.click(Nav(s="k.prof").pack())).text


async def test_permission_denied_from_backend(cashier_env):
    cashier_env.backend.fail("POST", f"/cashier/handovers/{UUIDRE}/confirm/", 403,
                             "permission_denied", "Bu amal uchun ruxsat yo'q.")
    view = await cashier_env.click(Nav(s="k.hoa", i=hexid("handover")).pack())
    view = await cashier_env.press(view, "Ha, qabul qildim")
    assert "ruxsatingiz yo'q" in view.text
