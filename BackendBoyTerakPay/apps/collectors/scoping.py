"""
Pattachining ko'rish doirasi.

YAGONA MANBA: `CollectorAssignment` (sektor) + `PlaceCollectorAssignment`
(joy). Sektor URL'dan, so'rov parametridan yoki tokendan OLINMAYDI
(27, 44, 51-bo'limlar).

Joy biriktirmasi sektordan USTUN: pattachining joylari =
  (biriktirilgan sektorlardagi joylar − boshqa pattachiga aniq berilganlar)
  + unga aniq biriktirilgan joylar (boshqa sektorda bo'lsa ham).
Joy bo'yicha har bir filtr `CollectorScope.places_q()` orqali o'tadi —
portfel, naqd qabul qilish va hisobotlar bir xil hisoblansin.

So'rovdagi `sector` parametri doirani faqat TORAYTIRA oladi. Kengaytirishga
urinish bo'sh natija beradi — «yo'q» va «ruxsat yo'q» javoblarini farqlash
mavjudlik faktini oshkor qilardi (06-threat-model.md).
"""

from __future__ import annotations

from dataclasses import dataclass, field

from django.db.models import Q

from apps.collectors.models import CollectorAssignment, PlaceCollectorAssignment
from apps.contracts.models import ContractStatus, RentalContract
from apps.sectors.models import Sector
from apps.shops.models import MarketPlace
from core.exceptions import NotFoundError, PermissionDeniedError


@dataclass(frozen=True)
class CollectorScope:
    """Pattachining ayni paytdagi haqiqiy hududi."""

    collector_id: int
    sector_ids: tuple[int, ...]
    market_ids: tuple[int, ...]
    sectors: tuple[Sector, ...]
    #: Unga aniq biriktirilgan joylar (sektoridan qat'i nazar).
    own_place_ids: tuple[int, ...] = field(default=())
    #: Uning sektorlaridagi, lekin BOSHQA pattachiga aniq berilgan joylar.
    excluded_place_ids: tuple[int, ...] = field(default=())

    @property
    def is_empty(self) -> bool:
        return not self.sector_ids and not self.own_place_ids

    def places_q(self, path: str = "") -> Q:
        """
        Joy bo'yicha doira filtri. `path` — MarketPlace'gacha bo'lgan yo'l:
        `""` (MarketPlace), `"market_place__"`, `"daily_charge__market_place__"`.
        """
        by_sector = Q(**{f"{path}sector_id__in": self.sector_ids})
        if self.excluded_place_ids:
            by_sector &= ~Q(**{f"{path}id__in": self.excluded_place_ids})
        if self.own_place_ids:
            return by_sector | Q(**{f"{path}id__in": self.own_place_ids})
        return by_sector

    def place_ids(self):
        """Doiradagi joy ID'lari (subquery) — `filter(market_place_id__in=...)` uchun."""
        return MarketPlace.objects.filter(self.places_q()).values("id")

    def describe(self) -> list[dict]:
        return [
            {
                "sector_public_id": str(s.public_id),
                "sector_id": s.id,
                "sector_code": s.code,
                "sector_name": s.name,
                "market_id": s.market_id,
                "market_name": s.market.name,
            }
            for s in self.sectors
        ]


def build_scope(user, *, sector_public_id: str | None = None) -> CollectorScope:
    """
    Pattachining biriktirilgan sektorlari va joylarini o'qiydi.

    `sector_public_id` berilsa, doira shu sektor bilan TORAYADI (sektor
    biriktirilgan bo'lishi yoki unda aniq biriktirilgan joy bo'lishi shart).
    Begona sektor so'ralsa 404 — chunki pattachi uchun u mavjud emas.
    """
    assignments = (
        CollectorAssignment.objects.active()
        .filter(collector=user)
        .select_related("sector", "sector__market")
        .order_by("sector__market__name", "sector__code")
    )
    sectors = [a.sector for a in assignments if a.sector.is_active]
    own_places = [
        a.market_place
        for a in PlaceCollectorAssignment.objects.active()
        .filter(collector=user)
        .select_related("market_place__sector__market")
        if a.market_place.sector.is_active
    ]
    # Faqat joy orqali kirgan sektorlar — ko'rsatish uchun (butun sektor emas).
    place_only_sectors = {
        p.sector.id: p.sector for p in own_places if p.sector.id not in {s.id for s in sectors}
    }

    if sector_public_id:
        wanted = str(sector_public_id)
        sectors = [s for s in sectors if str(s.public_id) == wanted]
        own_places = [p for p in own_places if str(p.sector.public_id) == wanted]
        place_only_sectors = {k: v for k, v in place_only_sectors.items() if str(v.public_id) == wanted}
        if not sectors and not own_places:
            raise NotFoundError("Sektor topilmadi yoki sizga biriktirilmagan.")

    sector_ids = tuple(s.id for s in sectors)
    excluded = ()
    if sector_ids:
        excluded = tuple(
            PlaceCollectorAssignment.objects.active()
            .filter(market_place__sector_id__in=sector_ids)
            .exclude(collector=user)
            .values_list("market_place_id", flat=True)
        )
    shown = [*sectors, *sorted(place_only_sectors.values(), key=lambda s: (s.market.name, s.code))]

    return CollectorScope(
        collector_id=user.id,
        sector_ids=sector_ids,
        market_ids=tuple(dict.fromkeys(s.market_id for s in shown)),
        sectors=tuple(shown),
        own_place_ids=tuple(p.id for p in own_places),
        excluded_place_ids=excluded,
    )


