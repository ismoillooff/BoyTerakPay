"""
Oddiy tezlik cheklovi.

Redis ishlatilmagani uchun cheklov bot JARAYONI ichida saqlanadi. Bot bitta
jarayon sifatida ishlaydi, shuning uchun bu yetarli. Ikkinchi himoya qatlami
backendda: DRF throttling (DatabaseCache) barcha jarayonlar uchun umumiy.
"""

from __future__ import annotations

import time
from collections import OrderedDict
from collections.abc import Awaitable, Callable
from typing import Any

from aiogram import BaseMiddleware
from aiogram.types import CallbackQuery, Message, TelegramObject

_MAX_TRACKED_USERS = 10_000


class RateLimitMiddleware(BaseMiddleware):
    """Bir foydalanuvchi uchun minimal interval."""

    def __init__(self, interval_seconds: float, *, silent: bool = False):
        self.interval = interval_seconds
        self.silent = silent
        self._seen: OrderedDict[int, float] = OrderedDict()

    async def __call__(
        self,
        handler: Callable[[TelegramObject, dict[str, Any]], Awaitable[Any]],
        event: TelegramObject,
        data: dict[str, Any],
    ) -> Any:
        user = data.get("event_from_user")
        if user is None:
            return await handler(event, data)

        now = time.monotonic()
        last = self._seen.get(user.id)
        if last is not None and (now - last) < self.interval:
            if isinstance(event, CallbackQuery):
                # Callback HAR DOIM ACK qilinadi — aks holda Telegram tugmada
                # «soat» belgisini uzoq ushlab turadi.
                try:
                    await event.answer("⏳ Iltimos, biroz kuting…")
                except Exception:  # noqa: BLE001
                    pass
            elif not self.silent and isinstance(event, Message):
                from bot.texts import uz

                await event.answer(uz.RATE_LIMITED)
            return None

        self._seen[user.id] = now
        self._seen.move_to_end(user.id)
        # Xotira cheksiz o'smasligi uchun eng eskisini chiqaramiz.
        while len(self._seen) > _MAX_TRACKED_USERS:
            self._seen.popitem(last=False)

        return await handler(event, data)
