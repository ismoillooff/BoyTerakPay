"""
Admin ko'rinish qamrovi — YAGONA manba.

`AccessContext.market_ids` sektor darajasidagi rol uchun ham sektorning
bozorini o'z ichiga oladi (faqat o'qish konteksti sifatida). Shu sabab
«bozor bo'yicha filtr» sektor boshqaruvchisiga butun bozorni ochib
qo'yardi. Bu modul ikki to'plamni aniq ajratadi:

  sector_ids — ko'rinadigan sektorlar. Sektorga bog'langan yozuvlar
               (hisoblanma, to'lov, naqd e'loni, QR, muammo) shu bo'yicha
               cheklanadi.
  market_ids — TO'LIQ ko'rinadigan bozorlar: faqat tashkilot yoki bozor
               darajasidagi rol. Sektorga bog'lanmagan bozor darajasidagi
               yozuvlar (kassaga topshirish, kassa jurnali) faqat shu
               to'plam bo'yicha ko'rinadi.

So'rov parametri (`market`, `sector`) qamrovni hech qachon KENGAYTIRMAYDI —
faqat toraytiradi. Qamrovdan tashqari qiymat bo'sh natija beradi.
"""

from __future__ import annotations

from dataclasses import dataclass

from django.db.models import Q

from apps.markets.models import Market
from apps.sectors.models import Sector
from core.exceptions import ValidationError


@dataclass(frozen=True)
class AdminScope:
    sector_ids: frozenset[int]
    market_ids: frozenset[int]
    visible_market_ids: frozenset[int]

    @property
    def is_empty(self) -> bool:
        return not self.sector_ids and not self.market_ids

    def sectors_q(self, path: str = "market_place__sector_id") -> Q:
        return Q(**{f"{path}__in": sorted(self.sector_ids)})

    def entity_q(self, market_path: str = "market_id", sector_path: str | None = None) -> Q:
        """
        Bozor darajasidagi yoki sektorga bog'langan yozuv uchun filtr.

        Sektori bor yozuv sektor bo'yicha, sektorsiz yozuv esa faqat to'liq
        ko'rinadigan bozor bo'yicha ko'rinadi.
        """
        condition = Q(**{f"{market_path}__in": sorted(self.market_ids)})
        if sector_path:
            condition |= Q(**{f"{sector_path}__in": sorted(self.sector_ids)})
        return condition


def _full_market_ids(access) -> set[int]:
    org_ids = {g.organization_id for g in access.grants if g.organization_id}
    market_ids = {g.market_id for g in access.grants if g.market_id}
    if org_ids:
        market_ids |= set(
            Market.objects.filter(organization_id__in=org_ids).values_list("id", flat=True)
        )
    return market_ids & set(access.market_ids)


def _int_param(value, field: str) -> int | None:
    if value in (None, ""):
        return None
    try:
        return int(value)
    except (TypeError, ValueError) as exc:
        raise ValidationError(f"{field} butun son bo'lishi kerak.") from exc


def build_admin_scope(access, *, market=None, sector=None) -> AdminScope:
    """Kirish kontekstidan (va ixtiyoriy toraytirish parametrlaridan) qamrov."""
    cache_key = "_admin_scope_base"
    base = getattr(access, "__dict__", {}).get(cache_key)
    if base is None:
        base = AdminScope(
            sector_ids=frozenset(access.sector_ids),
            market_ids=frozenset(_full_market_ids(access)),
            visible_market_ids=frozenset(access.market_ids),
        )
        # AccessContext frozen dataclass — keshni object.__setattr__ bilan
        # so'rov davomida saqlaymiz (qayta so'rov yubormaslik uchun).
        object.__setattr__(access, cache_key, base)

    market_id = _int_param(market, "market")
    sector_id = _int_param(sector, "sector")
    scope = base

    if market_id is not None:
        if market_id not in scope.visible_market_ids:
            return AdminScope(frozenset(), frozenset(), frozenset())
        sector_ids = frozenset(
            Sector.objects.filter(
                id__in=sorted(scope.sector_ids), market_id=market_id
            ).values_list("id", flat=True)
        )
        scope = AdminScope(
            sector_ids=sector_ids,
            market_ids=scope.market_ids & {market_id},
            visible_market_ids=frozenset({market_id}),
        )

    if sector_id is not None:
        if sector_id not in scope.sector_ids:
            return AdminScope(frozenset(), frozenset(), frozenset())
        market_of = Sector.objects.filter(pk=sector_id).values_list("market_id", flat=True).first()
        # Sektorga toraytirilganda sektorsiz bozor yozuvlari chiqib ketadi —
        # ular hech qaysi sektorga tegishli emas.
        scope = AdminScope(
            sector_ids=frozenset({sector_id}),
            market_ids=frozenset(),
            visible_market_ids=frozenset({market_of}) if market_of else frozenset(),
        )
    return scope


def scope_from_request(request) -> AdminScope:
    params = request.query_params
    return build_admin_scope(
        request.access, market=params.get("market"), sector=params.get("sector")
    )
