"""
Kassir veb-paneli (`/kassir`) uchun qo'shimcha endpointlar — /api/v1/cashier/.

Mavjud Mini App/Bot kassir API'si (`cashier_api.py`) O'ZGARMAYDI; bu yerda
faqat yangi imkoniyatlar. Qoidalar o'sha:
  * faqat CASHIER roli (`IsCashier`), qamrov — kassirning faol bozorlari;
    qamrovdan tashqaridagi obyekt 404;
  * pul — faqat butun tiyin;
  * har bir o'zgarish domen servisida (`services`, `services_day_close`)
    auditga yoziladi — view hech narsani o'zi yozmaydi.

Veb-paneldagi yozuv amallari (bankka topshirish, kun yopish) faqat `admin`
auditoriyali (parol bilan kirilgan) token bilan — bot delegatsiya tokeni
yoki Mini App orqali bu amallar hozircha ochilmagan.
"""

from __future__ import annotations

from datetime import timedelta

from django.db.models import Count, IntegerField, Max, OuterRef, Q, Subquery, Sum
from django.db.models.functions import Abs, Coalesce
from django.utils import timezone
from rest_framework import serializers

from core.money import MAX_AMOUNT_TIYIN
from rest_framework.permissions import BasePermission
from rest_framework.response import Response

from apps.audit.models import AuditLog
from apps.cashbox import services
from apps.cashbox.cashier_api import CashierView, _mask_phone, _row
from apps.cashbox.constants import CashboxEntryType, HandoverStatus
from apps.cashbox.models import CashboxEntry, CashHandover, CashierDayClose
from apps.cashbox.services_day_close import close_day, day_close_row, day_summary
from apps.collectors.models import CollectorAssignment, PlaceCollectorAssignment
from apps.markets.models import Market
from apps.roles.constants import Permission
from apps.roles.permissions import IsCashier, RequirePermission
from apps.users.models import AdminSession, User
from core.dates import business_today
from core.exceptions import ConflictError, NotFoundError, ValidationError
from core.pagination import DefaultPagination
from core.tokens import AUDIENCE_ADMIN


class WebPanelOnly(BasePermission):
    """Yozuv amali faqat veb-paneldan (parol bilan olingan `admin` token)."""

    message = "Bu amal faqat kassir veb-panelidan bajariladi."

    def has_permission(self, request, view) -> bool:
        return getattr(request, "token_audience", None) == AUDIENCE_ADMIN


def _int_param(request, name: str) -> int | None:
    raw = (request.query_params.get(name) or "").strip()
    if not raw:
        return None
    try:
        return int(raw)
    except ValueError as exc:
        raise ValidationError(f"{name} butun son (tiyin) bo'lishi kerak.") from exc


def _date_param(request, name: str):
    raw = (request.query_params.get(name) or "").strip()
    if not raw:
        return None
    try:
        return serializers.DateField().run_validation(raw)
    except serializers.ValidationError as exc:
        raise ValidationError("Sana YYYY-MM-DD formatida bo'lishi kerak.") from exc


def _resolve_market(view: CashierView, request, raw) -> Market:
    """Kassir bir nechta bozorda bo'lsa `market` (public_id) majburiy."""
    market_ids = view.market_ids(request)
    markets = Market.objects.filter(id__in=market_ids)
    if raw:
        market = markets.filter(public_id=raw).first() if _is_uuid(raw) else None
        if market is None:
            raise NotFoundError("Bozor topilmadi.")
        return market
    if len(market_ids) != 1:
        raise ValidationError("Bozorni tanlang.")
    return markets.get()


def _is_uuid(value) -> bool:
    import uuid

    try:
        uuid.UUID(str(value))
    except ValueError:
        return False
    return True


# ================================================================ topshiriqlar
class AcceptSerializer(serializers.Serializer):
    cashier_note = serializers.CharField(required=False, allow_blank=True, max_length=300)
    counted_amount_tiyin = serializers.IntegerField(required=False, min_value=0, max_value=MAX_AMOUNT_TIYIN)


