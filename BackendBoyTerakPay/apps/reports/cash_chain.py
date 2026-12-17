"""
Naqd pul zanjiri — pattachi ledgeri, kassa board va global ledger.

ASOSIY KAFOLAT: pattachi ledgerining yakuniy qoldig'i `metrics.collector_cash_balances`
bergan qo'ldagi naqd bilan TIYINMA-TIYIN teng. Ledger alohida formula emas —
o'sha formulaning hodisalarga yoyilgan ko'rinishi:

    qo'ldagi naqd = Σ tasdiqlangan naqd to'lov (collected_by)
                  − Σ kassir tasdiqlagan topshiriq

Hodisalar:
  + to'lov tasdiqlandi (confirmed_at)
  − to'lov bekor qilindi (reversed_at) — tasdiqlangan to'lov reversal bo'lsa,
    u formula yig'indisidan chiqadi; ledgerda bu alohida chiqim qatori;
  − topshiriq kassir tomonidan tasdiqlandi (confirmed_at);
  0 topshiriq yaratildi / nizoli / bekor qilindi — qoldiqqa ta'sir qilmaydi,
    lekin «band» holatni tushuntirish uchun ko'rsatiladi.

Hech narsa yozilmaydi — bu modul faqat O'QIYDI.
"""

from __future__ import annotations

from datetime import date, datetime, time, timedelta

from django.db.models import Count, Q, Sum
from django.utils import timezone

from apps.cash.constants import CashDeclarationStatus
from apps.cash.models import CashDeclaration
from apps.cashbox.constants import CashboxEntryType, HandoverStatus
from apps.cashbox.models import CashboxEntry, CashHandover
from apps.payments.constants import PaymentMethod, PaymentStatus
from apps.payments.models import Payment
from apps.reports import metrics
from apps.reports.scope import AdminScope

LEDGER_MAX_DAYS = 93


def _start(day: date) -> datetime:
    return timezone.make_aware(datetime.combine(day, time.min))


def _iso(value) -> str | None:
    return value.isoformat() if value else None


