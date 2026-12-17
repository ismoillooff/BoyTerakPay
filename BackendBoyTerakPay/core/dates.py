"""
Biznes sanasi.

Server UTC'da ishlashi mumkin, lekin `billing_date` HAR DOIM bozor
mintaqasidagi kalendar kunidir. `date.today()` yoki `datetime.utcnow().date()`
ishlatish — yarim tundan keyingi soatlarda bir kunlik siljish demak, ya'ni
hisoblanma noto'g'ri kunga tushadi. Shu sabab bitta manba: `business_today()`.
"""

from __future__ import annotations

from datetime import date, datetime, timedelta

from django.utils import timezone

ONE_DAY = timedelta(days=1)


def business_today() -> date:
    """Bozor mintaqasidagi (settings.TIME_ZONE) joriy kalendar kuni."""
    return timezone.localdate()


def business_date_of(moment: datetime) -> date:
    """Berilgan lahzaning bozor mintaqasidagi kalendar kuni."""
    return timezone.localtime(moment).date()


def date_range(start: date, end: date):
    """[start, end] — ikkala chegara ham kiradi."""
    if end < start:
        raise ValueError("end sanasi start dan oldin bo'lishi mumkin emas")
    current = start
    while current <= end:
        yield current
        current += ONE_DAY
