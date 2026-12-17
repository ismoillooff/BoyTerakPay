"""
Telegram WebApp initData ni server tomonda tekshirish.

Telegram rasmiy algoritmi:

    secret_key       = HMAC_SHA256(key="WebAppData", msg=<bot_token>)
    data_check_string = "\\n" bilan birlashtirilgan, kalit bo'yicha saralangan
                        "key=value" juftliklar ("hash" dan tashqari)
    kutilgan hash     = HMAC_SHA256(key=secret_key, msg=data_check_string)

Bu yerda TAQIQLANGAN narsa: mijoz yuborgan telegram_user_id ga imzosiz
ishonish. Faqat imzosi tasdiqlangan initData ichidagi `user.id` haqiqiy
identifikator hisoblanadi (25, 96-bo'limlar).
"""

from __future__ import annotations

import hashlib
import hmac
import json
import time
from urllib.parse import parse_qsl

from django.conf import settings
from django.core.cache import cache

from core.exceptions import AuthenticationError

_REPLAY_CACHE_PREFIX = "tg:initdata:"


class InitDataError(AuthenticationError):
    code = "init_data_invalid"
    message = "Telegram ma'lumotlari tasdiqlanmadi."


def verify_init_data(
    init_data: str,
    *,
    bot_token: str | None = None,
    max_age_seconds: int | None = None,
    enforce_single_use: bool = True,
) -> dict:
    """
    initData satrini tekshiradi va tarkibini qaytaradi.

    Qaytaradi: {"user": {...}, "auth_date": int, "raw": {...}}
    Har qanday nomuvofiqlikda InitDataError ko'taradi.
    """
    bot_token = bot_token or settings.TELEGRAM_BOT_TOKEN
    max_age = (
        max_age_seconds
        if max_age_seconds is not None
        else settings.TELEGRAM_INIT_DATA_MAX_AGE_SECONDS
    )

    if not bot_token:
        # Sozlanmagan bo'lsa, "hammasi joyida" deb o'tkazib yuborish mumkin emas.
        raise InitDataError("Telegram integratsiyasi sozlanmagan.")
    if not init_data:
        raise InitDataError("initData bo'sh.")

    pairs = dict(parse_qsl(init_data, keep_blank_values=True, strict_parsing=False))
    received_hash = pairs.pop("hash", "")
    if not received_hash:
        raise InitDataError("initData imzosi yo'q.")

    data_check_string = "\n".join(f"{key}={pairs[key]}" for key in sorted(pairs))
    secret_key = hmac.new(b"WebAppData", bot_token.encode(), hashlib.sha256).digest()
    expected_hash = hmac.new(
        secret_key, data_check_string.encode(), hashlib.sha256
    ).hexdigest()

    if not hmac.compare_digest(expected_hash, received_hash):
        raise InitDataError("initData imzosi mos kelmadi.")

    # --- eskirganlik tekshiruvi
    try:
        auth_date = int(pairs.get("auth_date", "0"))
    except ValueError as exc:
        raise InitDataError("auth_date noto'g'ri.") from exc

    age = int(time.time()) - auth_date
    if auth_date <= 0 or age > max_age:
        raise InitDataError("Telegram sessiyasi eskirgan. Mini App'ni qayta oching.")
    # Kelajakdagi sana — soat siljishi yoki soxtalashtirish belgisi.
    if age < -60:
        raise InitDataError("auth_date kelajakka tegishli.")

    # --- takroriy ishlatishdan himoya
    # initData faqat BIR MARTA tokenga almashtiriladi; ushlab olingan satr
    # ikkinchi marta sessiya ochish uchun ishlamaydi.
    if enforce_single_use:
        cache_key = f"{_REPLAY_CACHE_PREFIX}{expected_hash}"
        if not cache.add(cache_key, 1, timeout=max_age + 60):
            raise InitDataError("Bu Telegram sessiyasi allaqachon ishlatilgan.")

    # --- foydalanuvchi
    raw_user = pairs.get("user")
    if not raw_user:
        raise InitDataError("initData ichida foydalanuvchi yo'q.")
    try:
        user = json.loads(raw_user)
    except json.JSONDecodeError as exc:
        raise InitDataError("Foydalanuvchi ma'lumotini o'qib bo'lmadi.") from exc

    if not isinstance(user, dict) or not isinstance(user.get("id"), int):
        raise InitDataError("Telegram foydalanuvchi identifikatori yo'q.")

    return {"user": user, "auth_date": auth_date, "raw": pairs}
