"""
Qamrov filtri.

Har bir ro'yxat so'rovi foydalanuvchining haqiqiy qamrovi bilan cheklanadi.
So'rov parametridagi `market_id` KENGAYTIRA olmaydi — u faqat allaqachon
ruxsat etilgan to'plamni toraytiradi (27, 96-bo'limlar).
"""

from __future__ import annotations

from apps.roles.constants import Role


def scope_charges(queryset, access, *, market_id=None, sector_id=None):
    """DailyCharge queryset'ini foydalanuvchi ko'ra oladigan doiraga qisqartiradi."""
    # Tashkilot darajasidagi rollar barcha bozorlarni ko'radi.
    org_level = {Role.OWNER, Role.SUPER_ADMIN, Role.AUDITOR}
    if not (access.roles & org_level):
        queryset = queryset.filter(market_place__sector_id__in=access.sector_ids)

    if market_id is not None:
        queryset = queryset.filter(market_place__sector__market_id=market_id)
    if sector_id is not None:
        # So'ralgan sektor qamrovga kirmasa — bo'sh natija, xato emas:
        # mavjudlik faktining o'zi ham ma'lumot.
        if not access.can_see_sector(int(sector_id)) and not (access.roles & org_level):
            return queryset.none()
        queryset = queryset.filter(market_place__sector_id=sector_id)
    return queryset
