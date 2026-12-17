"""Analitika javoblari uchun umumiy yordamchilar (formula EMAS — faqat shakl)."""

from __future__ import annotations

from datetime import date, datetime, timedelta

from django.utils import timezone

from apps.reports.periods import Period, buckets, change_pct
from apps.roles.constants import Permission
from core.phone import mask_phone


def kpi(value: int, previous: int | None = None, trend: list | None = None) -> dict:
    return {
        "value": value,
        "previous": previous,
        "change_pct": change_pct(value, previous) if previous is not None else None,
        "trend": trend,
    }


def rate_kpi(value: float | None, previous: float | None) -> dict:
    """Foiz ko'rsatkichi — o'zgarish foiz PUNKTIDA (pp), nisbiy foizda emas."""
    change = None
    if value is not None and previous is not None:
        change = round(value - previous, 1)
    return {"value": value, "previous": previous, "change_pp": change}


def iso(value) -> str | None:
    if value is None:
        return None
    if isinstance(value, datetime):
        return timezone.localtime(value).isoformat()
    return value.isoformat()


def age_seconds(moment) -> int | None:
    if moment is None:
        return None
    return max(int((timezone.now() - moment).total_seconds()), 0)


def phone_for(access, phone: str) -> str:
    """Telefon to'liq faqat `user.view` ruxsati bilan; aks holda niqoblangan."""
    if access.has_permission(Permission.USER_VIEW):
        return phone
    return mask_phone(phone)


def spark_buckets(period: Period) -> tuple[list[tuple[date, date]], str]:
    """
    Kichik grafik (sparkline) oynasi.

    Davr kamida 7 bo'lakdan iborat bo'lsa — davrning o'zi. Qisqa davrda
    (masalan «Bugun») bitta nuqta ma'nosiz, shuning uchun davr oxirigacha
    bo'lgan so'nggi 14 kun ko'rsatiladi. Oyna javobda aniq qaytariladi.
    """
    window = buckets(period.date_from, period.date_to, period.granularity)
    if len(window) >= 7:
        return window, period.granularity
    start = period.date_to - timedelta(days=13)
    return buckets(start, period.date_to, "day"), "day"


def paginate_list(request, rows: list, *, default_size: int = 25, max_size: int = 200) -> dict:
    """Python'da hisoblangan (saralangan/filtrlangan) ro'yxatni sahifalash."""
    try:
        page = max(int(request.query_params.get("page", 1)), 1)
    except ValueError:
        page = 1
    try:
        size = int(request.query_params.get("page_size", default_size))
    except ValueError:
        size = default_size
    size = min(max(size, 1), max_size)
    start = (page - 1) * size
    return {
        "count": len(rows),
        "page": page,
        "page_size": size,
        "results": rows[start:start + size],
    }


def sort_rows(rows: list[dict], sort: str | None, allowed: set[str], default: str) -> list[dict]:
    """`sort=-field` kamayish, `sort=field` o'sish. None qiymatlar oxirida."""
    key = (sort or default).strip()
    reverse = key.startswith("-")
    field = key.lstrip("-")
    if field not in allowed:
        field, reverse = default.lstrip("-"), default.startswith("-")
    present = [r for r in rows if r.get(field) is not None]
    missing = [r for r in rows if r.get(field) is None]
    present.sort(key=lambda r: r[field], reverse=reverse)
    return present + missing
