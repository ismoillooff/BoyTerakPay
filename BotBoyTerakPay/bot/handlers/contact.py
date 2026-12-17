"""Kontakt (telefon) qabul qilish."""

from __future__ import annotations

import logging

from aiogram import Bot, F, Router
from aiogram.fsm.context import FSMContext
from aiogram.types import Message

from bot.api import BackendClient, BackendError
from bot.callbacks import Nav
from bot.screens.runner import run_screen
from bot.services.pending import PendingStore
from bot.keyboards.contact import remove_keyboard, request_contact_keyboard
from bot.services.render import render_state
from bot.texts import uz

router = Router(name="contact")
logger = logging.getLogger("boyterakpay.bot.contact")


@router.message(F.contact)
async def handle_contact(
    message: Message,
    bot: Bot,
    backend: BackendClient,
    pending: PendingStore,
    state: FSMContext,
) -> None:
    """
    Kontakt kelganda birinchi tekshiruv — u AYNAN yuboruvchiga tegishlimi.

    Bu tekshiruv bu yerda ham, backendda ham bajariladi. Bot ishonchli ichki
    xizmat bo'lsa-da, identity qarori faqat backendda qabul qilinadi
    (15, 96-bo'limlar).
    """
    contact = message.contact
    from_user = message.from_user

    if contact.user_id != from_user.id:
        logger.warning(
            "foreign_contact_rejected from_id=%s contact_id=%s",
            from_user.id, contact.user_id,
        )
        await message.answer(
            uz.CONTACT_MUST_BE_OWN, reply_markup=request_contact_keyboard()
        )
        return

    try:
        payload = await backend.link_contact(
            from_user_id=from_user.id,
            contact_user_id=contact.user_id,
            contact_phone=contact.phone_number,
            telegram_profile={
                "username": from_user.username or "",
                "first_name": from_user.first_name or "",
                "last_name": from_user.last_name or "",
            },
        )
    except BackendError as exc:
        if exc.code == "validation_error":
            await message.answer(
                uz.CONTACT_MUST_BE_OWN, reply_markup=request_contact_keyboard()
            )
            return
        await message.answer(uz.BACKEND_UNAVAILABLE, reply_markup=remove_keyboard())
        return

    # Kontakt klaviaturasi olib tashlanadi, so'ng rolga mos INLINE menyu.
    text, _ = render_state(payload)
    await message.answer(text, reply_markup=remove_keyboard())
    if payload.get("state") == "LINKED":
        await run_screen(
            bot=bot, event=message, nav=Nav(s="home"),
            backend=backend, pending=pending, state=state,
        )
