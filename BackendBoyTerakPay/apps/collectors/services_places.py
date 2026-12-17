"""
Savdo joyini pattachiga biriktirish (joy sektordan ustun — `scoping.py`).

Yozuvlar o'chirilmaydi: ko'chirish = eski biriktirmani `REVOKED` + `valid_to`
bilan yopish va yangisini yaratish. Har bir o'zgarish auditda before/after
bilan qoladi.

Pattachi qo'lidagi naqd bunga bog'liq EMAS (`Payment.collected_by` +
topshiriqlar). Joy ko'chirilganda eski pattachiga yo'naltirilgan, hali
tasdiqlanmagan naqd e'lonlari o'sha pattachida qoladi — ular e'lon paytidagi
mas'ulga tegishli.
"""

from __future__ import annotations

from django.db import transaction
from django.utils import timezone

from apps.audit import services as audit
from apps.audit.constants import AuditAction
from apps.collectors.models import CollectorAssignmentStatus, PlaceCollectorAssignment
from apps.shops.models import MarketPlace, MarketPlaceStatus
from apps.users.constants import UserStatus
from core.exceptions import NotFoundError, ValidationError

MAX_PLACES_PER_REQUEST = 200


def _clean_reason(reason: str | None, *, required: bool) -> str:
    reason = (reason or "").strip()
    if required and len(reason) < 3:
        raise ValidationError("Sabab majburiy (kamida 3 belgi).")
    return reason[:300]


@transaction.atomic
def assign_places(*, collector, places: list[MarketPlace], actor, reason: str = "") -> dict:
    """
    Joylarni pattachiga biriktiradi yoki boshqa pattachidan ko'chiradi.

    Idempotent: joy allaqachon shu pattachida bo'lsa o'zgarmaydi. Boshqa
    pattachidan ko'chirish bo'lsa sabab majburiy.
    """
    if collector.status in (UserStatus.SUSPENDED, UserStatus.TERMINATED):
        raise ValidationError("Bloklangan yoki to'xtatilgan pattachiga joy biriktirib bo'lmaydi.")
    if not places:
        raise ValidationError("Kamida bitta savdo joyi tanlang.")
    if len(places) > MAX_PLACES_PER_REQUEST:
        raise ValidationError(f"Bir so'rovda ko'pi bilan {MAX_PLACES_PER_REQUEST} ta joy.")
    closed = [p.code for p in places if p.status == MarketPlaceStatus.CLOSED]
    if closed:
        raise ValidationError(f"Yopilgan joylarga biriktirib bo'lmaydi: {', '.join(closed[:10])}.")

    current = {
        a.market_place_id: a
        for a in PlaceCollectorAssignment.objects.active()
        .select_for_update()
        .filter(market_place__in=places)
        .select_related("collector")
    }
    moving = [p for p in places if p.id in current and current[p.id].collector_id != collector.id]
    reason = _clean_reason(reason, required=bool(moving))

    now = timezone.now()
    assigned, moved, unchanged = [], [], []
    for place in places:
        existing = current.get(place.id)
        if existing and existing.collector_id == collector.id:
            unchanged.append(place.code)
            continue
        before = None
        if existing:
            existing.status = CollectorAssignmentStatus.REVOKED
            existing.valid_to = now
            existing.revoked_by = actor
            existing.reason = reason
            existing.save(update_fields=["status", "valid_to", "revoked_by", "reason", "updated_at"])
            before = {"collector": existing.collector.full_name, "collector_id": existing.collector_id}
            moved.append(place.code)
        else:
            assigned.append(place.code)
        PlaceCollectorAssignment.objects.create(
            market_place=place, collector=collector, assigned_by=actor, valid_from=now, reason=reason,
        )
        audit.record(
            AuditAction.PLACE_COLLECTOR_ASSIGNED,
            actor=actor,
            entity_type="MarketPlace",
            entity_id=place.id,
            before=before,
            after={"collector": collector.full_name, "collector_id": collector.id, "place": place.code},
            metadata={"reason": reason} if reason else None,
        )
    # Joyning egasi o'zgardi — unga yuborilgan, hali kutilayotgan naqd
    # e'lonlari yangi mas'ul pattachiga o'tadi (aks holda osilib qoladi).
    from apps.cash.routing import reroute_open_declarations

    changed = [p for p in places if p.code in assigned or p.code in moved]
    if changed:
        reroute_open_declarations(places=changed, actor=actor, reason="joy pattachisi o'zgardi")
    return {"assigned": assigned, "moved": moved, "unchanged": unchanged}


@transaction.atomic
def unassign_place(*, collector, place: MarketPlace, actor, reason: str) -> None:
    """Joyni pattachidan oladi — joy yana sektor pattachilariga qaytadi."""
    reason = _clean_reason(reason, required=True)
    assignment = (
        PlaceCollectorAssignment.objects.active()
        .select_for_update()
        .filter(market_place=place, collector=collector)
        .first()
    )
    if assignment is None:
        raise NotFoundError("Bu joy ushbu pattachiga biriktirilmagan.")
    assignment.status = CollectorAssignmentStatus.REVOKED
    assignment.valid_to = timezone.now()
    assignment.revoked_by = actor
    assignment.reason = reason
    assignment.save(update_fields=["status", "valid_to", "revoked_by", "reason", "updated_at"])
    audit.record(
        AuditAction.PLACE_COLLECTOR_UNASSIGNED,
        actor=actor,
        entity_type="MarketPlace",
        entity_id=place.id,
        before={"collector": collector.full_name, "collector_id": collector.id, "place": place.code},
        metadata={"reason": reason},
    )
    from apps.cash.routing import reroute_open_declarations

    reroute_open_declarations(places=[place], actor=actor, reason="joy pattachisi olindi")
