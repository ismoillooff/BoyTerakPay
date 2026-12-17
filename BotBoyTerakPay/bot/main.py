"""
Bot kirish nuqtasi.

Bot 2.0 vazifasi:
    ENTRY POINT + IDENTITY LINKING + ROLE-BASED INLINE OPERATIONS

Biznes mantiq bu yerda YO'Q. Bot Mini App bilan AYNAN bir xil backend
endpointlaridan foydalanadi (bot delegatsiya tokeni orqali) — rol, qamrov,
egalik va idempotentlik backendda tekshiriladi.
"""

from __future__ import annotations

import asyncio
import logging

from aiogram import Bot, Dispatcher, F
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ChatType, ParseMode
from aiogram.fsm.storage.memory import MemoryStorage
from aiogram.types import BotCommand

from bot.api import BackendClient
from bot.config import settings
from bot.handlers import contact as contact_handlers
from bot.handlers import fallback as fallback_handlers
from bot.handlers import inputs as input_handlers
from bot.handlers import navigation as navigation_handlers
from bot.handlers import start as start_handlers
from bot.logging_setup import configure_logging
from bot.middlewares.throttle import RateLimitMiddleware
from bot.services.pending import PendingStore

logger = logging.getLogger("boyterakpay.bot")


def build_dispatcher(backend: BackendClient, pending: PendingStore | None = None) -> Dispatcher:
    import bot.screens  # noqa: F401 — ekranlar registrini to'ldiradi

    dispatcher = Dispatcher(
        storage=MemoryStorage(),
        backend=backend,
        pending=pending or PendingStore(settings.pending_action_ttl_seconds),
    )

    # Bot FAQAT shaxsiy chatda ishlaydi: guruhga qo'shilsa ham qarz, balans,
    # telefon kabi ma'lumotlar guruhga chiqmaydi.
    dispatcher.message.filter(F.chat.type == ChatType.PRIVATE)
    dispatcher.callback_query.filter(F.message.chat.type == ChatType.PRIVATE)

    # Tezlik cheklovi: buyruq, kontakt, matn va callback uchun alohida (35-bo'lim).
    start_handlers.router.message.middleware(
        RateLimitMiddleware(settings.start_rate_limit_seconds)
    )
    contact_handlers.router.message.middleware(
        RateLimitMiddleware(settings.contact_rate_limit_seconds)
    )
    input_handlers.router.message.middleware(
        RateLimitMiddleware(settings.text_rate_limit_seconds)
    )
    navigation_handlers.router.callback_query.middleware(
        RateLimitMiddleware(settings.callback_rate_limit_seconds)
    )
    fallback_handlers.router.message.middleware(
        RateLimitMiddleware(settings.start_rate_limit_seconds, silent=True)
    )

    # Tartib muhim: FSM kiritish fallback'dan OLDIN, fallback eng OXIRIDA.
    dispatcher.include_router(start_handlers.router)
    dispatcher.include_router(contact_handlers.router)
    dispatcher.include_router(input_handlers.router)
    dispatcher.include_router(navigation_handlers.router)
    dispatcher.include_router(fallback_handlers.router)
    return dispatcher


async def set_commands(bot: Bot) -> None:
    await bot.set_my_commands(
        [
            BotCommand(command="start", description="Kabinetga kirish"),
            BotCommand(command="menu", description="Asosiy menyu"),
            BotCommand(command="help", description="Yordam"),
        ]
    )


async def run() -> None:
    configure_logging()
    settings.assert_loopback_backend()

    bot = Bot(
        token=settings.telegram_bot_token.get_secret_value(),
        default=DefaultBotProperties(parse_mode=ParseMode.HTML),
    )
    backend = BackendClient()
    dispatcher = build_dispatcher(backend)

    try:
        me = await bot.get_me()
        logger.info("Bot ishga tushdi: @%s (id=%s)", me.username, me.id)
        await set_commands(bot)

        if settings.bot_mode == "polling":
            # Eski navbatdagi yangilanishlarni tashlab yuboramiz: qayta ishga
            # tushirishda eski `/start` lar takroran qayta ishlanmasin.
            await bot.delete_webhook(drop_pending_updates=True)
            await dispatcher.start_polling(
                bot,
                handle_signals=True,
                allowed_updates=dispatcher.resolve_used_update_types(),
            )
        else:
            raise NotImplementedError(
                "Webhook rejimi keyingi fazada qo'shiladi (38-bo'lim)."
            )
    finally:
        await backend.aclose()
        await bot.session.close()
        logger.info("Bot to'xtadi.")


def main() -> None:
    try:
        asyncio.run(run())
    except (KeyboardInterrupt, SystemExit):
        pass


if __name__ == "__main__":
    main()
