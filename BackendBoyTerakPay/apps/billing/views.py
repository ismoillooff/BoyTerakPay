"""
Billing API.

Barcha ro'yxatlar sahifalanadi va `with_related()` bilan keladi —
cheksiz javob ham, N+1 ham bo'lmaydi.
"""

from __future__ import annotations

from datetime import datetime

from django.shortcuts import get_object_or_404
from rest_framework.response import Response

from core.admin_views import AdminAPIView

from apps.billing import debt as debt_service
from apps.billing import selectors, services
from apps.billing.models import DailyCharge
from apps.billing.scoping import scope_charges
from apps.billing.serializers import (
    ChargeActionSerializer,
    DailyChargeSerializer,
    DebtSummarySerializer,
    ManualChargeCreateSerializer,
)
from apps.contracts.models import RentalContract
from apps.roles.constants import Permission, Role
from apps.roles.permissions import RequirePermission
from core.dates import business_today
from core.exceptions import NotFoundError, ValidationError
from core.pagination import DefaultPagination
from apps.reports.scope import _int_param


def _parse_date(value, field: str):
    if not value:
        return None
    try:
        return datetime.strptime(value, "%Y-%m-%d").date()
    except ValueError as exc:
        raise ValidationError(f"{field} formati noto'g'ri (YYYY-MM-DD kutiladi).") from exc


class _PaginatedChargeView(AdminAPIView):
    """Sahifalangan hisoblanma ro'yxatlari uchun umumiy asos."""

    permission_classes = [RequirePermission]
    required_permission = Permission.BILLING_VIEW

    def paginated(self, request, queryset):
        paginator = DefaultPagination()
        page = paginator.paginate_queryset(queryset, request, view=self)
        serializer = DailyChargeSerializer(page, many=True)
        return paginator.get_paginated_response(serializer.data)


class ChargeListView(_PaginatedChargeView):
    """
    GET /api/v1/billing/charges/

    Parametrlar: date · date_from · date_to · status · market_id · sector_id
    · tenant_id · market_place_id
    """

    def get(self, request):
        params = request.query_params
        queryset = DailyCharge.objects.with_related()

        single_date = _parse_date(params.get("date"), "date")
        if single_date:
            queryset = queryset.filter(billing_date=single_date)
        else:
            date_from = _parse_date(params.get("date_from"), "date_from")
            date_to = _parse_date(params.get("date_to"), "date_to")
            if date_from:
                queryset = queryset.filter(billing_date__gte=date_from)
            if date_to:
                queryset = queryset.filter(billing_date__lte=date_to)

        if params.get("status"):
            queryset = queryset.filter(status=params["status"].upper())
        if params.get("tenant_id"):
            queryset = queryset.filter(tenant_id=params["tenant_id"])
        if params.get("market_place_id"):
            queryset = queryset.filter(market_place_id=params["market_place_id"])

        queryset = scope_charges(
            queryset,
            request.access,
            market_id=params.get("market_id"),
            sector_id=params.get("sector_id"),
        )
        if params.get("export") == "csv":
            from apps.reports.analytics_views import csv_response

            columns = ["billing_date", "market_place_code", "sector_code", "tenant_name", "rate_snapshot_tiyin",
                       "discount_amount_tiyin", "payable_amount_tiyin", "status", "source", "public_id"]
            rows = DailyChargeSerializer(queryset.with_related().order_by("-billing_date", "id")[:10_000], many=True).data
            return csv_response("hisoblanmalar.csv", columns, ([r.get(c, "") for c in columns] for r in rows))
        return self.paginated(request, queryset.order_by("-billing_date", "id"))


class TodayChargeListView(_PaginatedChargeView):
    """GET /api/v1/billing/charges/today/"""

    def get(self, request):
        queryset = selectors.charges_for_date(business_today())
        queryset = scope_charges(queryset, request.access)
        return self.paginated(request, queryset)


class UnpaidChargeListView(_PaginatedChargeView):
    """GET /api/v1/billing/charges/unpaid/"""

    def get(self, request):
        queryset = selectors.unpaid_charges()
        queryset = scope_charges(
            queryset,
            request.access,
            market_id=request.query_params.get("market_id"),
            sector_id=request.query_params.get("sector_id"),
        )
        return self.paginated(request, queryset)


