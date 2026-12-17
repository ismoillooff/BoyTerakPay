"""
JWT chiqarish va tekshirish.

Uchta AJRATILGAN auditoriya mavjud va ular bir-birini almashtira olmaydi:

  "miniapp" — Telegram initData tasdiqlanganidan keyin beriladi;
  "admin"   — admin web login (parol) dan keyin beriladi;
  "bot"     — bot jarayoniga ichki servis tokeni bilan, aniq bir Telegram
              foydalanuvchisi nomidan qisqa muddatga beriladi (Bot 2.0).

Bu ajratish ataylab: Telegram identifikatsiyasi admin panel uchun yetarli
autentifikatsiya EMAS (master spetsifikatsiya, 76-bo'lim).
"""

from __future__ import annotations

import time
import uuid

import jwt
from django.conf import settings

from core.exceptions import AuthenticationError

AUDIENCE_MINIAPP = "miniapp"
AUDIENCE_ADMIN = "admin"
AUDIENCE_BOT = "bot"
TOKEN_TYPE_ACCESS = "access"
TOKEN_TYPE_REFRESH = "refresh"


def issue_token(
    *,
    user_id: int,
    audience: str,
    ttl_seconds: int,
    token_type: str = TOKEN_TYPE_ACCESS,
    extra_claims: dict | None = None,
) -> str:
    now = int(time.time())
    payload = {
        "sub": str(user_id),
        "aud": audience,
        "typ": token_type,
        "iat": now,
        "exp": now + ttl_seconds,
        "jti": uuid.uuid4().hex,
    }
    if extra_claims:
        payload.update(extra_claims)
    return jwt.encode(payload, settings.JWT_SIGNING_KEY, algorithm=settings.JWT_ALGORITHM)


def decode_token(token: str, *, audience: str, token_type: str = TOKEN_TYPE_ACCESS) -> dict:
    """
    Tokenni tekshiradi. Yaroqsiz bo'lsa AuthenticationError ko'taradi.

    Diqqat: rol yoki ruxsatlar tokendan O'QILMAYDI. Token faqat "bu qaysi
    foydalanuvchi" degan savolga javob beradi; rol har bir so'rovda bazadan
    qayta o'qiladi (master spetsifikatsiya, 24-bo'lim).
    """
    try:
        payload = jwt.decode(
            token,
            settings.JWT_SIGNING_KEY,
            algorithms=[settings.JWT_ALGORITHM],
            audience=audience,
            options={"require": ["exp", "iat", "sub", "aud"]},
        )
    except jwt.ExpiredSignatureError as exc:
        raise AuthenticationError("Sessiya muddati tugagan.") from exc
    except jwt.InvalidAudienceError as exc:
        raise AuthenticationError("Token bu bo'lim uchun yaroqli emas.") from exc
    except jwt.InvalidTokenError as exc:
        raise AuthenticationError("Token yaroqsiz.") from exc

    if payload.get("typ") != token_type:
        raise AuthenticationError("Token turi mos emas.")
    return payload


# ------------------------------------------------- Mini App: parol bilan kirish
#
# Mini App tokeni ikki yo'l bilan olinadi. Telegram tokeni har so'rovda
# Telegram bog'lanishini talab qiladi; brauzerda parol bilan olingan token
# esa `amr=pwd` belgisi va parolga bog'langan barmoq izini (`pwh`) olib
# yuradi — parol o'zgartirilsa yoki o'chirilsa, eski token darhol kuchsiz.
AUTH_METHOD_CLAIM = "amr"
AUTH_METHOD_PASSWORD = "pwd"
PASSWORD_FINGERPRINT_CLAIM = "pwh"
_FINGERPRINT_LENGTH = 24


def password_fingerprint(user) -> str:
    """Parol xeshidan HMAC (SECRET_KEY bilan) — xeshning o'zi tokenga tushmaydi."""
    return user.get_session_auth_hash()[:_FINGERPRINT_LENGTH]


def password_claims(user) -> dict:
    return {
        AUTH_METHOD_CLAIM: AUTH_METHOD_PASSWORD,
        PASSWORD_FINGERPRINT_CLAIM: password_fingerprint(user),
    }


def is_password_token_current(payload: dict, user) -> bool:
    """Token berilgandan beri parol o'zgarmaganmi (o'chirilmaganmi)."""
    from django.utils.crypto import constant_time_compare

    if not user.has_usable_password():
        return False
    return constant_time_compare(
        str(payload.get(PASSWORD_FINGERPRINT_CLAIM, "")), password_fingerprint(user)
    )
