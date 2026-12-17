"""
Admin dashboard agregatlari.

Halollik qoidasi: hali mavjud bo'lmagan ma'lumot NOL sifatida ko'rsatilmaydi.
Ma'lumot manbai ulanmagan bo'lsa `null` qaytariladi va frontend uni «hali
mavjud emas» deb ko'rsatadi — soxta nol raqam adminni chalg'itardi.

69-bo'lim: pattachi panelidagi har bir muhim amal (naqd qabul qilish,
QR to'lovi, kassaga topshirish, qo'ldagi naqd) shu yerdan ko'rinadi.
"""

from __future__ import annotations

from datetime import date, timedelta

from django.db.models import Count, Q, Sum

from apps.billing.constants import DailyChargeStatus
from apps.billing.models import DailyCharge
from apps.contracts.models import ContractStatus, RentalContract
from apps.roles.constants import Role
from apps.users.constants import TelegramLinkStatus, UserStatus
from apps.users.models import User
from core.dates import business_today


def _scope(queryset, access, field: str = "market_place__sector_id"):
    """Foydalanuvchi qamrovi bilan cheklaydi."""
    return queryset.filter(**{f"{field}__in": list(access.sector_ids)})


def dashboard(access, *, as_of: date | None = None) -> dict:
    """
    ESKI (v1) dashboard javobi — shakli saqlangan, lekin raqamlar endi
    `apps.reports.metrics` dan: «undirildi» = taqsimot (qisman to'lov ham
    kiradi), qarz = PARTIAL to'langan qismi ayrilgan qoldiq. Ilgari bu yerda
    faqat PAID hisoblanmalar sanalardi va qarz oshirib ko'rsatilardi.
    Yangi panel `analytics/overview/` dan foydalanadi.
    """
    from apps.reports import metrics
    from apps.reports.scope import build_admin_scope

    as_of = as_of or business_today()
    scope = build_admin_scope(access)

    today_charges = metrics.charges(scope).filter(billing_date=as_of)
    all_open = _scope(
        DailyCharge.objects.filter(
            status__in=DailyChargeStatus.open_statuses(), billing_date__lte=as_of
        ),
        access,
    )

    today = today_charges.aggregate(
        expected=Sum("payable_amount_tiyin"),
        count=Count("id"),
        paid_count=Count("id", filter=Q(status=DailyChargeStatus.PAID)),
    )
    expected = today["expected"] or 0
    collected = metrics.collected_total(scope, as_of, as_of)

    total_debt = metrics.outstanding_by(scope, as_of, None).get("_all", {}).get(
        "outstanding_tiyin", 0
    )

    return {
        "as_of": as_of.isoformat(),
        "today": {
            "expected_tiyin": expected,
            "collected_tiyin": collected,
            "outstanding_tiyin": expected - collected,
            "charge_count": today["count"] or 0,
            "paid_count": today["paid_count"] or 0,
            "collection_rate": round(collected / expected * 100, 1) if expected else None,
        },
        "debt": {
            "total_outstanding_tiyin": total_debt,
            "debtor_count": all_open.values("tenant_id").distinct().count(),
        },
        "payment_methods": payment_methods(access, as_of=as_of),
        "cash_chain": cash_chain(access, as_of=as_of),
        "sectors": sector_breakdown(access, as_of=as_of),
        "trend": daily_trend(access, as_of=as_of, days=7),
        "debt_trend": debt_trend(access, as_of=as_of, days=14),
        "people": people_summary(access),
    }


def _scope_payments(queryset, access):
    """To'lovlarni foydalanuvchi qamrovi bilan cheklaydi."""
    return queryset.filter(market_id__in=list(access.market_ids))


def payment_methods(access, *, as_of: date | None = None) -> dict:
    """
    Bugungi pul qaysi kanal orqali keldi.

    Manba — TAQSIMOT (allocation), to'lov summasi emas: bugungi kunni
    yopgan pul bilan bugun kelgan pul boshqa-boshqa raqamlar. Bu yerda
    birinchisi kerak, shunda `expected − collected = outstanding`
    arifmetikasi buzilmaydi.
    """
    from apps.payments.constants import PaymentMethod, PaymentStatus
    from apps.payments.models import PaymentAllocation

    as_of = as_of or business_today()

    allocations = PaymentAllocation.objects.filter(
        daily_charge__billing_date=as_of, payment__status=PaymentStatus.CONFIRMED
    )
    allocations = allocations.filter(
        daily_charge__market_place__sector_id__in=list(access.sector_ids)
    )
    rows = allocations.values("payment__method").annotate(total=Sum("amount_tiyin"))
    by_method = {r["payment__method"]: r["total"] or 0 for r in rows}

    from apps.reports import metrics
    from apps.reports.scope import build_admin_scope

    received = metrics.payments(build_admin_scope(access)).filter(
        status=PaymentStatus.CONFIRMED, business_date=as_of
    ).aggregate(
        total=Sum("amount_tiyin"),
        count=Count("id"),
        cash=Sum("amount_tiyin", filter=Q(method=PaymentMethod.CASH)),
        online=Sum("amount_tiyin", filter=Q(method=PaymentMethod.ONLINE)),
    )

    return {
        "today_cash_tiyin": by_method.get(PaymentMethod.CASH, 0),
        "today_online_tiyin": by_method.get(PaymentMethod.ONLINE, 0),
        "received_total_tiyin": received["total"] or 0,
        "received_cash_tiyin": received["cash"] or 0,
        "received_online_tiyin": received["online"] or 0,
        "payment_count": received["count"] or 0,
    }


