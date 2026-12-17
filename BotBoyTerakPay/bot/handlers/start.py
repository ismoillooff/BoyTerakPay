"""`/start` va `/help` ishlovchilari."""

from __future__ import annotations

import logging

from aiogram import Bot, Router
from aiogram.filters import Command, CommandStart
from aiogram.fsm.context import FSMContext
from aiogram.types import Message

from bot.api import BackendClient, BackendError
from bot.callbacks import Nav
from bot.keyboards.contact import request_contact_keyboard
from bot.screens.runner import run_screen
from bot.services.pending import PendingStore
from bot.services.render import render_state
from bot.texts import uz

router = Router(name="start")
logger = logging.getLogger("boyterakpay.bot.start")


@router.message(CommandStart())
async def handle_start(
    message: Message,
    bot: Bot,
    backend: BackendClient,
    pending: PendingStore,
    state: FSMContext,
) -> None:
    """
    `/start` — yagona kirish nuqtasi (78-bo'lim).

    Bot rolni OLDINDAN bilmaydi: avval backenddan telegram_user_id bo'yicha
    holat so'raladi; ulangan foydalanuvchidan telefon qayta so'ralmaydi.
    Ulangan va faol bo'lsa — rolga mos INLINE menyu yuboriladi.
    """
    await state.set_state(None)
    await state.update_data(input=None)
    try:
        payload = await backend.bot_start(message.from_user.id)
    except BackendError:
        await message.answer(uz.BACKEND_UNAVAILABLE)
        return

    if payload.get("state") == "NEED_CONTACT":
        await message.answer(uz.WELCOME_UNLINKED, reply_markup=request_contact_keyboard())
        return
    if payload.get("state") != "LINKED":
        text, _ = render_state(payload)
        await message.answer(text)
        return

    await run_screen(
        bot=bot, event=message, nav=Nav(s="home"),
        backend=backend, pending=pending, state=state,
    )


@router.message(Command("menu"))
async def handle_menu(
    message: Message,
    bot: Bot,
    backend: BackendClient,
    pending: PendingStore,
    state: FSMContext,
) -> None:
    await run_screen(
        bot=bot, event=message, nav=Nav(s="home"),
        backend=backend, pending=pending, state=state,
    )


@router.message(Command("help"))
async def handle_help(message: Message) -> None:
    await message.answer(uz.HELP)
