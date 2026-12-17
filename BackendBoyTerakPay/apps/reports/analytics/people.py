"""
Pattachi (Collector 360) va Kassir (Cashier 360) analitikasi.

PORTFEL: pattachining FAOL `CollectorAssignment` sektorlari + unga aniq
biriktirilgan joylar (`PlaceCollectorAssignment`) − sektorlaridagi boshqa
pattachiga aniq berilgan joylar. Qoida `collectors/scoping.py` bilan bir xil
(joy sektordan ustun). Ko'rsatkichlar (kutilgan, undirilgan, qarz) JOY
kesimida guruhlanib, har bir portfelga yig'iladi. Almashinuv davrida bir
sektor ikki pattachida bo'lishi mumkin — aniq biriktirilmagan joylari
ikkala portfelda ham ko'rinadi (bu yashirilmaydi, hujjatlangan).

NAQD: pattachi SHAXSAN qabul qilgan naqd (`Payment.collected_by`) va uning
topshiriqlari — `metrics.collector_cash_balances` (F-5 formulasi).

So'rovlar soni pattachi soniga BOG'LIQ EMAS: har bir ko'rsatkich guruhlangan
bitta agregat so'rov.
"""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
from dataclasses import field as dc_field
from datetime import timedelta

from django.db.models import Avg, Count, DurationField, ExpressionWrapper, F, Max, Q, Sum
from django.utils import timezone

from apps.billing.constants import DailyChargeStatus
from apps.billing.models import DailyCharge
from apps.cash.constants import CashDeclarationStatus
from apps.cash.models import CashDeclaration
from apps.cashbox.constants import HandoverStatus
from apps.cashbox.models import CashboxEntry, CashHandover
from apps.cashbox.selectors import collector_cash_balance
from apps.collectors.constants import IssueStatus, VisitResult
from apps.collectors.models import (
    CollectionVisit,
    CollectorAssignment,
    CollectorIssue,
    PlaceCollectorAssignment,
)
from apps.contracts.models import ContractStatus, RentalContract
from apps.payments.constants import PaymentMethod, PaymentStatus
from apps.payments.models import Payment
from apps.qr_payments.models import PaymentSession
from apps.reports import metrics
from apps.reports.analytics.common import iso, kpi, phone_for, rate_kpi
from apps.reports.periods import Period, buckets, rate_pct
from apps.reports.scope import AdminScope
from apps.roles.constants import Role
from apps.roles.models import RoleAssignment
from apps.sectors.models import Sector
from apps.shops.models import MarketPlace
from apps.users.models import User
from core.exceptions import NotFoundError


def since(days: int):
    return timezone.now() - timedelta(days=days)


# ================================================================ PATTACHILAR
@dataclass
class Portfolio:
    """Pattachining admin qamrovidagi portfeli (qoida: `collectors/scoping.py`)."""

    sector_ids: set[int] = dc_field(default_factory=set)
    own_place_ids: set[int] = dc_field(default_factory=set)
    excluded_place_ids: set[int] = dc_field(default_factory=set)

    def q(self, path: str = "") -> Q:
        """Joy filtri; `path` — MarketPlace'gacha yo'l (`"market_place__"` ...)."""
        by_sector = Q(**{f"{path}sector_id__in": sorted(self.sector_ids)})
        if self.excluded_place_ids:
            by_sector &= ~Q(**{f"{path}id__in": sorted(self.excluded_place_ids)})
        if self.own_place_ids:
            return by_sector | Q(**{f"{path}id__in": sorted(self.own_place_ids)})
        return by_sector

    def covers(self, place_id: int, sector_id: int) -> bool:
        if place_id in self.own_place_ids:
            return True
        return sector_id in self.sector_ids and place_id not in self.excluded_place_ids


