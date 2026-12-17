"""
Admin Panel 2.0 analitika API — /api/v1/admin/analytics/…

View'lar YUPQA: qamrov (`scope_from_request`), davr (`resolve_period`) va
ruxsat shu yerda; hisob-kitob `apps.reports.analytics` va `metrics` da.
Barchasi faqat O'QIYDI.
"""

from __future__ import annotations

import csv
import uuid
from decimal import Decimal

from django.http import HttpResponse
from django.utils import timezone
from rest_framework.response import Response

from apps.notifications.models import Notification
from apps.reports.analytics import domains, finance, overview, people
from apps.reports.analytics.common import iso, paginate_list, sort_rows
from apps.reports.periods import resolve_period
from apps.reports.scope import scope_from_request
from apps.roles.constants import Permission
from core.admin_views import AdminAPIView
from core.exceptions import NotFoundError, ValidationError

_CSV_FORMULA_PREFIXES = ("=", "+", "-", "@", "\t", "\r")

COLLECTOR_CASH_FIELDS = (
    "cash_collected_tiyin", "cash_payment_count", "cash_in_hand_tiyin",
    "pending_handover_tiyin", "pending_handover_count", "available_to_hand_over_tiyin",
)


def csv_safe(value) -> str:
    """
    Spreadsheet formula injection himoyasi (=, +, -, @, tab, CR).

    Sonlar (tiyin summalari) o'zgartirilmaydi: manfiy tuzatish `-50000`
    formula emas va unga `'` qo'shilsa Excel uni matn deb o'qib, yig'indidan
    chiqarib yuborardi. Faqat MATN (foydalanuvchi kiritishi) neytrallanadi.
    """
    if value is None:
        return ""
    if isinstance(value, (int, float, Decimal)) and not isinstance(value, bool):
        return str(value)
    text = str(value)
    return f"'{text}" if text.startswith(_CSV_FORMULA_PREFIXES) else text


def csv_response(filename: str, header: list[str], rows) -> HttpResponse:
    response = HttpResponse(content_type="text/csv; charset=utf-8")
    response["Content-Disposition"] = f'attachment; filename="{filename}"'
    response.write("﻿")
    writer = csv.writer(response)
    writer.writerow(header)
    for row in rows:
        writer.writerow([csv_safe(v) for v in row])
    return response


def _hide_cash(rows: list[dict], access) -> list[dict]:
    """Kassa ruxsati yo'q rol (masalan SECTOR_MANAGER) naqd raqamlarini ko'rmaydi."""
    if access.has_permission(Permission.CASHBOX_VIEW):
        return rows
    for row in rows:
        for field in COLLECTOR_CASH_FIELDS:
            row[field] = None
    return rows


class _AnalyticsView(AdminAPIView):
    default_range = "today"

    def context(self, request):
        return (
            scope_from_request(request),
            resolve_period(request.query_params, default=self.default_range),
        )


class OverviewView(_AnalyticsView):
    """GET analytics/overview/ — Dashboard KPI, to'lov tarkibi, qarz yoshi, pul oqimi."""

    required_permission = Permission.REPORT_VIEW

    def get(self, request):
        scope, period = self.context(request)
        return Response(overview.overview(scope, period))


class TimeseriesView(_AnalyticsView):
    """GET analytics/timeseries/ — tushum kanallari, hisoblandi/undirildi, qarz."""

    required_permission = Permission.REPORT_VIEW
    default_range = "30d"

    def get(self, request):
        scope, period = self.context(request)
        return Response(overview.timeseries(scope, period))


class SectorPerformanceView(_AnalyticsView):
    required_permission = Permission.REPORT_VIEW

    def get(self, request):
        scope, period = self.context(request)
        data = overview.sector_performance(scope, period)
        data["results"] = sort_rows(
            data["results"], request.query_params.get("sort"),
            {"collection_rate", "charged_tiyin", "collected_tiyin", "debt_tiyin",
             "debtor_count", "active_shops", "code", "remaining_tiyin"},
            "code",
        )
        return Response(data)


