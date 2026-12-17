"""
Tuzilma CRUD (Admin Panel 2.0, L-faza): bozor · sektor · savdo joyi ·
shartnoma yakunlash · stavkalar (faqat o'qish) · pattachi biriktirmalari · kassir.

Har bir yozuv amali: backend ruxsati + qamrov tekshiruvi + domen servisi (audit
bilan). O'chirish YO'Q — faolsizlantirish/yakunlash.
"""

from __future__ import annotations

from django.db.models import Count, Q
from rest_framework.response import Response

from apps.billing.exceptions import AmbiguousRate, InvalidRate, RateNotFound
from apps.billing import services_admin as billing_admin
from apps.billing.models import ContractBillingPause, DailyCharge, RentalRate
from apps.billing.rates import get_effective_rate, load_rate_periods, resolve_rate
from apps.collectors.models import CollectorAssignment
from apps.contracts import services as contract_services
from apps.contracts.models import ContractStatus, RentalContract
from apps.markets import services as market_services
from apps.markets.models import Market
from apps.payments.allocation import available_credit
from apps.reports import metrics
from apps.reports.analytics.common import iso, paginate_list, phone_for
from apps.reports.periods import _parse_date
from apps.reports.scope import build_admin_scope, scope_from_request
from apps.roles.constants import Permission, Role
from apps.roles.models import RoleAssignment
from apps.sectors.models import Sector
from apps.shops.models import MarketPlace, MarketPlaceStatus
from apps.users import services_admin
from apps.users.models import User
from core.admin_views import AdminAPIView
from core.dates import business_today
from core.exceptions import NotFoundError, PermissionDeniedError, ValidationError
from core.money import require_tiyin


def _market_row(market: Market, counts: dict) -> dict:
    return {
        "id": market.id, "public_id": str(market.public_id), "code": market.code,
        "name": market.name, "address": market.address, "is_active": market.is_active,
        **counts,
    }


class StructureOverviewView(AdminAPIView):
    """GET admin/structure/overview/ — bozorlar va sektorlar hisoblagichlar bilan."""

    required_permission = Permission.STRUCTURE_VIEW

    def get(self, request):
        scope = build_admin_scope(request.access)
        sectors = list(
            Sector.objects.filter(id__in=sorted(scope.sector_ids)).order_by("market_id", "code")
        )
        place_counts = {
            r["sector_id"]: r
            for r in MarketPlace.objects.filter(sector_id__in=sorted(scope.sector_ids))
            .values("sector_id")
            .annotate(
                total=Count("id"),
                occupied=Count("id", filter=Q(status=MarketPlaceStatus.OCCUPIED)),
                closed=Count("id", filter=Q(status=MarketPlaceStatus.CLOSED)),
            )
        }
        collectors = {
            r["sector_id"]: r["n"]
            for r in CollectorAssignment.objects.active().filter(sector_id__in=sorted(scope.sector_ids))
            .values("sector_id").annotate(n=Count("collector_id", distinct=True))
        }
        by_market: dict[int, list] = {}
        for sector in sectors:
            counts = place_counts.get(sector.id, {})
            by_market.setdefault(sector.market_id, []).append({
                "id": sector.id, "public_id": str(sector.public_id), "code": sector.code,
                "name": sector.name, "is_active": sector.is_active,
                "places": counts.get("total", 0), "occupied": counts.get("occupied", 0),
                "closed": counts.get("closed", 0), "collectors": collectors.get(sector.id, 0),
            })
        markets = Market.objects.filter(id__in=sorted(scope.visible_market_ids)).order_by("name")
        return Response({
            "can_create_market": bool(request.access.organization_ids)
            and request.access.has_permission(Permission.STRUCTURE_MANAGE),
            "markets": [
                {
                    **_market_row(market, {}),
                    "full_access": market.id in scope.market_ids,
                    "sectors": by_market.get(market.id, []),
                }
                for market in markets
            ],
        })