def _portfolios(scope: AdminScope) -> dict[int, Portfolio]:
    """{collector_id: Portfolio} — qamrovdagi faol sektor va joy biriktirmalari."""
    portfolios: dict[int, Portfolio] = defaultdict(Portfolio)
    sector_ids = sorted(scope.sector_ids)
    for collector_id, sector_id in (
        CollectorAssignment.objects.active()
        .filter(sector_id__in=sector_ids)
        .values_list("collector_id", "sector_id")
    ):
        portfolios[collector_id].sector_ids.add(sector_id)
    explicit = list(
        PlaceCollectorAssignment.objects.active()
        .filter(market_place__sector_id__in=sector_ids)
        .values_list("collector_id", "market_place_id", "market_place__sector_id")
    )
    for collector_id, place_id, _sector_id in explicit:
        portfolios[collector_id].own_place_ids.add(place_id)
    # Boshqa pattachiga aniq berilgan joy sektor portfelidan chiqadi.
    for collector_id, portfolio in list(portfolios.items()):
        portfolio.excluded_place_ids = {
            place_id for owner, place_id, sector_id in explicit
            if owner != collector_id and sector_id in portfolio.sector_ids
        }
    # Rolli, lekin portfeli yo'q pattachi ham ro'yxatda ko'rinsin (bo'sh portfel).
    for collector_id in (
        RoleAssignment.objects.active()
        .filter(role=Role.COLLECTOR, sector_id__in=sector_ids)
        .values_list("user_id", flat=True)
    ):
        portfolios.setdefault(collector_id, Portfolio())
    return dict(portfolios)


def _place_values(scope: AdminScope, period: Period) -> dict:
    """Joy kesimidagi portfel ko'rsatkichlari — har biri bitta guruhlash bilan."""
    key = "market_place_id"
    start, end = period.date_from, period.date_to
    charged = {
        r[key]: r["t"] or 0
        for r in metrics.charges(scope).filter(billing_date__gte=start, billing_date__lte=end)
        .values(key).annotate(t=Sum("payable_amount_tiyin"))
    }
    collected = {
        r[f"daily_charge__{key}"]: r["t"] or 0
        for r in metrics.confirmed_allocations(scope)
        .filter(daily_charge__billing_date__gte=start, daily_charge__billing_date__lte=end)
        .values(f"daily_charge__{key}").annotate(t=Sum("amount_tiyin"))
    }
    online = {
        r[key]: r["t"] or 0
        for r in metrics.payments(scope).filter(
            status=PaymentStatus.CONFIRMED, method=PaymentMethod.ONLINE,
            business_date__gte=start, business_date__lte=end,
        ).values(key).annotate(t=Sum("amount_tiyin"))
    }
    outstanding = {
        k: v["outstanding_tiyin"] for k, v in metrics.outstanding_by(scope, end, key).items()
    }
    shops = {
        pid: 1
        for pid in RentalContract.objects.filter(status=ContractStatus.ACTIVE)
        .filter(scope.sectors_q()).values_list(key, flat=True).distinct()
    }
    place_sector = dict(
        MarketPlace.objects.filter(sector_id__in=sorted(scope.sector_ids)).values_list("id", "sector_id")
    )
    return {"charged": charged, "collected": collected, "online": online,
            "outstanding": outstanding, "shops": shops, "place_sector": place_sector}


def _sum_places(mapping: dict, portfolio: Portfolio, place_sector: dict[int, int]) -> int:
    return sum(
        value for place_id, value in mapping.items()
        if place_id in place_sector and portfolio.covers(place_id, place_sector[place_id])
    )


