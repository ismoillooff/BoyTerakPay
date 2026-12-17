"""
Analitika davrlari — sana semantikasining YAGONA manbai.

Frontend preset nomini yuboradi (`range=7d`), sanalarni esa BACKEND hisoblaydi.
Shunda Dashboard, Analytics, Pattachi sahifasi va Hisobotlarda «7 kun» bir xil
ma'noni anglatadi: bugun ham kiradi, ya'ni [bugun − 6, bugun].

Barcha sanalar biznes mintaqasida (settings.TIME_ZONE = Asia/Tashkent):
`billing_date` va `business_date` allaqachon mahalliy kalendar kuni, vaqt
tamg'alari esa `timezone.localdate` orqali o'giriladi.
"""

from __future__ import annotations

import calendar
from dataclasses import dataclass
from datetime import date, datetime, timedelta

from core.dates import business_today
from core.exceptions import ValidationError

RANGE_PRESETS = (
    "today", "yesterday", "7d", "30d", "this_month", "last_month",
    "3m", "6m", "1y", "custom",
)
COMPARE_MODES = ("previous_period", "previous_week", "previous_month", "previous_year", "none")
GRANULARITIES = ("day", "week", "month")

MAX_SPAN_DAYS = 3 * 366
MAX_BUCKETS = 400


def shift_months(day: date, months: int) -> date:
    """Oy qo'shish/ayirish; oy oxiri qisqartiriladi (31-mart − 1 oy = 28/29-fevral)."""
    index = day.year * 12 + (day.month - 1) + months
    year, month = divmod(index, 12)
    month += 1
    last = calendar.monthrange(year, month)[1]
    return date(year, month, min(day.day, last))


@dataclass(frozen=True)
class Period:
    date_from: date
    date_to: date
    preset: str
    compare_mode: str
    compare_from: date | None
    compare_to: date | None
    granularity: str

    @property
    def days(self) -> int:
        return (self.date_to - self.date_from).days + 1

    @property
    def has_comparison(self) -> bool:
        return self.compare_from is not None

    def as_dict(self) -> dict:
        return {
            "preset": self.preset,
            "date_from": self.date_from.isoformat(),
            "date_to": self.date_to.isoformat(),
            "days": self.days,
            "compare": self.compare_mode,
            "compare_from": self.compare_from.isoformat() if self.compare_from else None,
            "compare_to": self.compare_to.isoformat() if self.compare_to else None,
            "granularity": self.granularity,
            "timezone": "Asia/Tashkent",
        }

    def previous(self) -> "Period | None":
        if not self.has_comparison:
            return None
        return Period(
            date_from=self.compare_from,
            date_to=self.compare_to,
            preset="compare",
            compare_mode="none",
            compare_from=None,
            compare_to=None,
            granularity=self.granularity,
        )


def _parse_date(value: str | None, field: str) -> date | None:
    if not value:
        return None
    try:
        return datetime.strptime(value, "%Y-%m-%d").date()
    except ValueError as exc:
        raise ValidationError(f"{field} formati noto'g'ri (YYYY-MM-DD).") from exc


def preset_bounds(preset: str, today: date) -> tuple[date, date]:
    if preset == "today":
        return today, today
    if preset == "yesterday":
        day = today - timedelta(days=1)
        return day, day
    if preset == "7d":
        return today - timedelta(days=6), today
    if preset == "30d":
        return today - timedelta(days=29), today
    if preset == "this_month":
        return today.replace(day=1), today
    if preset == "last_month":
        end = today.replace(day=1) - timedelta(days=1)
        return end.replace(day=1), end
    if preset in ("3m", "6m", "1y"):
        months = {"3m": 3, "6m": 6, "1y": 12}[preset]
        return shift_months(today, -months) + timedelta(days=1), today
    raise ValidationError("Noma'lum davr.")