# ================================================================ pattachi ledgeri
def _collector_events(collector_id: int, market_ids) -> list[dict]:
    """Pattachi naqdiga oid BARCHA hodisalar (vaqt tartibida, eng eskisi birinchi)."""
    market_ids = sorted(market_ids)
    events: list[dict] = []

    payments = (
        Payment.objects.filter(
            collected_by_id=collector_id, method=PaymentMethod.CASH, market_id__in=market_ids,
            confirmed_at__isnull=False,
        )
        .select_related("tenant", "market_place")
        .only(
            "public_id", "amount_tiyin", "status", "confirmed_at", "reversed_at", "source",
            "reversal_reason", "tenant__display_name", "market_place__code",
        )
    )
    for p in payments:
        seller = p.tenant.name if p.tenant_id else None
        shop = p.market_place.code if p.market_place_id else None
        base = {
            "source_type": "PAYMENT", "source_public_id": str(p.public_id),
            "link": f"/payments/{p.public_id}", "seller": seller, "shop": shop,
        }
        events.append({
            **base, "at": p.confirmed_at, "type": "CASH_COLLECTED",
            "direction": "IN", "amount_tiyin": p.amount_tiyin, "effect_tiyin": p.amount_tiyin,
            "note": "Sotuvchi e'loni tasdiqlandi" if p.source == "SELLER_DECLARED_CASH" else "Naqd qabul qilindi",
        })
        if p.status == PaymentStatus.REVERSED and p.reversed_at:
            events.append({
                **base, "at": p.reversed_at, "type": "PAYMENT_REVERSED",
                "direction": "OUT", "amount_tiyin": p.amount_tiyin, "effect_tiyin": -p.amount_tiyin,
                "note": p.reversal_reason or "To'lov bekor qilindi",
            })

    handovers = CashHandover.objects.filter(
        collector_id=collector_id, market_id__in=market_ids
    ).select_related("cashier")
    for h in handovers:
        base = {
            "source_type": "HANDOVER", "source_public_id": str(h.public_id),
            "link": f"/handovers/{h.public_id}", "seller": None, "shop": None,
            "reference": h.reference,
        }
        events.append({
            **base, "at": h.created_at, "type": "HANDOVER_CREATED", "direction": "HOLD",
            "amount_tiyin": h.amount_tiyin, "effect_tiyin": 0,
            "note": f"{h.reference} kassaga yuborildi (kassir tasdig'igacha qoldiq o'zgarmaydi)",
        })
        if h.status == HandoverStatus.CONFIRMED and h.confirmed_at:
            events.append({
                **base, "at": h.confirmed_at, "type": "HANDOVER_CONFIRMED", "direction": "OUT",
                "amount_tiyin": h.amount_tiyin, "effect_tiyin": -h.amount_tiyin,
                "note": f"{h.reference} kassir {h.cashier.full_name if h.cashier_id else ''} qabul qildi".strip(),
                "actor": h.cashier.full_name if h.cashier_id else None,
            })
        elif h.status == HandoverStatus.DISPUTED and h.disputed_at:
            events.append({
                **base, "at": h.disputed_at, "type": "HANDOVER_DISPUTED", "direction": "HOLD",
                "amount_tiyin": h.amount_tiyin, "effect_tiyin": 0,
                "note": h.dispute_note or "Nizo — pul pattachida band",
                "actor": h.cashier.full_name if h.cashier_id else None,
            })
        elif h.status == HandoverStatus.CANCELLED and h.cancelled_at:
            events.append({
                **base, "at": h.cancelled_at, "type": "HANDOVER_CANCELLED", "direction": "HOLD",
                "amount_tiyin": h.amount_tiyin, "effect_tiyin": 0,
                "note": h.cancel_reason or "Topshiriq bekor qilindi — pul pattachida qoladi",
            })

    from apps.cashbox.constants import CashboxEntryType
    from apps.cashbox.models import CashboxEntry

    for entry in CashboxEntry.objects.filter(
        entry_type=CashboxEntryType.REVERSAL, handover__collector_id=collector_id,
        market_id__in=market_ids,
    ).select_related("handover"):
        events.append({
            "source_type": "CASHBOX_ENTRY", "source_public_id": str(entry.public_id),
            "link": f"/cashbox?market={entry.market_id}", "seller": None, "shop": None,
            "reference": entry.handover.reference if entry.handover_id else None,
            "at": entry.created_at, "type": "CASH_RETURNED", "direction": "IN",
            "amount_tiyin": -entry.amount_tiyin, "effect_tiyin": -entry.amount_tiyin,
            "note": entry.note or "Bekor qilingan to'lov naqdi kassadan qaytarildi",
        })

    # Bir lahzadagi hodisalar: kirim chiqimdan oldin (qoldiq hech qachon soxta manfiy bo'lmasin).
    order = {"IN": 0, "HOLD": 1, "OUT": 2}
    events.sort(key=lambda e: (e["at"], order[e["direction"]]))
    return events


def collector_ledger(collector_id: int, market_ids, *, date_from: date | None, date_to: date | None) -> dict:
    events = _collector_events(collector_id, market_ids)
    start = _start(date_from) if date_from else None
    end = _start(date_to + timedelta(days=1)) if date_to else None

    opening = 0
    balance = 0
    rows = []
    for event in events:
        if start and event["at"] < start:
            opening += event["effect_tiyin"]
            balance = opening
            continue
        if end and event["at"] >= end:
            break
        balance += event["effect_tiyin"]
        rows.append({**event, "at": _iso(event["at"]), "balance_after_tiyin": balance})

    current = metrics.collector_cash_balances([collector_id], market_ids)[collector_id]
    total = sum(e["effect_tiyin"] for e in events)
    return {
        "opening_balance_tiyin": opening,
        "closing_balance_tiyin": balance if rows else opening,
        "totals": {
            "in_tiyin": sum(r["effect_tiyin"] for r in rows if r["effect_tiyin"] > 0),
            "out_tiyin": -sum(r["effect_tiyin"] for r in rows if r["effect_tiyin"] < 0),
        },
        "current_balance_tiyin": current["in_hand_tiyin"],
        # O'z-o'zini tekshirish: hodisalar yig'indisi formula bilan mos bo'lishi shart.
        "consistent": total == current["in_hand_tiyin"],
        "pending_handover_tiyin": current["pending_handover_tiyin"],
        "disputed_handover_tiyin": current["disputed_handover_tiyin"],
        "rows": list(reversed(rows)),
    }


