"""
Pul bilan ishlash.

QAROR (ADR-0002): barcha summalar butun son sifatida TIYINda saqlanadi
(1 UZS = 100 tiyin). float hech qachon ishlatilmaydi; Decimal faqat tashqi
dunyodan (foydalanuvchi kiritishi, provayder javobi) kelgan qiymatni butun
tiyinga aylantirish chegarasida qo'llaniladi.

Sabab:
  * butun son arifmetikasi yaxlitlash siljishini (drift) mutlaqo yo'q qiladi;
  * SQLite'da haqiqiy NUMERIC turi yo'q — Decimal matn/real sifatida saqlanadi,
    ya'ni DB darajasidagi taqqoslash va CHECK ifodalari ishonchsiz bo'ladi;
  * BIGINT diapazoni (~9.2e18) UZS uchun amalda cheksiz.
"""

from __future__ import annotations

from decimal import ROUND_HALF_UP, Decimal, InvalidOperation

MINOR_UNITS = 100
CURRENCY = "UZS"


class MoneyError(ValueError):
    """Pul qiymatini talqin qilib bo'lmadi."""


def to_tiyin(value: str | int | Decimal) -> int:
    """
    Foydalanuvchi/provayder bergan UZS qiymatini butun tiyinga aylantiradi.

    >>> to_tiyin("50000")
    5000000
    >>> to_tiyin(Decimal("50000.55"))
    5000055
    """
    if isinstance(value, int):
        return value * MINOR_UNITS
    try:
        amount = Decimal(str(value).replace(" ", "").replace(",", "."))
    except (InvalidOperation, AttributeError) as exc:
        raise MoneyError(f"Noto'g'ri pul qiymati: {value!r}") from exc
    tiyin = (amount * MINOR_UNITS).quantize(Decimal("1"), rounding=ROUND_HALF_UP)
    return int(tiyin)


def to_uzs(tiyin: int) -> Decimal:
    """Tiyinni ko'rsatish uchun UZS Decimal'iga aylantiradi."""
    return (Decimal(tiyin) / MINOR_UNITS).quantize(Decimal("0.01"))


def format_uzs(tiyin: int) -> str:
    """
    Odam o'qiydigan ko'rinish.

    >>> format_uzs(5000000)
    '50 000 UZS'
    >>> format_uzs(5000055)
    '50 000,55 UZS'
    """
    negative = tiyin < 0
    whole, minor = divmod(abs(tiyin), MINOR_UNITS)
    text = f"{whole:,}".replace(",", " ")
    if minor:
        text = f"{text},{minor:02d}"
    return f"{'-' if negative else ''}{text} {CURRENCY}"


def format_sum(tiyin: int) -> str:
    """
    Foydalanuvchiga yuboriladigan xabarlar uchun summa: mingliklar ajratilgan,
    valyuta so'zi «so'm» (Telegram xabarlari va Mini App matnlari shu so'zni
    ishlatadi; `format_uzs` esa hisobot/ko'chirma uchun «UZS» beradi).

    Tiyin qoldig'i xabarlarda ko'rsatilmaydi — ijara summalari butun so'mda.

    >>> format_sum(100000000)
    "1 000 000 so'm"
    """
    negative = tiyin < 0
    whole = abs(tiyin) // MINOR_UNITS
    text = f"{whole:,}".replace(",", " ")
    return f"{'-' if negative else ''}{text} so'm"


def split_evenly(total_tiyin: int, parts: int) -> list[int]:
    """
    Summani qoldiqsiz bo'ladi — yig'indi har doim total_tiyin ga teng.

    Yaxlitlashda bir tiyin ham yo'qolmasligi kerak (moliyaviy invariant F-1).
    """
    if parts <= 0:
        raise MoneyError("parts musbat bo'lishi kerak")
    base, remainder = divmod(total_tiyin, parts)
    return [base + (1 if i < remainder else 0) for i in range(parts)]


# ---------------------------------------------------------------- kirish chegarasi
#: Bitta amal uchun mutlaq yuqori chegara (10 mlrd so'm). Biznes limiti EMAS —
#: aql-hush chegarasi: SQLite INTEGER toshib ketishi (OverflowError → 500) va
#: bexosdan qo'shilgan nollar (10^15 tiyin) moliyaviy jurnalga tushmasin.
MAX_AMOUNT_TIYIN = 10_000_000_000 * MINOR_UNITS


def require_tiyin(
    value, *, field: str = "Summa", allow_zero: bool = False, allow_negative: bool = False
) -> int:
    """
    Tashqi kirishdagi summani QAT'IY butun tiyinga aylantiradi.

    `int()` dan farqi: `True` (=1), `12.9` (→12, jim yaxlitlash) va
    `"1e3"` kabi qiymatlar rad etiladi; mutlaq qiymat `MAX_AMOUNT_TIYIN`
    dan oshmasligi tekshiriladi.
    """
    from core.exceptions import ValidationError

    if isinstance(value, bool):
        raise ValidationError(f"{field} butun son (tiyin) bo'lishi kerak.")
    if isinstance(value, str):
        text = value.strip()
        digits = text[1:] if text[:1] in "+-" else text
        if not digits.isdigit() or not digits.isascii():
            raise ValidationError(f"{field} butun son (tiyin) bo'lishi kerak.")
        value = int(text)
    elif not isinstance(value, int):
        raise ValidationError(f"{field} butun son (tiyin) bo'lishi kerak.")

    if abs(value) > MAX_AMOUNT_TIYIN:
        raise ValidationError(f"{field} ruxsat etilgan chegaradan katta.")
    if value < 0 and not allow_negative:
        raise ValidationError(f"{field} manfiy bo'lishi mumkin emas.")
    if value == 0 and not allow_zero:
        raise ValidationError(f"{field} noldan farq qilishi kerak.")
    return value
