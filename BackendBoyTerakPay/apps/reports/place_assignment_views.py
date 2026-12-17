"""
Admin: savdo joyini pattachiga biriktirish (joy sektordan ustun).

  GET  admin/place-assignments/                        — qamrovdagi joylar + hozirgi pattachisi
  GET  admin/collectors/<uuid>/places/                 — pattachining joy biriktirmalari (tarix bilan)
  POST admin/collectors/<uuid>/places/                 — {place_ids: [uuid...], reason}
  POST admin/collectors/<uuid>/places/revoke/          — {place_id: uuid, reason}

Hozirgi pattachi `source` bilan qaytadi: PLACE (aniq biriktirilgan), SECTOR
(sektor pattachisi — `scoping.assigned_collector` bilan bir xil qoida), NONE.
"""

from __future__ import annotations

import uuid

from django.db.models import Q
from rest_framework.response import Response

from apps.collectors.models import CollectorAssignment, PlaceCollectorAssignment
from apps.collectors.services_places import assign_places, unassign_place
from apps.contracts.models import ContractStatus, RentalContract
from apps.reports.analytics.common import iso, paginate_list
from apps.reports.scope import build_admin_scope
from apps.reports.structure_views import _collector_in_scope
from apps.roles.constants import Permission
from apps.shops.models import MarketPlace, MarketPlaceStatus
from core.admin_views import AdminAPIView
from core.exceptions import NotFoundError, ValidationError


def _person(user) -> dict | None:
    if user is None:
        return None
    return {"public_id": str(user.public_id), "full_name": user.full_name}


def _sector_collectors(sector_ids) -> dict[int, object]:
    """{sector_id: pattachi} — eng eski faol biriktirma (`assigned_collector` qoidasi)."""
    result: dict[int, object] = {}
    for a in (
        CollectorAssignment.objects.active()
        .filter(sector_id__in=sector_ids)
        .select_related("collector")
        .order_by("valid_from", "id")
    ):
        result.setdefault(a.sector_id, a.collector)
    return result


class PlaceAssignmentListView(AdminAPIView):
    """
    GET admin/place-assignments/

    Filtrlar: `collector` (uuid — `relation` uchun), `market`, `sector` (id),
    `q` (joy kodi yoki sotuvchi), `occupancy` = occupied (sukut) | all,
    `relation` = all | unassigned | this | other (collector'ga nisbatan).
    """

    required_permission = Permission.REPORT_VIEW

    def get(self, request):
        params = request.query_params
        scope = build_admin_scope(request.access)
        places = MarketPlace.objects.filter(sector_id__in=sorted(scope.sector_ids)).select_related(
            "sector", "sector__market"
        )
        if params.get("market"):
            places = places.filter(sector__market_id=params["market"])
        if params.get("sector"):
            places = places.filter(sector_id=params["sector"])
        if (params.get("occupancy") or "occupied") == "occupied":
            places = places.filter(status=MarketPlaceStatus.OCCUPIED)
        else:
            places = places.exclude(status=MarketPlaceStatus.CLOSED)

        contracts = {
            c.market_place_id: c
            for c in RentalContract.objects.filter(
                status=ContractStatus.ACTIVE, market_place__in=places
            ).select_related("tenant__user").order_by("start_date")
        }
        q = (params.get("q") or "").strip().lower()
        if q:
            seller_hits = {
                pid for pid, c in contracts.items() if q in c.tenant.user.full_name.lower()
            }
            places = places.filter(Q(code__icontains=q) | Q(id__in=seller_hits))

        places = list(places.order_by("sector__market__name", "sector__code", "code"))
        explicit = {
            a.market_place_id: a
            for a in PlaceCollectorAssignment.objects.active()
            .filter(market_place__in=places)
            .select_related("collector")
        }
        by_sector = _sector_collectors({p.sector_id for p in places})

        target = params.get("collector") or ""
        relation = params.get("relation") or "all"
        if relation in ("this", "other") and not target:
            raise ValidationError("relation uchun collector parametri kerak.")
        rows = []
        for place in places:
            a = explicit.get(place.id)
            if a is not None:
                current, source = a.collector, "PLACE"
            else:
                current = by_sector.get(place.sector_id)
                source = "SECTOR" if current else "NONE"
            is_this = bool(target and current and str(current.public_id) == target)
            if relation == "unassigned" and source == "PLACE":
                continue
            if relation == "this" and not is_this:
                continue
            if relation == "other" and (source != "PLACE" or is_this):
                continue
            contract = contracts.get(place.id)
            rows.append({
                "public_id": str(place.public_id),
                "code": place.code,
                "status": place.status,
                "sector": {"id": place.sector_id, "code": place.sector.code, "name": place.sector.name},
                "market_name": place.sector.market.name,
                "seller_name": contract.tenant.user.full_name if contract else None,
                "daily_rate_tiyin": contract.daily_rate if contract else None,
                "collector": _person(current),
                "source": source,
                "assigned_at": iso(a.valid_from) if a else None,
            })
        return Response(paginate_list(request, rows, default_size=50, max_size=200))