class TenantChargeHistoryView(_PaginatedChargeView):
    """GET /api/v1/billing/tenants/{tenant_id}/charges/"""

    def get(self, request, tenant_id: int):
        queryset = selectors.charges_for_tenant(
            tenant_id,
            date_from=_parse_date(request.query_params.get("date_from"), "date_from"),
            date_to=_parse_date(request.query_params.get("date_to"), "date_to"),
        )
        return self.paginated(request, scope_charges(queryset, request.access))


class MarketPlaceChargeHistoryView(_PaginatedChargeView):
    """GET /api/v1/billing/market-places/{market_place_id}/charges/"""

    def get(self, request, market_place_id: int):
        queryset = selectors.charges_for_market_place(
            market_place_id,
            date_from=_parse_date(request.query_params.get("date_from"), "date_from"),
            date_to=_parse_date(request.query_params.get("date_to"), "date_to"),
        )
        return self.paginated(request, scope_charges(queryset, request.access))


class DebtSummaryView(AdminAPIView):
    """GET /api/v1/billing/debt/{tenant_id}/"""

    permission_classes = [RequirePermission]
    required_permission = Permission.BILLING_VIEW

    def get(self, request, tenant_id: int):
        from apps.tenants.models import Tenant

        from apps.reports.scope import build_admin_scope

        tenant = get_object_or_404(
            Tenant.objects.select_related("market"), pk=tenant_id
        )
        if not (request.access.roles & {Role.OWNER, Role.SUPER_ADMIN, Role.AUDITOR}):
            # `can_see_market` sektor boshqaruvchisiga sektorning BUTUN bozorini
            # ochardi. To'liq bozor qamrovi yoki o'z sektoridagi shartnoma shart.
            scope = build_admin_scope(request.access)
            in_scope = tenant.market_id in scope.market_ids or RentalContract.objects.filter(
                tenant=tenant, market_place__sector_id__in=sorted(scope.sector_ids)
            ).exists()
            if not in_scope:
                raise NotFoundError("Ijarachi topilmadi.")

        summary = debt_service.compute_debt(
            tenant_id, as_of=_parse_date(request.query_params.get("as_of"), "as_of")
        )
        return Response(DebtSummarySerializer(summary.as_dict()).data)


class DebtorListView(AdminAPIView):
    """GET /api/v1/billing/debtors/"""

    permission_classes = [RequirePermission]
    required_permission = Permission.BILLING_VIEW

    def get(self, request):
        market_id = request.query_params.get("market_id")
        rows = debt_service.debtors(
            market_id=_int_param(market_id, "market_id"),
            as_of=_parse_date(request.query_params.get("as_of"), "as_of"),
            limit=max(1, min(_int_param(request.query_params.get("limit"), "limit") or 100, 200)),
            sector_ids=request.access.sector_ids,
        )
        return Response({"results": rows, "count": len(rows)})


class BillingHealthView(AdminAPIView):
    """GET /api/v1/billing/health/"""

    permission_classes = [RequirePermission]
    required_permission = Permission.BILLING_HEALTH_VIEW

    def get(self, request):
        org_level = {Role.OWNER, Role.SUPER_ADMIN, Role.AUDITOR}
        return Response(
            selectors.billing_health(
                as_of=_parse_date(request.query_params.get("as_of"), "as_of"),
                market_id=_int_param(request.query_params.get("market_id"), "market_id"),
                # `market_id` faqat toraytiradi; qamrov sektorlar bo'yicha.
                sector_ids=None if request.access.roles & org_level else request.access.sector_ids,
            )
        )


class ManualChargeCreateView(AdminAPIView):
    """
    POST /api/v1/billing/charges/manual/

    Faqat FINANCE_ADMIN va SUPER_ADMIN (4-talab). Sabab majburiy.
    """

    permission_classes = [RequirePermission]
    required_permission = Permission.BILLING_CHARGE_MANUAL

    def post(self, request):
        serializer = ManualChargeCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data

        contract = _get_contract(data["contract_public_id"], request.access)
        replaces = None
        if data.get("replaces_public_id"):
            # Qamrov ichida va AYNAN shu shartnomaga tegishli bo'lishi shart —
            # aks holda begona bozor hisoblanmasi bog'lanardi (va 404/201 farqi
            # uning mavjudligini oshkor qilardi).
            replaces = (
                scope_charges(DailyCharge.objects.all(), request.access)
                .filter(public_id=data["replaces_public_id"], contract=contract)
                .first()
            )
            if replaces is None:
                raise NotFoundError("Almashtirilayotgan hisoblanma topilmadi.")

        charge = services.create_manual_charge(
            contract=contract,
            billing_date=data["billing_date"],
            actor=request.user,
            reason=data["reason"],
            amount_tiyin=data.get("amount_tiyin"),
            discount_tiyin=data.get("discount_tiyin", 0),
            replaces=replaces,
        )
        return Response(DailyChargeSerializer(charge).data, status=201)