class MarketPerformanceView(_AnalyticsView):
    required_permission = Permission.REPORT_VIEW

    def get(self, request):
        scope, period = self.context(request)
        return Response(overview.market_performance(scope, period))


class AttentionView(AdminAPIView):
    required_permission = Permission.REPORT_VIEW

    def get(self, request):
        return Response(finance.attention(scope_from_request(request), request.access))


class FinanceControlView(_AnalyticsView):
    required_permission = Permission.PAYMENT_VIEW

    def get(self, request):
        scope, period = self.context(request)
        return Response(finance.finance_control(scope, period))


class ReconciliationView(AdminAPIView):
    """GET analytics/reconciliation/ — anomaliyalar (read-only), type/section/severity filtri."""

    required_permission = Permission.PAYMENT_VIEW

    def get(self, request):
        rows = finance.reconciliation(scope_from_request(request), request.access)
        summary = finance.reconciliation_summary(rows)
        params = request.query_params
        if params.get("type"):
            rows = [r for r in rows if r["type"] == params["type"].upper()]
        if params.get("section"):
            rows = [r for r in rows if r["section"] == params["section"]]
        if params.get("severity"):
            rows = [r for r in rows if r["severity"] == params["severity"]]
        severity = {"high": 0, "medium": 1, "low": 2}
        rows.sort(key=lambda r: (severity[r["severity"]], -(r["age_seconds"] or 0)))
        return Response({**paginate_list(request, rows), "summary": summary})


class DebtAnalyticsView(_AnalyticsView):
    required_permission = Permission.BILLING_VIEW
    default_range = "30d"

    def get(self, request):
        scope, period = self.context(request)
        data = domains.debt_analytics(scope, period)
        for row in data["top_debtors"]:
            row["phone"] = None
        return Response(data)


class PaymentAnalyticsView(_AnalyticsView):
    required_permission = Permission.PAYMENT_VIEW
    default_range = "30d"

    def get(self, request):
        scope, period = self.context(request)
        return Response(domains.payment_analytics(scope, period))


class SellerAnalyticsView(_AnalyticsView):
    required_permission = Permission.REPORT_VIEW
    default_range = "30d"

    def get(self, request):
        scope, period = self.context(request)
        return Response(domains.seller_analytics(scope, period, request.access))


class DebtorListView(AdminAPIView):
    """GET admin/debtors/ — backend sahifalash, 200 ta cheklov YO'Q."""

    required_permission = Permission.BILLING_VIEW

    def get(self, request):
        from apps.reports.periods import _parse_date
        from core.dates import business_today

        scope = scope_from_request(request)
        as_of = _parse_date(request.query_params.get("as_of"), "as_of") or business_today()
        rows = domains.debtor_rows(scope, as_of, request.query_params, request.access)
        payload = paginate_list(request, rows)
        payload["summary"] = {
            "debtor_count": len(rows),
            "outstanding_tiyin": sum(r["outstanding_tiyin"] for r in rows),
            "as_of": as_of.isoformat(),
        }
        return Response(payload)


# ---------------------------------------------------------------- pattachilar
COLLECTOR_SORTS = {
    "full_name", "collection_rate", "expected_tiyin", "collected_tiyin", "cash_collected_tiyin",
    "cash_in_hand_tiyin", "pending_handover_tiyin", "portfolio_debt_tiyin", "last_activity_at",
    "assigned_shops", "dispute_count",
}


class CollectorListView(_AnalyticsView):
    required_permission = Permission.REPORT_VIEW

    def get(self, request):
        scope, period = self.context(request)
        rows = people.collector_rows(scope, period, request.access)
        rows = people.filter_collectors(rows, request.query_params)
        rows = sort_rows(rows, request.query_params.get("sort"), COLLECTOR_SORTS, "full_name")
        rows = _hide_cash(rows, request.access)
        return Response({**paginate_list(request, rows), "period": period.as_dict()})


class CollectorDetailView(_AnalyticsView):
    required_permission = Permission.REPORT_VIEW
    default_range = "30d"

    def get(self, request, public_id):
        scope, period = self.context(request)
        data = people.collector_detail(scope, period, public_id, request.access)
        if not request.access.has_permission(Permission.CASHBOX_VIEW):
            data["cash"] = None
            data["kpis"]["cash_collected"] = None
        return Response(data)