def compare_bounds(mode: str, start: date, end: date) -> tuple[date | None, date | None]:
    if mode == "none":
        return None, None
    if mode == "previous_period":
        span = (end - start).days + 1
        prev_end = start - timedelta(days=1)
        return prev_end - timedelta(days=span - 1), prev_end
    if mode == "previous_week":
        return start - timedelta(days=7), end - timedelta(days=7)
    if mode == "previous_month":
        return shift_months(start, -1), shift_months(end, -1)
    if mode == "previous_year":
        return shift_months(start, -12), shift_months(end, -12)
    raise ValidationError("Noma'lum taqqoslash rejimi.")


def auto_granularity(days: int) -> str:
    if days <= 62:
        return "day"
    if days <= 190:
        return "week"
    return "month"


def resolve_period(params, *, today: date | None = None, default: str = "today") -> Period:
    """So'rov parametrlaridan davr: range · date_from · date_to · compare · granularity."""
    today = today or business_today()
    preset = (params.get("range") or "").strip() or None
    date_from = _parse_date(params.get("date_from"), "date_from")
    date_to = _parse_date(params.get("date_to"), "date_to")

    if preset is None:
        preset = "custom" if (date_from or date_to) else default
    if preset not in RANGE_PRESETS:
        raise ValidationError(f"range quyidagilardan biri bo'lishi kerak: {', '.join(RANGE_PRESETS)}.")

    if preset == "custom":
        if not date_from or not date_to:
            raise ValidationError("custom davr uchun date_from va date_to majburiy.")
        start, end = date_from, date_to
    else:
        start, end = preset_bounds(preset, today)

    if end < start:
        raise ValidationError("date_to sanasi date_from dan oldin bo'lolmaydi.")
    if (end - start).days + 1 > MAX_SPAN_DAYS:
        raise ValidationError("Davr 3 yildan oshmasligi kerak.")

    mode = (params.get("compare") or "previous_period").strip()
    if mode not in COMPARE_MODES:
        raise ValidationError(f"compare quyidagilardan biri bo'lishi kerak: {', '.join(COMPARE_MODES)}.")
    compare_from, compare_to = compare_bounds(mode, start, end)

    days = (end - start).days + 1
    granularity = (params.get("granularity") or "").strip() or auto_granularity(days)
    if granularity not in GRANULARITIES:
        raise ValidationError("granularity: day | week | month.")
    if granularity == "day" and days > MAX_BUCKETS:
        granularity = "week"

    return Period(start, end, preset, mode, compare_from, compare_to, granularity)


def bucket_start(day: date, granularity: str) -> date:
    if granularity == "week":
        return day - timedelta(days=day.weekday())  # dushanba
    if granularity == "month":
        return day.replace(day=1)
    return day


def buckets(start: date, end: date, granularity: str) -> list[tuple[date, date]]:
    """[start, end] ni ketma-ket bo'laklarga ajratadi; chekka bo'laklar davr bilan kesiladi."""
    result: list[tuple[date, date]] = []
    cursor = start
    while cursor <= end:
        head = bucket_start(cursor, granularity)
        if granularity == "day":
            tail = cursor
        elif granularity == "week":
            tail = head + timedelta(days=6)
        else:
            tail = head.replace(day=calendar.monthrange(head.year, head.month)[1])
        tail = min(tail, end)
        result.append((cursor, tail))
        cursor = tail + timedelta(days=1)
    return result


def change_pct(current: int, previous: int | None) -> float | None:
    """
    Foizli o'zgarish. Maxraj nol bo'lsa `None` — «+100%» yoki cheksizlik
    ko'rsatish adminni chalg'itardi (oldingi davrda ma'lumot yo'q edi).
    """
    if previous is None or previous == 0:
        return None
    return round((current - previous) / abs(previous) * 100, 1)


def rate_pct(numerator: int, denominator: int) -> float | None:
    """Ulush foizda (1 kasr). Maxraj nol → None (N/A), 0% EMAS."""
    if not denominator:
        return None
    return round(numerator / denominator * 100, 1)
