"""Foydalanuvchi bo'yicha o'qish so'rovlari."""

from __future__ import annotations


from apps.collectors.models import CollectorAssignment
from apps.contracts.models import ContractStatus, RentalContract
from apps.users.constants import TelegramLinkStatus
from apps.users.models import User


def find_by_phone(phone_normalized: str) -> User | None:
    return User.objects.filter(phone_normalized=phone_normalized).first()


def find_by_telegram_id(telegram_user_id: int) -> User | None:
    return User.objects.filter(
        telegram_user_id=telegram_user_id,
        telegram_link_status=TelegramLinkStatus.LINKED,
    ).first()


def active_contracts_for_user(user: User) -> list[RentalContract]:
    """Sotuvchining amaldagi shartnomalari (savdo joyi va bozor bilan)."""
    return list(
        RentalContract.objects.filter(
            tenant__user=user, status=ContractStatus.ACTIVE
        ).select_related("market_place__sector__market", "tenant")
    )


def active_sectors_for_collector(user: User) -> list:
    return list(
        CollectorAssignment.objects.active()
        .filter(collector=user)
        .select_related("sector__market")
    )


def describe_seller(user: User) -> dict | None:
    """
    Bot xabari uchun sotuvchi konteksti.

    Faol shartnoma bo'lmasa None qaytadi — bot «Faol savdo joyi topilmadi»
    holatini ko'rsatadi (67-bo'lim).
    """
    contracts = active_contracts_for_user(user)
    if not contracts:
        return None
    places = [
        {
            "market_place_code": c.market_place.code,
            "sector_code": c.market_place.sector.code,
            "market_name": c.market_place.sector.market.name,
            "daily_rate": c.daily_rate,
        }
        for c in contracts
    ]
    return {"places": places, "primary": places[0]}


def describe_collector(user: User) -> dict | None:
    """Pattachining biriktirilgan sektorlari (68-bo'lim)."""
    assignments = active_sectors_for_collector(user)
    if not assignments:
        return None
    return {
        "sectors": [
            {
                "sector_code": a.sector.code,
                "sector_name": a.sector.name,
                "market_name": a.sector.market.name,
            }
            for a in assignments
        ]
    }