def collector_rows(scope: AdminScope, period: Period, access) -> list[dict]:
    portfolios = _portfolios(scope)
    ids = list(portfolios)
    if not ids:
        return []
    users = {u.id: u for u in User.objects.filter(id__in=ids)}
    values = _place_values(scope, period)
    place_sector = values["place_sector"]
    own_sectors = {place_sector[p] for v in portfolios.values() for p in v.own_place_ids if p in place_sector}
    sectors = {
        s.id: s for s in Sector.objects.filter(
            id__in={sid for v in portfolios.values() for sid in v.sector_ids} | own_sectors
        ).select_related("market")
    }
    start, end = period.date_from, period.date_to

    cash_collected = {
        r["collected_by_id"]: (r["t"] or 0, r["n"])
        for r in Payment.objects.filter(
            collected_by_id__in=ids, method=PaymentMethod.CASH, status=PaymentStatus.CONFIRMED,
            market_id__in=sorted(scope.visible_market_ids),
            business_date__gte=start, business_date__lte=end,
        ).values("collected_by_id").annotate(t=Sum("amount_tiyin"), n=Count("id"))
    }
    balances = metrics.collector_cash_balances(ids, scope.visible_market_ids)
    disputes = defaultdict(int)
    for r in CashDeclaration.objects.filter(
        collector_id__in=ids, status=CashDeclarationStatus.DISPUTED,
        market_id__in=sorted(scope.visible_market_ids),
    ).values("collector_id").annotate(n=Count("id")):
        disputes[r["collector_id"]] += r["n"]
    for cid, bal in balances.items():
        disputes[cid] += bal["disputed_handover_count"]
    open_issues = {
        r["collector_id"]: r["n"]
        for r in CollectorIssue.objects.filter(
            collector_id__in=ids, status__in=IssueStatus.open_statuses()
        ).values("collector_id").annotate(n=Count("id"))
    }

    activity = defaultdict(list)
    for mapping in (
        metrics.last_activity(Payment, "collected_by_id", "created_at", ids),
        metrics.last_activity(CollectionVisit, "collector_id", "visited_at", ids),
        metrics.last_activity(CashHandover, "collector_id", "created_at", ids),
        metrics.last_activity(PaymentSession, "collector_id", "created_at", ids),
    ):
        for cid, at in mapping.items():
            if at:
                activity[cid].append(at)

    rows = []
    for cid, portfolio in portfolios.items():
        user = users.get(cid)
        if user is None:
            continue
        charged = _sum_places(values["charged"], portfolio, place_sector)
        collected = _sum_places(values["collected"], portfolio, place_sector)
        cash_total, cash_count = cash_collected.get(cid, (0, 0))
        balance = balances[cid]
        shown = portfolio.sector_ids | {place_sector[p] for p in portfolio.own_place_ids if p in place_sector}
        sector_objs = [sectors[s] for s in sorted(shown) if s in sectors]
        rows.append({
            "id": user.id,
            "public_id": str(user.public_id),
            "full_name": user.full_name,
            "phone": phone_for(access, user.phone_normalized),
            "status": user.status,
            "telegram_linked": user.is_telegram_linked,
            "markets": sorted({s.market.name for s in sector_objs}),
            "sectors": [{"id": s.id, "code": s.code, "name": s.name} for s in sector_objs],
            "assigned_shops": _sum_places(values["shops"], portfolio, place_sector),
            "assigned_place_count": len(portfolio.own_place_ids),
            "expected_tiyin": charged,
            "collected_tiyin": collected,
            "remaining_tiyin": charged - collected,
            "collection_rate": rate_pct(collected, charged),
            "cash_collected_tiyin": cash_total,
            "cash_payment_count": cash_count,
            "online_portfolio_tiyin": _sum_places(values["online"], portfolio, place_sector),
            "cash_in_hand_tiyin": balance["in_hand_tiyin"],
            "pending_handover_tiyin": balance["pending_handover_tiyin"],
            "pending_handover_count": balance["pending_handover_count"],
            "available_to_hand_over_tiyin": balance["available_to_hand_over_tiyin"],
            "portfolio_debt_tiyin": _sum_places(values["outstanding"], portfolio, place_sector),
            "dispute_count": disputes.get(cid, 0),
            "open_issue_count": open_issues.get(cid, 0),
            "last_activity_at": iso(max(activity[cid])) if activity.get(cid) else None,
        })
    return rows


def filter_collectors(rows: list[dict], params) -> list[dict]:
    q = (params.get("q") or "").strip().lower()
    if q:
        rows = [
            r for r in rows
            if q in r["full_name"].lower() or q in r["phone"].replace(" ", "")
            or q == r["public_id"]
        ]
    if params.get("status"):
        rows = [r for r in rows if r["status"] == params["status"].upper()]
    if params.get("has_pending") in ("1", "true"):
        rows = [r for r in rows if r["pending_handover_count"] > 0]
    if params.get("has_dispute") in ("1", "true"):
        rows = [r for r in rows if r["dispute_count"] > 0]
    for field, param, op in (
        ("collection_rate", "rate_min", "ge"), ("collection_rate", "rate_max", "le"),
        ("cash_in_hand_tiyin", "cash_min", "ge"),
    ):
        raw = params.get(param)
        if raw in (None, ""):
            continue
        try:
            bound = float(raw)
        except ValueError:
            continue
        rows = [
            r for r in rows if r[field] is not None
            and (r[field] >= bound if op == "ge" else r[field] <= bound)
        ]
    return rows


