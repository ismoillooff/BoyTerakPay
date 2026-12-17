"""Admin dashboard va audit ko'rinishi."""

from __future__ import annotations

from datetime import datetime

from django.db.models import Q
from rest_framework.response import Response

from core.admin_views import AdminAPIView

from apps.audit.models import AuditLog
from apps.reports import selectors
from apps.roles.constants import Permission, Role
from apps.roles.permissions import RequirePermission
from apps.users.serializers import AuditLogSerializer
from core.exceptions import ValidationError
from core.pagination import DefaultPagination


def _parse_date(value, field):
    if not value:
        return None
    try:
        return datetime.strptime(value, "%Y-%m-%d").date()
    except ValueError as exc:
        raise ValidationError(f"{field} formati noto'g'ri (YYYY-MM-DD).") from exc


class DashboardView(AdminAPIView):
    """GET /api/v1/admin/dashboard/"""

    permission_classes = [RequirePermission]
    required_permission = Permission.REPORT_VIEW

    def get(self, request):
        return Response(
            selectors.dashboard(
                request.access,
                as_of=_parse_date(request.query_params.get("as_of"), "as_of"),
            )
        )


class StructureView(AdminAPIView):
    """GET /api/v1/admin/structure/ — formalar uchun bozor/sektor/savdo joyi."""

    permission_classes = [RequirePermission]
    required_permission = Permission.STRUCTURE_VIEW

    def get(self, request):
        return Response({"markets": selectors.structure_tree(request.access)})


class AuditLogView(AdminAPIView):
    """
    GET /api/v1/admin/audit/

    Jurnal faqat O'QILADI. Telefon raqamlari yozuv paytida niqoblangan.
    """

    permission_classes = [RequirePermission]
    required_permission = Permission.AUDIT_VIEW

    def get(self, request):
        queryset = AuditLog.objects.all()
        queryset = _scoped_audit(
            queryset,
            request.access,
            include_system=bool(
                request.access.roles & {Role.OWNER, Role.SUPER_ADMIN, Role.AUDITOR}
            ),
        )
        params = request.query_params

        if params.get("action"):
            queryset = queryset.filter(action=params["action"].upper())
        if params.get("outcome"):
            queryset = queryset.filter(outcome=params["outcome"].upper())
        if params.get("entity_type"):
            queryset = queryset.filter(entity_type=params["entity_type"])
        if params.get("entity_id"):
            queryset = queryset.filter(entity_id=params["entity_id"])
        if params.get("search"):
            queryset = queryset.filter(actor_label__icontains=params["search"])
        if params.get("channel"):
            from apps.reports.cash_chain_views import AUDIT_CHANNELS

            if params["channel"] not in AUDIT_CHANNELS:
                raise ValidationError("Noma'lum kanal.")
            queryset = queryset.filter(metadata__channel=params["channel"])

        date_from = _parse_date(params.get("date_from"), "date_from")
        date_to = _parse_date(params.get("date_to"), "date_to")
        if date_from:
            queryset = queryset.filter(created_at__date__gte=date_from)
        if date_to:
            queryset = queryset.filter(created_at__date__lte=date_to)

        paginator = DefaultPagination()
        page = paginator.paginate_queryset(queryset.order_by("-created_at"), request, view=self)
        rows = list(AuditLogSerializer(page, many=True).data)
        _attach_entity_links(rows, request.access)
        return paginator.get_paginated_response(rows)

    def filtered(self, request):
        """Eksport bilan bir xil filtr — ro'yxat va CSV hech qachon farq qilmasin."""
        queryset = _scoped_audit(
            AuditLog.objects.all(), request.access,
            include_system=bool(request.access.roles & {Role.OWNER, Role.SUPER_ADMIN, Role.AUDITOR}),
        )
        params = request.query_params
        for key, lookup in (("action", "action"), ("outcome", "outcome")):
            if params.get(key):
                queryset = queryset.filter(**{lookup: params[key].upper()})
        if params.get("entity_type"):
            queryset = queryset.filter(entity_type=params["entity_type"])
        if params.get("search"):
            queryset = queryset.filter(actor_label__icontains=params["search"])
        if params.get("channel"):
            from apps.reports.cash_chain_views import AUDIT_CHANNELS

            if params["channel"] not in AUDIT_CHANNELS:
                raise ValidationError("Noma'lum kanal.")
            queryset = queryset.filter(metadata__channel=params["channel"])
        date_from = _parse_date(params.get("date_from"), "date_from")
        date_to = _parse_date(params.get("date_to"), "date_to")
        if date_from:
            queryset = queryset.filter(created_at__date__gte=date_from)
        if date_to:
            queryset = queryset.filter(created_at__date__lte=date_to)
        return queryset.order_by("-created_at")


class AuditMetaView(AdminAPIView):
    """GET /api/v1/admin/audit/meta/ — hodisa turlari lug'ati (filtr uchun)."""

    permission_classes = [RequirePermission]
    required_permission = Permission.AUDIT_VIEW

    def get(self, request):
        from apps.audit.constants import AuditAction

        entity_types = sorted(
            _scoped_audit(AuditLog.objects.all(), request.access,
                          include_system=bool(request.access.roles & {Role.OWNER, Role.SUPER_ADMIN, Role.AUDITOR}))
            .exclude(entity_type="").values_list("entity_type", flat=True).distinct()[:100]
        )
        return Response({
            "actions": [{"value": value, "label": label} for value, label in AuditAction.choices],
            "entity_types": entity_types,
        })


