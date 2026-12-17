"""
Admin panel uchun katalog ro'yxatlari: savdo joylari va shartnomalar.

Bu endpointlar faqat O'QISH uchun — tuzilmani o'zgartirish Django admin
orqali yoki keyingi fazalarda alohida endpointlar bilan bajariladi.
"""

from __future__ import annotations

from django.db.models import Q
from rest_framework import serializers

from core.admin_views import AdminAPIView

from apps.contracts.models import ContractStatus, RentalContract
from apps.roles.constants import Permission
from apps.roles.permissions import RequirePermission
from apps.reports.analytics.common import phone_for
from apps.shops.models import MarketPlace
from core.pagination import DefaultPagination



def _scope(queryset, access, field: str):
    """
    Qamrovdagi sektorlar. Tashkilot darajasidagi rol uchun ham `sector_ids`
    tashkilotning barcha sektorlarini o'z ichiga oladi (build_access_context) —
    oldingi «hammasi» shoxi boshqa tashkilot yozuvlarini ham ochib qo'yardi.
    """
    return queryset.filter(**{f"{field}__in": sorted(access.sector_ids)})


class MarketPlaceRowSerializer(serializers.Serializer):
    id = serializers.IntegerField()
    public_id = serializers.UUIDField()
    code = serializers.CharField()
    status = serializers.CharField()
    description = serializers.CharField(allow_blank=True)
    collection_order = serializers.IntegerField()
    sector_id = serializers.IntegerField()
    sector_code = serializers.CharField()
    market_name = serializers.CharField()
    tenant_name = serializers.CharField(allow_null=True)
    daily_rate_tiyin = serializers.IntegerField(allow_null=True)


class MarketPlaceListView(AdminAPIView):
    """GET /api/v1/admin/market-places/"""

    permission_classes = [RequirePermission]
    required_permission = Permission.STRUCTURE_VIEW

    def get(self, request):
        queryset = _scope(
            MarketPlace.objects.select_related("sector__market"),
            request.access,
            "sector_id",
        )
        params = request.query_params
        if params.get("search"):
            queryset = queryset.filter(code__icontains=params["search"])
        if params.get("sector_id") or params.get("sector"):
            queryset = queryset.filter(sector_id=params.get("sector_id") or params.get("sector"))
        if params.get("market"):
            queryset = queryset.filter(sector__market_id=params["market"])
        if params.get("status"):
            queryset = queryset.filter(status=params["status"].upper())

        paginator = DefaultPagination()
        page = paginator.paginate_queryset(
            queryset.order_by("sector__code", "code"), request, view=self
        )

        # Joriy shartnomalarni bitta so'rovda olamiz — N+1 yo'q.
        contracts = {
            c.market_place_id: c
            for c in RentalContract.objects.filter(
                market_place__in=[p.id for p in page], status=ContractStatus.ACTIVE
            ).select_related("tenant__user")
        }

        rows = [
            {
                "id": place.id,
                "public_id": place.public_id,
                "code": place.code,
                "status": place.status,
                "description": place.description,
                "collection_order": place.collection_order,
                "sector_id": place.sector_id,
                "sector_code": place.sector.code,
                "market_name": place.sector.market.name,
                "tenant_name": (
                    contracts[place.id].tenant.name if place.id in contracts else None
                ),
                "daily_rate_tiyin": (
                    contracts[place.id].daily_rate if place.id in contracts else None
                ),
            }
            for place in page
        ]
        return paginator.get_paginated_response(
            MarketPlaceRowSerializer(rows, many=True).data
        )


class ContractRowSerializer(serializers.Serializer):
    public_id = serializers.UUIDField()
    market_place_code = serializers.CharField()
    sector_code = serializers.CharField()
    tenant_name = serializers.CharField()
    tenant_phone = serializers.CharField()
    market_name = serializers.CharField()
    daily_rate_tiyin = serializers.IntegerField()
    current_debt_tiyin = serializers.IntegerField()
    start_date = serializers.DateField()
    end_date = serializers.DateField(allow_null=True)
    status = serializers.CharField()


class ContractListView(AdminAPIView):
    """GET /api/v1/admin/contracts/"""

    permission_classes = [RequirePermission]
    required_permission = Permission.STRUCTURE_VIEW

    def get(self, request):
        queryset = _scope(
            RentalContract.objects.select_related(
                "tenant__user", "market_place__sector__market"
            ),
            request.access,
            "market_place__sector_id",
        )
        params = request.query_params
        if params.get("status"):
            queryset = queryset.filter(status=params["status"].upper())
        if params.get("market"):
            queryset = queryset.filter(market_place__sector__market_id=params["market"])
        if params.get("sector"):
            queryset = queryset.filter(market_place__sector_id=params["sector"])
        if params.get("search"):
            queryset = queryset.filter(
                Q(market_place__code__icontains=params["search"])
                | Q(tenant__user__full_name__icontains=params["search"])
                | Q(tenant__display_name__icontains=params["search"])
            )

        paginator = DefaultPagination()
        page = paginator.paginate_queryset(
            queryset.order_by("-start_date", "market_place__code"), request, view=self
        )
        # Joriy qarz — yagona formula (metrics), sahifadagi shartnomalar uchun bitta so'rov.
        from apps.reports import metrics
        from apps.reports.scope import build_admin_scope
        from core.dates import business_today

        debt = metrics.outstanding_by(
            build_admin_scope(request.access), business_today(), "contract_id",
            extra=Q(contract_id__in=[c.id for c in page]),
        )
        rows = [
            {
                "public_id": c.public_id,
                "market_name": c.market_place.sector.market.name,
                "current_debt_tiyin": debt.get(c.id, {}).get("outstanding_tiyin", 0),
                "market_place_code": c.market_place.code,
                "sector_code": c.market_place.sector.code,
                "tenant_name": c.tenant.name,
                "tenant_phone": phone_for(request.access, c.tenant.user.phone_normalized),
                "daily_rate_tiyin": c.daily_rate,
                "trade_type": c.trade_type,
                "start_date": c.start_date,
                "end_date": c.end_date,
                "status": c.status,
            }
            for c in page
        ]
        return paginator.get_paginated_response(
            ContractRowSerializer(rows, many=True).data
        )
