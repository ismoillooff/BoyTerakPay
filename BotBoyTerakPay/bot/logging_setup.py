"""
Loglashni sozlash + sirlarni oshkor qilmaslik himoyasi (116-bo'lim).

aiogram xato paytida so'rov URL'ini logga yozishi mumkin, URL esa bot tokenini
o'z ichiga oladi. Bundan tashqari bot endi foydalanuvchi nomidan JWT va ichki
servis tokeni bilan ishlaydi. Shu sabab barcha log yozuvlari filtrdan o'tadi:

  * bot tokeni;
  * ichki servis tokeni (X-Internal-Token);
  * `Bearer <...>` sarlavhalari va har qanday JWT ko'rinishidagi qator;
  * Telegram initData (`hash=` / `auth_date=` / `query_id=`).
"""

from __future__ import annotations

import logging
import re

from bot.config import settings

_JWT = re.compile(r"eyJ[A-Za-z0-9_-]{5,}\.[A-Za-z0-9_-]{5,}\.[A-Za-z0-9_-]{5,}")
_BEARER = re.compile(r"(?i)bearer\s+[A-Za-z0-9._~+/=-]+")
_INIT_DATA = re.compile(r"(?i)(hash|auth_date|query_id|signature)=[^&\s]+")


def redact(text: str, secrets: tuple[str, ...]) -> str:
    for secret in secrets:
        if secret and secret in text:
            text = text.replace(secret, "<REDACTED>")
    text = _BEARER.sub("Bearer <REDACTED>", text)
    text = _JWT.sub("<JWT_REDACTED>", text)
    return _INIT_DATA.sub(lambda m: f"{m.group(1)}=<REDACTED>", text)


class RedactSecretsFilter(logging.Filter):
    """Log matni va argumentlaridan sirlarni olib tashlaydi."""

    def __init__(self) -> None:
        super().__init__()
        self._secrets = tuple(
            s for s in (
                settings.telegram_bot_token.get_secret_value(),
                settings.bot_internal_api_token.get_secret_value(),
            ) if s
        )

    def filter(self, record: logging.LogRecord) -> bool:
        if isinstance(record.msg, str):
            record.msg = redact(record.msg, self._secrets)
        if isinstance(record.args, dict):
            record.args = {
                key: redact(value, self._secrets) if isinstance(value, str) else value
                for key, value in record.args.items()
            }
        elif record.args:
            args = record.args if isinstance(record.args, tuple) else (record.args,)
            record.args = tuple(
                redact(arg, self._secrets) if isinstance(arg, str) else arg for arg in args
            )
        if record.exc_info and record.exc_info[1] is not None:
            # Istisno matni (masalan aiogram URL bilan) ham tozalanadi.
            record.exc_text = redact(
                logging.Formatter().formatException(record.exc_info), self._secrets
            )
            record.exc_info = None
        return True


# Orqaga moslik: eski nom.
RedactTokenFilter = RedactSecretsFilter


def configure_logging() -> None:
    handler = logging.StreamHandler()
    handler.setFormatter(
        logging.Formatter("%(asctime)s %(levelname)s %(name)s | %(message)s")
    )
    handler.addFilter(RedactSecretsFilter())

    root = logging.getLogger()
    root.handlers.clear()
    root.addHandler(handler)
    root.setLevel(settings.log_level.upper())

    # aiogram juda gapdon; INFO yetarli.
    logging.getLogger("aiogram.event").setLevel(logging.WARNING)
    # httpx/httpcore DEBUG darajasida sarlavhalarni yozadi — hech qachon
    # DEBUG ga tushirilmaydi (Authorization / X-Internal-Token).
    logging.getLogger("httpx").setLevel(logging.WARNING)
    logging.getLogger("httpcore").setLevel(logging.WARNING)