class AuditExportView(AuditLogView):
    """
    GET /api/v1/admin/audit/export.csv — joriy filtr bilan, eng ko'pi 5000 qator.

    Cheklov ataylab: jurnal cheksiz o'sadi va to'liq eksport bitta so'rovda
    serverni band qilardi. Katta davr kerak bo'lsa — sana oralig'i bilan bo'laklab.
    """

    MAX_ROWS = 5000

    def get(self, request):
        from django.utils import timezone

        from apps.reports.analytics_views import csv_response

        rows = self.filtered(request)[: self.MAX_ROWS]
        return csv_response(
            f"audit-{timezone.localdate().isoformat()}.csv",
            ["Vaqt", "Hodisa", "Natija", "Kim", "Rol", "Obyekt", "Obyekt ID", "IP", "So'rov ID", "Metama'lumot"],
            ([r.created_at.isoformat(), r.action, r.outcome, r.actor_label, r.actor_role, r.entity_type,
              r.entity_id, r.ip_address or "", r.request_id, r.metadata] for r in rows),
        )


def _scoped_audit(queryset, access, *, include_system=False):
    """
    Market admin boshqa bozor entity/audit izlarini ko'rmaydi.

    ID ro'yxatlari Python'ga yuklanmaydi — har bir entity turi uchun
    SUBQUERY ishlatiladi. Oldingi yondashuv (barcha ID'larni `IN [...]`
    ga yozish) jadvallar o'sgan sari sekinlashardi va SQLite'ning bog'langan
    o'zgaruvchilar chegarasiga urilib yiqilardi.
    """
    from django.db.models import CharField
    from django.db.models.functions import Cast

    from apps.billing.models import DailyCharge
    from apps.cash.models import CashDeclaration
    from apps.cashbox.models import CashHandover, CashboxEntry
    from apps.collectors.models import CollectorIssue
    from apps.contracts.models import RentalContract
    from apps.payments.models import Payment
    from apps.qr_payments.models import PaymentSession
    from apps.reports.scope import build_admin_scope
    from apps.support.models import SupportTicket
    from apps.users.models import User

    scope = build_admin_scope(access)
    market_ids, sector_ids = sorted(scope.market_ids), sorted(scope.sector_ids)
    sectored = lambda path: Q(**{f"{path}__in": sector_ids})  # noqa: E731
    mapping = {
        "Payment": Payment.objects.filter(scope.entity_q("market_id", "market_place__sector_id")),
        "CashDeclaration": CashDeclaration.objects.filter(scope.entity_q("market_id", "market_place__sector_id")),
        "CashHandover": CashHandover.objects.filter(market_id__in=market_ids),
        "CashboxEntry": CashboxEntry.objects.filter(market_id__in=market_ids),
        "PaymentSession": PaymentSession.objects.filter(scope.entity_q("market_id", "market_place__sector_id")),
        "SupportTicket": SupportTicket.objects.filter(scope.entity_q("tenant__market_id", "market_place__sector_id")),
        "CollectorIssue": CollectorIssue.objects.filter(scope.entity_q("market_id", "sector_id")),
        "DailyCharge": DailyCharge.objects.filter(sectored("market_place__sector_id")),
        "RentalContract": RentalContract.objects.filter(sectored("market_place__sector_id")),
        "User": User.objects.filter(
            Q(tenants__market_id__in=market_ids)
            | Q(tenants__contracts__market_place__sector_id__in=sector_ids)
            | Q(role_assignments__market_id__in=market_ids)
            | Q(role_assignments__sector_id__in=sector_ids)
        ),
    }
    allowed = Q(pk__in=[])
    for entity_type, model_qs in mapping.items():
        ids = model_qs.annotate(_sid=Cast("id", CharField())).values("_sid")
        allowed |= Q(entity_type=entity_type, entity_id__in=ids)
    if include_system:
        # TelegramUser kabi pre-auth hodisalari hali tashkilotga bog'lanmagan.
        # Ular faqat organization-level read-only rollarga ko'rinadi.
        allowed |= Q(entity_type__in=["", "TelegramUser"])
    return queryset.filter(allowed)


def _attach_entity_links(rows, access):
    """Public UUID bilan xavfsiz deep-link; ichki PK URLga chiqmaydi.

    Har bir entity turi uchun BITTA so'rov (qator boshiga so'rov yo'q).
    """
    from apps.cash.models import CashDeclaration
    from apps.cashbox.models import CashHandover, CashboxEntry
    from apps.collectors.models import CollectorIssue
    from apps.payments.models import Payment
    from apps.qr_payments.models import PaymentSession
    from apps.support.models import SupportTicket

    mapping = {
        "Payment": (Payment, "/payments/"), "CashDeclaration": (CashDeclaration, "/cash/"),
        "CashHandover": (CashHandover, "/handovers/"), "CashboxEntry": (CashboxEntry, "/cashbox/"),
        "PaymentSession": (PaymentSession, "/qr/"), "SupportTicket": (SupportTicket, "/support/"),
        "CollectorIssue": (CollectorIssue, "/issues/"),
    }
    wanted: dict[str, set[int]] = {}
    for row in rows:
        if row["entity_type"] in mapping and str(row["entity_id"]).isdigit():
            wanted.setdefault(row["entity_type"], set()).add(int(row["entity_id"]))
    resolved: dict[tuple[str, str], str] = {}
    for entity_type, ids in wanted.items():
        model, prefix = mapping[entity_type]
        for pk, public_id in model.objects.filter(pk__in=ids).values_list("pk", "public_id"):
            resolved[(entity_type, str(pk))] = f"{prefix}{public_id}"
    for row in rows:
        link = resolved.get((row["entity_type"], str(row["entity_id"])))
        if link:
            row["entity_link"] = link
