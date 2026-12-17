"""
Telefon raqamini kanonik ko'rinishga keltirish.

Identity faktori bo'lgani uchun bitta manba: normalize_phone(). Bazada
faqat E.164 (+998901234567) saqlanadi; qidiruv ham shu ko'rinish bo'yicha.
"""

from __future__ import annotations

import phonenumbers

DEFAULT_REGION = "UZ"


class PhoneError(ValueError):
    """Telefon raqamini talqin qilib bo'lmadi."""


def normalize_phone(raw: str, region: str = DEFAULT_REGION) -> str:
    """
    Ixtiyoriy ko'rinishdagi raqamni E.164 ga aylantiradi.

    >>> normalize_phone("90 123 45 67")
    '+998901234567'
    >>> normalize_phone("998901234567")
    '+998901234567'
    >>> normalize_phone("+998 90 123 45 67")
    '+998901234567'
    """
    if not raw or not str(raw).strip():
        raise PhoneError("Telefon raqami bo'sh")

    text = str(raw).strip()

    # Harf BO'LMASLIGI kerak. libphonenumber "vanity" raqamlarni qo'llab
    # quvvatlaydi va harflarni telefon klaviaturasi bo'yicha raqamga
    # aylantiradi (X->9, Y->9): "+998XXXXXXXXX" jimgina "+998999999999"
    # bo'lib ketadi — YAROQLI, lekin butunlay boshqa raqam. Telefon bu yerda
    # identity faktori (hisob, Telegram ulanishi, admin kirishi), shuning
    # uchun bunday "tuzatish" xato yozuvni yaratadi: import faylidagi tasodifiy
    # harf yoki shablon qiymat boshqa odamning raqamiga aylanadi.
    if any(char.isalpha() for char in text):
        raise PhoneError("Telefon raqamida harf bo'lmasligi kerak")

    # Telegram contact ba'zan "+" siz keladi; xalqaro prefiksni tiklaymiz.
    if not text.startswith("+") and text.startswith("998") and len(text) == 12:
        text = "+" + text

    try:
        parsed = phonenumbers.parse(text, region)
    except phonenumbers.NumberParseException as exc:
        raise PhoneError(f"Telefon raqamini o'qib bo'lmadi: {exc.args[0]}") from exc

    if not phonenumbers.is_valid_number(parsed):
        raise PhoneError("Telefon raqami yaroqsiz")

    return phonenumbers.format_number(parsed, phonenumbers.PhoneNumberFormat.E164)


def mask_phone(phone: str) -> str:
    """
    Log va audit uchun niqoblangan ko'rinish (to'liq raqam logga tushmasin).

    >>> mask_phone("+998901234567")
    '+99890*****67'
    """
    if not phone or len(phone) < 6:
        return "***"
    return f"{phone[:6]}{'*' * (len(phone) - 8)}{phone[-2:]}"
