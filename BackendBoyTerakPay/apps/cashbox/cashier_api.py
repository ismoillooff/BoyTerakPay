"""Scoped Cashier Mini App API.

Every query is bounded by active cashier market assignments. Financial
mutations are delegated to ``cashbox.services`` and never performed here.
"""
from __future__ import annotations

from django.db.models import Count, Prefetch, Q, Sum
from rest_framework import serializers

from core.money import MAX_AMOUNT_TIYIN
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.cashbox import selectors, services
from apps.cashbox.constants import CashboxEntryType, HandoverStatus
from apps.cashbox.models import CashboxEntry, CashHandover
from apps.collectors.models import CollectorAssignment
from apps.markets.models import Market
from apps.notifications import services as notification_services
from apps.notifications.models import Notification
from apps.roles.constants import Permission
from apps.roles.permissions import IsCashier, RequirePermission
from apps.sectors.models import Sector
from apps.tenants.seller_serializers import NotificationSerializer
from core.dates import business_today
from core.exceptions import NotFoundError, ValidationError
from core.pagination import DefaultPagination


class HandoverConfirmSerializer(serializers.Serializer):
    counted_amount_tiyin = serializers.IntegerField(required=False, min_value=0, max_value=MAX_AMOUNT_TIYIN)
    idempotency_key = serializers.CharField(required=False, max_length=64)


class HandoverDisputeSerializer(serializers.Serializer):
    REASONS = ("AMOUNT_MISMATCH", "INCOMPLETE_CASH", "INVALID_DETAILS", "OTHER")
    counted_amount_tiyin = serializers.IntegerField(min_value=0, max_value=MAX_AMOUNT_TIYIN)
    reason = serializers.ChoiceField(choices=REASONS)
    note = serializers.CharField(required=False, allow_blank=True, max_length=300)

    def validate(self, attrs):
        if attrs["reason"] == "OTHER" and not (attrs.get("note") or "").strip():
            raise serializers.ValidationError({"note": "Boshqa sabab uchun izoh majburiy."})
        return attrs


class CashierView(APIView):
    permission_classes = [IsCashier]

    def market_ids(self, request) -> list[int]:
        return list(request.access.market_ids)

    def handovers(self, request):
        assignments = CollectorAssignment.objects.active().select_related("sector")
        return (
            CashHandover.objects.with_related()
            .filter(market_id__in=self.market_ids(request))
            .prefetch_related(Prefetch("collector__collector_assignments", assignments,
                                       to_attr="cashier_active_assignments"))
        )

    def get_handover(self, request, public_id) -> CashHandover:
        handover = self.handovers(request).filter(public_id=public_id).first()
        if handover is None:
            raise NotFoundError("Topshiriq topilmadi.")
        return handover


def _mask_phone(phone: str) -> str:
    if len(phone) < 7:
        return "***"
    return f"{phone[:4]} ** *** {phone[-2:]}"


def _apply_handover_filters(queryset, request, *, default_status: str | None = None):
    status = request.query_params.get("status", default_status or "").upper()
    if status and status not in {"ALL", *HandoverStatus.values}:
        raise ValidationError("Noto'g'ri topshiriq holati.")
    if status and status != "ALL":
        queryset = queryset.filter(status=status)
    search = request.query_params.get("search", "").strip()
    if search:
        queryset = queryset.filter(
            Q(reference__icontains=search) | Q(collector__full_name__icontains=search)
        )
    collector = request.query_params.get("collector", "").strip()
    if collector:
        queryset = queryset.filter(collector__public_id=collector)
    market = request.query_params.get("market", "").strip()
    if market:
        queryset = queryset.filter(market__public_id=market)
    sector = request.query_params.get("sector", "").strip()
    if sector:
        queryset = queryset.filter(
            collector__collector_assignments__sector__public_id=sector,
            collector__collector_assignments__status="ACTIVE",
        )
    for name, lookup in (("amount_min", "amount_tiyin__gte"), ("amount_max", "amount_tiyin__lte")):
        raw = request.query_params.get(name, "").strip()
        if raw:
            try:
                queryset = queryset.filter(**{lookup: int(raw)})
            except ValueError as exc:
                raise ValidationError("Summa butun tiyinda bo'lishi kerak.") from exc
    date_field = serializers.DateField()
    try:
        if request.query_params.get("date_from"):
            queryset = queryset.filter(business_date__gte=date_field.run_validation(request.query_params["date_from"]))
        if request.query_params.get("date_to"):
            queryset = queryset.filter(business_date__lte=date_field.run_validation(request.query_params["date_to"]))
    except serializers.ValidationError as exc:
        raise ValidationError("Sana YYYY-MM-DD formatida bo'lishi kerak.") from exc
    return queryset.distinct()


