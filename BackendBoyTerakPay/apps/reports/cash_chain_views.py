"""
Admin panel — pattachi 360°, naqd zanjiri va topshiriq boshqaruvi.

Ruxsatlar:
  * profil/tashrif/biriktirmalar — `report.view`;
  * naqd raqamlari (ledger, yig'im, board) — `cashbox.view` (SECTOR_MANAGER ko'rmaydi);
  * topshiriqni qabul qilish/nizo — `handover.confirm` (kassir vazifasi);
  * kutilayotgan topshiriqni bekor qilish — `cash.dispute_resolve`.

Qamrovdan tashqari obyekt — 404. Yozuv amallari mavjud domen servislari
orqali (ular auditga yozadi) — bu yerda moliyaviy mantiq takrorlanmaydi.
"""

from __future__ import annotations

from datetime import timedelta

from django.db.models import Q
from rest_framework.response import Response

from apps.audit.models import AuditLog
from apps.cashbox import services as cashbox_services
from apps.cashbox.models import CashHandover
from apps.collectors.models import CollectorAssignment
from apps.payments.constants import PaymentMethod
from apps.payments.models import Payment
from apps.reports import cash_chain
from apps.reports.analytics.common import paginate_list
from apps.reports.analytics.people import _collector_or_404
from apps.reports.analytics_views import csv_response
from apps.reports.periods import _parse_date
from apps.reports.scope import build_admin_scope, scope_from_request
from apps.roles.constants import Permission
from core.admin_views import AdminAPIView
from core.dates import business_today
from core.exceptions import NotFoundError, PermissionDeniedError, ValidationError
from core.money import require_tiyin
from core.pagination import DefaultPagination

EXPORT_LIMIT = 10_000


def wants_csv(request) -> bool:
    # `?format=` DRF render tanlovi uchun band — eksport alohida parametrda.
    return request.query_params.get("export") == "csv"


def _require_cash(request) -> None:
    if not request.access.has_permission(Permission.CASHBOX_VIEW):
        raise PermissionDeniedError("Naqd ma'lumotlari uchun cashbox.view ruxsati kerak.")


def _date_range(params, *, default_days: int = 30):
    today = business_today()
    date_to = _parse_date(params.get("date_to"), "date_to") or today
    date_from = _parse_date(params.get("date_from"), "date_from") or date_to - timedelta(days=default_days - 1)
    if date_from > date_to:
        raise ValidationError("date_from date_to dan keyin bo'lolmaydi.")
    if (date_to - date_from).days > cash_chain.LEDGER_MAX_DAYS:
        raise ValidationError(f"Oraliq {cash_chain.LEDGER_MAX_DAYS} kundan oshmasin.")
    return date_from, date_to


# ================================================================ pattachi
class CollectorOverviewView(AdminAPIView):
    """GET admin/collectors/<uuid>/overview/"""

    required_permission = Permission.REPORT_VIEW

    def get(self, request, public_id):
        scope = scope_from_request(request)
        user, portfolio = _collector_or_404(scope, public_id)
        data = cash_chain.collector_overview(user, portfolio, scope)
        if not request.access.has_permission(Permission.CASHBOX_VIEW):
            for key in ("in_hand_tiyin", "handed_over_today_tiyin", "handed_over_total_tiyin",
                        "pending_handover_tiyin", "collected_today_tiyin", "collected_week_tiyin",
                        "collected_month_tiyin", "today_remaining_tiyin"):
                data["kpis"][key] = None
        return Response(data)


class CollectorLedgerView(AdminAPIView):
    """GET admin/collectors/<uuid>/cash-ledger/?date_from&date_to[&export=csv]"""

    required_permission = Permission.REPORT_VIEW

    def get(self, request, public_id):
        _require_cash(request)
        scope = scope_from_request(request)
        user, _ = _collector_or_404(scope, public_id)
        date_from = _parse_date(request.query_params.get("date_from"), "date_from")
        date_to = _parse_date(request.query_params.get("date_to"), "date_to")
        data = cash_chain.collector_ledger(user.id, scope.market_ids, date_from=date_from, date_to=date_to)
        if wants_csv(request):
            return csv_response(
                f"ledger-{user.phone_normalized[-4:]}.csv",
                ["Vaqt", "Hodisa", "Yo'nalish", "Summa (tiyin)", "Ta'sir (tiyin)", "Qoldiq (tiyin)", "Sotuvchi", "Joy", "Manba", "Izoh"],
                ([r["at"], r["type"], r["direction"], r["amount_tiyin"], r["effect_tiyin"], r["balance_after_tiyin"],
                  r.get("seller") or "", r.get("shop") or "", r.get("reference") or r["source_public_id"], r["note"]]
                 for r in reversed(data["rows"])),
            )
        page = paginate_list(request, data.pop("rows"), default_size=50, max_size=500)
        return Response({**data, **page})