# ---------------------------------------------------------------- bozor
class MarketCreateView(AdminAPIView):
    required_permission = Permission.STRUCTURE_MANAGE

    def post(self, request):
        org_ids = sorted(request.access.organization_ids)
        if not org_ids:
            raise PermissionDeniedError("Bozor yaratish faqat tashkilot darajasidagi rol uchun.")
        org_id = request.data.get("organization_id") or org_ids[0]
        if int(org_id) not in org_ids:
            raise PermissionDeniedError("Bu tashkilot sizning qamrovingizda emas.")
        market = market_services.create_market(
            organization_id=int(org_id), name=request.data.get("name", ""),
            code=request.data.get("code", ""), address=request.data.get("address", ""),
            actor=request.user,
        )
        return Response(_market_row(market, {}), status=201)


class MarketUpdateView(AdminAPIView):
    required_permission = Permission.STRUCTURE_MANAGE

    def patch(self, request, public_id):
        market = Market.objects.filter(public_id=public_id).first()
        if market is None or market.id not in build_admin_scope(request.access).market_ids:
            raise NotFoundError("Bozor topilmadi.")
        data = {k: request.data[k] for k in ("name", "address", "is_active") if k in request.data}
        market = market_services.update_market(market, actor=request.user, **data)
        return Response(_market_row(market, {}))


# ---------------------------------------------------------------- sektor
def _sector_row(sector: Sector) -> dict:
    return {"id": sector.id, "public_id": str(sector.public_id), "code": sector.code,
            "name": sector.name, "is_active": sector.is_active, "market_id": sector.market_id}


class SectorCreateView(AdminAPIView):
    required_permission = Permission.STRUCTURE_MANAGE

    def post(self, request):
        market = Market.objects.filter(pk=request.data.get("market_id")).first()
        if market is None or market.id not in build_admin_scope(request.access).market_ids:
            raise NotFoundError("Bozor topilmadi.")
        sector = market_services.create_sector(
            market=market, name=request.data.get("name", ""), code=request.data.get("code", ""),
            actor=request.user,
        )
        return Response(_sector_row(sector), status=201)


class SectorUpdateView(AdminAPIView):
    required_permission = Permission.STRUCTURE_MANAGE

    def patch(self, request, public_id):
        sector = Sector.objects.filter(public_id=public_id).first()
        if sector is None or sector.market_id not in build_admin_scope(request.access).market_ids:
            raise NotFoundError("Sektor topilmadi.")
        data = {k: request.data[k] for k in ("name", "is_active") if k in request.data}
        return Response(_sector_row(market_services.update_sector(sector, actor=request.user, **data)))


# ---------------------------------------------------------------- savdo joyi
def _place_row(place: MarketPlace) -> dict:
    return {"id": place.id, "public_id": str(place.public_id), "code": place.code,
            "description": place.description, "status": place.status,
            "collection_order": place.collection_order, "sector_id": place.sector_id}


class PlaceCreateView(AdminAPIView):
    required_permission = Permission.STRUCTURE_MANAGE

    def post(self, request):
        sector = Sector.objects.filter(pk=request.data.get("sector_id")).first()
        if sector is None or sector.id not in build_admin_scope(request.access).sector_ids:
            raise NotFoundError("Sektor topilmadi.")
        place = market_services.create_place(
            sector=sector, code=request.data.get("code", ""),
            description=request.data.get("description", ""),
            collection_order=request.data.get("collection_order"), actor=request.user,
        )
        return Response(_place_row(place), status=201)


class PlaceUpdateView(AdminAPIView):
    required_permission = Permission.STRUCTURE_MANAGE

    def patch(self, request, public_id):
        place = MarketPlace.objects.filter(public_id=public_id).first()
        if place is None or place.sector_id not in build_admin_scope(request.access).sector_ids:
            raise NotFoundError("Savdo joyi topilmadi.")
        data = {k: request.data[k] for k in ("description", "collection_order", "status") if k in request.data}
        return Response(_place_row(market_services.update_place(place, actor=request.user, **data)))