# ================================================================ pattachi umumiy
def collector_overview(user, portfolio, scope: AdminScope) -> dict:
    """Profil sarlavhasi va KPI: bugun/hafta/oy, qo'lda, band, tashriflar, reyting."""
    from apps.collectors.models import CollectionVisit, CollectorAssignment
    from apps.reports.analytics.people import _portfolios
    from apps.shops.models import MarketPlace, MarketPlaceStatus
    from core.dates import business_today

    today = business_today()
    market_ids = sorted(scope.market_ids)
    cash = Payment.objects.filter(
        collected_by=user, method=PaymentMethod.CASH, status=PaymentStatus.CONFIRMED,
        market_id__in=market_ids,
    )

    def collected_since(day: date) -> int:
        return cash.filter(confirmed_at__gte=_start(day)).aggregate(t=Sum("amount_tiyin"))["t"] or 0

    week_start = today - timedelta(days=today.weekday())
    month_start = today.replace(day=1)
    balance = metrics.collector_cash_balances([user.id], market_ids)[user.id]
    handed_today = CashHandover.objects.filter(
        collector=user, status=HandoverStatus.CONFIRMED, confirmed_at__gte=_start(today)
    ).aggregate(t=Sum("amount_tiyin"))["t"] or 0

    # Qamrov: pattachi boshqa bozorda ham ishlasa, o'sha e'lonlar bu yerga kirmaydi.
    declarations = CashDeclaration.objects.filter(collector=user).filter(
        scope.entity_q("market_id", "market_place__sector_id")
    )
    decl = declarations.aggregate(
        total=Count("id"),
        confirmed=Count("id", filter=Q(status=CashDeclarationStatus.COLLECTOR_CONFIRMED)),
        cancelled=Count("id", filter=Q(status=CashDeclarationStatus.CANCELLED)),
        rejected=Count("id", filter=Q(status=CashDeclarationStatus.REJECTED)),
        waiting=Count("id", filter=Q(status=CashDeclarationStatus.WAITING_COLLECTOR_CONFIRMATION)),
        waiting_t=Sum("amount_tiyin", filter=Q(status=CashDeclarationStatus.WAITING_COLLECTOR_CONFIRMATION)),
        disputed=Count("id", filter=Q(status=CashDeclarationStatus.DISPUTED)),
    )

    active_places = MarketPlace.objects.filter(portfolio.q(), status=MarketPlaceStatus.OCCUPIED)
    assigned_count = active_places.count()
    visited_today = CollectionVisit.objects.filter(
        collector=user, billing_date=today, market_place__in=active_places
    ).values("market_place_id").distinct().count()

    debtor_shops = metrics.outstanding_by(
        scope, today, "market_place_id", extra=portfolio.q("market_place__")
    )
    debtor_count = sum(1 for v in debtor_shops.values() if v["outstanding_tiyin"] > 0)
    portfolio_outstanding = sum(max(v["outstanding_tiyin"], 0) for v in debtor_shops.values())

    # Bugungi yig'im rejasi: portfel joylarining bugungi hisoblanmalari.
    from apps.billing.models import DailyCharge

    today_plan = DailyCharge.objects.filter(
        portfolio.q("market_place__"), billing_date=today
    ).exclude(status="CANCELLED").aggregate(t=Sum("payable_amount_tiyin"))["t"] or 0
    collected_today = collected_since(today)

    # Reyting: shu oy qabul qilingan naqd bo'yicha, qamrovdagi pattachilar orasida.
    peers = list(_portfolios(scope))
    ranking = {
        row["collected_by_id"]: row["t"] or 0
        for row in Payment.objects.filter(
            collected_by_id__in=peers, method=PaymentMethod.CASH, status=PaymentStatus.CONFIRMED,
            market_id__in=market_ids, confirmed_at__gte=_start(month_start),
        ).values("collected_by_id").annotate(t=Sum("amount_tiyin"))
    }
    ordered = sorted(peers, key=lambda cid: -ranking.get(cid, 0))
    rank = ordered.index(user.id) + 1 if user.id in ordered else None

    last_payment = cash.order_by("-confirmed_at").values_list("confirmed_at", flat=True).first()
    last_visit = CollectionVisit.objects.filter(collector=user).order_by("-visited_at").values_list("visited_at", flat=True).first()
    last_activity = max([x for x in (last_payment, last_visit) if x], default=None)

    from apps.reports.analytics import finance

    alerts = []
    if balance["in_hand_tiyin"] >= finance.collector_cash_limit_tiyin():
        alerts.append({"severity": "high", "title": "Qo'lidagi naqd chegaradan oshgan",
                       "detail": f"Chegara {finance.collector_cash_limit_tiyin() // 100} so'm"})
    old_pending = CashHandover.objects.filter(
        collector=user, status=HandoverStatus.PENDING,
        created_at__lt=timezone.now() - timedelta(hours=finance.pending_handover_hours()),
    ).count()
    if old_pending:
        alerts.append({"severity": "medium", "title": f"{old_pending} ta topshiriq uzoq kutmoqda",
                       "detail": f"{finance.pending_handover_hours()} soatdan ortiq"})
    if decl["total"] >= 5 and decl["rejected"] * 100 >= decl["total"] * 20:
        alerts.append({"severity": "medium", "title": "Rad etilgan e'lonlar ulushi yuqori",
                       "detail": f"{decl['rejected']} / {decl['total']}"})
    if balance["disputed_handover_count"]:
        alerts.append({"severity": "high", "title": f"{balance['disputed_handover_count']} ta nizoli topshiriq",
                       "detail": "Admin qarori kerak"})

    assignments = CollectorAssignment.objects.active().filter(collector=user).select_related("sector__market")
    return {
        "collector": {
            "id": user.id,
            "public_id": str(user.public_id),
            "full_name": user.full_name,
            "phone": user.phone_normalized,
            "status": user.status,
            "telegram_linked": user.is_telegram_linked,
            "markets": sorted({a.sector.market.name for a in assignments}),
            "sectors": [{"id": a.sector_id, "code": a.sector.code, "name": a.sector.name} for a in assignments],
            "last_activity_at": _iso(last_activity),
        },
        "kpis": {
            "collected_today_tiyin": collected_today,
            "today_plan_tiyin": today_plan,
            # Reja − shu pattachi bugun olgan naqd (online to'lovlar kirmaydi).
            "today_remaining_tiyin": max(today_plan - collected_today, 0),
            "portfolio_outstanding_tiyin": portfolio_outstanding,
            "collected_week_tiyin": collected_since(week_start),
            "collected_month_tiyin": collected_since(month_start),
            "in_hand_tiyin": balance["in_hand_tiyin"],
            "handed_over_today_tiyin": handed_today,
            "handed_over_total_tiyin": balance["handed_over_tiyin"],
            "pending_handover_tiyin": balance["pending_handover_tiyin"],
            "pending_handover_count": balance["pending_handover_count"],
            "disputed_handover_count": balance["disputed_handover_count"],
            "waiting_declaration_count": decl["waiting"],
            "waiting_declaration_tiyin": decl["waiting_t"] or 0,
            "rejected_declaration_count": decl["rejected"],
            "confirmed_declaration_count": decl["confirmed"],
            "cancelled_declaration_count": decl["cancelled"],
            "declaration_count": decl["total"],
            "disputed_declaration_count": decl["disputed"],
            "debtor_shop_count": debtor_count,
            "assigned_shop_count": assigned_count,
            "visited_today": visited_today,
            "unvisited_today": max(assigned_count - visited_today, 0),
            "efficiency_pct": round(visited_today * 100 / assigned_count, 1) if assigned_count else None,
            "rank": rank,
            "rank_of": len(ordered),
        },
        "alerts": alerts,
    }


