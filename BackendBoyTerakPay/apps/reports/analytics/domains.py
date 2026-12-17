"""Qarz, to'lov va sotuvchi analitikasi; qarzdorlar ro'yxati; filtr lug'atlari; global qidiruv."""

from __future__ import annotations

from collections import defaultdict
from datetime import timedelta

from django.db.models import Count, Min, Q, Sum

from apps.billing.constants import DailyChargeStatus
from apps.billing.models import DailyCharge
from apps.cashbox.models import CashHandover
from apps.contracts.models import ContractStatus, RentalContract
from apps.markets.models import Market
from apps.payments.constants import PaymentStatus
from apps.payments.models import CreditEntry
from apps.reports import metrics
from apps.reports.analytics.common import kpi, phone_for, rate_kpi
from apps.reports.periods import Period, buckets, rate_pct
from apps.reports.scope import AdminScope
from apps.roles.constants import Permission, Role
from apps.roles.models import RoleAssignment
from apps.sectors.models import Sector
from apps.tenants.models import Tenant
from core.exceptions import ValidationError


# ================================================================ QARZ
def debt_analytics(scope: AdminScope, period: Period) -> dict:
    start, end = period.date_from, period.date_to
    prev = period.previous()
    windows = buckets(start, end, period.granularity)
    ends = [e for _, e in windows]
    if prev:
        ends.append(prev.date_to)
    points = metrics.debt_series(scope, ends + [end])
    total = points[end]

    charged = metrics.charged_total(scope, start, end)
    collected = metrics.collected_total(scope, start, end)
    # Qaytarilgan eski qarz: davrda yaratilgan taqsimot, davrdan OLDINGI kunlarga.
    recovered = metrics.confirmed_allocations(scope).filter(
        daily_charge__billing_date__lt=start,
        created_at__date__gte=start, created_at__date__lte=end,
    ).aggregate(t=Sum("amount_tiyin"))["t"] or 0
    debtors = metrics.debtor_count(scope, end)
    oldest = DailyCharge.objects.filter(
        status__in=metrics.OPEN, billing_date__lte=end
    ).filter(scope.sectors_q()).aggregate(d=Min("billing_date"))["d"]

    by_market = metrics.outstanding_by(scope, end, "market_place__sector__market_id")
    by_sector = metrics.outstanding_by(scope, end, "market_place__sector_id")
    market_names = dict(Market.objects.filter(id__in=list(by_market)).values_list("id", "name"))
    sector_info = {
        s.id: s for s in Sector.objects.filter(id__in=list(by_sector)).select_related("market")
    }
    return {
        "period": period.as_dict(),
        "kpis": {
            "total_debt": kpi(total, points[prev.date_to] if prev else None),
            # Yangi qarz: davr uchun hisoblangan, hali yopilmagan qism.
            "new_debt": kpi(charged - collected),
            "recovered_debt": kpi(recovered),
            "debtor_count": {"value": debtors},
            "average_debt": {"value": total // debtors if debtors else None},
            "oldest_debt_days": {"value": (end - oldest).days if oldest else None,
                                 "date": oldest.isoformat() if oldest else None},
            "collection_rate": rate_kpi(rate_pct(collected, charged), None),
        },
        "trend": [
            {"date_from": s.isoformat(), "date_to": e.isoformat(), "debt_tiyin": points[e]}
            for s, e in windows
        ],
        "aging": metrics.debt_aging(scope, end),
        "by_market": sorted(
            [{"id": k, "name": market_names.get(k, "—"), **v} for k, v in by_market.items()],
            key=lambda r: -r["outstanding_tiyin"],
        ),
        "by_sector": sorted(
            [
                {"id": k, "code": sector_info[k].code if k in sector_info else "—",
                 "market_name": sector_info[k].market.name if k in sector_info else "—", **v}
                for k, v in by_sector.items()
            ],
            key=lambda r: -r["outstanding_tiyin"],
        ),
        "top_debtors": debtor_rows(scope, end, {})[:10],
    }


# ================================================================ QARZDORLAR RO'YXATI
AGING_KEYS = {key for key, *_ in metrics.AGING_BUCKETS}


def debtor_rows(scope: AdminScope, as_of, params, access=None) -> list[dict]:
    """
    Qarzdorlar — cheklovsiz (sahifalash chaqiruvchida). PARTIAL to'langan qismi
    ayriladi. So'rovlar soni qarzdorlar soniga bog'liq emas.

    Filtrlar: q · aging (bo'lak kaliti) · min_amount (tiyin) · collector (id)
    · sort (debt | oldest | name).
    """
    extra = Q()
    collector = params.get("collector") if params else None
    if collector:
        from apps.collectors.models import CollectorAssignment

        sectors = list(
            CollectorAssignment.objects.active().filter(collector_id=collector)
            .values_list("sector_id", flat=True)
        )
        extra &= Q(market_place__sector_id__in=sectors)

    aging = (params.get("aging") if params else None) or ""
    tenant_filter = None
    if aging:
        if aging not in AGING_KEYS:
            raise ValidationError("aging noto'g'ri.")
        low, high = next((lo, hi) for key, lo, hi in metrics.AGING_BUCKETS if key == aging)
        bucket_q = Q(billing_date__lte=as_of - timedelta(days=low))
        if high is not None:
            bucket_q &= Q(billing_date__gte=as_of - timedelta(days=high))
        tenant_filter = DailyCharge.objects.filter(
            bucket_q, status__in=metrics.OPEN
        ).filter(scope.sectors_q()).values("tenant_id")

    grouped = metrics.outstanding_by(scope, as_of, "tenant_id", extra=extra)
    open_qs = DailyCharge.objects.filter(status__in=metrics.OPEN, billing_date__lte=as_of).filter(
        scope.sectors_q()
    ).filter(extra)
    if tenant_filter is not None:
        allowed = set(tenant_filter.values_list("tenant_id", flat=True))
        grouped = {k: v for k, v in grouped.items() if k in allowed}
    oldest = {
        r["tenant_id"]: r["d"]
        for r in open_qs.values("tenant_id").annotate(d=Min("billing_date"))
    }
    tenants = {
        t.id: t for t in Tenant.objects.filter(id__in=list(grouped)).select_related("user", "market")
    }
    places: dict[int, list[str]] = defaultdict(list)
    for tenant_id, code in RentalContract.objects.filter(
        tenant_id__in=list(grouped), status=ContractStatus.ACTIVE
    ).values_list("tenant_id", "market_place__code"):
        places[tenant_id].append(code)

    rows = []
    for tenant_id, value in grouped.items():
        if value["outstanding_tiyin"] <= 0 or tenant_id not in tenants:
            continue
        tenant = tenants[tenant_id]
        first = oldest.get(tenant_id)
        rows.append({
            "tenant_id": tenant_id,
            "tenant_public_id": str(tenant.public_id),
            # 360° sahifa foydalanuvchi bo'yicha ochiladi (ijarachi profili emas).
            "user_public_id": str(tenant.user.public_id),
            "name": tenant.name,
            "phone": phone_for(access, tenant.user.phone_normalized) if access else None,
            "market_name": tenant.market.name,
            "places": sorted(places.get(tenant_id, [])),
            "outstanding_tiyin": value["outstanding_tiyin"],
            "unpaid_charge_count": value["open_charges"],
            "oldest_unpaid_date": first.isoformat() if first else None,
            "overdue_days": (as_of - first).days if first else 0,
        })

    q = ((params.get("q") if params else None) or "").strip().lower()
    if q:
        rows = [r for r in rows if q in r["name"].lower() or any(q in p.lower() for p in r["places"])]
    min_amount = params.get("min_amount") if params else None
    if min_amount:
        try:
            bound = int(min_amount)
        except ValueError as exc:
            raise ValidationError("min_amount butun tiyinda bo'lishi kerak.") from exc
        rows = [r for r in rows if r["outstanding_tiyin"] >= bound]

    sort = ((params.get("sort") if params else None) or "debt").lstrip("-")
    if sort == "oldest":
        rows.sort(key=lambda r: (-r["overdue_days"], -r["outstanding_tiyin"]))
    elif sort == "name":
        rows.sort(key=lambda r: r["name"].lower())
    else:
        rows.sort(key=lambda r: (-r["outstanding_tiyin"], r["name"].lower()))
    return rows


# ================================================================ TO'LOVLAR
def payment_analytics(scope: AdminScope, period: Period) -> dict:
    start, end = period.date_from, period.date_to
    pays = metrics.payments(scope).filter(business_date__gte=start, business_date__lte=end)
    by_status = {
        r["status"]: {"count": r["n"], "amount_tiyin": r["t"] or 0}
        for r in pays.values("status").annotate(n=Count("id"), t=Sum("amount_tiyin"))
    }
    statuses = {s: by_status.get(s, {"count": 0, "amount_tiyin": 0}) for s in PaymentStatus.values}
    confirmed = statuses[PaymentStatus.CONFIRMED]
    failed = statuses[PaymentStatus.FAILED]

    channel_status = defaultdict(lambda: {s: 0 for s in PaymentStatus.values})
    for r in pays.annotate(channel=metrics.channel_expression()).values("channel", "status").annotate(n=Count("id")):
        channel_status[r["channel"]][r["status"]] = r["n"]
    mix = metrics.received_mix(scope, start, end)
    providers = []
    for key in metrics.CHANNELS:
        counts = channel_status[key]
        info = mix["channels"][key]
        providers.append({
            "key": key,
            "confirmed_tiyin": info["amount_tiyin"],
            "confirmed_count": info["count"],
            "failed_count": counts[PaymentStatus.FAILED],
            "pending_count": counts[PaymentStatus.PENDING],
            "reversed_count": counts[PaymentStatus.REVERSED],
            "share_pct": rate_pct(info["amount_tiyin"], mix["total_tiyin"]),
            "success_rate": (
                rate_pct(info["count"], info["count"] + counts[PaymentStatus.FAILED])
                if key != "CASH" else None
            ),
            "average_tiyin": info["amount_tiyin"] // info["count"] if info["count"] else None,
        })

    windows = buckets(start, end, period.granularity)
    days = metrics.received_by_day(scope, start, end)
    series = [
        {
            "date_from": s.isoformat(), "date_to": e.isoformat(),
            **{k: metrics.sum_range(days, s, e, k) for k in (*metrics.CHANNELS, "total", "count")},
        }
        for s, e in windows
    ]
    online_done = confirmed["count"] + failed["count"]
    return {
        "period": period.as_dict(),
        "kpis": {
            "confirmed": confirmed,
            "pending": statuses[PaymentStatus.PENDING],
            "failed": failed,
            "reversed": statuses[PaymentStatus.REVERSED],
            "average_tiyin": {"value": confirmed["amount_tiyin"] // confirmed["count"] if confirmed["count"] else None},
            "success_rate": {"value": rate_pct(confirmed["count"], online_done)},
        },
        "providers": providers,
        "series": series,
    }


# ================================================================ SOTUVCHILAR
def seller_analytics(scope: AdminScope, period: Period, access) -> dict:
    start, end = period.date_from, period.date_to
    active = RentalContract.objects.filter(status=ContractStatus.ACTIVE).filter(scope.sectors_q())
    active_tenants = set(active.values_list("tenant_id", flat=True))
    day_status = defaultdict(set)
    for tenant_id, status in (
        DailyCharge.objects.filter(billing_date=end, status__in=metrics.BILLABLE)
        .filter(scope.sectors_q()).values_list("tenant_id", "status")
    ):
        day_status[status].add(tenant_id)
    paid_day = day_status[DailyChargeStatus.PAID] - day_status[DailyChargeStatus.UNPAID] - day_status[DailyChargeStatus.PARTIAL]
    unpaid_day = day_status[DailyChargeStatus.UNPAID] | day_status[DailyChargeStatus.PARTIAL]

    credit = {
        r["tenant_id"]: r["t"] or 0
        for r in CreditEntry.objects.filter(tenant_id__in=sorted(active_tenants))
        .values("tenant_id").annotate(t=Sum("amount_tiyin"))
    }
    credit_holders = {t: v for t, v in credit.items() if v > 0}
    debt_total = metrics.debt_series(scope, [end])[end]
    debtor_count = metrics.debtor_count(scope, end)

    confirmed = metrics.payments(scope).filter(
        status=PaymentStatus.CONFIRMED, business_date__gte=start, business_date__lte=end
    )
    per_tenant = defaultdict(int)
    for tenant_id, n in confirmed.values("tenant_id").annotate(n=Count("id")).values_list("tenant_id", "n"):
        per_tenant[tenant_id] = n
    frequency = {"0": 0, "1": 0, "2_5": 0, "6_15": 0, "16_plus": 0}
    for tenant_id in active_tenants:
        n = per_tenant.get(tenant_id, 0)
        key = "0" if n == 0 else "1" if n == 1 else "2_5" if n <= 5 else "6_15" if n <= 15 else "16_plus"
        frequency[key] += 1
    method_tenants = {
        r["channel"]: r["n"]
        for r in confirmed.annotate(channel=metrics.channel_expression())
        .values("channel").annotate(n=Count("tenant_id", distinct=True))
    }
    return {
        "period": period.as_dict(),
        "kpis": {
            "active_sellers": {"value": len(active_tenants)},
            "debtors": {"value": debtor_count},
            "paid_on_day": {"value": len(paid_day), "date": end.isoformat()},
            "unpaid_on_day": {"value": len(unpaid_day), "date": end.isoformat()},
            "credit_holders": {"value": len(credit_holders), "amount_tiyin": sum(credit_holders.values())},
            "average_debt": {"value": debt_total // debtor_count if debtor_count else None},
        },
        "method_distribution": [
            {"key": key, "seller_count": method_tenants.get(key, 0)} for key in metrics.CHANNELS
        ],
        "payment_frequency": [{"bucket": k, "seller_count": v} for k, v in frequency.items()],
        "top_debtors": debtor_rows(scope, end, {}, access)[:10],
    }


# ================================================================ FILTR LUG'ATLARI
def lookups(scope: AdminScope) -> dict:
    """Filtr ro'yxatlari (bozor, sektor, pattachi, kassir) — faqat qamrov ichida."""
    markets = Market.objects.filter(id__in=sorted(scope.visible_market_ids)).order_by("name")
    sectors = Sector.objects.filter(id__in=sorted(scope.sector_ids)).order_by("market_id", "code")
    collector_ids = RoleAssignment.objects.active().filter(
        role=Role.COLLECTOR, sector_id__in=sorted(scope.sector_ids)
    ).values_list("user_id", flat=True)
    cashier_ids = RoleAssignment.objects.active().filter(
        role=Role.CASHIER, market_id__in=sorted(scope.market_ids)
    ).values_list("user_id", flat=True)
    from apps.users.models import User

    def people(ids):
        return [
            {"id": u.id, "public_id": str(u.public_id), "full_name": u.full_name, "status": u.status}
            for u in User.objects.filter(id__in=ids).order_by("full_name")
        ]

    return {
        "markets": [
            {"id": m.id, "public_id": str(m.public_id), "code": m.code, "name": m.name,
             "is_active": m.is_active, "full_access": m.id in scope.market_ids}
            for m in markets
        ],
        "sectors": [
            {"id": s.id, "public_id": str(s.public_id), "code": s.code, "name": s.name,
             "market_id": s.market_id, "is_active": s.is_active}
            for s in sectors
        ],
        "collectors": people(collector_ids),
        "cashiers": people(cashier_ids),
        "providers": ["CLICK", "PAYME", "CASH"],
    }


# ================================================================ GLOBAL QIDIRUV
def global_search(scope: AdminScope, access, query: str, *, limit: int = 6) -> dict:
    """
    Guruhlangan qidiruv. Har bir guruh o'z ruxsati bilan: ruxsat bo'lmasa guruh
    umuman qaytarilmaydi (hatto «0 ta» ham — mavjudlik faktining o'zi ma'lumot).
    """
    from apps.users.models import User

    q = query.strip()
    if len(q) < 2:
        return {"query": q, "groups": []}
    groups = []

    if access.has_permission(Permission.USER_VIEW):
        tenants = Tenant.objects.filter(
            Q(contracts__market_place__sector_id__in=sorted(scope.sector_ids))
            | Q(market_id__in=sorted(scope.market_ids))
        ).filter(
            Q(display_name__icontains=q) | Q(user__full_name__icontains=q)
            | Q(user__phone_normalized__icontains=q) | Q(contracts__market_place__code__icontains=q)
        ).select_related("user", "market").distinct()[:limit]
        groups.append({"key": "sellers", "label": "Sotuvchilar", "results": [
            {"title": t.name, "subtitle": f"{t.market.name} · {t.user.phone_normalized}",
             "link": f"/sellers/{t.user.public_id}"}
            for t in tenants
        ]})
        staff = []
        from apps.reports.analytics.people import _cashier_markets, _portfolios

        collector_ids = set(_portfolios(scope))
        cashier_ids = set(_cashier_markets(scope))
        for user in User.objects.filter(id__in=collector_ids | cashier_ids).filter(
            Q(full_name__icontains=q) | Q(phone_normalized__icontains=q)
        )[:limit]:
            kind = "collectors" if user.id in collector_ids else "cashiers"
            staff.append({
                "title": user.full_name,
                "subtitle": "Pattachi" if kind == "collectors" else "Kassir",
                "link": f"/{kind}/{user.public_id}",
            })
        groups.append({"key": "staff", "label": "Pattachi va kassirlar", "results": staff})

    if access.has_permission(Permission.STRUCTURE_VIEW):
        from apps.shops.models import MarketPlace

        places = MarketPlace.objects.filter(
            sector_id__in=sorted(scope.sector_ids), code__icontains=q
        ).select_related("sector")[:limit]
        groups.append({"key": "places", "label": "Savdo joylari", "results": [
            {"title": p.code, "subtitle": f"{p.sector.code} sektori · {p.status}",
             "link": f"/places?search={p.code}"}
            for p in places
        ]})
        contract_q = (
            Q(tenant__display_name__icontains=q) | Q(tenant__user__full_name__icontains=q)
            | Q(market_place__code__icontains=q)
        )
        if len(q) >= 8:
            # Shartnomaning alohida «raqami» yo'q — tashqi identifikator public_id.
            contract_q |= Q(public_id__icontains=q)
        contracts = RentalContract.objects.filter(scope.sectors_q()).filter(
            contract_q
        ).select_related("tenant", "market_place")[:limit]
        groups.append({"key": "contracts", "label": "Shartnomalar", "results": [
            {"title": f"{c.market_place.code} · {c.tenant.name}", "subtitle": c.status,
             "link": f"/contracts/{c.public_id}"}
            for c in contracts
        ]})

    if access.has_permission(Permission.PAYMENT_VIEW):
        pay_q = Q(tenant__display_name__icontains=q) | Q(provider_transactions__provider_event_id__icontains=q)
        if len(q) >= 8:
            pay_q |= Q(public_id__icontains=q)
        payments = metrics.payments(scope).filter(pay_q).select_related("tenant").distinct().order_by(
            "-created_at"
        )[:limit]
        groups.append({"key": "payments", "label": "To'lovlar", "results": [
            {"title": f"{p.amount_tiyin // 100:,} so'm".replace(",", " "),
             "subtitle": f"{p.tenant.name if p.tenant_id else '—'} · {p.status} · {p.provider or p.method}",
             "link": f"/payments/{p.public_id}"}
            for p in payments
        ]})

    if access.has_permission(Permission.CASHBOX_VIEW) and scope.market_ids:
        handovers = CashHandover.objects.filter(
            market_id__in=sorted(scope.market_ids), reference__icontains=q
        ).select_related("collector")[:limit]
        groups.append({"key": "handovers", "label": "Topshiriqlar", "results": [
            {"title": h.reference, "subtitle": f"{h.collector.full_name} · {h.status}",
             "link": f"/handovers/{h.public_id}"}
            for h in handovers
        ]})

    return {"query": q, "groups": [g for g in groups if g["results"]]}