# ---------------------------------------------------------------- shartnoma
def _contract_or_404(request, public_id) -> RentalContract:
    contract = (
        RentalContract.objects.select_related("tenant__user", "market_place__sector__market")
        .filter(public_id=public_id).first()
    )
    if contract is None or contract.market_place.sector_id not in build_admin_scope(request.access).sector_ids:
        raise NotFoundError("Shartnoma topilmadi.")
    return contract


def _effective_rate(contract, day, periods=None) -> dict:
    try:
        rate = resolve_rate(contract, day, periods=periods) if periods is not None else get_effective_rate(contract, day)
        return {"amount_tiyin": rate.amount_tiyin, "source": rate.source, "error": None}
    except (RateNotFound, AmbiguousRate, InvalidRate) as exc:
        # Stavka jadvalidagi xato YASHIRILMAYDI — adminga aynan shu kerak.
        return {"amount_tiyin": None, "source": None, "error": str(exc)}


class ContractDetailView(AdminAPIView):
    """GET admin/contracts/<public_id>/ — qarz, avans, stavka davrlari, tarix."""

    required_permission = Permission.STRUCTURE_VIEW

    def get(self, request, public_id):
        contract = _contract_or_404(request, public_id)
        today = business_today()
        scope = build_admin_scope(request.access)
        debt = metrics.outstanding_by(scope, today, "contract_id", extra=Q(contract_id=contract.id))
        periods = list(RentalRate.objects.filter(contract=contract).order_by("valid_from"))
        charges = DailyCharge.objects.filter(contract=contract).order_by("-billing_date")[:14]
        from apps.reports.admin_operations import _audit

        return Response({
            "public_id": str(contract.public_id),
            "status": contract.status,
            "start_date": contract.start_date.isoformat(),
            "end_date": contract.end_date.isoformat() if contract.end_date else None,
            "note": contract.note,
            "trade_type": contract.trade_type,
            "daily_rate_tiyin": contract.daily_rate,
            "effective_rate_today": _effective_rate(contract, today),
            "rate_periods": [
                {"amount_tiyin": p.amount_tiyin, "valid_from": p.valid_from.isoformat(),
                 "valid_to": p.valid_to.isoformat() if p.valid_to else None, "reason": p.reason}
                for p in periods
            ],
            "seller": {
                "name": contract.tenant.name,
                "phone": phone_for(request.access, contract.tenant.user.phone_normalized),
                "tenant_id": contract.tenant_id,
                "user_public_id": str(contract.tenant.user.public_id),
            },
            "place": {"code": contract.market_place.code, "sector_code": contract.market_place.sector.code,
                      "market_name": contract.market_place.sector.market.name},
            "current_debt_tiyin": debt.get(contract.id, {}).get("outstanding_tiyin", 0),
            "available_credit_tiyin": available_credit(contract.tenant_id),
            "last_billed_date": iso(contract_services.last_billed_date(contract)),
            "recent_charges": [
                {"billing_date": c.billing_date.isoformat(), "payable_tiyin": c.payable_amount_tiyin,
                 "status": c.status, "rate_snapshot_tiyin": c.rate_snapshot_tiyin}
                for c in charges
            ],
            "can_manage": request.access.has_permission(Permission.CONTRACT_MANAGE),
            "can_manage_rates": request.access.has_permission(Permission.BILLING_RATE_MANAGE),
            "first_changeable_date": iso(billing_admin._first_changeable_day(contract)),
            "billing_pauses": [
                {"id": pause.id, "start_date": pause.start_date.isoformat(),
                 "end_date": pause.end_date.isoformat() if pause.end_date else None,
                 "reason": pause.reason,
                 "active": pause.covers(today),
                 "created_by": pause.created_by.full_name if pause.created_by_id else None}
                for pause in ContractBillingPause.objects.filter(contract=contract)
                .select_related("created_by").order_by("-start_date")
            ],
            "audit_timeline": _audit("RentalContract", contract.id),
        })