class CashierHandoverAcceptView(CashierView):
    """
    POST /api/v1/cashier/handovers/{uuid}/accept/ — {cashier_note?, counted_amount_tiyin?}

    `confirm/` bilan bir xil domen amali (Mini App/Bot shuni ishlatadi) +
    kassir izohi. Tasdiqlangan topshiriq qayta tasdiqlansa o'zgarmaydi
    (idempotent), nizoli/bekor qilingani esa 409.
    """

    permission_classes = [IsCashier, RequirePermission]
    required_permission = Permission.HANDOVER_CONFIRM

    def post(self, request, public_id):
        serializer = AcceptSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        handover = self.get_handover(request, public_id)
        if handover.status == HandoverStatus.CONFIRMED:
            raise ConflictError("Topshiriq allaqachon qabul qilingan — qayta tahrirlanmaydi.")
        services.confirm_handover(
            handover, cashier=request.user,
            counted_amount_tiyin=serializer.validated_data.get("counted_amount_tiyin"),
            cashier_note=serializer.validated_data.get("cashier_note", ""),
        )
        return Response(handover_detail(self.get_handover(request, public_id)))


def handover_detail(handover: CashHandover) -> dict:
    """Tafsilot: asosiy qator + kassir izohi, kassa yozuvi, audit tarixi."""
    entry = handover.cashbox_entries.filter(entry_type=CashboxEntryType.HANDOVER).first()
    timeline = [
        {
            "at": a.created_at.isoformat(),
            "action": a.action,
            "label": a.get_action_display(),
            "outcome": a.outcome,
            "actor": a.actor_label or None,
            "metadata": {k: v for k, v in (a.metadata or {}).items() if k in (
                "reference", "amount_tiyin", "expected_tiyin", "counted_tiyin", "note",
                "cashier_note", "reason",
            )},
        }
        for a in AuditLog.objects.filter(entity_type="CashHandover", entity_id=str(handover.id)).order_by("created_at")[:50]
    ]
    return {
        **_row(handover),
        "collector_note": handover.note or None,
        "cashier_note": handover.cashier_note or None,
        "resolution_note": handover.resolution_note or None,
        "resolved_by_name": handover.resolved_by.full_name if handover.resolved_by_id else None,
        "cancel_reason": handover.cancel_reason or None,
        "cashbox_entry": {
            "public_id": str(entry.public_id), "amount_tiyin": entry.amount_tiyin,
            "business_date": entry.business_date.isoformat(), "created_at": entry.created_at.isoformat(),
            "actor_name": entry.created_by.full_name if entry.created_by_id else "Tizim",
        } if entry else None,
        "audit_timeline": timeline,
    }


# ================================================================ kassa jurnali
class CashierCashboxEntriesView(CashierView):
    """
    GET /api/v1/cashier/cashbox/entries/

    Filtrlar: date_from, date_to, type, collector (uuid), amount_min/amount_max
    (mutlaq qiymat, tiyin), market (uuid). Har bir qatorda `balance_after_tiyin`
    — o'sha yozuvdan keyingi bozor kassasi qoldig'i (butun jurnal bo'yicha,
    filtrdan qat'i nazar; jurnal faqat qo'shiladi, shuning uchun id tartibi = vaqt).
    """

    permission_classes = [IsCashier, RequirePermission]
    required_permission = Permission.CASHBOX_VIEW

    def get(self, request):
        market_ids = self.market_ids(request)
        entries = CashboxEntry.objects.filter(market_id__in=market_ids).select_related(
            "market", "handover", "handover__collector", "created_by"
        )
        params = request.query_params
        if params.get("market"):
            if not _is_uuid(params["market"]):
                raise NotFoundError("Bozor topilmadi.")
            entries = entries.filter(market__public_id=params["market"])
        date_from, date_to = _date_param(request, "date_from"), _date_param(request, "date_to")
        if date_from:
            entries = entries.filter(business_date__gte=date_from)
        if date_to:
            entries = entries.filter(business_date__lte=date_to)
        entry_type = (params.get("type") or "").upper()
        if entry_type:
            if entry_type not in CashboxEntryType.values:
                raise ValidationError("Noma'lum yozuv turi.")
            entries = entries.filter(entry_type=entry_type)
        if params.get("collector"):
            if not _is_uuid(params["collector"]):
                raise ValidationError("Pattachi identifikatori noto'g'ri.")
            entries = entries.filter(handover__collector__public_id=params["collector"])
        amount_min, amount_max = _int_param(request, "amount_min"), _int_param(request, "amount_max")
        if amount_min is not None or amount_max is not None:
            entries = entries.annotate(abs_amount=Abs("amount_tiyin"))
            if amount_min is not None:
                entries = entries.filter(abs_amount__gte=amount_min)
            if amount_max is not None:
                entries = entries.filter(abs_amount__lte=amount_max)

        running = (
            CashboxEntry.objects.filter(market_id=OuterRef("market_id"), id__lte=OuterRef("id"))
            .order_by()
            .values("market_id")
            .annotate(t=Sum("amount_tiyin"))
            .values("t")
        )
        entries = entries.annotate(
            balance_after=Coalesce(Subquery(running, output_field=IntegerField()), 0)
        ).order_by("-id")

        paginator = DefaultPagination()
        page = paginator.paginate_queryset(entries, request, view=self)
        response = paginator.get_paginated_response([_ledger_row(e) for e in page])
        response.data["balance_tiyin"] = sum(
            (CashboxEntry.objects.filter(market_id=mid).aggregate(t=Sum("amount_tiyin"))["t"] or 0)
            for mid in market_ids
        )
        response.data["types"] = [{"value": v, "label": label} for v, label in CashboxEntryType.choices]
        return response


