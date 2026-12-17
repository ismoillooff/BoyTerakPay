"""
Qayta ishlatiladigan formatlagichlar (127-bo'lim).

Bu yerda HECH QANDAY moliyaviy hisob yo'q — faqat backend qaytargan qiymatni
ko'rsatish. Summalar backenddan TIYINda keladi (butun son), float ishlatilmaydi.
"""

from __future__ import annotations

from datetime import date, datetime
from html import escape
from zoneinfo import ZoneInfo

TZ = ZoneInfo("Asia/Tashkent")
NBSP = " "

MONTHS = (
    "yanvar", "fevral", "mart", "aprel", "may", "iyun",
    "iyul", "avgust", "sentabr", "oktabr", "noyabr", "dekabr",
)


def h(value) -> str:
    """Backend matnini HTML uchun xavfsiz qiladi (ism, izoh va h.k.)."""
    return escape(str(value if value is not None else ""), quote=False)


def clip(text: str, limit: int = 60) -> str:
    text = str(text or "")
    return text if len(text) <= limit else text[: limit - 1].rstrip() + "…"


def money(tiyin: int | None, *, currency: bool = True) -> str:
    """125000000 -> «1 250 000 so'm». Tiyin qoldig'i bo'lsa «,50»."""
    if tiyin is None:
        return "—"
    value = int(tiyin)
    sign = "−" if value < 0 else ""
    soum, rest = divmod(abs(value), 100)
    text = f"{soum:,}".replace(",", NBSP)
    if rest:
        text += f",{rest:02d}"
    return f"{sign}{text}{NBSP}so'm" if currency else f"{sign}{text}"


def money_short(tiyin: int | None) -> str:
    """Tugmalar uchun ixcham: 750 000 -> «750k», 1 250 000 -> «1.25 mln»."""
    if not tiyin:
        return "0"
    soum = int(tiyin) // 100
    if soum >= 1_000_000:
        return f"{soum / 1_000_000:.2f}".rstrip("0").rstrip(".") + " mln"
    if soum >= 1_000:
        return f"{soum // 1_000}k"
    return str(soum)


def parse_amount_tiyin(raw: str) -> int | None:
    """
    Foydalanuvchi yozgan summani (so'mda) tiyinga o'giradi.

    Faqat BUTUN so'm qabul qilinadi: «500 000», «500000», «500.000». Bu
    faqat kiritishni o'qish — chegaralarni baribir backend tekshiradi.
    """
    cleaned = (raw or "").strip().lower()
    for token in ("so'm", "som", "sum", "so‘m", "uzs"):
        cleaned = cleaned.replace(token, "")
    cleaned = cleaned.replace(" ", "").replace(NBSP, "").replace(".", "").replace(",", "")
    if not cleaned.isdigit() or len(cleaned) > 12:
        return None
    soum = int(cleaned)
    if soum <= 0:
        return None
    return soum * 100


def local_today() -> date:
    """Bozor vaqti bo'yicha bugungi sana (server TZ dan qat'i nazar)."""
    return datetime.now(TZ).date()


def short_ref(public_id) -> str:
    """UUID -> foydalanuvchi uchun qisqa havola raqami (#AB12CD34)."""
    raw = str(public_id or "").replace("-", "")
    return f"#{raw[:8].upper()}" if raw else "—"


def _as_date(value) -> date | None:
    if not value:
        return None
    if isinstance(value, datetime):
        return value.astimezone(TZ).date()
    if isinstance(value, date):
        return value
    try:
        return date.fromisoformat(str(value)[:10])
    except ValueError:
        return None


def _as_datetime(value) -> datetime | None:
    if not value:
        return None
    if isinstance(value, datetime):
        return value.astimezone(TZ)
    try:
        parsed = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    except ValueError:
        return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=TZ)
    return parsed.astimezone(TZ)


def fdate(value) -> str:
    """2026-09-19 -> «19 sentabr 2026»."""
    day = _as_date(value)
    if day is None:
        return "—"
    return f"{day.day} {MONTHS[day.month - 1]} {day.year}"


def fdate_short(value) -> str:
    day = _as_date(value)
    return day.strftime("%d.%m") if day else "—"


def fdatetime(value) -> str:
    moment = _as_datetime(value)
    return moment.strftime("%d.%m.%Y %H:%M") if moment else "—"


def ftime(value) -> str:
    moment = _as_datetime(value)
    return moment.strftime("%H:%M") if moment else "—"


def mask_phone(phone: str | None) -> str:
    """+998901234567 -> «+998 90 *** ** 67». Backend allaqachon niqoblagan bo'lsa tegmaydi."""
    raw = str(phone or "")
    if "*" in raw:
        return raw
    digits = "".join(ch for ch in raw if ch.isdigit())
    if len(digits) < 7:
        return "***"
    if len(digits) == 12 and digits.startswith("998"):
        return f"+998 {digits[3:5]} *** ** {digits[-2:]}"
    return f"{raw[:4]} *** ** {digits[-2:]}"


def full_phone(phone: str | None) -> str:
    digits = "".join(ch for ch in str(phone or "") if ch.isdigit())
    if len(digits) == 12 and digits.startswith("998"):
        return f"+998 {digits[3:5]} {digits[5:8]} {digits[8:10]} {digits[10:]}"
    return h(phone or "—")