class CollectorShopsView(AdminAPIView):
    required_permission = Permission.REPORT_VIEW

    def get(self, request, public_id):
        rows = people.collector_shops(scope_from_request(request), public_id, request.query_params, request.access)
        rows = sort_rows(rows, request.query_params.get("sort"), {"code", "debt_tiyin", "last_payment_at", "last_visit_at"}, "code")
        return Response(paginate_list(request, rows))


# ---------------------------------------------------------------- kassirlar
class CashierListView(_AnalyticsView):
    required_permission = Permission.CASHBOX_VIEW

    def get(self, request):
        scope, period = self.context(request)
        rows = people.filter_cashiers(people.cashier_rows(scope, period, request.access), request.query_params)
        rows = sort_rows(
            rows, request.query_params.get("sort"),
            {"full_name", "received_tiyin", "confirmed_count", "disputed_count", "market_pending_count",
             "cashbox_balance_tiyin", "last_activity_at"},
            "full_name",
        )
        return Response({**paginate_list(request, rows), "period": period.as_dict()})


class CashierDetailView(_AnalyticsView):
    required_permission = Permission.CASHBOX_VIEW
    default_range = "30d"

    def get(self, request, public_id):
        scope, period = self.context(request)
        return Response(people.cashier_detail(scope, period, public_id, request.access))


# ---------------------------------------------------------------- yordamchi
class LookupsView(AdminAPIView):
    required_permission = Permission.REPORT_VIEW

    def get(self, request):
        return Response(domains.lookups(scope_from_request(request)))


class GlobalSearchView(AdminAPIView):
    required_permission = Permission.REPORT_VIEW

    def get(self, request):
        return Response(domains.global_search(
            scope_from_request(request), request.access, request.query_params.get("q", "")
        ))


class ExportView(_AnalyticsView):
    """
    GET analytics/export/<kind>.csv — joriy filtrlar bilan CSV.

    Har bir tur o'z ruxsatini alohida tekshiradi (umumiy `report.view` dan
    tashqari). Telefon faqat `user.view` bilan to'liq; formula injection himoyasi.
    """

    required_permission = Permission.REPORT_VIEW
    KIND_PERMISSIONS = {
        "debtors": Permission.BILLING_VIEW,
        "collectors": Permission.REPORT_VIEW,
        "cashiers": Permission.CASHBOX_VIEW,
        "sectors": Permission.REPORT_VIEW,
        "markets": Permission.REPORT_VIEW,
        "reconciliation": Permission.PAYMENT_VIEW,
    }

    def get(self, request, kind):
        needed = self.KIND_PERMISSIONS.get(kind)
        if needed is None:
            raise NotFoundError("Eksport turi topilmadi.")
        if not request.access.has_permission(needed):
            from core.exceptions import PermissionDeniedError

            raise PermissionDeniedError("Bu eksport uchun ruxsat yo'q.")
        scope, period = self.context(request)
        stamp = timezone.localdate().isoformat()
        if kind == "debtors":
            rows = domains.debtor_rows(scope, period.date_to, request.query_params, request.access)
            return csv_response(f"qarzdorlar-{stamp}.csv",
                ["Sotuvchi", "Telefon", "Bozor", "Joylar", "Qarz (tiyin)", "Kunlar soni", "Eng eski kun"],
                ([r["name"], r["phone"], r["market_name"], " ".join(r["places"]), r["outstanding_tiyin"],
                  r["unpaid_charge_count"], r["oldest_unpaid_date"]] for r in rows))
        if kind == "collectors":
            rows = _hide_cash(people.collector_rows(scope, period, request.access), request.access)
            return csv_response(f"pattachilar-{stamp}.csv",
                ["Pattachi", "Telefon", "Holat", "Sektorlar", "Joylar", "Kutilgan (tiyin)", "Undirilgan (tiyin)",
                 "Undirish %", "Naqd (tiyin)", "Qo'ldagi naqd (tiyin)", "Kutilayotgan topshiriq (tiyin)", "Portfel qarzi (tiyin)"],
                ([r["full_name"], r["phone"], r["status"], " ".join(s["code"] for s in r["sectors"]),
                  r["assigned_shops"], r["expected_tiyin"], r["collected_tiyin"], r["collection_rate"],
                  r["cash_collected_tiyin"], r["cash_in_hand_tiyin"], r["pending_handover_tiyin"],
                  r["portfolio_debt_tiyin"]] for r in rows))
        if kind == "cashiers":
            rows = people.cashier_rows(scope, period, request.access)
            return csv_response(f"kassirlar-{stamp}.csv",
                ["Kassir", "Telefon", "Holat", "Qabul qilindi (tiyin)", "Tasdiqlangan", "Nizoli", "Kassa qoldig'i (tiyin)"],
                ([r["full_name"], r["phone"], r["status"], r["received_tiyin"], r["confirmed_count"],
                  r["disputed_count"], r["cashbox_balance_tiyin"]] for r in rows))
        if kind in ("sectors", "markets"):
            data = (overview.sector_performance if kind == "sectors" else overview.market_performance)(scope, period)
            return csv_response(f"{kind}-{stamp}.csv",
                ["Kod", "Nomi", "Hisoblandi (tiyin)", "Undirildi (tiyin)", "Undirish %", "Qarz (tiyin)",
                 "Qarzdorlar", "Faol joylar", "Naqd (tiyin)", "Online (tiyin)"],
                ([r["code"], r["name"], r["charged_tiyin"], r["collected_tiyin"], r["collection_rate"],
                  r["debt_tiyin"], r["debtor_count"], r["active_shops"], r["cash_tiyin"], r["online_tiyin"]]
                 for r in data["results"]))
        rows = finance.reconciliation(scope, request.access)
        return csv_response(f"reconciliation-{stamp}.csv",
            ["Tur", "Jiddiylik", "Obyekt", "ID", "Summa (tiyin)", "Vaqt", "Provayder", "Havola"],
            ([r["type"], r["severity"], r["entity_type"], r["entity_public_id"], r["amount_tiyin"],
              r["occurred_at"], r["provider"], r["reference"]] for r in rows))