def collector_visits(user, portfolio, params) -> dict:
    """Bugungi marshrut (portfel joylari + bugungi tashrif) va tashrif tarixi."""
    from apps.collectors.models import CollectionVisit
    from apps.contracts.models import ContractStatus, RentalContract
    from apps.reports.periods import _parse_date
    from apps.shops.models import MarketPlace, MarketPlaceStatus
    from core.dates import business_today

    day = _parse_date(params.get("date"), "date") or business_today()
    places = list(
        MarketPlace.objects.filter(portfolio.q(), status=MarketPlaceStatus.OCCUPIED)
        .select_related("sector").order_by("sector__code", "collection_order", "code")
    )
    visits = {}
    for v in CollectionVisit.objects.filter(collector=user, billing_date=day).order_by("visited_at"):
        visits[v.market_place_id] = v
    sellers = dict(
        RentalContract.objects.filter(market_place__in=places, status=ContractStatus.ACTIVE)
        .values_list("market_place_id", "tenant__display_name")
    )
    route = [
        {
            "place_public_id": str(p.public_id), "code": p.code, "sector": p.sector.code,
            "order": p.collection_order, "seller": sellers.get(p.id),
            "visited_at": _iso(visits[p.id].visited_at) if p.id in visits else None,
            "result": visits[p.id].result if p.id in visits else None,
            "note": visits[p.id].note if p.id in visits else "",
        }
        for p in places
    ]

    history = CollectionVisit.objects.filter(collector=user).select_related("market_place", "sector")
    date_from = _parse_date(params.get("date_from"), "date_from")
    date_to = _parse_date(params.get("date_to"), "date_to")
    if date_from:
        history = history.filter(billing_date__gte=date_from)
    if date_to:
        history = history.filter(billing_date__lte=date_to)
    if params.get("result"):
        history = history.filter(result=params["result"].upper())
    history_rows = [
        {"visited_at": _iso(v.visited_at), "billing_date": v.billing_date.isoformat(),
         "code": v.market_place.code, "sector": v.sector.code, "result": v.result, "note": v.note}
        for v in history.order_by("-visited_at")[:500]
    ]
    return {
        "date": day.isoformat(),
        "route": route,
        "visited": sum(1 for r in route if r["visited_at"]),
        "total": len(route),
        # Joylashuv (GPS) modelda saqlanmaydi — UI buni aniq aytadi.
        "location_tracking": False,
        "history": history_rows,
    }