def _ledger_row(entry: CashboxEntry) -> dict:
    handover = entry.handover if entry.handover_id else None
    source = None
    if handover:
        source = {"type": "HANDOVER", "public_id": str(handover.public_id), "label": handover.reference,
                  "collector_name": handover.collector.full_name}
    elif entry.entry_type == CashboxEntryType.DEPOSIT:
        source = {"type": "DEPOSIT", "public_id": None, "label": entry.note.split(" · ")[0], "collector_name": None}
    return {
        "public_id": str(entry.public_id),
        "created_at": entry.created_at.isoformat(),
        "business_date": entry.business_date.isoformat(),
        "entry_type": entry.entry_type,
        "entry_type_label": entry.get_entry_type_display(),
        "in_tiyin": entry.amount_tiyin if entry.amount_tiyin > 0 else 0,
        "out_tiyin": -entry.amount_tiyin if entry.amount_tiyin < 0 else 0,
        "amount_tiyin": entry.amount_tiyin,
        "balance_after_tiyin": entry.balance_after,
        "market_name": entry.market.name,
        "source": source,
        "actor_name": entry.created_by.full_name if entry.created_by_id else "Tizim",
        "note": entry.note,
    }


# ================================================================ bankka topshirish
class DepositSerializer(serializers.Serializer):
    amount_tiyin = serializers.IntegerField(min_value=1, max_value=MAX_AMOUNT_TIYIN)
    deposited_on = serializers.DateField(required=False)
    document_reference = serializers.CharField(max_length=100)
    recipient = serializers.CharField(max_length=100)
    note = serializers.CharField(required=False, allow_blank=True, max_length=200)
    market = serializers.CharField(required=False, allow_blank=True)
    idempotency_key = serializers.CharField(max_length=64)


class CashierBankDepositsView(CashierView):
    """
    GET  /api/v1/cashier/bank-deposits/ — bankka topshirishlar tarixi
    POST /api/v1/cashier/bank-deposits/ — {amount_tiyin, deposited_on?, document_reference,
         recipient, note?, market?, idempotency_key}

    Kassadagi qoldiqdan ko'p topshirib bo'lmaydi (409) — tekshiruv domen
    servisida (`create_deposit`), jurnal chiqimi + audit o'sha yerda.
    """

    @property
    def permission_classes(self):
        if self.request.method == "POST":
            return [IsCashier, RequirePermission, WebPanelOnly]
        return [IsCashier, RequirePermission]

    @property
    def required_permission(self):
        return Permission.CASHBOX_DEPOSIT if self.request.method == "POST" else Permission.CASHBOX_VIEW

    def get(self, request):
        entries = (
            CashboxEntry.objects.filter(market_id__in=self.market_ids(request), entry_type=CashboxEntryType.DEPOSIT)
            .select_related("market", "created_by")
            .order_by("-id")
        )
        paginator = DefaultPagination()
        page = paginator.paginate_queryset(entries, request, view=self)
        response = paginator.get_paginated_response([
            {"public_id": str(e.public_id), "created_at": e.created_at.isoformat(),
             "business_date": e.business_date.isoformat(), "amount_tiyin": -e.amount_tiyin,
             "market_name": e.market.name, "note": e.note,
             "actor_name": e.created_by.full_name if e.created_by_id else "Tizim"}
            for e in page
        ])
        response.data["balance_tiyin"] = CashboxEntry.objects.filter(
            market_id__in=self.market_ids(request)
        ).aggregate(t=Sum("amount_tiyin"))["t"] or 0
        return response

    def post(self, request):
        serializer = DepositSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        market = _resolve_market(self, request, data.get("market"))
        entry = services.create_deposit(
            market=market, actor=request.user, amount_tiyin=data["amount_tiyin"],
            document_reference=data["document_reference"], reason=data.get("note", ""),
            idempotency_key=data["idempotency_key"], deposited_on=data.get("deposited_on"),
            recipient=data["recipient"],
        )
        entry = CashboxEntry.objects.select_related("market", "handover", "created_by").get(pk=entry.pk)
        entry.balance_after = CashboxEntry.objects.filter(market=market, id__lte=entry.id).aggregate(
            t=Sum("amount_tiyin"))["t"] or 0
        return Response(_ledger_row(entry), status=201)


