"""Kutilmagan xabarlar uchun ishlovchi."""

from __future__ import annotations

import re

from aiogram import Bot, F, Router
from aiogram.fsm.context import FSMContext
from aiogram.types import Message

from bot.api import BackendClient, BackendError
from bot.callbacks import Nav
from bot.screens.runner import run_screen
from bot.services.pending import PendingStore
from bot.keyboards.contact import request_contact_keyboard
from bot.services.render import render_state
from bot.texts import uz

router = Router(name="fallback")

_LOOKS_LIKE_PHONE = re.compile(r"^[\s+()\-\d]{7,20}$")


@router.message(F.text)
async def handle_text(
    message: Message,
    bot: Bot,
    backend: BackendClient,
    pending: PendingStore,
    state: FSMContext,
) -> None:
    """
    Ixtiyoriy matn.

    Qo'lda yozilgan telefon raqami identity isboti sifatida QABUL QILINMAYDI —
    faqat Telegram kontakti tan olinadi (14-bo'lim).
    """
    text = (message.text or "").strip()

    try:
        payload = await backend.bot_start(message.from_user.id)
    except BackendError:
        await message.answer(uz.BACKEND_UNAVAILABLE)
        return

    if payload.get("state") == "NEED_CONTACT":
        prompt = (
            uz.CONTACT_TYPED_MANUALLY
            if _LOOKS_LIKE_PHONE.match(text)
            else uz.WELCOME_UNLINKED
        )
        await message.answer(prompt, reply_markup=request_contact_keyboard())
        return

    if payload.get("state") != "LINKED":
        rendered, _ = render_state(payload)
        await message.answer(rendered)
        return
    # Oddiy matn — navigatsiya buyrug'i emas; foydalanuvchiga menyu ko'rsatiladi.
    await run_screen(
        bot=bot, event=message, nav=Nav(s="home"),
        backend=backend, pending=pending, state=state,
    )