class ContractEndView(AdminAPIView):
    """POST admin/contracts/<public_id>/end/ — {reason, confirmation: joy kodi}."""

    required_permission = Permission.CONTRACT_MANAGE

    def post(self, request, public_id):
        contract = _contract_or_404(request, public_id)
        if request.data.get("confirmation") != contract.market_place.code:
            raise ValidationError("Tasdiqlash qiymati savdo joyi kodiga mos emas.")
        contract = contract_services.end_contract(
            contract, end_date=_parse_date(request.data.get("end_date"), "end_date"),
            reason=request.data.get("reason", ""), actor=request.user,
        )
        return Response({"public_id": str(contract.public_id), "status": contract.status,
                         "end_date": contract.end_date.isoformat() if contract.end_date else None})


class ContractNoteView(AdminAPIView):
    required_permission = Permission.CONTRACT_MANAGE

    def patch(self, request, public_id):
        contract = contract_services.update_contract_note(
            _contract_or_404(request, public_id), note=request.data.get("note", ""), actor=request.user
        )
        return Response({"public_id": str(contract.public_id), "note": contract.note})


class ContractRateChangeView(AdminAPIView):
    """POST admin/contracts/<public_id>/rates/ — {amount_tiyin, valid_from, reason}."""

    required_permission = Permission.BILLING_RATE_MANAGE

    def post(self, request, public_id):
        contract = _contract_or_404(request, public_id)
        valid_from = _parse_date(request.data.get("valid_from"), "valid_from")
        if valid_from is None:
            raise ValidationError("valid_from majburiy.")
        amount = request.data.get("amount_tiyin")
        if isinstance(amount, bool) or not isinstance(amount, int):
            raise ValidationError("amount_tiyin butun son (tiyin) bo'lishi kerak.")
        amount = require_tiyin(amount, field="amount_tiyin")
        period = billing_admin.change_rate(
            contract=contract, amount_tiyin=amount, valid_from=valid_from,
            reason=request.data.get("reason", ""), actor=request.user,
        )
        return Response({"amount_tiyin": period.amount_tiyin, "valid_from": period.valid_from.isoformat(),
                         "valid_to": None}, status=201)


class ContractPauseView(AdminAPIView):
    """POST admin/contracts/<public_id>/pauses/ — {start_date, end_date?, reason}."""

    required_permission = Permission.CONTRACT_MANAGE

    def post(self, request, public_id):
        contract = _contract_or_404(request, public_id)
        start = _parse_date(request.data.get("start_date"), "start_date")
        if start is None:
            raise ValidationError("start_date majburiy.")
        pause = billing_admin.pause_billing(
            contract=contract, start_date=start,
            end_date=_parse_date(request.data.get("end_date"), "end_date"),
            reason=request.data.get("reason", ""), actor=request.user,
        )
        return Response({"id": pause.id, "start_date": pause.start_date.isoformat(),
                         "end_date": pause.end_date.isoformat() if pause.end_date else None}, status=201)


class ContractPauseEndView(AdminAPIView):
    """POST admin/contracts/<public_id>/pauses/<id>/end/ — {end_date}."""

    required_permission = Permission.CONTRACT_MANAGE

    def post(self, request, public_id, pause_id):
        contract = _contract_or_404(request, public_id)
        end = _parse_date(request.data.get("end_date"), "end_date")
        if end is None:
            raise ValidationError("end_date majburiy.")
        pause = billing_admin.end_pause(contract=contract, pause_id=pause_id, end_date=end, actor=request.user)
        return Response({"id": pause.id, "end_date": pause.end_date.isoformat()})