def _collector_or_404(scope: AdminScope, public_id) -> tuple[User, Portfolio]:
    user = User.objects.filter(public_id=public_id).first()
    portfolios = _portfolios(scope)
    if user is None or user.id not in portfolios:
        raise NotFoundError("Pattachi topilmadi.")
    return user, portfolios[user.id]


def collector_detail(scope: AdminScope, period: Period, public_id, access) -> dict:
    user, portfolio = _collector_or_404(scope, public_id)
    row = next(r for r in collector_rows(scope, period, access) if r["id"] == user.id)
    sector_q = portfolio.q("market_place__")
    prev = period.previous()

    windows = buckets(period.date_from, period.date_to, period.granularity)
    charged_days = metrics.charged_by_day(scope, period.date_from, period.date_to, extra=sector_q)
    collected_days = metrics.collected_by_day(
        scope, period.date_from, period.date_to,
        extra=portfolio.q("daily_charge__market_place__"),
    )
    cash_days = {
        r["business_date"]: r["t"] or 0
        for r in Payment.objects.filter(
            collected_by=user, method=PaymentMethod.CASH, status=PaymentStatus.CONFIRMED,
            market_id__in=sorted(scope.visible_market_ids),
            business_date__gte=period.date_from, business_date__lte=period.date_to,
        ).values("business_date").annotate(t=Sum("amount_tiyin"))
    }
    online_days = {
        r["business_date"]: r["t"] or 0
        for r in metrics.payments(scope).filter(
            sector_q, status=PaymentStatus.CONFIRMED, method=PaymentMethod.ONLINE,
            business_date__gte=period.date_from, business_date__lte=period.date_to,
        ).values("business_date").annotate(t=Sum("amount_tiyin"))
    }
    debt_points = metrics.debt_series(
        scope, [e for _, e in windows], extra_charge=sector_q
    )
    series = [
        {
            "date_from": s.isoformat(), "date_to": e.isoformat(),
            "expected_tiyin": metrics.sum_range(charged_days, s, e),
            "collected_tiyin": metrics.sum_range(collected_days, s, e),
            "cash_tiyin": metrics.sum_range(cash_days, s, e),
            "online_tiyin": metrics.sum_range(online_days, s, e),
            "debt_tiyin": debt_points[e],
        }
        for s, e in windows
    ]

    previous = None
    if prev:
        p_charged = metrics.charged_total(scope, prev.date_from, prev.date_to, extra=sector_q)
        p_collected = metrics.collected_total(
            scope, prev.date_from, prev.date_to,
            extra=portfolio.q("daily_charge__market_place__"),
        )
        p_cash = Payment.objects.filter(
            collected_by=user, method=PaymentMethod.CASH, status=PaymentStatus.CONFIRMED,
            market_id__in=sorted(scope.visible_market_ids),
            business_date__gte=prev.date_from, business_date__lte=prev.date_to,
        ).aggregate(t=Sum("amount_tiyin"))["t"] or 0
        previous = {"expected": p_charged, "collected": p_collected, "cash": p_cash}

    # Naqd bloki — YAGONA manba `collector_cash_balance` (Mini App bilan bir xil).
    balance = collector_cash_balance(
        user.id, market_ids=scope.visible_market_ids, today=period.date_to
    ).as_dict()
    handovers = CashHandover.objects.filter(
        collector=user, market_id__in=sorted(scope.visible_market_ids)
    )
    handover_counts = handovers.aggregate(
        confirmed=Count("id", filter=Q(status=HandoverStatus.CONFIRMED)),
        pending=Count("id", filter=Q(status=HandoverStatus.PENDING)),
        disputed=Count("id", filter=Q(status=HandoverStatus.DISPUTED)),
    )

    return {
        "period": period.as_dict(),
        "collector": {
            **{k: row[k] for k in (
                "id", "public_id", "full_name", "phone", "status", "telegram_linked",
                "markets", "sectors", "assigned_shops", "last_activity_at",
            )},
            "roles": sorted(
                RoleAssignment.objects.active().filter(user=user).values_list("role", flat=True).distinct()
            ),
        },
        "kpis": {
            "expected": kpi(row["expected_tiyin"], previous["expected"] if previous else None),
            "collected": kpi(row["collected_tiyin"], previous["collected"] if previous else None),
            "remaining": kpi(row["remaining_tiyin"]),
            "collection_rate": rate_kpi(
                row["collection_rate"],
                rate_pct(previous["collected"], previous["expected"]) if previous else None,
            ),
            "cash_collected": kpi(row["cash_collected_tiyin"], previous["cash"] if previous else None),
            "online_portfolio": kpi(row["online_portfolio_tiyin"]),
            "portfolio_debt": kpi(row["portfolio_debt_tiyin"]),
            "disputes": {"value": row["dispute_count"]},
            "open_issues": {"value": row["open_issue_count"]},
        },
        "cash": {
            **balance,
            "confirmed_handover_count": handover_counts["confirmed"],
            "pending_handover_count": handover_counts["pending"],
            "disputed_handover_count": handover_counts["disputed"],
        },
        "series": series,
        "performance": collector_performance(user, portfolio, period, scope),
    }