class CashierMeView(CashierView):
    def get(self, request):
        market_ids = self.market_ids(request)
        markets = Market.objects.filter(id__in=market_ids).select_related("organization")
        pending = CashHandover.objects.filter(
            market_id__in=market_ids, status=HandoverStatus.PENDING
        ).aggregate(total=Sum("amount_tiyin"), count=Count("id"))
        return Response({
            "user": {"public_id": str(request.user.public_id),
                     "full_name": request.user.full_name,
                     "phone_masked": _mask_phone(request.user.phone_normalized),
                     "telegram_linked": request.user.is_telegram_linked},
            "role": "CASHIER",
            "markets": [{"public_id": str(m.public_id), "name": m.name,
                         "organization_name": m.organization.name} for m in markets],
            "sectors": [{"public_id": str(s.public_id), "name": s.name,
                         "code": s.code, "market_name": s.market.name}
                        for s in Sector.objects.filter(market_id__in=market_ids)
                        .select_related("market")],
            "pending_handovers_tiyin": pending["total"] or 0,
            "pending_handovers_count": pending["count"] or 0,
            "cashbox_balance_tiyin": sum(selectors.cashbox_balance(mid) for mid in market_ids),
            "unread_notifications": notification_services.unread_count(request.user.id),
        })


class CashierDashboardView(CashierView):
    def get(self, request):
        market_ids = self.market_ids(request)
        today = business_today()
        rows = CashHandover.objects.filter(market_id__in=market_ids)
        def totals(queryset):
            value = queryset.aggregate(amount=Sum("amount_tiyin"), count=Count("id"))
            return {"amount_tiyin": value["amount"] or 0, "count": value["count"] or 0}
        return Response({
            "as_of": today.isoformat(),
            "today_received_tiyin": CashboxEntry.objects.filter(
                market_id__in=market_ids, business_date=today,
                entry_type=CashboxEntryType.HANDOVER,
            ).aggregate(total=Sum("amount_tiyin"))["total"] or 0,
            "pending": totals(rows.filter(status=HandoverStatus.PENDING)),
            "confirmed_today": totals(rows.filter(confirmed_at__date=today, status=HandoverStatus.CONFIRMED)),
            "disputed": totals(rows.filter(status=HandoverStatus.DISPUTED)),
            "cashbox_balance_tiyin": sum(selectors.cashbox_balance(mid) for mid in market_ids),
            "unread_notifications": notification_services.unread_count(request.user.id),
            # Veb-panel uchun qo'shimcha maydonlar (Mini App/Bot e'tiborsiz qoldiradi).
            **dashboard_extras(market_ids),
        })


class CashierHandoversView(CashierView):
    def get(self, request):
        queryset = _apply_handover_filters(self.handovers(request), request, default_status="PENDING")
        status = request.query_params.get("status", "PENDING").upper()
        ordering = "created_at" if status == HandoverStatus.PENDING else "-created_at"
        paginator = DefaultPagination()
        page = paginator.paginate_queryset(queryset.order_by(ordering), request, view=self)
        return paginator.get_paginated_response([_row(h) for h in page])


class CashierHandoverDetailView(CashierView):
    def get(self, request, public_id):
        # `_row` maydonlari o'zgarmagan; kassir izohi, kassa yozuvi va audit tarixi qo'shimcha.
        return Response(handover_detail(self.get_handover(request, public_id)))


class CashierHandoverConfirmView(CashierView):
    permission_classes = [IsCashier, RequirePermission]
    required_permission = Permission.HANDOVER_CONFIRM

    def post(self, request, public_id):
        serializer = HandoverConfirmSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        handover = services.confirm_handover(
            self.get_handover(request, public_id), cashier=request.user,
            counted_amount_tiyin=serializer.validated_data.get("counted_amount_tiyin"),
        )
        return Response(_row(self.get_handover(request, handover.public_id)))


class CashierHandoverDisputeView(CashierHandoverConfirmView):
    def post(self, request, public_id):
        serializer = HandoverDisputeSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        values = serializer.validated_data
        reason = values["reason"]
        note = values.get("note", "").strip()
        handover = services.dispute_handover(
            self.get_handover(request, public_id), cashier=request.user,
            counted_amount_tiyin=values["counted_amount_tiyin"],
            note=f"[{reason}] {note or reason.replace('_', ' ').title()}",
        )
        return Response(_row(self.get_handover(request, handover.public_id)))


class CashierHistoryView(CashierView):
    def get(self, request):
        queryset = _apply_handover_filters(self.handovers(request), request, default_status="ALL")
        summary = queryset.aggregate(
            confirmed_amount=Sum("amount_tiyin", filter=Q(status=HandoverStatus.CONFIRMED)),
            confirmed_count=Count("id", filter=Q(status=HandoverStatus.CONFIRMED)),
            disputed_amount=Sum("amount_tiyin", filter=Q(status=HandoverStatus.DISPUTED)),
            disputed_count=Count("id", filter=Q(status=HandoverStatus.DISPUTED)),
        )
        paginator = DefaultPagination()
        page = paginator.paginate_queryset(queryset.order_by("-created_at"), request, view=self)
        response = paginator.get_paginated_response([_row(h) for h in page])
        response.data["summary"] = {key: value or 0 for key, value in summary.items()}
        return response


