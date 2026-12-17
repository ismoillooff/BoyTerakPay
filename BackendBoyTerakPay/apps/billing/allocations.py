"""
To'lov taqsimoti bilan bog'lanish nuqtasi (PHASE 8 uchun tayyorlangan).

PHASE 7 da to'lov modeli hali yo'q. Qarz xizmati esa allaqachon «qancha
to'langan?» degan savolga muhtoj. Shu sabab bu yerda PORT (interfeys)
belgilanadi va uning bo'sh amalga oshirilishi beriladi.

PHASE 8 da `settings.BILLING_ALLOCATION_SOURCE` ga haqiqiy amalga oshirish
yo'li yoziladi — qarz xizmatining kodiga TEGILMAYDI.
"""

from __future__ import annotations

from typing import Protocol, Sequence, runtime_checkable

from django.conf import settings
from django.utils.module_loading import import_string


@runtime_checkable
class AllocationSource(Protocol):
    """To'langan summalar manbai."""

    def paid_amounts(self, charge_ids: Sequence[int]) -> dict[int, int]:
        """{daily_charge_id: to'langan_tiyin}. Yo'q kalit = 0 to'langan."""

    def available_credit(self, tenant_id: int) -> int:
        """Ijarachining ishlatilmagan avansi (tiyin)."""


class NullAllocationSource:
    """
    PHASE 8 gacha ishlatiladigan amalga oshirish.

    Hech narsa to'lanmagan deb hisoblaydi. Bu ataylab: to'lov tizimi
    ulanmaguncha qarz «to'liq to'lanmagan» ko'rinadi, ya'ni xato tomonga —
    kam emas, ko'p qarz ko'rsatiladi. Teskarisi (jimgina «to'langan» deb
    hisoblash) moliyaviy jihatdan xavfli bo'lardi.
    """

    def paid_amounts(self, charge_ids: Sequence[int]) -> dict[int, int]:
        return {}

    def available_credit(self, tenant_id: int) -> int:
        return 0


def get_allocation_source() -> AllocationSource:
    path = getattr(settings, "BILLING_ALLOCATION_SOURCE", "")
    if not path:
        return NullAllocationSource()
    return import_string(path)()
