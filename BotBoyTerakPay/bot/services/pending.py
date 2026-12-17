"""
Tasdiqlash kutayotgan amallar va ikki marta bosishdan himoya (111-bo'lim).

Moliyaviy amal ikki bosqichli:

    tasdiqlash oynasi  ->  [✅ Ha]  ->  backend

Tasdiqlash oynasi ochilganda amal parametrlari va BITTA idempotency kaliti
bot xotirasida saqlanadi; tugmada faqat qisqa tasodifiy kalit (`i`) bo'ladi.
Shu tariqa:

  * callback_data ichida summa yoki boshqa sezgir ma'lumot yo'q;
  * [✅ Ha] ikki marta bosilsa ham backendga AYNAN o'sha idempotency kaliti
    ketadi — backend takroriy moliyaviy ta'sirni rad etadi;
  * bir vaqtda ikki bosish — ikkinchisi lock'ga uriladi va kutadi/rad etiladi;
  * kalit boshqa foydalanuvchiga tegishli bo'lsa yoki muddati o'tgan bo'lsa —
    «amal eskirgan» (stale callback).

Bot bitta jarayon sifatida ishlaydi, shuning uchun xotira yetarli. Jarayon
qayta ishga tushsa kutilayotgan amallar yo'qoladi — bu xavfsiz tomonga xato:
foydalanuvchi amalni qaytadan boshlaydi, backend esa hech narsa yaratmagan.
"""

from __future__ import annotations

import asyncio
import secrets
import time
import uuid
from dataclasses import dataclass, field

_MAX_ITEMS = 20_000


@dataclass
class PendingAction:
    token: str
    owner: int
    action: str
    params: dict
    idempotency_key: str
    created: float
    result: dict | None = None
    lock: asyncio.Lock = field(default_factory=asyncio.Lock)


class ActionBusy(RuntimeError):
    """Xuddi shu amal hozir bajarilmoqda."""


class PendingStore:
    def __init__(self, ttl_seconds: int = 900) -> None:
        self.ttl = ttl_seconds
        self._items: dict[str, PendingAction] = {}

    def put(self, owner: int, action: str, params: dict) -> PendingAction:
        self._gc()
        token = secrets.token_urlsafe(6)[:8]
        item = PendingAction(
            token=token,
            owner=owner,
            action=action,
            params=dict(params),
            idempotency_key=f"bot:{action}:{uuid.uuid4().hex}"[:64],
            created=time.monotonic(),
        )
        self._items[token] = item
        return item

    def get(self, owner: int, token: str, action: str | None = None) -> PendingAction | None:
        item = self._items.get(token or "")
        if item is None or item.owner != owner:
            return None
        if action is not None and item.action != action:
            return None
        if time.monotonic() - item.created > self.ttl:
            self._items.pop(item.token, None)
            return None
        return item

    def discard(self, token: str) -> None:
        self._items.pop(token, None)

    def _gc(self) -> None:
        now = time.monotonic()
        expired = [k for k, v in self._items.items() if now - v.created > self.ttl]
        for key in expired:
            self._items.pop(key, None)
        while len(self._items) > _MAX_ITEMS:
            self._items.pop(next(iter(self._items)))