# ================================================================ kassa board
def board(scope: AdminScope, date_from: date, date_to: date) -> dict:
    """Naqd pul bosqichlari: sotuvchi e'loni → pattachi → topshiriq → kassir → kassa → bank."""
    market_ids = sorted(scope.market_ids)
    start, end = _start(date_from), _start(date_to + timedelta(days=1))
    decl_q = scope.entity_q("market_id", "market_place__sector_id")

    waiting = CashDeclaration.objects.filter(decl_q, status=CashDeclarationStatus.WAITING_COLLECTOR_CONFIRMATION).aggregate(n=Count("id"), t=Sum("amount_tiyin"))
    confirmed_decl = CashDeclaration.objects.filter(decl_q, status=CashDeclarationStatus.COLLECTOR_CONFIRMED, resolved_at__gte=start, resolved_at__lt=end).aggregate(n=Count("id"), t=Sum("amount_tiyin"))
    rejected_decl = CashDeclaration.objects.filter(decl_q, status__in=[CashDeclarationStatus.REJECTED, CashDeclarationStatus.DISPUTED], resolved_at__gte=start, resolved_at__lt=end).aggregate(n=Count("id"), t=Sum("amount_tiyin"))
    collected = Payment.objects.filter(
        method=PaymentMethod.CASH, status=PaymentStatus.CONFIRMED, market_id__in=market_ids,
        confirmed_at__gte=start, confirmed_at__lt=end,
    ).aggregate(n=Count("id"), t=Sum("amount_tiyin"))
    chain = metrics.cash_chain_totals(scope) or {}
    accepted = CashHandover.objects.filter(
        market_id__in=market_ids, status=HandoverStatus.CONFIRMED, confirmed_at__gte=start, confirmed_at__lt=end
    ).aggregate(n=Count("id"), t=Sum("amount_tiyin"))
    deposits = CashboxEntry.objects.filter(
        market_id__in=market_ids, entry_type=CashboxEntryType.DEPOSIT, created_at__gte=start, created_at__lt=end
    ).aggregate(n=Count("id"), t=Sum("amount_tiyin"))

    def stage(key, label, n, t, *, kind, link, hint=""):
        return {"key": key, "label": label, "count": n or 0, "amount_tiyin": t or 0, "kind": kind, "link": link, "hint": hint}

    return {
        "date_from": date_from.isoformat(),
        "date_to": date_to.isoformat(),
        "cash_chain_available": bool(market_ids),
        "stages": [
            stage("declared", "Sotuvchi e'lon qildi", waiting["n"], waiting["t"], kind="now",
                  link="/cash?status=WAITING_COLLECTOR_CONFIRMATION", hint="pattachi tasdig'ini kutmoqda"),
            stage("confirmed", "Pattachi tasdiqladi", confirmed_decl["n"], confirmed_decl["t"], kind="period",
                  link="/cash?status=COLLECTOR_CONFIRMED", hint=f"rad/nizo: {rejected_decl['n'] or 0} ta"),
            stage("collected", "Pattachi qabul qildi", collected["n"], collected["t"], kind="period",
                  link="/payments?method=CASH&status=CONFIRMED", hint="barcha tasdiqlangan naqd to'lovlar"),
            stage("holding", "Pattachilar qo'lida", None, chain.get("collector_cash_in_hand_tiyin"), kind="now",
                  link="/collectors?sort=-cash_in_hand_tiyin", hint="qo'ldagi naqd (joriy)"),
            stage("pending", "Topshiriq kutilmoqda", chain.get("pending_handovers_count"), chain.get("pending_handovers_tiyin"), kind="now",
                  link="/handovers?status=PENDING", hint=f"nizoli: {chain.get('disputed_handovers_count', 0)} ta"),
            stage("accepted", "Kassir qabul qildi", accepted["n"], accepted["t"], kind="period",
                  link="/handovers?status=CONFIRMED"),
            stage("cashbox", "Kassada", None, chain.get("cashbox_balance_tiyin"), kind="now", link="/cashbox"),
            stage("deposited", "Bankka topshirildi", deposits["n"], -(deposits["t"] or 0), kind="period",
                  link="/cashbox?entry_type=DEPOSIT"),
        ],
        "disputed_handovers": {"count": chain.get("disputed_handovers_count", 0), "amount_tiyin": chain.get("disputed_handovers_tiyin", 0)},
    }