def cash_chain(access, *, as_of: date | None = None) -> dict:
    """
    Naqd zanjirining holati: kimda qancha pul turibdi.

    F-5: pattachi qoldig'i saqlanmaydi, hisoblanadi. Bu yerda ham xuddi
    shu formula ishlatiladi, faqat barcha pattachilar kesimida.
    """
    from apps.cash.constants import CashDeclarationStatus
    from apps.cash.models import CashDeclaration
    from apps.cashbox.constants import HandoverStatus
    from apps.cashbox.models import CashboxEntry, CashHandover
    from apps.payments.constants import PaymentMethod, PaymentStatus
    from apps.payments.models import Payment

    from apps.reports.scope import build_admin_scope

    as_of = as_of or business_today()
    market_ids = sorted(build_admin_scope(access).market_ids)

    cash_payments = Payment.objects.filter(
        method=PaymentMethod.CASH, status=PaymentStatus.CONFIRMED
    )
    handovers = CashHandover.objects.all()
    declarations = CashDeclaration.objects.all()
    entries = CashboxEntry.objects.all()
    cash_payments = cash_payments.filter(market_id__in=market_ids)
    handovers = handovers.filter(market_id__in=market_ids)
    declarations = declarations.filter(market_id__in=market_ids)
    entries = entries.filter(market_id__in=market_ids)

    received = cash_payments.aggregate(total=Sum("amount_tiyin"))["total"] or 0
    confirmed_handovers = (
        handovers.filter(status=HandoverStatus.CONFIRMED).aggregate(
            total=Sum("amount_tiyin")
        )["total"]
        or 0
    )

    per_collector = list(
        cash_payments.values("collected_by_id", "collected_by__full_name")
        .annotate(received_tiyin=Sum("amount_tiyin"))
        .order_by("-received_tiyin")[:20]
    )
    handed_by_collector = {
        row["collector_id"]: row["total"] or 0
        for row in handovers.filter(status=HandoverStatus.CONFIRMED)
        .values("collector_id")
        .annotate(total=Sum("amount_tiyin"))
    }
    collectors = [
        {
            "collector_id": row["collected_by_id"],
            "full_name": row["collected_by__full_name"],
            "received_tiyin": row["received_tiyin"] or 0,
            "handed_over_tiyin": handed_by_collector.get(row["collected_by_id"], 0),
            "in_hand_tiyin": (row["received_tiyin"] or 0)
            - handed_by_collector.get(row["collected_by_id"], 0),
        }
        for row in per_collector
        if row["collected_by_id"]
    ]

    return {
        "collector_cash_in_hand_tiyin": received - confirmed_handovers,
        "cashbox_balance_tiyin": entries.aggregate(total=Sum("amount_tiyin"))["total"] or 0,
        "pending_handovers_tiyin": handovers.filter(
            status=HandoverStatus.PENDING
        ).aggregate(total=Sum("amount_tiyin"))["total"]
        or 0,
        "pending_handovers_count": handovers.filter(
            status=HandoverStatus.PENDING
        ).count(),
        "disputed_handovers_count": handovers.filter(
            status=HandoverStatus.DISPUTED
        ).count(),
        "waiting_cash_confirmations": declarations.filter(
            status=CashDeclarationStatus.WAITING_COLLECTOR_CONFIRMATION
        ).count(),
        "disputed_cash_declarations": declarations.filter(
            status=CashDeclarationStatus.DISPUTED
        ).count(),
        "collectors": collectors,
    }


def sector_breakdown(access, *, as_of: date | None = None) -> list[dict]:
    as_of = as_of or business_today()
    from apps.reports import metrics
    from apps.reports.scope import build_admin_scope

    scope = build_admin_scope(access)
    queryset = metrics.charges(scope).filter(billing_date=as_of)
    collected = {
        row["daily_charge__market_place__sector__code"]: row["t"] or 0
        for row in metrics.confirmed_allocations(scope)
        .filter(daily_charge__billing_date=as_of)
        .values("daily_charge__market_place__sector__code")
        .annotate(t=Sum("amount_tiyin"))
    }
    rows = list(
        queryset.values(
            "market_place__sector__code", "market_place__sector__name"
        )
        .annotate(
            expected_tiyin=Sum("payable_amount_tiyin"),
            charge_count=Count("id"),
        )
        .order_by("market_place__sector__code")
    )
    for row in rows:
        row["collected_tiyin"] = collected.get(row["market_place__sector__code"], 0)
    return rows