def require_scope(user, *, sector_public_id: str | None = None) -> CollectorScope:
    """Doirasi bo'sh pattachi hech qanday moliyaviy amal bajara olmaydi."""
    scope = build_scope(user, sector_public_id=sector_public_id)
    if scope.is_empty:
        raise PermissionDeniedError(
            "Sizga hech qanday sektor yoki savdo joyi biriktirilmagan. Ma'muriyatga murojaat qiling."
        )
    return scope


# ---------------------------------------------------------------- obyektlar
def scoped_places(scope: CollectorScope):
    """Doiradagi savdo joylari."""
    return MarketPlace.objects.filter(scope.places_q()).select_related(
        "sector", "sector__market"
    )


def get_place(scope: CollectorScope, public_id) -> MarketPlace:
    """
    Savdo joyini FAQAT doira ichidan qaytaradi.

    Boshqa pattachining savdo joyi ID si berilsa 404 (IDOR himoyasi, 51-bo'lim).
    """
    place = scoped_places(scope).filter(public_id=public_id).first()
    if place is None:
        raise NotFoundError("Savdo joyi topilmadi yoki sizga biriktirilmagan.")
    return place


def scoped_contracts(scope: CollectorScope, *, only_active: bool = True):
    """Doiradagi amaldagi shartnomalar — savdo joyi va ijarachi bilan."""
    queryset = RentalContract.objects.filter(
        scope.places_q("market_place__")
    ).select_related(
        "tenant", "tenant__user", "market_place", "market_place__sector",
        "market_place__sector__market",
    )
    if only_active:
        queryset = queryset.filter(status=ContractStatus.ACTIVE)
    return queryset


def active_contract_for_place(scope: CollectorScope, place: MarketPlace):
    """Savdo joyidagi amaldagi shartnoma (bo'sh joyda None)."""
    return (
        scoped_contracts(scope)
        .filter(market_place=place)
        .order_by("-start_date")
        .first()
    )


def get_contract(scope: CollectorScope, public_id) -> RentalContract:
    contract = scoped_contracts(scope, only_active=False).filter(
        public_id=public_id
    ).first()
    if contract is None:
        raise NotFoundError("Shartnoma topilmadi yoki sizga biriktirilmagan.")
    return contract


def assigned_collector(sector) -> "User | None":  # noqa: F821
    """
    Sektorga biriktirilgan pattachi.

    Bir sektorda bir vaqtda bir nechta faol pattachi bo'lishi mumkin
    (almashinuv davri). Bunday holatda ENG ESKI biriktirma tanlanadi —
    tanlov deterministik bo'lishi kerak, aks holda sotuvchining naqd
    e'loni har safar boshqa odamga tushardi.
    """
    assignment = (
        CollectorAssignment.objects.active()
        .filter(sector=sector)
        .select_related("collector")
        .order_by("valid_from", "id")
        .first()
    )
    return assignment.collector if assignment else None


def collector_for_place(place) -> "User | None":  # noqa: F821
    """
    Savdo joyining mas'ul pattachisi — YAGONA resolver.

    Joyga aniq biriktirma bo'lsa o'sha pattachi (sektoridan qat'i nazar),
    aks holda sektor pattachisi (`assigned_collector`). Sotuvchining naqd
    e'loni shu natijaga yo'naltiriladi.
    """
    explicit = (
        PlaceCollectorAssignment.objects.active()
        .filter(market_place=place)
        .select_related("collector")
        .first()
    )
    if explicit is not None:
        return explicit.collector
    return assigned_collector(place.sector)
