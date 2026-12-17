"""Dashboard (Command Center), vaqt qatorlari va bozor/sektor samaradorligi."""

from __future__ import annotations

from django.db.models import Count, Q, Sum

from apps.billing.models import DailyCharge
from apps.cashbox.constants import CashboxEntryType, HandoverStatus
from apps.cashbox.models import CashboxEntry, CashHandover
from apps.contracts.models import ContractStatus, RentalContract
from apps.markets.models import Market
from apps.payments.constants import PaymentMethod, PaymentStatus
from apps.reports import metrics
from apps.reports.analytics.common import kpi, rate_kpi, spark_buckets
from apps.reports.periods import Period, buckets, rate_pct
from apps.reports.scope import AdminScope
from apps.sectors.models import Sector


def _series_from_days(by_day: dict, windows, key: str | None = None) -> list[int]:
    return [metrics.sum_range(by_day, start, end, key) for start, end in windows]


def overview(scope: AdminScope, period: Period) -> dict:
    """
    Dashboard uchun BITTA javob: KPI'lar (taqqoslash + sparkline), to'lov
    tarkibi, qarz yoshi va pul oqimi. Ikkinchi darajali vidjetlar (grafik,
    sektorlar, e'tibor) alohida endpointlardan dangasa yuklanadi.
    """
    prev = period.previous()
    spark, spark_granularity = spark_buckets(period)
    spark_start = min(spark[0][0], period.date_from)
    fetch_start = min(spark_start, prev.date_from) if prev else spark_start

    charged_days = metrics.charged_by_day(scope, fetch_start, period.date_to)
    collected_days = metrics.collected_by_day(scope, fetch_start, period.date_to)
    received_days = metrics.received_by_day(scope, fetch_start, period.date_to)

    def total(by_day, p, key=None):
        return metrics.sum_range(by_day, p.date_from, p.date_to, key)

    charged = total(charged_days, period)
    collected = total(collected_days, period)
    received = total(received_days, period, "total")
    cash = total(received_days, period, "CASH")
    online = received - cash

    p_charged = total(charged_days, prev) if prev else None
    p_collected = total(collected_days, prev) if prev else None
    p_received = total(received_days, prev, "total") if prev else None
    p_cash = total(received_days, prev, "CASH") if prev else None
    p_online = (p_received - p_cash) if prev else None

    spark_ends = [end for _, end in spark]
    debt_points = metrics.debt_series(
        scope, spark_ends + ([prev.date_to] if prev else []) + [period.date_to]
    )
    debt_now = debt_points[period.date_to]
    debt_prev = debt_points[prev.date_to] if prev else None

    rate = rate_pct(collected, charged)
    p_rate = rate_pct(p_collected, p_charged) if prev else None

    online_days = {
        d: {"v": v["total"] - v["CASH"]} for d, v in received_days.items()
    }
    chain = metrics.cash_chain_totals(scope)
    handed = _handed_over(scope, period.date_from, period.date_to)
    p_handed = _handed_over(scope, prev.date_from, prev.date_to) if prev else None

    mix = metrics.received_mix(scope, period.date_from, period.date_to)
    return {
        "period": period.as_dict(),
        "spark_window": {
            "date_from": spark[0][0].isoformat(),
            "date_to": spark[-1][1].isoformat(),
            "granularity": spark_granularity,
        },
        "cash_chain_available": chain is not None,
        "kpis": {
            "charged": kpi(charged, p_charged, _series_from_days(charged_days, spark)),
            "received": kpi(received, p_received, _series_from_days(received_days, spark, "total")),
            "collected": kpi(collected, p_collected, _series_from_days(collected_days, spark)),
            "remaining": kpi(charged - collected, (p_charged - p_collected) if prev else None),
            "collection_rate": rate_kpi(rate, p_rate),
            "online": kpi(online, p_online, _series_from_days(online_days, spark, "v")),
            "cash": kpi(cash, p_cash, _series_from_days(received_days, spark, "CASH")),
            "debt": kpi(debt_now, debt_prev, [debt_points[e] for e in spark_ends]),
            "debtor_count": {"value": metrics.debtor_count(scope, period.date_to)},
            "handed_over": (
                kpi(handed["amount_tiyin"], p_handed["amount_tiyin"] if p_handed else None)
                if chain is not None else None
            ),
            "collector_cash_in_hand": (
                {"value": chain["collector_cash_in_hand_tiyin"]} if chain else None
            ),
            "pending_handovers": (
                {"value": chain["pending_handovers_tiyin"], "count": chain["pending_handovers_count"]}
                if chain else None
            ),
            "cashbox_balance": {"value": chain["cashbox_balance_tiyin"]} if chain else None,
        },
        "payment_mix": _mix_rows(mix),
        "debt_aging": metrics.debt_aging(scope, period.date_to),
        "money_flow": money_flow(scope, period, mix=mix, chain=chain, handed=handed),
    }