def percent(value) -> str:
    if value is None:
        return "—"
    return f"{float(value):.1f}".rstrip("0").rstrip(".") + "%"


# ---------------------------------------------------------------- holatlar
CHARGE_STATUS = {
    "UNPAID": "🔴 To'lanmagan",
    "PARTIAL": "🟡 Qisman to'langan",
    "PAID": "🟢 To'langan",
    "EXEMPT": "⚪️ Ozod qilingan",
    "CANCELLED": "⚪️ Bekor qilingan",
    "NO_CHARGE": "⚪️ Bugun hisoblanma yo'q",
    "VACANT": "⚪️ Bo'sh joy",
}

PAYMENT_DISPLAY_STATUS = {
    "PAID": "🟢 To'langan",
    "PENDING": "🟡 Kutilmoqda",
    "FAILED": "🔴 Muvaffaqiyatsiz",
    "CANCELLED": "⚪️ Bekor qilingan",
    "EXPIRED": "⚪️ Muddati o'tgan",
}

PAYMENT_STATUS = {
    "CONFIRMED": "🟢 Tasdiqlangan",
    "PENDING": "🟡 Kutilmoqda",
    "FAILED": "🔴 Muvaffaqiyatsiz",
    "REVERSED": "⚪️ Bekor qilingan",
}

DECLARATION_STATUS = {
    "WAITING_COLLECTOR_CONFIRMATION": "🟡 Pattachi tasdig'i kutilmoqda",
    "COLLECTOR_CONFIRMED": "🟢 Tasdiqlangan",
    "REJECTED": "🔴 Rad etilgan",
    "DISPUTED": "🟠 Nizoli",
    "CANCELLED": "⚪️ Bekor qilingan",
    "DECLARED": "🟡 E'lon qilindi",
}

HANDOVER_STATUS = {
    "PENDING": "🟡 Kassir tasdig'i kutilmoqda",
    "CONFIRMED": "🟢 Qabul qilindi",
    "DISPUTED": "🟠 Nizoli",
    "CANCELLED": "⚪️ Bekor qilingan",
}

QR_STATUS = {
    "PENDING": "🟡 To'lov kutilmoqda",
    "PAID": "🟢 To'landi",
    "EXPIRED": "⚪️ Muddati tugadi",
    "CANCELLED": "⚪️ Bekor qilindi",
}

TICKET_STATUS = {
    "SUBMITTED": "🟡 Yuborildi",
    "IN_REVIEW": "🔵 Ko'rib chiqilmoqda",
    "ANSWERED": "🟢 Javob berildi",
    "CLOSED": "⚪️ Yopilgan",
}

ISSUE_STATUS = {
    "OPEN": "🟡 Ochiq",
    "IN_REVIEW": "🔵 Ko'rib chiqilmoqda",
    "RESOLVED": "🟢 Hal qilindi",
    "CLOSED": "⚪️ Yopildi",
}

CASHBOX_ENTRY = {
    "HANDOVER": "📥 Topshiriq",
    "DEPOSIT": "🏦 Bankka topshirish",
    "ADJUSTMENT": "✏️ Tuzatish",
    "REVERSAL": "↩️ Teskari yozuv",
}

VISIT_RESULT = {
    "PAID": "To'ladi",
    "UNPAID": "To'lamadi",
    "SELLER_ABSENT": "Sotuvchi yo'q",
    "SHOP_CLOSED": "Savdo joyi yopiq",
    "REFUSED_TO_PAY": "To'lashdan bosh tortdi",
    "ISSUE_REPORTED": "Muammo bildirildi",
    "SKIPPED": "O'tkazib yuborildi",
}

ISSUE_CATEGORY = {
    "SHOP_CLOSED": "Savdo joyi yopiq",
    "SELLER_ABSENT": "Sotuvchi yo'q",
    "REFUSED_TO_PAY": "To'lashdan bosh tortdi",
    "SELLER_CHANGED": "Sotuvchi almashtirilgan",
    "WRONG_PHONE": "Telefon noto'g'ri",
    "WRONG_RATE": "Tarif noto'g'ri",
    "WRONG_SHOP_DATA": "Savdo joyi ma'lumoti noto'g'ri",
    "PAYMENT_PROBLEM": "To'lov muammosi",
    "QR_NOT_WORKING": "QR ishlamadi",
    "OTHER": "Boshqa",
}

METHOD = {"CASH": "💵 Naqd", "ONLINE": "💳 Online"}
PROVIDER = {"CLICK": "Click", "PAYME": "Payme", "MOCK": "Test provayder"}


def status(mapping: dict, value) -> str:
    return mapping.get(str(value or ""), h(value or "—"))


def provider(value) -> str:
    return PROVIDER.get(str(value or "").upper(), h(value or "—"))


def debt_state(total_due_tiyin: int | None, today_status: str | None) -> str:
    """
    Sotuvchi bosh sahifasidagi umumiy holat — backend raqamlarining KO'RINISHI.

    Hisob-kitob yo'q: qarz summasi va bugungi holat backenddan keladi.
    """
    if not total_due_tiyin:
        return "🟢 <b>TO'LANGAN</b>"
    if today_status == "PARTIAL":
        return "🟡 <b>QISMAN</b>"
    return "🔴 <b>QARZDOR</b>"