# ================================================================ global ledger
LEDGER_TYPES = (
    "CASH_DECLARED", "DECLARATION_CONFIRMED", "DECLARATION_REJECTED", "CASH_COLLECTED", "PAYMENT_REVERSED",
    "HANDOVER_CREATED", "HANDOVER_CONFIRMED", "HANDOVER_DISPUTED", "HANDOVER_CANCELLED",
    "CASHBOX_HANDOVER", "CASHBOX_DEPOSIT", "CASHBOX_ADJUSTMENT", "CASHBOX_REVERSAL",
)


def global_ledger(scope: AdminScope, date_from: date, date_to: date, params) -> list[dict]:
    """Davr ichidagi barcha naqd hodisalari (eng yangisi birinchi)."""
    market_ids = sorted(scope.market_ids)
    start, end = _start(date_from), _start(date_to + timedelta(days=1))
    collector = params.get("collector")
    cashier = params.get("cashier")
    rows: list[dict] = []

    def add(**row):
        rows.append(row)

    decls = CashDeclaration.objects.filter(scope.entity_q("market_id", "market_place__sector_id")).select_related(
        "tenant", "market_place", "collector", "payment"
    )
    if collector:
        decls = decls.filter(collector_id=collector)
    for d in decls.filter(Q(declared_at__gte=start, declared_at__lt=end) | Q(resolved_at__gte=start, resolved_at__lt=end)):
        common = dict(seller=d.tenant.name, collector=d.collector.full_name, cashier=None,
                      shop=d.market_place.code if d.market_place_id else None, amount_tiyin=d.amount_tiyin,
                      source_type="CASH_DECLARATION", link=f"/cash/{d.public_id}", status=d.status)
        if start <= d.declared_at < end:
            add(at=d.declared_at, type="CASH_DECLARED", direction="HOLD", **common)
        if d.resolved_at and start <= d.resolved_at < end:
            kind = "DECLARATION_CONFIRMED" if d.status == CashDeclarationStatus.COLLECTOR_CONFIRMED else "DECLARATION_REJECTED"
            add(at=d.resolved_at, type=kind, direction="HOLD", **common)

    pays = Payment.objects.filter(method=PaymentMethod.CASH, market_id__in=market_ids, confirmed_at__isnull=False).select_related(
        "tenant", "market_place", "collected_by"
    )
    if collector:
        pays = pays.filter(collected_by_id=collector)
    for p in pays.filter(Q(confirmed_at__gte=start, confirmed_at__lt=end) | Q(reversed_at__gte=start, reversed_at__lt=end)):
        common = dict(seller=p.tenant.name if p.tenant_id else None,
                      collector=p.collected_by.full_name if p.collected_by_id else None, cashier=None,
                      shop=p.market_place.code if p.market_place_id else None, amount_tiyin=p.amount_tiyin,
                      source_type="PAYMENT", link=f"/payments/{p.public_id}", status=p.status)
        if start <= p.confirmed_at < end:
            add(at=p.confirmed_at, type="CASH_COLLECTED", direction="IN", **common)
        if p.reversed_at and start <= p.reversed_at < end:
            add(at=p.reversed_at, type="PAYMENT_REVERSED", direction="OUT", **common)

    hands = CashHandover.objects.filter(market_id__in=market_ids).select_related("collector", "cashier")
    if collector:
        hands = hands.filter(collector_id=collector)
    if cashier:
        hands = hands.filter(cashier_id=cashier)
    for h in hands.filter(
        Q(created_at__gte=start, created_at__lt=end) | Q(confirmed_at__gte=start, confirmed_at__lt=end)
        | Q(disputed_at__gte=start, disputed_at__lt=end) | Q(cancelled_at__gte=start, cancelled_at__lt=end)
    ):
        common = dict(seller=None, collector=h.collector.full_name, cashier=h.cashier.full_name if h.cashier_id else None,
                      shop=None, amount_tiyin=h.amount_tiyin, source_type="HANDOVER",
                      link=f"/handovers/{h.public_id}", status=h.status, reference=h.reference)
        for at, kind, direction in (
            (h.created_at, "HANDOVER_CREATED", "HOLD"), (h.confirmed_at, "HANDOVER_CONFIRMED", "OUT"),
            (h.disputed_at, "HANDOVER_DISPUTED", "HOLD"), (h.cancelled_at, "HANDOVER_CANCELLED", "HOLD"),
        ):
            if at and start <= at < end:
                add(at=at, type=kind, direction=direction, **common)

    entries = CashboxEntry.objects.filter(market_id__in=market_ids, created_at__gte=start, created_at__lt=end).select_related(
        "created_by", "handover__collector"
    )
    if cashier:
        entries = entries.filter(created_by_id=cashier)
    if collector:
        entries = entries.filter(handover__collector_id=collector)
    for e in entries:
        add(at=e.created_at, type=f"CASHBOX_{e.entry_type}", direction="IN" if e.amount_tiyin > 0 else "OUT",
            seller=None, collector=e.handover.collector.full_name if e.handover_id else None,
            cashier=e.created_by.full_name if e.created_by_id else None, shop=None,
            amount_tiyin=abs(e.amount_tiyin), source_type="CASHBOX_ENTRY", link=f"/cashbox/{e.public_id}",
            status=e.entry_type, reference=e.handover.reference if e.handover_id else None, note=e.note)

    kind = (params.get("type") or "").upper()
    if kind:
        rows = [r for r in rows if r["type"] == kind]
    q = (params.get("q") or "").strip().lower()
    if q:
        rows = [r for r in rows if any(q in str(r.get(k) or "").lower() for k in ("seller", "collector", "cashier", "shop", "reference"))]
    rows.sort(key=lambda r: r["at"], reverse=True)
    for r in rows:
        r["at"] = _iso(r["at"])
    return rows
