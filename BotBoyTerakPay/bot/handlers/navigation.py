"""
Inline callback ishlovchilari (104, 110–112-bo'limlar).

Tartib HAR DOIM:
    1. callback darhol ACK qilinadi (uzun API so'rovi ACK'ni kechiktirmaydi);
    2. moliyaviy tugma bo'lsa — tugmalar «⏳ Bajarilmoqda…» ga almashadi;
    3. runner: backend session (identity + holat + rol) -> ekran -> tahrirlash.
"""

from __future__ import annotations

import logging

from aiogram import Bot, F, Router
from aiogram.exceptions import TelegramBadRequest
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery

from bot.api import BackendClient
from bot.callbacks import DEEP_LINK_PREFIX, Nav, parse_deep_link
from bot.screens import REGISTRY
from bot.screens.common import deep_link_target
from bot.screens.engine import deliver, show_processing, stale_screen
from bot.screens.runner import resolve_session, run_screen
from bot.services.pending import PendingStore

router = Router(name="navigation")
logger = logging.getLogger("boyterakpay.bot.navigation")


async def _ack(callback: CallbackQuery, text: str | None = None) -> None:
    try:
        await callback.answer(text)
    except TelegramBadRequest:
        # Juda eski callback (query_id muddati o'tgan) — e'tiborsiz.
        pass


@router.callback_query(Nav.filter(F.s == "noop"))
async def on_noop(callback: CallbackQuery) -> None:
    await _ack(callback)


@router.callback_query(Nav.filter())
async def on_nav(
    callback: CallbackQuery,
    callback_data: Nav,
    bot: Bot,
    backend: BackendClient,
    pending: PendingStore,
    state: FSMContext,
) -> None:
    sdef = REGISTRY.get(callback_data.s)
    if sdef is not None and sdef.financial:
        await _ack(callback, "⏳ Bajarilmoqda…")
        await show_processing(callback)
    else:
        await _ack(callback)
    await run_screen(
        bot=bot, event=callback, nav=callback_data,
        backend=backend, pending=pending, state=state,
    )


@router.callback_query(F.data.startswith(f"{DEEP_LINK_PREFIX}:"))
async def on_deep_link(
    callback: CallbackQuery,
    bot: Bot,
    backend: BackendClient,
    pending: PendingStore,
    state: FSMContext,
) -> None:
    """Backend bildirishnomasidagi «🤖 Botda ko'rish» tugmasi."""
    await _ack(callback)
    parsed = parse_deep_link(callback.data or "")
    if parsed is None:
        await deliver(bot, callback, stale_screen())
        return
    screen_name, public_id = parsed
    session, gate = await resolve_session(backend, callback.from_user.id)
    if gate is not None:
        await deliver(bot, callback, gate)
        return
    target = deep_link_target({"screen": screen_name, "public_id": public_id}, session["panels"])
    nav = Nav(s=target[0], i=target[1]) if target else Nav(s="home")
    # Bildirishnoma xabarining o'zi tahrirlanmasin — ekran yangi xabarda ochiladi.
    callback_message = callback.model_copy(update={"message": None})
    await run_screen(
        bot=bot, event=callback_message, nav=nav,
        backend=backend, pending=pending, state=state,
    )


@router.callback_query()
async def on_stale(callback: CallbackQuery, bot: Bot) -> None:
    """Noma'lum yoki eski formatdagi callback — xavfsiz rad etiladi."""
    logger.info("stale_callback")
    await _ack(callback, "Tugma eskirgan")
    await deliver(bot, callback, stale_screen())
