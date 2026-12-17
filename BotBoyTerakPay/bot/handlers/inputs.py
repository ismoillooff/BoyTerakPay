"""FSM matn kiritish (106-bo'lim): summa, izoh, murojaat matni, qidiruv."""

from __future__ import annotations

from aiogram import Bot, F, Router
from aiogram.filters import StateFilter
from aiogram.fsm.context import FSMContext
from aiogram.types import Message

from bot.api import BackendClient
from bot.screens.runner import run_input
from bot.services.pending import PendingStore
from bot.states import Input

router = Router(name="inputs")


@router.message(StateFilter(Input.text), F.text, ~F.text.startswith("/"))
async def on_text_input(
    message: Message,
    bot: Bot,
    backend: BackendClient,
    pending: PendingStore,
    state: FSMContext,
) -> None:
    await run_input(bot=bot, message=message, backend=backend, pending=pending, state=state)


@router.message(StateFilter(Input.text), ~F.text)
async def on_non_text(message: Message) -> None:
    await message.answer("✍️ Iltimos, matn ko'rinishida yozing yoki «❌ Bekor qilish» ni bosing.")