def collector_performance(user, portfolio, period: Period, scope: AdminScope) -> dict:
    """
    Faktik ko'rsatkichlar. Biznes ta'rifi berilmagan «ball» yoki reyting YO'Q
    (45-bo'lim) — faqat o'lchanadigan qiymatlar.
    """
    start, end = period.date_from, period.date_to
    visits = CollectionVisit.objects.filter(
        collector=user, billing_date__gte=start, billing_date__lte=end
    )
    visit_stats = visits.aggregate(
        total=Count("id"),
        shops=Count("market_place_id", distinct=True),
        paid=Count("id", filter=Q(result=VisitResult.PAID)),
        unpaid=Count("id", filter=~Q(result=VisitResult.PAID)),
    )
    cash = Payment.objects.filter(
        collected_by=user, method=PaymentMethod.CASH, status=PaymentStatus.CONFIRMED,
        market_id__in=sorted(scope.visible_market_ids),
        business_date__gte=start, business_date__lte=end,
    ).aggregate(t=Sum("amount_tiyin"), n=Count("id"))
    handovers = CashHandover.objects.filter(
        collector=user, confirmed_at__date__gte=start, confirmed_at__date__lte=end,
        status=HandoverStatus.CONFIRMED,
    ).annotate(
        lag=ExpressionWrapper(F("confirmed_at") - F("created_at"), output_field=DurationField())
    ).aggregate(avg=Avg("lag"), n=Count("id"))
    declarations = CashDeclaration.objects.filter(
        collector=user, business_date__gte=start, business_date__lte=end
    ).aggregate(
        total=Count("id"), disputed=Count("id", filter=Q(status=CashDeclarationStatus.DISPUTED))
    )
    handover_total = CashHandover.objects.filter(
        collector=user, business_date__gte=start, business_date__lte=end
    ).aggregate(
        total=Count("id"), disputed=Count("id", filter=Q(status=HandoverStatus.DISPUTED))
    )
    # Undirilgan eski qarz: davr ichida yaratilgan taqsimotlar, davr boshidan
    # OLDINGI kunlarga (portfel sektorlarida).
    recovered = metrics.confirmed_allocations(scope).filter(
        daily_charge__market_place_id__in=MarketPlace.objects.filter(portfolio.q()).values("id"),
        daily_charge__billing_date__lt=start,
        created_at__date__gte=start, created_at__date__lte=end,
    ).aggregate(t=Sum("amount_tiyin"))["t"] or 0

    lag = handovers["avg"]
    disputed = (declarations["disputed"] or 0) + (handover_total["disputed"] or 0)
    total_ops = (declarations["total"] or 0) + (handover_total["total"] or 0)
    return {
        "visits": visit_stats["total"] or 0,
        "visited_shops": visit_stats["shops"] or 0,
        "paid_visits": visit_stats["paid"] or 0,
        "unpaid_visits": visit_stats["unpaid"] or 0,
        "cash_payment_count": cash["n"] or 0,
        "average_cash_payment_tiyin": (cash["t"] or 0) // cash["n"] if cash["n"] else None,
        "debt_recovered_tiyin": recovered,
        "confirmed_handover_count": handovers["n"] or 0,
        "average_handover_hours": round(lag.total_seconds() / 3600, 1) if lag else None,
        "dispute_count": disputed,
        "dispute_rate": rate_pct(disputed, total_ops),
    }