class CollectorCashCollectedView(AdminAPIView):
    """
    GET admin/collectors/<uuid>/cash-collected/ — pattachi shaxsan qabul qilgan naqd.

    Har to'lov qaysi qarz kunlariga taqsimlangani bilan (FIFO izi).
    """

    required_permission = Permission.PAYMENT_VIEW

    def get(self, request, public_id):
        _require_cash(request)
        scope = scope_from_request(request)
        user, _ = _collector_or_404(scope, public_id)
        params = request.query_params
        qs = Payment.objects.filter(
            collected_by=user, method=PaymentMethod.CASH, market_id__in=sorted(scope.market_ids)
        ).select_related("tenant", "market_place__sector__market")
        if params.get("status"):
            qs = qs.filter(status=params["status"].upper())
        if params.get("sector"):
            qs = qs.filter(market_place__sector_id=params["sector"])
        if params.get("market"):
            qs = qs.filter(market_id=params["market"])
        if params.get("seller"):
            qs = qs.filter(tenant_id=params["seller"])
        if params.get("q"):
            qs = qs.filter(Q(market_place__code__icontains=params["q"]) | Q(tenant__display_name__icontains=params["q"]))
        for key, lookup in (("amount_min", "amount_tiyin__gte"), ("amount_max", "amount_tiyin__lte")):
            if params.get(key):
                try:
                    qs = qs.filter(**{lookup: int(params[key])})
                except ValueError as exc:
                    raise ValidationError(f"{key} butun tiyinda bo'lishi kerak.") from exc
        date_from = _parse_date(params.get("date_from"), "date_from")
        date_to = _parse_date(params.get("date_to"), "date_to")
        if date_from:
            qs = qs.filter(business_date__gte=date_from)
        if date_to:
            qs = qs.filter(business_date__lte=date_to)
        qs = qs.order_by("-confirmed_at", "-created_at")

        def row(p, allocations):
            return {
                "public_id": str(p.public_id),
                "confirmed_at": p.confirmed_at.isoformat() if p.confirmed_at else None,
                "business_date": p.business_date.isoformat(),
                "seller": p.tenant.name if p.tenant_id else None,
                "shop": p.market_place.code if p.market_place_id else None,
                "sector": p.market_place.sector.code if p.market_place_id else None,
                "market": p.market_place.sector.market.name if p.market_place_id else None,
                "amount_tiyin": p.amount_tiyin,
                "status": p.status,
                "source": p.source,
                "allocations": allocations.get(p.id, []),
                "allocated_tiyin": sum(a["amount_tiyin"] for a in allocations.get(p.id, [])),
            }

        def allocations_for(payments):
            from apps.payments.models import PaymentAllocation

            grouped: dict[int, list] = {}
            for a in PaymentAllocation.objects.filter(payment__in=payments).order_by("billing_date_snapshot"):
                grouped.setdefault(a.payment_id, []).append(
                    {"billing_date": a.billing_date_snapshot.isoformat(), "amount_tiyin": a.amount_tiyin}
                )
            return grouped

        if wants_csv(request):
            items = list(qs[:EXPORT_LIMIT])
            allocs = allocations_for(items)
            return csv_response(
                "pattachi-naqd.csv",
                ["Vaqt", "Sotuvchi", "Joy", "Sektor", "Summa (tiyin)", "Holat", "Manba", "Qarz kunlari", "To'lov ID"],
                ([r["confirmed_at"], r["seller"], r["shop"], r["sector"], r["amount_tiyin"], r["status"], r["source"],
                  " ".join(a["billing_date"] for a in r["allocations"]), r["public_id"]]
                 for r in (row(p, allocs) for p in items)),
            )
        paginator = DefaultPagination()
        page = paginator.paginate_queryset(qs, request, view=self)
        allocs = allocations_for(page)
        return paginator.get_paginated_response([row(p, allocs) for p in page])


class CollectorVisitsView(AdminAPIView):
    """GET admin/collectors/<uuid>/visits/?date=&date_from&date_to&result"""

    required_permission = Permission.REPORT_VIEW

    def get(self, request, public_id):
        scope = scope_from_request(request)
        user, portfolio = _collector_or_404(scope, public_id)
        return Response(cash_chain.collector_visits(user, portfolio, request.query_params))


