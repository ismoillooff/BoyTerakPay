"""
Tuzilgan callback'lar (104, 110, 126-bo'limlar).

Yagona format: `v1:<ekran>:<id>:<sahifa>:<filtr>` — aiogram `CallbackData`.

  * `v1` — versiya. Format o'zgarsa prefiks almashtiriladi va eski tugmalar
    «eskirgan» deb xavfsiz rad etiladi (stale callback).
  * `<ekran>` — ekran kodi, masalan `s.debt`, `c.shop`, `k.ho`.
  * `<id>` — FAQAT ommaviy UUID (tire olib tashlangan 32 hex) yoki bot
    xotirasidagi qisqa amal kaliti. Telefon, summa, sir — hech qachon.
  * `<sahifa>`, `<filtr>` — sahifalash va ro'yxat filtri.

Callback'dagi ID ruxsat EMAS: har bosishda backend rol, qamrov va egalikni
qayta tekshiradi (begona ID -> 404/403).
"""

from __future__ import annotations

import re
import uuid

from aiogram.filters.callback_data import CallbackData
from pydantic import field_validator

VERSION = "v1"
DEEP_LINK_PREFIX = "dl"

_HEX32 = re.compile(r"^[0-9a-f]{32}$")
_TOKEN = re.compile(r"^[A-Za-z0-9_-]{6,16}$")
_FILTER = re.compile(r"^[A-Za-z0-9_.+-]{0,16}$")


class Nav(CallbackData, prefix=VERSION):
    s: str
    i: str = ""
    p: int = 0
    f: str = ""

    @field_validator("i", "f", mode="before")
    @classmethod
    def _empty(cls, value):
        # aiogram bo'sh segmentni None qilib ochadi.
        return "" if value is None else value

    @field_validator("p", mode="before")
    @classmethod
    def _page(cls, value):
        return 0 if value in (None, "") else value


def compact_id(public_id: str | None) -> str:
    """UUID -> 32 hex (callback baytlarini tejash). Noto'g'ri qiymat -> ''."""
    if not public_id:
        return ""
    try:
        return uuid.UUID(str(public_id)).hex
    except (ValueError, AttributeError, TypeError):
        return ""


def expand_id(value: str | None) -> str | None:
    """32 hex -> kanonik UUID. Qat'iy tekshiruv: yo'l in'ektsiyasining oldi olinadi."""
    if not value or not _HEX32.match(value):
        return None
    return str(uuid.UUID(hex=value))


def is_token(value: str | None) -> bool:
    return bool(value and _TOKEN.match(value))


def safe_filter(value: str | None) -> str:
    return value if value and _FILTER.match(value) else ""


def parse_deep_link(data: str) -> tuple[str, str | None] | None:
    """`dl:<screen>:<hex>` (backend bildirishnomasidagi tugma) -> (screen, uuid)."""
    parts = (data or "").split(":")
    if len(parts) != 3 or parts[0] != DEEP_LINK_PREFIX:
        return None
    screen, raw = parts[1], parts[2]
    if not re.match(r"^[a-z_]{1,24}$", screen):
        return None
    if raw and expand_id(raw) is None:
        return None
    return screen, expand_id(raw) if raw else None