# ================================================================ pattachilar
class CashierCollectorsView(CashierView):
    """
    GET /api/v1/cashier/collectors/ — kassir bozorlaridagi pattachilar va
    topshirish holati. `q` — ism bo'yicha qidiruv.
    """

    def get(self, request):
        from apps.reports import metrics

        market_ids = self.market_ids(request)
        ids = set(
            CollectorAssignment.objects.active().filter(sector__market_id__in=market_ids)
            .values_list("collector_id", flat=True)
        )
        ids |= set(
            PlaceCollectorAssignment.objects.active().filter(market_place__sector__market_id__in=market_ids)
            .values_list("collector_id", flat=True)
        )
        ids |= set(CashHandover.objects.filter(market_id__in=market_ids).values_list("collector_id", flat=True))
        users = User.objects.filter(id__in=ids)
        q = (request.query_params.get("q") or "").strip()
        if q:
            users = users.filter(full_name__icontains=q)
        users = list(users.order_by("full_name"))
        today = business_today()
        stats = {
            r["collector_id"]: r
            for r in CashHandover.objects.filter(market_id__in=market_ids, collector_id__in=[u.id for u in users])
            .values("collector_id")
            .annotate(
                today_confirmed=Sum("amount_tiyin", filter=Q(status=HandoverStatus.CONFIRMED, confirmed_at__date=today)),
                pending_t=Sum("amount_tiyin", filter=Q(status=HandoverStatus.PENDING)),
                pending_n=Count("id", filter=Q(status=HandoverStatus.PENDING)),
                disputed_t=Sum("amount_tiyin", filter=Q(status=HandoverStatus.DISPUTED)),
                disputed_n=Count("id", filter=Q(status=HandoverStatus.DISPUTED)),
                last_at=Max("created_at"),
                total_n=Count("id"),
            )
        }
        balances = metrics.collector_cash_balances([u.id for u in users], market_ids)
        rows = []
        for user in users:
            s = stats.get(user.id, {})
            rows.append({
                "public_id": str(user.public_id),
                "full_name": user.full_name,
                "phone_masked": _mask_phone(user.phone_normalized),
                "status": user.status,
                "today_handed_over_tiyin": s.get("today_confirmed") or 0,
                "pending_tiyin": s.get("pending_t") or 0,
                "pending_count": s.get("pending_n") or 0,
                "disputed_tiyin": s.get("disputed_t") or 0,
                "disputed_count": s.get("disputed_n") or 0,
                "handover_count": s.get("total_n") or 0,
                "last_handover_at": s["last_at"].isoformat() if s.get("last_at") else None,
                "cash_in_hand_tiyin": balances.get(user.id, {}).get("in_hand_tiyin"),
            })
        return Response({"count": len(rows), "results": rows})


# ================================================================ nizolar
class CashierDisputesView(CashierView):
    """
    GET /api/v1/cashier/disputes/ — `state` = open (sukut) | resolved | all.
    Nizo — kassir sanagan summa e'londan farq qilgan topshiriq.
    """

    def get(self, request):
        queryset = self.handovers(request).filter(disputed_at__isnull=False).select_related("resolved_by")
        state = (request.query_params.get("state") or "open").lower()
        if state == "open":
            queryset = queryset.filter(status=HandoverStatus.DISPUTED)
        elif state == "resolved":
            queryset = queryset.exclude(status=HandoverStatus.DISPUTED)
        elif state != "all":
            raise ValidationError("state: open | resolved | all.")
        paginator = DefaultPagination()
        page = paginator.paginate_queryset(queryset.order_by("-disputed_at"), request, view=self)
        rows = []
        for h in page:
            reason, _, text = (h.dispute_note or "").partition("] ")
            rows.append({
                **_row(h),
                "difference_tiyin": (h.counted_amount_tiyin or 0) - h.amount_tiyin,
                "reason_code": reason.lstrip("[") if text else None,
                "reason_text": text or h.dispute_note,
                "resolution_note": h.resolution_note or None,
                "resolved_by_name": h.resolved_by.full_name if h.resolved_by_id else None,
            })
        return paginator.get_paginated_response(rows)