def collector_shops(scope: AdminScope, public_id, params, access) -> list[dict]:
    """Portfeldagi savdo joylari: qarz, bugungi holat, oxirgi to'lov va tashrif."""
    user, portfolio = _collector_or_404(scope, public_id)
    from core.dates import business_today

    today = business_today()
    places = list(
        MarketPlace.objects.filter(portfolio.q())
        .select_related("sector")
        .order_by("sector__code", "collection_order", "code")
    )
    place_ids = [p.id for p in places]
    contracts = {
        c.market_place_id: c
        for c in RentalContract.objects.filter(
            market_place_id__in=place_ids, status=ContractStatus.ACTIVE
        ).select_related("tenant", "tenant__user")
    }
    contract_ids = [c.id for c in contracts.values()]
    debt = metrics.outstanding_by(
        scope, today, "contract_id", extra=Q(contract_id__in=contract_ids)
    )
    today_status = {
        r["contract_id"]: r["status"]
        for r in DailyCharge.objects.filter(contract_id__in=contract_ids, billing_date=today)
        .exclude(status=DailyChargeStatus.CANCELLED).values("contract_id", "status")
    }
    last_payment = {
        r["market_place_id"]: r["at"]
        for r in Payment.objects.filter(
            market_place_id__in=place_ids, status=PaymentStatus.CONFIRMED
        ).values("market_place_id").annotate(at=Max("paid_at"))
    }
    # Oxirgi tashrif: so'nggi 90 kun ichida (butun tarixni o'qimaslik uchun).
    # Kamayish tartibida birinchi uchragani — eng oxirgisi.
    last_visit: dict[int, tuple] = {}
    for place_id, visited_at, result in (
        CollectionVisit.objects.filter(market_place_id__in=place_ids, visited_at__gte=since(90))
        .order_by("market_place_id", "-visited_at")
        .values_list("market_place_id", "visited_at", "result")
    ):
        last_visit.setdefault(place_id, (visited_at, result))
    rows = []
    for place in places:
        contract = contracts.get(place.id)
        outstanding = debt.get(contract.id, {}).get("outstanding_tiyin", 0) if contract else 0
        visit = last_visit.get(place.id)
        status = today_status.get(contract.id) if contract else None
        rows.append({
            "place_id": place.id,
            "place_public_id": str(place.public_id),
            "code": place.code,
            "sector_code": place.sector.code,
            "place_status": place.status,
            "seller_name": contract.tenant.name if contract else None,
            "seller_phone": phone_for(access, contract.tenant.user.phone_normalized) if contract else None,
            "tenant_id": contract.tenant_id if contract else None,
            "contract_public_id": str(contract.public_id) if contract else None,
            "daily_rate_tiyin": contract.daily_rate if contract else None,
            "debt_tiyin": outstanding,
            "today_status": status,
            "last_payment_at": iso(last_payment.get(place.id)),
            "last_visit_at": iso(visit[0]) if visit else None,
            "last_visit_result": visit[1] if visit else None,
            "collection_status": (
                "VACANT" if contract is None
                else "DEBTOR" if outstanding > 0 and status != DailyChargeStatus.PAID
                else "PAID_TODAY" if status == DailyChargeStatus.PAID
                else "CLEAR"
            ),
        })
    q = (params.get("q") or "").strip().lower()
    if q:
        rows = [r for r in rows if q in r["code"].lower() or q in (r["seller_name"] or "").lower()]
    status_filter = (params.get("status") or "").upper()
    if status_filter:
        rows = [r for r in rows if r["collection_status"] == status_filter]
    return rows


# ================================================================ KASSIRLAR
def _cashier_markets(scope: AdminScope) -> dict[int, set[int]]:
    result: dict[int, set[int]] = defaultdict(set)
    for user_id, market_id in (
        RoleAssignment.objects.active()
        .filter(role=Role.CASHIER, market_id__in=sorted(scope.market_ids))
        .values_list("user_id", "market_id")
    ):
        result[user_id].add(market_id)
    return result


