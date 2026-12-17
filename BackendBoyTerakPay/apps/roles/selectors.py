"""
Kirish kontekstini (rol + qamrov + ruxsat) bazadan hisoblash.

Bu YAGONA manba: bot ham, Mini App ham, admin API ham rolni shu yerdan oladi.
Rol hech qachon token ichidan, so'rov tanasidan yoki tugma callback'idan
olinmaydi (17, 24, 96-bo'limlar).
"""

from __future__ import annotations

from dataclasses import dataclass, field

from django.db.models import Q

from apps.markets.models import Market
from apps.roles.constants import (
    MINI_APP_PANEL_BY_ROLE,
    ROLE_PERMISSIONS,
    Role,
)
from apps.roles.models import RoleAssignment
from apps.sectors.models import Sector


@dataclass(frozen=True)
class RoleGrant:
    role: str
    organization_id: int | None = None
    market_id: int | None = None
    sector_id: int | None = None


@dataclass(frozen=True)
class AccessContext:
    """Foydalanuvchining ayni paytdagi haqiqiy vakolatlari."""

    user_id: int
    grants: tuple[RoleGrant, ...] = ()
    permissions: frozenset[str] = field(default_factory=frozenset)
    roles: frozenset[str] = field(default_factory=frozenset)
    organization_ids: frozenset[int] = field(default_factory=frozenset)
    market_ids: frozenset[int] = field(default_factory=frozenset)
    sector_ids: frozenset[int] = field(default_factory=frozenset)

    def has_permission(self, permission: str) -> bool:
        return permission in self.permissions

    def has_role(self, role: str) -> bool:
        return role in self.roles

    def can_see_sector(self, sector_id: int) -> bool:
        return sector_id in self.sector_ids

    def can_see_market(self, market_id: int) -> bool:
        return market_id in self.market_ids

    @property
    def mini_app_panels(self) -> list[str]:
        """Foydalanuvchi ochishi mumkin bo'lgan Mini App panellari."""
        order = [Role.SELLER, Role.COLLECTOR, Role.CASHIER]
        return [MINI_APP_PANEL_BY_ROLE[r] for r in order if r in self.roles]


def build_access_context(user, *, at=None) -> AccessContext:
    """
    Foydalanuvchining faol rol biriktirmalarini o'qib, qamrovni kengaytiradi.

    Kengaytirish qoidasi:
      ORGANIZATION darajasi -> tashkilotdagi barcha bozor va sektorlar;
      MARKET darajasi       -> bozor va uning barcha sektorlari;
      SECTOR darajasi       -> faqat o'sha sektor.
    """
    if user is None or not getattr(user, "is_access_allowed", False):
        return AccessContext(user_id=getattr(user, "id", 0))

    assignments = list(
        RoleAssignment.objects.active(at=at)
        .filter(user=user)
        .values("role", "organization_id", "market_id", "sector_id")
    )
    if not assignments:
        return AccessContext(user_id=user.id)

    grants = tuple(
        RoleGrant(
            role=a["role"],
            organization_id=a["organization_id"],
            market_id=a["market_id"],
            sector_id=a["sector_id"],
        )
        for a in assignments
    )

    roles = {g.role for g in grants}
    permissions: set[str] = set()
    for role in roles:
        permissions |= ROLE_PERMISSIONS.get(role, frozenset())

    org_ids = {g.organization_id for g in grants if g.organization_id}
    market_ids = {g.market_id for g in grants if g.market_id}
    sector_ids = {g.sector_id for g in grants if g.sector_id}

    # Tashkilot darajasidagi rol -> uning barcha bozorlari
    if org_ids:
        market_ids |= set(
            Market.objects.filter(organization_id__in=org_ids).values_list("id", flat=True)
        )

    # Bozor darajasidagi rol -> uning barcha sektorlari
    if market_ids:
        sector_ids |= set(
            Sector.objects.filter(market_id__in=market_ids).values_list("id", flat=True)
        )

    # Sektor darajasidagi rol -> sektor tegishli bozor ham ko'rinadi (faqat o'qish
    # uchun kontekst; ruxsat baribir Permission bilan cheklanadi).
    if sector_ids:
        market_ids |= set(
            Sector.objects.filter(id__in=sector_ids).values_list("market_id", flat=True)
        )

    return AccessContext(
        user_id=user.id,
        grants=grants,
        permissions=frozenset(permissions),
        roles=frozenset(roles),
        organization_ids=frozenset(org_ids),
        market_ids=frozenset(market_ids),
        sector_ids=frozenset(sector_ids),
    )


def sector_scope_q(context: AccessContext, field_path: str = "sector_id") -> Q:
    """Queryset'ni foydalanuvchi ko'ra oladigan sektorlar bilan cheklaydi."""
    return Q(**{f"{field_path}__in": list(context.sector_ids)})