def _handed_over(scope: AdminScope, start, end) -> dict:
    """Davrda KASSIR TASDIQLAGAN topshiriqlar (tasdiqlangan kun bo'yicha)."""
    row = CashHandover.objects.filter(
        market_id__in=sorted(scope.market_ids),
        status=HandoverStatus.CONFIRMED,
        confirmed_at__date__gte=start,
        confirmed_at__date__lte=end,
    ).aggregate(t=Sum("amount_tiyin"), n=Count("id"))
    return {"amount_tiyin": row["t"] or 0, "count": row["n"] or 0}


def _mix_rows(mix: dict) -> dict:
    total = mix["total_tiyin"]
    return {
        "total_tiyin": total,
        "count": mix["count"],
        "channels": [
            {
                "key": key,
                "amount_tiyin": value["amount_tiyin"],
                "count": value["count"],
                "share_pct": rate_pct(value["amount_tiyin"], total),
            }
            for key, value in mix["channels"].items()
        ],
    }


def money_flow(scope: AdminScope, period: Period, *, mix=None, chain=None, handed=None) -> dict:
    """
    Pul oqimi: sotuvchilar → kanallar → (naqd) pattachi → topshirish → kassa.

    Davr oqimlari (`flow`) va joriy qoldiqlar (`balances`) ATAYLAB ajratilgan:
    ularni bir chiziqda qo'shish noto'g'ri bo'lardi.
    """
    mix = mix or metrics.received_mix(scope, period.date_from, period.date_to)
    chain = chain if chain is not None else metrics.cash_chain_totals(scope)
    channels = mix["channels"]
    flow = {
        "click_tiyin": channels["CLICK"]["amount_tiyin"],
        "payme_tiyin": channels["PAYME"]["amount_tiyin"],
        "other_online_tiyin": channels["OTHER"]["amount_tiyin"],
        "online_tiyin": mix["online_tiyin"],
        "cash_tiyin": mix["cash_tiyin"],
        "total_tiyin": mix["total_tiyin"],
    }
    if chain is None:
        return {"flow": flow, "cash_chain": None}
    handed = handed or _handed_over(scope, period.date_from, period.date_to)
    cashbox_in = CashboxEntry.objects.filter(
        market_id__in=sorted(scope.market_ids),
        entry_type=CashboxEntryType.HANDOVER,
        business_date__gte=period.date_from,
        business_date__lte=period.date_to,
    ).aggregate(t=Sum("amount_tiyin"))["t"] or 0
    return {
        "flow": {
            **flow,
            "handed_over_confirmed_tiyin": handed["amount_tiyin"],
            "cashbox_inflow_tiyin": cashbox_in,
        },
        "cash_chain": {
            "collector_cash_in_hand_tiyin": chain["collector_cash_in_hand_tiyin"],
            "pending_handovers_tiyin": chain["pending_handovers_tiyin"],
            "disputed_handovers_tiyin": chain["disputed_handovers_tiyin"],
            "cashbox_balance_tiyin": chain["cashbox_balance_tiyin"],
        },
    }


def timeseries(scope: AdminScope, period: Period) -> dict:
    """Grafiklar uchun bo'laklangan qatorlar (tushum kanallari, hisoblandi/undirildi, qarz)."""
    windows = buckets(period.date_from, period.date_to, period.granularity)
    charged_days = metrics.charged_by_day(scope, period.date_from, period.date_to)
    collected_days = metrics.collected_by_day(scope, period.date_from, period.date_to)
    received_days = metrics.received_by_day(scope, period.date_from, period.date_to)
    debt_points = metrics.debt_series(scope, [end for _, end in windows])

    rows = []
    for start, end in windows:
        charged = metrics.sum_range(charged_days, start, end)
        collected = metrics.sum_range(collected_days, start, end)
        received = {
            key: metrics.sum_range(received_days, start, end, key)
            for key in (*metrics.CHANNELS, "total", "count")
        }
        rows.append({
            "date_from": start.isoformat(),
            "date_to": end.isoformat(),
            "received": received,
            "charged_tiyin": charged,
            "collected_tiyin": collected,
            "remaining_tiyin": charged - collected,
            "collection_rate": rate_pct(collected, charged),
            "debt_tiyin": debt_points[end],
        })
    charged_total = sum(r["charged_tiyin"] for r in rows)
    collected_total = sum(r["collected_tiyin"] for r in rows)
    return {
        "period": period.as_dict(),
        "buckets": rows,
        "summary": {
            "received_tiyin": sum(r["received"]["total"] for r in rows),
            "charged_tiyin": charged_total,
            "collected_tiyin": collected_total,
            "remaining_tiyin": charged_total - collected_total,
            "collection_rate": rate_pct(collected_total, charged_total),
            "average_daily_received_tiyin": (
                sum(r["received"]["total"] for r in rows) // period.days
            ),
        },
    }