def cashier_rows(scope: AdminScope, period: Period, access) -> list[dict]:
    markets_by_cashier = _cashier_markets(scope)
    ids = list(markets_by_cashier)
    if not ids:
        return []
    from apps.markets.models import Market

    users = {u.id: u for u in User.objects.filter(id__in=ids)}
    market_names = dict(Market.objects.filter(id__in=sorted(scope.market_ids)).values_list("id", "name"))
    start, end = period.date_from, period.date_to
    handovers = CashHandover.objects.filter(cashier_id__in=ids, market_id__in=sorted(scope.market_ids))
    received = {
        r["cashier_id"]: r
        for r in handovers.filter(
            status=HandoverStatus.CONFIRMED, confirmed_at__date__gte=start, confirmed_at__date__lte=end
        ).values("cashier_id").annotate(t=Sum("amount_tiyin"), n=Count("id"))
    }
    disputed = {
        r["cashier_id"]: r
        for r in handovers.filter(status=HandoverStatus.DISPUTED)
        .values("cashier_id").annotate(t=Sum("amount_tiyin"), n=Count("id"))
    }
    pending_by_market = {
        r["market_id"]: r
        for r in CashHandover.objects.filter(
            status=HandoverStatus.PENDING, market_id__in=sorted(scope.market_ids)
        ).values("market_id").annotate(t=Sum("amount_tiyin"), n=Count("id"))
    }
    balance_by_market = {
        r["market_id"]: r["t"] or 0
        for r in CashboxEntry.objects.filter(market_id__in=sorted(scope.market_ids))
        .values("market_id").annotate(t=Sum("amount_tiyin"))
    }
    activity = defaultdict(list)
    for mapping in (
        metrics.last_activity(CashHandover, "cashier_id", "confirmed_at", ids),
        metrics.last_activity(CashHandover, "cashier_id", "disputed_at", ids),
        metrics.last_activity(CashboxEntry, "created_by_id", "created_at", ids),
    ):
        for cid, at in mapping.items():
            if at:
                activity[cid].append(at)

    rows = []
    for cid, market_ids in markets_by_cashier.items():
        user = users.get(cid)
        if user is None:
            continue
        rec = received.get(cid, {})
        dis = disputed.get(cid, {})
        rows.append({
            "id": user.id,
            "public_id": str(user.public_id),
            "full_name": user.full_name,
            "phone": phone_for(access, user.phone_normalized),
            "status": user.status,
            "markets": [{"id": m, "name": market_names.get(m, "")} for m in sorted(market_ids)],
            "received_tiyin": rec.get("t") or 0,
            "confirmed_count": rec.get("n") or 0,
            "disputed_tiyin": dis.get("t") or 0,
            "disputed_count": dis.get("n") or 0,
            # PENDING topshiriq hali kassirga biriktirilmagan — u bozor navbatida.
            "market_pending_tiyin": sum((pending_by_market.get(m) or {}).get("t") or 0 for m in market_ids),
            "market_pending_count": sum((pending_by_market.get(m) or {}).get("n") or 0 for m in market_ids),
            "cashbox_balance_tiyin": sum(balance_by_market.get(m, 0) for m in market_ids),
            "last_activity_at": iso(max(activity[cid])) if activity.get(cid) else None,
        })
    return rows


def filter_cashiers(rows: list[dict], params) -> list[dict]:
    q = (params.get("q") or "").strip().lower()
    if q:
        rows = [r for r in rows if q in r["full_name"].lower() or q in r["phone"].replace(" ", "")]
    if params.get("status"):
        rows = [r for r in rows if r["status"] == params["status"].upper()]
    if params.get("has_pending") in ("1", "true"):
        rows = [r for r in rows if r["market_pending_count"] > 0]
    if params.get("has_dispute") in ("1", "true"):
        rows = [r for r in rows if r["disputed_count"] > 0]
    return rows