class CashierCashboxView(CashierView):
    permission_classes = [IsCashier, RequirePermission]
    required_permission = Permission.CASHBOX_VIEW

    def get(self, request):
        market_ids = self.market_ids(request)
        today = business_today()
        entries = CashboxEntry.objects.filter(market_id__in=market_ids).select_related(
            "market", "handover", "created_by"
        )
        if request.query_params.get("date_from"):
            entries = entries.filter(business_date__gte=request.query_params["date_from"])
        if request.query_params.get("date_to"):
            entries = entries.filter(business_date__lte=request.query_params["date_to"])
        paginator = DefaultPagination()
        page = paginator.paginate_queryset(entries, request, view=self)
        paginated = paginator.get_paginated_response([_entry_row(e) for e in page]).data
        return Response({
            "as_of": today.isoformat(),
            "balance_tiyin": sum(selectors.cashbox_balance(mid) for mid in market_ids),
            "today_in_tiyin": CashboxEntry.objects.filter(
                market_id__in=market_ids, business_date=today,
                entry_type=CashboxEntryType.HANDOVER,
            ).aggregate(total=Sum("amount_tiyin"))["total"] or 0,
            "today_adjustments_tiyin": CashboxEntry.objects.filter(
                market_id__in=market_ids, business_date=today,
                entry_type__in=[CashboxEntryType.ADJUSTMENT, CashboxEntryType.REVERSAL],
            ).aggregate(total=Sum("amount_tiyin"))["total"] or 0,
            "confirmed_handovers_count": CashboxEntry.objects.filter(
                market_id__in=market_ids, entry_type=CashboxEntryType.HANDOVER
            ).count(),
            "entries": paginated["results"], "count": paginated["count"],
            "next": paginated["next"], "previous": paginated["previous"],
        })


class CashierCashboxEntryDetailView(CashierView):
    permission_classes = [IsCashier, RequirePermission]
    required_permission = Permission.CASHBOX_VIEW

    def get(self, request, public_id):
        entry = CashboxEntry.objects.filter(
            public_id=public_id, market_id__in=self.market_ids(request)
        ).select_related("market", "handover", "created_by").first()
        if entry is None:
            raise NotFoundError("Kassa yozuvi topilmadi.")
        return Response(_entry_row(entry))


class CashierNotificationsView(CashierView):
    def get(self, request):
        queryset = Notification.objects.for_user(request.user.id)
        if request.query_params.get("unread") == "1":
            queryset = queryset.unread()
        paginator = DefaultPagination()
        page = paginator.paginate_queryset(queryset, request, view=self)
        response = paginator.get_paginated_response(NotificationSerializer(page, many=True).data)
        response.data["unread_count"] = notification_services.unread_count(request.user.id)
        return response


class CashierNotificationReadView(CashierView):
    def post(self, request, public_id):
        changed = notification_services.mark_read(user_id=request.user.id, public_id=public_id)
        return Response({"changed": changed, "unread_count": notification_services.unread_count(request.user.id)})


class CashierNotificationReadAllView(CashierView):
    def post(self, request):
        return Response({"marked": notification_services.mark_all_read(user_id=request.user.id), "unread_count": 0})


def _sector_names(handover: CashHandover) -> list[str]:
    assignments = getattr(handover.collector, "cashier_active_assignments", [])
    return sorted({a.sector.name for a in assignments if a.sector.market_id == handover.market_id})


def _row(handover: CashHandover) -> dict:
    sectors = _sector_names(handover)
    return {
        "public_id": str(handover.public_id), "reference": handover.reference,
        "status": handover.status, "amount_tiyin": handover.amount_tiyin,
        "counted_amount_tiyin": handover.counted_amount_tiyin,
        "mismatch_tiyin": handover.mismatch_tiyin,
        "collector_name": handover.collector.full_name,
        "collector_phone_masked": _mask_phone(handover.collector.phone_normalized),
        "sector_names": sectors, "sector_name": ", ".join(sectors) or "—",
        "market_name": handover.market.name, "payment_count": handover.payment_count_snapshot,
        "balance_snapshot_tiyin": handover.balance_snapshot_tiyin,
        "business_date": handover.business_date.isoformat(),
        "created_at": handover.created_at.isoformat(),
        "confirmed_at": handover.confirmed_at.isoformat() if handover.confirmed_at else None,
        "disputed_at": handover.disputed_at.isoformat() if handover.disputed_at else None,
        "cashier_name": handover.cashier.full_name if handover.cashier_id else None,
        "dispute_note": handover.dispute_note, "note": handover.note,
    }


def _entry_row(entry: CashboxEntry) -> dict:
    return {
        "public_id": str(entry.public_id), "entry_type": entry.entry_type,
        "amount_tiyin": entry.amount_tiyin, "market_name": entry.market.name,
        "handover_public_id": str(entry.handover.public_id) if entry.handover_id else None,
        "handover_reference": entry.handover.reference if entry.handover_id else None,
        "actor_name": entry.created_by.full_name if entry.created_by_id else "Tizim",
        "business_date": entry.business_date.isoformat(), "note": entry.note,
        "created_at": entry.created_at.isoformat(),
    }


# Veb-panel yordamchilari — faylning oxirida (sikl importdan qochish uchun).
from apps.cashbox.cashier_web_api import dashboard_extras, handover_detail  # noqa: E402