# ================================================================ kun yopish
class DayCloseSerializer(serializers.Serializer):
    acknowledge_open = serializers.BooleanField(required=False, default=False)
    note = serializers.CharField(required=False, allow_blank=True, max_length=300)
    market = serializers.CharField(required=False, allow_blank=True)


class CashierDayCloseView(CashierView):
    """
    GET  /api/v1/cashier/day-close/?market= — bugungi hisobot + yopilganmi + oxirgi yopishlar
    POST /api/v1/cashier/day-close/ — {acknowledge_open, note?, market?}
    """

    @property
    def permission_classes(self):
        if self.request.method == "POST":
            return [IsCashier, RequirePermission, WebPanelOnly]
        return [IsCashier, RequirePermission]

    required_permission = Permission.CASHBOX_VIEW

    def get(self, request):
        market = _resolve_market(self, request, request.query_params.get("market"))
        today = business_today()
        closed = CashierDayClose.objects.filter(cashier=request.user, market=market, business_date=today).first()
        recent = CashierDayClose.objects.filter(cashier=request.user, market_id__in=self.market_ids(request)) \
            .select_related("market")[:14]
        return Response({
            "summary": day_summary(market=market, cashier=request.user, day=today),
            "closed": day_close_row(closed) if closed else None,
            "history": [day_close_row(r) for r in recent],
        })

    def post(self, request):
        serializer = DayCloseSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        market = _resolve_market(self, request, data.get("market"))
        record = close_day(market=market, cashier=request.user,
                           acknowledge_open=data["acknowledge_open"], note=data.get("note", ""))
        return Response(day_close_row(CashierDayClose.objects.select_related("market").get(pk=record.pk)), status=201)


# ================================================================ profil
class CashierProfileView(CashierView):
    """GET /api/v1/cashier/profile/ — kassirning o'z profili, qamrovi va sessiyalari."""

    def get(self, request):
        user = request.user
        now = timezone.now()
        sessions = AdminSession.objects.filter(user=user, revoked_at__isnull=True, expires_at__gt=now) \
            .order_by("-last_used_at", "-created_at")[:20]
        last_audit = AuditLog.objects.filter(actor_user_id=user.id).aggregate(t=Max("created_at"))["t"]
        last_session = max((s.last_used_at for s in sessions if s.last_used_at), default=None)
        last_activity = max([t for t in (last_audit, last_session) if t], default=None)
        markets = Market.objects.filter(id__in=self.market_ids(request)).select_related("organization")
        return Response({
            "public_id": str(user.public_id),
            "full_name": user.full_name,
            "phone": user.phone_normalized,
            "status": user.status,
            "telegram_linked": user.is_telegram_linked,
            "roles": sorted(request.access.roles),
            "markets": [{"public_id": str(m.public_id), "name": m.name, "code": m.code,
                         "organization_name": m.organization.name} for m in markets],
            "sessions": [
                {"created_at": s.created_at.isoformat(),
                 "last_used_at": s.last_used_at.isoformat() if s.last_used_at else None,
                 "expires_at": s.expires_at.isoformat(), "ip_address": s.ip_address,
                 "user_agent": (s.user_agent or "")[:120]}
                for s in sessions
            ],
            "last_activity_at": last_activity.isoformat() if last_activity else None,
        })


# ================================================================ dashboard qo'shimchalari
def dashboard_extras(market_ids: list[int]) -> dict:
    """Mavjud dashboard javobiga QO'SHILADIGAN maydonlar (Mini App/Bot uchun ortiqcha, zararsiz)."""
    today = business_today()
    deposited = CashboxEntry.objects.filter(
        market_id__in=market_ids, business_date=today, entry_type=CashboxEntryType.DEPOSIT
    ).aggregate(t=Sum("amount_tiyin"))["t"] or 0
    handovers = CashHandover.objects.with_related().filter(market_id__in=market_ids)
    oldest = handovers.filter(status=HandoverStatus.PENDING).order_by("created_at").values_list(
        "created_at", flat=True).first()
    return {
        "deposited_today_tiyin": -deposited,
        "recent_confirmed": [_row(h) for h in handovers.filter(status=HandoverStatus.CONFIRMED).order_by("-confirmed_at")[:5]],
        "recent_disputes": [_row(h) for h in handovers.filter(disputed_at__isnull=False).order_by("-disputed_at")[:5]],
        "oldest_pending_at": oldest.isoformat() if oldest else None,
        "stale_pending_count": handovers.filter(
            status=HandoverStatus.PENDING, created_at__lt=timezone.now() - timedelta(hours=24)
        ).count(),
    }