class CollectorAssignmentListView(AdminAPIView):
    """GET admin/collectors/<uuid>/assignments/list/ — biriktirmalar tarixi."""

    required_permission = Permission.REPORT_VIEW

    def get(self, request, public_id):
        scope = scope_from_request(request)
        user, _ = _collector_or_404(scope, public_id)
        reasons = {
            str(row.after.get("sector") if row.after else "") or str((row.before or {}).get("sector")): row
            for row in AuditLog.objects.filter(entity_type="User", entity_id=str(user.id),
                                               action__in=["COLLECTOR_ASSIGNED", "COLLECTOR_UNASSIGNED"]).order_by("created_at")
        }
        rows = []
        for a in CollectorAssignment.objects.filter(collector=user).select_related("sector__market", "assigned_by").order_by("-valid_from"):
            log = reasons.get(a.sector.code)
            rows.append({
                "id": a.id,
                "sector_id": a.sector_id,
                "sector": a.sector.code,
                "sector_name": a.sector.name,
                "market": a.sector.market.name,
                "status": a.status,
                "valid_from": a.valid_from.isoformat() if a.valid_from else None,
                "valid_to": a.valid_to.isoformat() if a.valid_to else None,
                "assigned_by": a.assigned_by.full_name if a.assigned_by_id else None,
                "revoke_reason": (log.metadata or {}).get("reason") if log and a.status != "ACTIVE" else None,
                "in_scope": a.sector_id in scope.sector_ids,
            })
        return Response({"results": rows})


# ================================================================ topshiriq amallari
def _handover_in_scope(request, public_id) -> CashHandover:
    handover = CashHandover.objects.select_related("market", "collector", "cashier").filter(public_id=public_id).first()
    if handover is None or handover.market_id not in build_admin_scope(request.access).market_ids:
        raise NotFoundError("Topshiriq topilmadi.")
    return handover


#: Audit yozuvi qaysi kanaldan kelgani (`metadata.channel`, core/context.py).
AUDIT_CHANNELS = ("admin", "miniapp", "telegram_bot", "provider", "system", "django_admin")


def _amount(value, field="counted_amount_tiyin") -> int:
    if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        raise ValidationError(f"{field} manfiy bo'lmagan butun tiyin bo'lishi kerak.")
    return require_tiyin(value, field=field, allow_zero=True)


class HandoverAcceptView(AdminAPIView):
    """
    POST admin/handovers/<uuid>/accept/ — {confirmation: raqam}

    Kassir vazifasi: pul sanab qabul qilindi → kassa jurnaliga kirim, pattachi
    qoldig'i kamayadi. Summa farq qilsa — `dispute/` ishlatiladi.
    """

    required_permission = Permission.HANDOVER_CONFIRM

    def post(self, request, public_id):
        from apps.reports.admin_operations import _handover_row

        handover = _handover_in_scope(request, public_id)
        if request.data.get("confirmation") != handover.reference:
            raise ValidationError("Tasdiqlash qiymati topshiriq raqamiga mos emas.")
        cashbox_services.confirm_handover(handover, cashier=request.user)
        return Response(_handover_row(CashHandover.objects.with_related().get(pk=handover.pk)))


class HandoverDisputeView(AdminAPIView):
    """POST admin/handovers/<uuid>/dispute/ — {counted_amount_tiyin, note}"""

    required_permission = Permission.HANDOVER_CONFIRM

    def post(self, request, public_id):
        from apps.reports.admin_operations import _handover_row

        handover = _handover_in_scope(request, public_id)
        cashbox_services.dispute_handover(
            handover, cashier=request.user,
            counted_amount_tiyin=_amount(request.data.get("counted_amount_tiyin")),
            note=request.data.get("note", ""),
        )
        return Response(_handover_row(CashHandover.objects.with_related().get(pk=handover.pk)))


class HandoverCancelView(AdminAPIView):
    """POST admin/handovers/<uuid>/cancel/ — {reason, confirmation} — faqat PENDING."""

    required_permission = Permission.CASH_DISPUTE_RESOLVE

    def post(self, request, public_id):
        from apps.reports.admin_operations import _handover_row

        handover = _handover_in_scope(request, public_id)
        if request.data.get("confirmation") != handover.reference:
            raise ValidationError("Tasdiqlash qiymati topshiriq raqamiga mos emas.")
        cashbox_services.cancel_handover(handover, actor=request.user, reason=request.data.get("reason", ""))
        return Response(_handover_row(CashHandover.objects.with_related().get(pk=handover.pk)))