def cashier_detail(scope: AdminScope, period: Period, public_id, access) -> dict:
    user = User.objects.filter(public_id=public_id).first()
    markets_by_cashier = _cashier_markets(scope)
    if user is None or user.id not in markets_by_cashier:
        raise NotFoundError("Kassir topilmadi.")
    row = next(r for r in cashier_rows(scope, period, access) if r["id"] == user.id)
    market_ids = sorted(markets_by_cashier[user.id])
    prev = period.previous()

    confirmed = CashHandover.objects.filter(
        cashier=user, status=HandoverStatus.CONFIRMED, market_id__in=market_ids
    )
    windows = buckets(period.date_from, period.date_to, period.granularity)
    by_day = defaultdict(int)
    for confirmed_at, amount in confirmed.filter(
        confirmed_at__date__gte=period.date_from, confirmed_at__date__lte=period.date_to
    ).values_list("confirmed_at", "amount_tiyin"):
        by_day[timezone.localdate(confirmed_at)] += amount
    series = [
        {"date_from": s.isoformat(), "date_to": e.isoformat(),
         "received_tiyin": metrics.sum_range(by_day, s, e)}
        for s, e in windows
    ]
    p_received = None
    if prev:
        p_received = confirmed.filter(
            confirmed_at__date__gte=prev.date_from, confirmed_at__date__lte=prev.date_to
        ).aggregate(t=Sum("amount_tiyin"))["t"] or 0
    stats = confirmed.filter(
        confirmed_at__date__gte=period.date_from, confirmed_at__date__lte=period.date_to
    ).aggregate(avg=Avg("amount_tiyin"))
    movement = {
        r["entry_type"]: {"amount_tiyin": r["t"] or 0, "count": r["n"]}
        for r in CashboxEntry.objects.filter(
            market_id__in=market_ids,
            business_date__gte=period.date_from, business_date__lte=period.date_to,
        ).values("entry_type").annotate(t=Sum("amount_tiyin"), n=Count("id"))
    }
    return {
        "period": period.as_dict(),
        "cashier": {
            **{k: row[k] for k in ("id", "public_id", "full_name", "phone", "status", "markets", "last_activity_at")},
            "roles": sorted(
                RoleAssignment.objects.active().filter(user=user).values_list("role", flat=True).distinct()
            ),
        },
        "kpis": {
            "received": kpi(row["received_tiyin"], p_received),
            "confirmed_count": {"value": row["confirmed_count"]},
            "disputed": {"value": row["disputed_tiyin"], "count": row["disputed_count"]},
            "market_pending": {"value": row["market_pending_tiyin"], "count": row["market_pending_count"]},
            "average_handover_tiyin": {"value": int(stats["avg"]) if stats["avg"] is not None else None},
            "cashbox_balance": {"value": row["cashbox_balance_tiyin"]},
        },
        "cashbox_movement": movement,
        "series": series,
        "timeline": cashier_timeline(user, market_ids, limit=50),
    }


def cashier_timeline(user, market_ids, *, limit: int = 50) -> list[dict]:
    """Kassirning haqiqiy hodisalari: tasdiqlash, nizo, kassa yozuvlari."""
    events = []
    for h in (
        CashHandover.objects.filter(cashier=user, market_id__in=market_ids)
        .exclude(status=HandoverStatus.PENDING)
        .select_related("collector")
        .order_by("-updated_at")[:limit]
    ):
        at = h.confirmed_at or h.disputed_at or h.cancelled_at or h.updated_at
        events.append({
            "at": iso(at),
            "kind": "HANDOVER",
            "status": h.status,
            "amount_tiyin": h.amount_tiyin,
            "counted_amount_tiyin": h.counted_amount_tiyin,
            "counterparty": h.collector.full_name,
            "reference": h.reference,
            "link": f"/handovers/{h.public_id}",
        })
    for e in (
        CashboxEntry.objects.filter(created_by=user, market_id__in=market_ids)
        .exclude(entry_type="HANDOVER")
        .select_related("handover")
        .order_by("-created_at")[:limit]
    ):
        events.append({
            "at": iso(e.created_at),
            "kind": "CASHBOX",
            "status": e.entry_type,
            "amount_tiyin": e.amount_tiyin,
            "counted_amount_tiyin": None,
            "counterparty": e.note or None,
            "reference": e.handover.reference if e.handover_id else None,
            "link": f"/cashbox/{e.public_id}",
        })
    events.sort(key=lambda x: x["at"] or "", reverse=True)
    return events[:limit]