# ---------------------------------------------------------------- tuzilma kesimi
def _grouped_metrics(scope: AdminScope, period: Period, level: str) -> dict:
    """level: 'sector' | 'market' — bir xil formulalar, boshqa guruhlash."""
    charge_key = "market_place__sector_id" if level == "sector" else "market_place__sector__market_id"
    charged = {
        row[charge_key]: row["t"] or 0
        for row in metrics.charges(scope)
        .filter(billing_date__gte=period.date_from, billing_date__lte=period.date_to)
        .values(charge_key).annotate(t=Sum("payable_amount_tiyin"))
    }
    collected = {
        row[f"daily_charge__{charge_key}"]: row["t"] or 0
        for row in metrics.confirmed_allocations(scope)
        .filter(
            daily_charge__billing_date__gte=period.date_from,
            daily_charge__billing_date__lte=period.date_to,
        )
        .values(f"daily_charge__{charge_key}").annotate(t=Sum("amount_tiyin"))
    }
    outstanding = metrics.outstanding_by(scope, period.date_to, charge_key)
    debtors = {
        row[charge_key]: row["n"]
        for row in DailyCharge.objects.filter(
            status__in=metrics.OPEN, billing_date__lte=period.date_to
        ).filter(scope.sectors_q())
        .values(charge_key).annotate(n=Count("tenant_id", distinct=True))
    }
    shops = {
        row[charge_key]: row["n"]
        for row in RentalContract.objects.filter(status=ContractStatus.ACTIVE)
        .filter(scope.sectors_q())
        .values(charge_key).annotate(n=Count("market_place_id", distinct=True))
    }
    received_rows = (
        metrics.payments(scope)
        .filter(
            status=PaymentStatus.CONFIRMED,
            business_date__gte=period.date_from,
            business_date__lte=period.date_to,
        )
    )
    pay_key = "market_place__sector_id" if level == "sector" else "market_id"
    received: dict = {}
    for row in received_rows.values(pay_key).annotate(
        cash=Sum("amount_tiyin", filter=Q(method=PaymentMethod.CASH)),
        online=Sum("amount_tiyin", filter=Q(method=PaymentMethod.ONLINE)),
    ):
        received[row[pay_key]] = {"cash": row["cash"] or 0, "online": row["online"] or 0}
    return {
        "charged": charged, "collected": collected, "outstanding": outstanding,
        "debtors": debtors, "shops": shops, "received": received,
    }


def _row(values: dict, key) -> dict:
    charged = values["charged"].get(key, 0)
    collected = values["collected"].get(key, 0)
    received = values["received"].get(key, {"cash": 0, "online": 0})
    return {
        "charged_tiyin": charged,
        "collected_tiyin": collected,
        "remaining_tiyin": charged - collected,
        "collection_rate": rate_pct(collected, charged),
        "debt_tiyin": values["outstanding"].get(key, {}).get("outstanding_tiyin", 0),
        "debtor_count": values["debtors"].get(key, 0),
        "active_shops": values["shops"].get(key, 0),
        "cash_tiyin": received["cash"],
        "online_tiyin": received["online"],
    }


def sector_performance(scope: AdminScope, period: Period) -> dict:
    values = _grouped_metrics(scope, period, "sector")
    sectors = Sector.objects.filter(id__in=sorted(scope.sector_ids)).select_related("market").order_by(
        "market__name", "code"
    )
    rows = [
        {
            "id": sector.id,
            "public_id": str(sector.public_id),
            "code": sector.code,
            "name": sector.name,
            "is_active": sector.is_active,
            "market_id": sector.market_id,
            "market_name": sector.market.name,
            **_row(values, sector.id),
        }
        for sector in sectors
    ]
    return {"period": period.as_dict(), "results": rows}


def market_performance(scope: AdminScope, period: Period) -> dict:
    values = _grouped_metrics(scope, period, "market")
    market_ids = set(scope.visible_market_ids)
    markets = Market.objects.filter(id__in=sorted(market_ids)).order_by("name")
    rows = [
        {
            "id": market.id,
            "public_id": str(market.public_id),
            "code": market.code,
            "name": market.name,
            "is_active": market.is_active,
            **_row(values, market.id),
        }
        for market in markets
    ]
    return {"period": period.as_dict(), "results": rows}