def daily_trend(access, *, as_of: date | None = None, days: int = 7) -> list[dict]:
    """Oxirgi N kunning kunlik ko'rsatkichlari — bitta agregat so'rov."""
    as_of = as_of or business_today()
    start = as_of - timedelta(days=days - 1)

    from apps.reports import metrics
    from apps.reports.scope import build_admin_scope

    scope = build_admin_scope(access)
    expected = metrics.charged_by_day(scope, start, as_of)
    collected = metrics.collected_by_day(scope, start, as_of)
    rows = {
        day: {"expected_tiyin": expected.get(day, 0), "collected_tiyin": collected.get(day, 0)}
        for day in set(expected) | set(collected)
    }
    # Hisoblanmasi yo'q kunlar ham ko'rinsin — grafikda teshik qolmasin.
    result = []
    for offset in range(days):
        day = start + timedelta(days=offset)
        row = rows.get(day)
        result.append({
            "date": day.isoformat(),
            "expected_tiyin": (row or {}).get("expected_tiyin") or 0,
            "collected_tiyin": (row or {}).get("collected_tiyin") or 0,
        })
    return result


def debt_trend(access, *, as_of: date | None = None, days: int = 14) -> list[dict]:
    """
    Kunlik qarz dinamikasi.

    Har bir kun uchun O'SHA KUNGACHA to'plangan yopilmagan qoldiq. Bu
    «qarz o'smoqdami yoki kamaymoqdami» degan savolga javob beradi —
    bitta kunlik raqamdan ko'ra ancha foydali.
    """
    as_of = as_of or business_today()
    start = as_of - timedelta(days=days - 1)

    from apps.reports import metrics
    from apps.reports.scope import build_admin_scope

    days_list = [start + timedelta(days=offset) for offset in range(days)]
    points = metrics.debt_series(build_admin_scope(access), days_list)
    return [{"date": day.isoformat(), "outstanding_tiyin": points[day]} for day in days_list]


def people_summary(access) -> dict:
    """Foydalanuvchilar bo'yicha qisqa statistika."""

    market_ids, sector_ids = list(access.market_ids), list(access.sector_ids)
    sellers = User.objects.filter(tenants__market_id__in=market_ids).distinct()
    collectors = User.objects.filter(
        role_assignments__role=Role.COLLECTOR,
        role_assignments__sector_id__in=sector_ids,
    ).distinct()
    cashiers = User.objects.filter(
        role_assignments__role=Role.CASHIER,
        role_assignments__market_id__in=market_ids,
    ).distinct()
    users = User.objects.filter(
        Q(tenants__market_id__in=market_ids)
        | Q(role_assignments__market_id__in=market_ids)
        | Q(role_assignments__sector_id__in=sector_ids)
        | Q(role_assignments__organization_id__in=access.organization_ids)
    ).distinct()
    return {
        "sellers": sellers.count(),
        "collectors": collectors.count(),
        "cashiers": cashiers.count(),
        "telegram_linked": users.filter(
            telegram_link_status=TelegramLinkStatus.LINKED
        ).count(),
        "awaiting_telegram": users.filter(status=UserStatus.INVITED).count(),
        "suspended": users.filter(status=UserStatus.SUSPENDED).count(),
    }


def structure_tree(access) -> list[dict]:
    """Formalar uchun bozor → sektor → bo'sh savdo joylari daraxti."""
    from apps.markets.models import Market
    from apps.shops.models import MarketPlace

    markets = Market.objects.filter(
        is_active=True, id__in=list(access.market_ids)
    ).prefetch_related("sectors")

    occupied = set(
        RentalContract.objects.filter(status=ContractStatus.ACTIVE).values_list(
            "market_place_id", flat=True
        )
    )
    places_by_sector: dict[int, list] = {}
    for place in MarketPlace.objects.filter(
        sector__market__in=markets
    ).order_by("code"):
        places_by_sector.setdefault(place.sector_id, []).append(place)

    return [
        {
            "id": market.id,
            "code": market.code,
            "name": market.name,
            "sectors": [
                {
                    "id": sector.id,
                    "code": sector.code,
                    "name": sector.name,
                    "places": [
                        {
                            "id": p.id,
                            "code": p.code,
                            "is_occupied": p.id in occupied,
                        }
                        for p in places_by_sector.get(sector.id, [])
                    ],
                }
                for sector in market.sectors.all()
                if sector.is_active
                and (
                    sector.id in access.sector_ids
                )
            ],
        }
        for market in markets
    ]