# ---------------------------------------------------------------- bildirishnomalar
class AdminNotificationListView(AdminAPIView):
    """
    GET admin/notifications/ — joriy adminning O'Z bildirishnomalari.

    Boshqa foydalanuvchining bildirishnomasi hech qachon qaytarilmaydi
    (recipient = request.user). `unread=1` — faqat o'qilmaganlar.
    """

    required_permission = Permission.SELF_VIEW

    def get(self, request):
        qs = Notification.objects.filter(recipient=request.user).order_by("-created_at")
        if request.query_params.get("kind"):
            qs = qs.filter(kind=request.query_params["kind"].upper())
        unread_total = qs.filter(read_at__isnull=True).count()
        if request.query_params.get("unread") in ("1", "true"):
            qs = qs.filter(read_at__isnull=True)
        rows = [
            {
                "public_id": str(n.public_id), "kind": n.kind, "title": n.title, "body": n.body,
                "link": n.link, "created_at": iso(n.created_at), "read_at": iso(n.read_at),
            }
            for n in qs[:100]
        ]
        return Response({"results": rows, "unread_count": unread_total})


class AdminNotificationReadView(AdminAPIView):
    """POST admin/notifications/read/ — {public_ids: [...]} yoki {all: true}."""

    required_permission = Permission.SELF_VIEW

    def post(self, request):
        qs = Notification.objects.filter(recipient=request.user, read_at__isnull=True)
        if request.data.get("all") is True:
            updated = qs.update(read_at=timezone.now())
        else:
            ids = request.data.get("public_ids") or []
            if not isinstance(ids, list) or not ids or len(ids) > 200:
                raise ValidationError("public_ids ro'yxati kerak (1–200).")
            try:
                parsed = [uuid.UUID(str(i)) for i in ids]
            except ValueError as exc:
                raise ValidationError("public_ids noto'g'ri formatda.") from exc
            updated = qs.filter(public_id__in=parsed).update(read_at=timezone.now())
        return Response({"updated": updated})