# ================================================================ naqd zanjiri
class CashChainBoardView(AdminAPIView):
    """GET admin/cash-chain/board/?date_from&date_to (sukut: bugun)"""

    required_permission = Permission.CASHBOX_VIEW

    def get(self, request):
        date_from, date_to = _date_range(request.query_params, default_days=1)
        return Response(cash_chain.board(scope_from_request(request), date_from, date_to))


class CashChainLedgerView(AdminAPIView):
    """GET admin/cash-chain/ledger/?date_from&date_to&type&collector&cashier&q[&export=csv]"""

    required_permission = Permission.CASHBOX_VIEW

    def get(self, request):
        date_from, date_to = _date_range(request.query_params, default_days=7)
        rows = cash_chain.global_ledger(scope_from_request(request), date_from, date_to, request.query_params)
        if wants_csv(request):
            return csv_response(
                f"naqd-zanjiri-{date_from}-{date_to}.csv",
                ["Vaqt", "Hodisa", "Yo'nalish", "Summa (tiyin)", "Sotuvchi", "Pattachi", "Kassir", "Joy", "Raqam", "Holat"],
                ([r["at"], r["type"], r["direction"], r["amount_tiyin"], r.get("seller") or "", r.get("collector") or "",
                  r.get("cashier") or "", r.get("shop") or "", r.get("reference") or "", r["status"]] for r in rows[:EXPORT_LIMIT]),
            )
        return Response({**paginate_list(request, rows, default_size=50, max_size=200),
                         "date_from": date_from.isoformat(), "date_to": date_to.isoformat(),
                         "types": list(cash_chain.LEDGER_TYPES)})


# ================================================================ foydalanuvchi auditi
class UserAuditView(AdminAPIView):
    """
    GET admin/users/<uuid>/audit/ — shaxsga bog'liq BARCHA hodisalar.

    Uch manba: hisob obyekti sifatida (rol, bloklash), aktor sifatida (u nima
    qildi) va uning pul yozuvlari (pattachi topshiriqlari, naqd e'lonlari).
    """

    required_permission = Permission.AUDIT_VIEW

    def get(self, request, public_id):
        from apps.cash.models import CashDeclaration
        from apps.users.views_admin import _visible_users
        from apps.users.serializers import AuditLogSerializer

        user = _visible_users(request.access).filter(public_id=public_id).first()
        if user is None:
            raise NotFoundError("Foydalanuvchi topilmadi.")
        handover_ids = [str(i) for i in CashHandover.objects.filter(Q(collector=user) | Q(cashier=user)).values_list("id", flat=True)]
        declaration_ids = [str(i) for i in CashDeclaration.objects.filter(collector=user).values_list("id", flat=True)]
        qs = AuditLog.objects.filter(
            Q(entity_type="User", entity_id=str(user.id))
            | Q(actor_user_id=user.id)
            | Q(entity_type="CashHandover", entity_id__in=handover_ids)
            | Q(entity_type="CashDeclaration", entity_id__in=declaration_ids)
        )
        if not (request.access.roles & {"OWNER", "SUPER_ADMIN", "AUDITOR"}):
            # Bir odam boshqa bozorda ham ishlasa, o'sha bozor izlari ko'rinmaydi.
            from apps.reports.views import _scoped_audit

            qs = _scoped_audit(qs, request.access)
        channel = (request.query_params.get("channel") or "").strip()
        if channel in AUDIT_CHANNELS:
            qs = qs.filter(metadata__channel=channel)
        category = request.query_params.get("category")
        if category == "money":
            qs = qs.filter(entity_type__in=["CashHandover", "CashDeclaration", "Payment", "CashboxEntry"])
        elif category == "access":
            qs = qs.filter(action__in=["ADMIN_LOGIN_OK", "ADMIN_LOGIN_FAILED", "ADMIN_LOGOUT", "ADMIN_SESSION_REVOKED",
                                       "ACCESS_DENIED_SUSPENDED", "MINI_APP_AUTH_OK", "TELEGRAM_LINKED", "TELEGRAM_UNLINKED"])
        elif category == "roles":
            qs = qs.filter(action__in=["ROLE_GRANTED", "ROLE_REVOKED", "COLLECTOR_ASSIGNED", "COLLECTOR_UNASSIGNED",
                                       "USER_SUSPENDED", "USER_REACTIVATED", "CASHIER_CREATED", "COLLECTOR_CREATED", "SELLER_CREATED"])
        paginator = DefaultPagination()
        page = paginator.paginate_queryset(qs.order_by("-created_at"), request, view=self)
        return paginator.get_paginated_response(list(AuditLogSerializer(page, many=True).data))