class CollectorPlacesView(AdminAPIView):
    """GET/POST admin/collectors/<uuid>/places/"""

    @property
    def required_permission(self):
        # O'qish — hisobot ko'ruvchiga; o'zgartirish — rol beruvchiga (sektor biriktirish bilan bir xil).
        return Permission.REPORT_VIEW if self.request.method == "GET" else Permission.ROLE_ASSIGN

    def get(self, request, public_id):
        collector = _collector_in_scope(request, public_id)
        scope = build_admin_scope(request.access)
        qs = (
            PlaceCollectorAssignment.objects.filter(
                collector=collector, market_place__sector_id__in=sorted(scope.sector_ids)
            )
            .select_related("market_place__sector", "assigned_by", "revoked_by")
            .order_by("-valid_from")
        )
        if request.query_params.get("history") not in ("1", "true"):
            qs = qs.active()
        rows = [
            {
                "id": a.id,
                "place_public_id": str(a.market_place.public_id),
                "code": a.market_place.code,
                "sector_code": a.market_place.sector.code,
                "status": a.status,
                "valid_from": iso(a.valid_from),
                "valid_to": iso(a.valid_to),
                "assigned_by": a.assigned_by.full_name if a.assigned_by else None,
                "revoked_by": a.revoked_by.full_name if a.revoked_by else None,
                "reason": a.reason or None,
            }
            for a in qs[:500]
        ]
        return Response({"count": len(rows), "results": rows})

    def post(self, request, public_id):
        collector = _collector_in_scope(request, public_id)
        raw = request.data.get("place_ids")
        if not isinstance(raw, list) or not raw:
            raise ValidationError("place_ids ro'yxati kerak.")
        try:
            ids = [str(uuid.UUID(str(x))) for x in raw]
        except ValueError as exc:
            raise ValidationError("Savdo joyi identifikatori noto'g'ri.") from exc
        scope = build_admin_scope(request.access)
        places = list(
            MarketPlace.objects.filter(public_id__in=ids, sector_id__in=sorted(scope.sector_ids))
        )
        if len(places) != len(set(ids)):
            raise NotFoundError("Ba'zi savdo joylari topilmadi yoki qamrovingizda emas.")
        result = assign_places(
            collector=collector, places=places, actor=request.user, reason=request.data.get("reason", "")
        )
        return Response(result, status=201 if result["assigned"] or result["moved"] else 200)


class CollectorPlaceRevokeView(AdminAPIView):
    """POST admin/collectors/<uuid>/places/revoke/ — {place_id, reason}."""

    required_permission = Permission.ROLE_ASSIGN

    def post(self, request, public_id):
        collector = _collector_in_scope(request, public_id)
        scope = build_admin_scope(request.access)
        try:
            place_uuid = uuid.UUID(str(request.data.get("place_id")))
        except ValueError:
            place_uuid = None
        place = MarketPlace.objects.filter(
            public_id=place_uuid, sector_id__in=sorted(scope.sector_ids)
        ).first() if place_uuid else None
        if place is None:
            raise NotFoundError("Savdo joyi topilmadi.")
        unassign_place(collector=collector, place=place, actor=request.user, reason=request.data.get("reason", ""))
        return Response({"place_id": str(place.public_id), "status": "REVOKED"})