class ChargeCancelView(AdminAPIView):
    """POST /api/v1/billing/charges/{public_id}/cancel/"""

    permission_classes = [RequirePermission]
    required_permission = Permission.BILLING_CHARGE_CANCEL

    def post(self, request, public_id):
        serializer = ChargeActionSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        charge = _get_charge(public_id, request.access)
        charge = services.cancel_charge(
            charge=charge, actor=request.user, reason=serializer.validated_data["reason"]
        )
        return Response(DailyChargeSerializer(charge).data)


class ChargeExemptView(AdminAPIView):
    """POST /api/v1/billing/charges/{public_id}/exempt/"""

    permission_classes = [RequirePermission]
    required_permission = Permission.BILLING_CHARGE_CANCEL

    def post(self, request, public_id):
        serializer = ChargeActionSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        charge = _get_charge(public_id, request.access)
        charge = services.exempt_charge(
            charge=charge, actor=request.user, reason=serializer.validated_data["reason"]
        )
        return Response(DailyChargeSerializer(charge).data)


# ---------------------------------------------------------------- yordamchi
def _get_charge(public_id, access) -> DailyCharge:
    charge = (
        scope_charges(DailyCharge.objects.with_related(), access)
        .filter(public_id=public_id)
        .first()
    )
    if charge is None:
        raise NotFoundError("Hisoblanma topilmadi.")
    return charge


def _get_contract(public_id, access) -> RentalContract:
    from apps.roles.constants import Role

    contract = (
        RentalContract.objects.select_related(
            "tenant", "tenant__user", "market_place", "market_place__sector"
        )
        .filter(public_id=public_id)
        .first()
    )
    if contract is None:
        raise NotFoundError("Shartnoma topilmadi.")
    if not (access.roles & {Role.OWNER, Role.SUPER_ADMIN}):
        if contract.market_place.sector_id not in access.sector_ids:
            raise NotFoundError("Shartnoma topilmadi.")
    return contract


class BillingRunListView(AdminAPIView):
    """
    GET /api/v1/billing/runs/ — hisoblash yugurishlari jurnali.

    «2026-08-30 kuni hisoblash muvaffaqiyatli o'tganmi?» degan savolga
    javob. Yugurish tizim darajasidagi amal (bozorga bog'lanmagan), shuning
    uchun `billing.health_view` bilan himoyalangan. Faqat o'qish.

    Filtrlar: `status` · `date_from` · `date_to` · `include_dry_run=1`.
    """

    permission_classes = [RequirePermission]
    required_permission = Permission.BILLING_HEALTH_VIEW

    def get(self, request):
        from apps.billing.models import BillingRun

        params = request.query_params
        queryset = BillingRun.objects.select_related("triggered_by").order_by("-started_at")
        if params.get("include_dry_run") != "1":
            queryset = queryset.filter(dry_run=False)
        if params.get("status"):
            queryset = queryset.filter(status=params["status"].upper())
        date_from = _parse_date(params.get("date_from"), "date_from")
        date_to = _parse_date(params.get("date_to"), "date_to")
        if date_from:
            queryset = queryset.filter(billing_date__gte=date_from)
        if date_to:
            queryset = queryset.filter(billing_date__lte=date_to)

        paginator = DefaultPagination()
        page = paginator.paginate_queryset(queryset, request, view=self)
        return paginator.get_paginated_response([
            {
                "run_id": str(run.run_id),
                "batch_id": str(run.batch_id),
                "billing_date": run.billing_date.isoformat(),
                "status": run.status,
                "dry_run": run.dry_run,
                "contracts_scanned": run.contracts_scanned,
                "charges_created": run.charges_created,
                "charges_skipped": run.charges_skipped,
                "errors_count": run.errors_count,
                "skip_breakdown": run.skip_breakdown,
                # Xato matni ichki tafsilot — faqat qisqa ko'rinish.
                "errors": [str(e)[:200] for e in (run.errors or [])[:20]],
                "started_at": run.started_at.isoformat(),
                "finished_at": run.finished_at.isoformat() if run.finished_at else None,
                "duration_seconds": run.duration_seconds,
                "triggered_by": run.triggered_by.full_name if run.triggered_by_id else None,
            }
            for run in page
        ])
