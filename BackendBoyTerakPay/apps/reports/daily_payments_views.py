"""
Admin panel — kunlik to'lov nazorati (/api/v1/admin/daily-payments/).

  daily-payments/         — hisoblanmalar kesimi, ruxsat `billing.view`;
  daily-payments/report/  — kunlik hisobot (shu kuni to'laganlar), `payment.view`.

Qamrov `scope_from_request` orqali (market/sector faqat toraytiradi). Faqat O'QIYDI.
"""

from __future__ import annotations

from rest_framework.response import Response

from apps.reports import daily_payments
from apps.reports.analytics.common import paginate_list
from apps.reports.analytics_views import csv_response
from apps.reports.periods import _parse_date
from apps.reports.scope import scope_from_request
from apps.roles.constants import Permission
from core.admin_views import AdminAPIView
from core.dates import business_today

EXPORT_LIMIT = 10_000


class DailyPaymentsView(AdminAPIView):
    """
    GET admin/daily-payments/

    Parametrlar: date (sukut: bugun) · market · sector · status (OPEN, UNPAID,
    PARTIAL, PAID, EXEMPT) · q · collector · sort (place | remaining | paid |
    name | last_paid) · page · page_size · export=csv.

    `summary` — kun bo'yicha jami (qamrov bo'yicha; q/collector/status ta'sir
    qilmaydi). `counts` — holat tablari uchun (q/collector dan keyin).
    """

    required_permission = Permission.BILLING_VIEW

    def get(self, request):
        params = request.query_params
        day = _parse_date(params.get("date"), "date") or business_today()
        scope = scope_from_request(request)

        rows = daily_payments.day_rows(scope, day, request.access)
        filtered = daily_payments.filter_rows(rows, params)
        listed = daily_payments.sort_rows(
            daily_payments.by_status(filtered, params.get("status")), params.get("sort")
        )

        if params.get("export") == "csv":
            columns = [
                "market_place_code", "sector_code", "market_name", "tenant_name", "status",
                "payable_tiyin", "paid_tiyin", "remaining_tiyin", "channels", "cash_collectors",
                "assigned_collectors", "last_paid_at",
            ]
            return csv_response(
                f"kunlik-tolov-{day.isoformat()}.csv",
                ["date", *columns],
                (
                    [day.isoformat(), *(_csv_cell(row[c]) for c in columns)]
                    for row in listed[:EXPORT_LIMIT]
                ),
            )

        payload = paginate_list(request, listed)
        payload.update({
            "date": day.isoformat(),
            "is_today": day == business_today(),
            "summary": {
                **daily_payments.day_summary(scope, day),
                "places": daily_payments.status_counts(rows),
                "missing_charge_count": daily_payments.missing_charge_count(scope, day),
            },
            "counts": daily_payments.status_counts(filtered),
        })
        return Response(payload)


class DailyPaymentReportView(AdminAPIView):
    """
    GET admin/daily-payments/report/ — qog'oz «kunlik hisobot» shaklidagi ro'yxat.

    Parametrlar: date (sukut: bugun) · market · sector · q · channel (CASH |
    ONLINE) · sort (place | total | name) · export=csv. Sahifalanmaydi: bir
    kunlik to'lovchilar soni chegaralangan va hisobot to'liq chop etiladi.
    """

    required_permission = Permission.PAYMENT_VIEW

    def get(self, request):
        params = request.query_params
        day = _parse_date(params.get("date"), "date") or business_today()
        report = daily_payments.day_report(scope_from_request(request), day, params)

        if params.get("export") == "csv":
            # Odam o'qiydigan hisobot — summalar SO'MDA (qog'oz shakli kabi).
            som = _som_plain
            rows = [
                [
                    row["n"], row["name"], ", ".join(row["places"]), ", ".join(row["trade_types"]),
                    som(row["cash_tiyin"]), som(row["online_tiyin"]), som(row["total_tiyin"]), _report_note(row),
                ]
                for row in report["results"]
            ]
            totals = report["totals"]
            rows.append(["", "Jami", "", "", som(totals["cash_tiyin"]), som(totals["online_tiyin"]), som(totals["total_tiyin"]), ""])
            return csv_response(
                f"kunlik-hisobot-{day.isoformat()}.csv",
                ["№", "Savdogar (F.I.Sh)", "Joy raqami", "Savdo turi", "Naqd (so'm)", "Plastik / online (so'm)",
                 "Jami (so'm)", "Izoh"],
                rows,
            )

        return Response({"date": day.isoformat(), "is_today": day == business_today(), **report})


def _report_note(row) -> str:
    parts = []
    if row["old_debt_tiyin"]:
        parts.append(f"eski qarzga {_som(row['old_debt_tiyin'])}")
    if row["advance_tiyin"]:
        parts.append(f"avans {_som(row['advance_tiyin'])}")
    if row["payment_count"] > 1:
        parts.append(f"{row['payment_count']} ta to'lov")
    return "; ".join([*parts, *row["notes"]])


def _som_plain(tiyin: int) -> str:
    """CSV uchun so'm: 1250000 yoki 1250000.50 — tiyin yo'qolmaydi (float yo'q)."""
    whole, minor = divmod(tiyin, 100)
    return f"{whole}.{minor:02d}" if minor else str(whole)


def _som(tiyin: int) -> str:
    """Izoh matni uchun: «1 250 000»."""
    whole, minor = divmod(tiyin, 100)
    text = f"{whole:,}".replace(",", " ")
    return f"{text},{minor:02d}" if minor else text


def _csv_cell(value):
    if isinstance(value, list):
        return ", ".join(item["full_name"] if isinstance(item, dict) else str(item) for item in value)
    return value
