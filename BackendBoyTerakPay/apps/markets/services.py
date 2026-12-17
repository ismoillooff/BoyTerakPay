"""
Bozor tuzilmasi (bozor → sektor → savdo joyi) boshqaruvi.

Moliyaviy tarix bog'langan obyektlar O'CHIRILMAYDI — faqat faolsizlantiriladi
(`is_active=False`) yoki savdo joyi yopiladi (CLOSED). Amaldagi shartnomasi bor
bozor/sektorni faolsizlantirish taqiqlanadi: aks holda hisoblash davom etib,
tuzilma esa «yo'q» ko'rinardi.
"""

from __future__ import annotations

from django.db import IntegrityError, transaction

from apps.audit import services as audit
from apps.audit.constants import AuditAction
from apps.contracts.models import ContractStatus, RentalContract
from apps.markets.models import Market
from apps.sectors.models import Sector
from apps.shops.models import MarketPlace, MarketPlaceStatus
from core.exceptions import ConflictError, ValidationError


def _clean(value, field: str, *, max_length: int, required: bool = True) -> str:
    text = (value or "").strip()
    if required and not text:
        raise ValidationError(f"{field} majburiy.")
    if len(text) > max_length:
        raise ValidationError(f"{field} {max_length} belgidan oshmasin.")
    return text


def _changes(obj, fields: dict) -> tuple[dict, dict]:
    before, after = {}, {}
    for name, value in fields.items():
        old = getattr(obj, name)
        if old != value:
            before[name], after[name] = old, value
            setattr(obj, name, value)
    return before, after


def _active_contracts(**lookup) -> bool:
    return RentalContract.objects.filter(status=ContractStatus.ACTIVE, **lookup).exists()


# ---------------------------------------------------------------- bozor
@transaction.atomic
def create_market(*, organization_id: int, name: str, code: str, address: str = "", actor) -> Market:
    name = _clean(name, "Nomi", max_length=200)
    code = _clean(code, "Kod", max_length=32).lower()
    try:
        market = Market.objects.create(
            organization_id=organization_id, name=name, code=code,
            address=_clean(address, "Manzil", max_length=300, required=False),
        )
    except IntegrityError as exc:
        raise ConflictError("Bu kod bilan bozor allaqachon mavjud.") from exc
    audit.record(AuditAction.STRUCTURE_CREATED, actor=actor, entity_type="Market",
                 entity_id=market.id, after={"name": name, "code": code})
    return market


@transaction.atomic
def update_market(market: Market, *, actor, **data) -> Market:
    fields = {}
    if "name" in data:
        fields["name"] = _clean(data["name"], "Nomi", max_length=200)
    if "address" in data:
        fields["address"] = _clean(data["address"], "Manzil", max_length=300, required=False)
    if "is_active" in data:
        active = bool(data["is_active"])
        if not active and _active_contracts(market_place__sector__market=market):
            raise ConflictError("Bozorda amaldagi shartnomalar bor — avval ularni yakunlang.")
        fields["is_active"] = active
    before, after = _changes(market, fields)
    if after:
        market.save(update_fields=[*after, "updated_at"])
        audit.record(AuditAction.STRUCTURE_UPDATED, actor=actor, entity_type="Market",
                     entity_id=market.id, before=before, after=after)
    return market


# ---------------------------------------------------------------- sektor
@transaction.atomic
def create_sector(*, market: Market, name: str, code: str, actor) -> Sector:
    name = _clean(name, "Nomi", max_length=120)
    code = _clean(code, "Kod", max_length=16).upper()
    try:
        sector = Sector.objects.create(market=market, name=name, code=code)
    except IntegrityError as exc:
        raise ConflictError("Bu bozorda shu kodli sektor mavjud.") from exc
    audit.record(AuditAction.STRUCTURE_CREATED, actor=actor, entity_type="Sector",
                 entity_id=sector.id, after={"market": market.code, "name": name, "code": code})
    return sector


@transaction.atomic
def update_sector(sector: Sector, *, actor, **data) -> Sector:
    fields = {}
    if "name" in data:
        fields["name"] = _clean(data["name"], "Nomi", max_length=120)
    if "is_active" in data:
        active = bool(data["is_active"])
        if not active and _active_contracts(market_place__sector=sector):
            raise ConflictError("Sektorda amaldagi shartnomalar bor — avval ularni yakunlang.")
        fields["is_active"] = active
    before, after = _changes(sector, fields)
    if after:
        sector.save(update_fields=[*after, "updated_at"])
        audit.record(AuditAction.STRUCTURE_UPDATED, actor=actor, entity_type="Sector",
                     entity_id=sector.id, before=before, after=after)
    return sector


# ---------------------------------------------------------------- savdo joyi
@transaction.atomic
def create_place(*, sector: Sector, code: str, description: str = "", collection_order=None,
                 actor) -> MarketPlace:
    code = _clean(code, "Kod", max_length=32).upper()
    fields = {"sector": sector, "code": code,
              "description": _clean(description, "Tavsif", max_length=200, required=False)}
    if collection_order not in (None, ""):
        try:
            fields["collection_order"] = int(collection_order)
        except (TypeError, ValueError) as exc:
            raise ValidationError("Aylanish tartibi butun son bo'lishi kerak.") from exc
    try:
        place = MarketPlace.objects.create(**fields)
    except IntegrityError as exc:
        raise ConflictError("Bu sektorda shu kodli savdo joyi mavjud.") from exc
    audit.record(AuditAction.STRUCTURE_CREATED, actor=actor, entity_type="MarketPlace",
                 entity_id=place.id, after={"sector": sector.code, "code": code})
    return place


@transaction.atomic
def update_place(place: MarketPlace, *, actor, **data) -> MarketPlace:
    """
    Holat faqat AVAILABLE ↔ CLOSED o'zgaradi. OCCUPIED — shartnomadan hosila:
    uni qo'lda qo'yish yoki olib tashlash taqiqlanadi.
    """
    fields = {}
    if "description" in data:
        fields["description"] = _clean(data["description"], "Tavsif", max_length=200, required=False)
    if "collection_order" in data:
        try:
            fields["collection_order"] = int(data["collection_order"])
        except (TypeError, ValueError) as exc:
            raise ValidationError("Aylanish tartibi butun son bo'lishi kerak.") from exc
    if "status" in data:
        status = str(data["status"]).upper()
        if status not in (MarketPlaceStatus.AVAILABLE, MarketPlaceStatus.CLOSED):
            raise ValidationError("Holat faqat AVAILABLE yoki CLOSED bo'lishi mumkin.")
        if _active_contracts(market_place=place):
            raise ConflictError("Savdo joyida amaldagi shartnoma bor — holatni shartnoma belgilaydi.")
        fields["status"] = status
    before, after = _changes(place, fields)
    if after:
        place.save(update_fields=[*after, "updated_at"])
        audit.record(AuditAction.STRUCTURE_UPDATED, actor=actor, entity_type="MarketPlace",
                     entity_id=place.id, before=before, after=after)
    return place