class RateListView(AdminAPIView):
    """
    GET admin/rates/ — amaldagi shartnomalar stavkasi (FAQAT O'QISH).

    Bugungi amaldagi stavka billing bilan AYNAN bir xil funksiyadan
    (`resolve_rate`) olinadi; jadvaldagi xato (teshik/kesishuv) ko'rsatiladi.
    """

    required_permission = Permission.BILLING_VIEW

    def get(self, request):
        scope = scope_from_request(request)
        today = business_today()
        qs = RentalContract.objects.filter(status=ContractStatus.ACTIVE).filter(scope.sectors_q()).select_related(
            "tenant", "market_place__sector__market"
        ).order_by("market_place__sector__code", "market_place__code")
        q = (request.query_params.get("q") or "").strip()
        if q:
            qs = qs.filter(Q(market_place__code__icontains=q) | Q(tenant__display_name__icontains=q))
        contracts = list(qs)
        periods = load_rate_periods([c.id for c in contracts])
        rows = []
        for c in contracts:
            own = periods.get(c.id, [])
            upcoming = sorted((p for p in own if p.valid_from > today), key=lambda p: p.valid_from)
            rows.append({
                "contract_public_id": str(c.public_id),
                "place_code": c.market_place.code,
                "sector_code": c.market_place.sector.code,
                "market_name": c.market_place.sector.market.name,
                "seller_name": c.tenant.name,
                "base_rate_tiyin": c.daily_rate,
                "effective_today": _effective_rate(c, today, periods=own),
                "period_count": len(own),
                "next_change": (
                    {"valid_from": upcoming[0].valid_from.isoformat(), "amount_tiyin": upcoming[0].amount_tiyin}
                    if upcoming else None
                ),
            })
        if request.query_params.get("issues") in ("1", "true"):
            rows = [r for r in rows if r["effective_today"]["error"]]
        return Response(paginate_list(request, rows))


# ---------------------------------------------------------------- odamlar
def _collector_in_scope(request, public_id) -> User:
    """Pattachi qamrovdagi biror sektorda COLLECTOR roliga ega (yoki ega bo'lgan) bo'lishi shart."""
    user = User.objects.filter(public_id=public_id).first()
    scope = build_admin_scope(request.access)
    if user is None or not RoleAssignment.objects.filter(
        user=user, role=Role.COLLECTOR, sector_id__in=sorted(scope.sector_ids)
    ).exists():
        raise NotFoundError("Pattachi topilmadi.")
    return user


def _sector_in_scope(request, sector_id) -> Sector:
    sector = Sector.objects.select_related("market").filter(pk=sector_id).first()
    if sector is None or sector.id not in build_admin_scope(request.access).sector_ids:
        raise NotFoundError("Sektor topilmadi.")
    return sector


class CollectorAssignView(AdminAPIView):
    """POST admin/collectors/<public_id>/assignments/ — {sector_id}."""

    required_permission = Permission.ROLE_ASSIGN

    def post(self, request, public_id):
        collector = _collector_in_scope(request, public_id)
        sector = _sector_in_scope(request, request.data.get("sector_id"))
        assignment = services_admin.assign_collector_sector(collector=collector, sector=sector, actor=request.user)
        return Response({"sector_id": sector.id, "status": assignment.status}, status=201)


class CollectorUnassignView(AdminAPIView):
    """POST admin/collectors/<public_id>/assignments/revoke/ — {sector_id, reason}."""

    required_permission = Permission.ROLE_ASSIGN

    def post(self, request, public_id):
        collector = _collector_in_scope(request, public_id)
        sector = _sector_in_scope(request, request.data.get("sector_id"))
        services_admin.revoke_collector_sector(
            collector=collector, sector=sector, actor=request.user, reason=request.data.get("reason", "")
        )
        return Response({"sector_id": sector.id, "status": "REVOKED"})


class CashierCreateView(AdminAPIView):
    """POST admin/cashiers/ — {full_name, phone, market_id}."""

    required_permission = Permission.USER_CREATE

    def post(self, request):
        market = Market.objects.filter(pk=request.data.get("market_id")).first()
        if market is None or market.id not in build_admin_scope(request.access).market_ids:
            raise NotFoundError("Bozor topilmadi.")
        if not request.access.has_permission(Permission.ROLE_ASSIGN):
            raise PermissionDeniedError("Rol berish uchun ruxsat yo'q.")
        result = services_admin.create_cashier(
            full_name=(request.data.get("full_name") or "").strip(),
            phone=request.data.get("phone", ""), market=market, actor=request.user,
            notes=request.data.get("notes", ""), access=request.access,
        )
        user = result["user"]
        return Response({"public_id": str(user.public_id), "full_name": user.full_name,
                         "created": result["created"]}, status=201)
