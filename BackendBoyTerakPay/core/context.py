"""So'rov doirasidagi kontekst (request_id) — loglar va audit uchun."""

from __future__ import annotations

import contextvars
import uuid

_request_id: contextvars.ContextVar[str] = contextvars.ContextVar(
    "request_id", default=""
)


def new_request_id() -> str:
    return uuid.uuid4().hex


def set_request_id(value: str) -> None:
    _request_id.set(value)


def get_request_id() -> str:
    return _request_id.get()


# ---------------------------------------------------------------- kanal
# Hodisa qaysi kanaldan kelgani: audit timeline'da «Telegram bot orqali»,
# «Mini App'dan», «admin paneldan» yoki «tizim (fon vazifasi)» deb ajratish
# uchun. Autentifikatsiya sinfi o'rnatadi; middleware har so'rov boshida
# tozalaydi (oqimlar qayta ishlatilganda eski qiymat sizib o'tmasin).
CHANNEL_ADMIN = "admin"
CHANNEL_MINIAPP = "miniapp"
CHANNEL_TELEGRAM_BOT = "telegram_bot"
CHANNEL_PROVIDER = "provider"
CHANNEL_SYSTEM = "system"

_channel: contextvars.ContextVar[str] = contextvars.ContextVar("channel", default="")


def set_channel(value: str) -> None:
    _channel.set(value)


def get_channel() -> str:
    """Joriy kanal. So'rovdan tashqarida (buyruq, worker) — `system`."""
    value = _channel.get()
    if value:
        return value
    return "" if _request_id.get() else CHANNEL_SYSTEM
