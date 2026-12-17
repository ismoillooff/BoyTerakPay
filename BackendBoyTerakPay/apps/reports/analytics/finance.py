"""
Finance Control Center, «E'tibor talab qiladi» ogohlantirishlari va
Reconciliation markazi.

QOIDA: bu modul HECH NARSANI O'ZGARTIRMAYDI. Sahifa ochilganda moliyaviy holat
«tuzatilmaydi» — anomaliya faqat ko'rsatiladi va manba yozuviga havola beriladi.
Har bir ogohlantirish/anomaliya bazadagi aniq dalilga (so'rovga) tayanadi.
"""

from __future__ import annotations

from datetime import timedelta

from django.conf import settings
from django.db.models import (
    BigIntegerField, Count, Exists, F, Max, Min, OuterRef, Q, Subquery, Sum, Value,
)
from django.db.models.functions import Coalesce
from django.utils import timezone

from apps.billing.constants import DailyChargeStatus
from apps.cash.constants import CashDeclarationStatus
from apps.cash.models import CashDeclaration
from apps.cashbox.constants import HandoverStatus
from apps.cashbox.models import CashHandover
from apps.collectors.constants import IssueStatus
from apps.collectors.models import CollectorIssue
from apps.notifications.constants import TelegramDeliveryStatus
from apps.notifications.models import Notification
from apps.payments.constants import (
    PaymentMethod,
    PaymentProvider,
    PaymentStatus,
    ProviderTransactionStatus,
    WebhookProcessingStatus,
)
from apps.payments.models import (
    CreditEntry,
    PaymentAllocation,
    PaymentWebhookEvent,
    ProviderTransaction,
)
from apps.reports import metrics
from apps.reports.analytics.common import age_seconds, iso
from apps.reports.analytics.overview import _handed_over, money_flow
from apps.reports.periods import Period, rate_pct
from apps.reports.scope import AdminScope
from apps.roles.constants import Permission
from apps.support.constants import TicketStatus
from apps.support.models import SupportTicket


def _setting(name: str, default: int) -> int:
    return int(getattr(settings, name, default))


def pending_payment_minutes() -> int:
    return _setting("PAYMENT_PENDING_ALERT_MINUTES", 30)


def pending_handover_hours() -> int:
    return _setting("ADMIN_HANDOVER_PENDING_ALERT_HOURS", 12)


def collector_cash_limit_tiyin() -> int:
    return _setting("ADMIN_COLLECTOR_CASH_ALERT_TIYIN", 500_000_000)  # 5 000 000 so'm


def low_collection_rate_pct() -> int:
    return _setting("ADMIN_LOW_COLLECTION_RATE_PCT", 70)


def waiting_cash_hours() -> int:
    return _setting("ADMIN_CASH_WAITING_ALERT_HOURS", 24)


# ================================================================ FINANCE CONTROL
def finance_control(scope: AdminScope, period: Period) -> dict:
    """Buxgalteriya/operatsion nazorat: davr oqimi + joriy qoldiqlar + provayderlar."""
    start, end = period.date_from, period.date_to
    charged = metrics.charged_total(scope, start, end)
    collected = metrics.collected_total(scope, start, end)
    mix = metrics.received_mix(scope, start, end)
    chain = metrics.cash_chain_totals(scope)
    pays = metrics.payments(scope)

    pending = pays.filter(status=PaymentStatus.PENDING).aggregate(t=Sum("amount_tiyin"), n=Count("id"))
    failed = pays.filter(
        status=PaymentStatus.FAILED, updated_at__date__gte=start, updated_at__date__lte=end
    ).aggregate(t=Sum("amount_tiyin"), n=Count("id"))
    reversed_ = pays.filter(
        status=PaymentStatus.REVERSED, reversed_at__date__gte=start, reversed_at__date__lte=end
    ).aggregate(t=Sum("amount_tiyin"), n=Count("id"))
    disputed_cash = CashDeclaration.objects.filter(
        scope.entity_q("market_id", "market_place__sector_id"),
        status=CashDeclarationStatus.DISPUTED,
    ).aggregate(t=Sum("amount_tiyin"), n=Count("id"))
    handed = _handed_over(scope, start, end) if chain else None

    return {
        "period": period.as_dict(),
        "cash_chain_available": chain is not None,
        "totals": {
            "charged_tiyin": charged,
            "collected_tiyin": collected,
            "outstanding_tiyin": charged - collected,
            "collection_rate": rate_pct(collected, charged),
            "received_tiyin": mix["total_tiyin"],
            "online_tiyin": mix["online_tiyin"],
            "cash_tiyin": mix["cash_tiyin"],
            "debt_tiyin": metrics.debt_series(scope, [end])[end],
            "credit_balance_tiyin": metrics.available_credit_total(scope),
            "pending_provider_tiyin": pending["t"] or 0,
            "pending_provider_count": pending["n"] or 0,
            "failed_tiyin": failed["t"] or 0,
            "failed_count": failed["n"] or 0,
            "reversed_tiyin": reversed_["t"] or 0,
            "reversed_count": reversed_["n"] or 0,
            "disputed_cash_tiyin": disputed_cash["t"] or 0,
            "disputed_cash_count": disputed_cash["n"] or 0,
        },
        "cash_chain": (
            {**chain, "handed_over_in_period_tiyin": handed["amount_tiyin"],
             "handed_over_in_period_count": handed["count"]}
            if chain else None
        ),
        "money_flow": money_flow(scope, period, mix=mix, chain=chain, handed=handed),
        "providers": provider_status(scope, period),
        "recent_events": recent_financial_events(scope, limit=20),
    }


def provider_status(scope: AdminScope, period: Period) -> list[dict]:
    """Har bir online provayder: davrdagi natijalar, oxirgi muvaffaqiyat, callback xatolari (24s)."""
    start, end = period.date_from, period.date_to
    pays = metrics.payments(scope).filter(method=PaymentMethod.ONLINE)
    rows = {
        r["provider"]: r
        for r in pays.filter(business_date__gte=start, business_date__lte=end)
        .values("provider")
        .annotate(
            confirmed_t=Sum("amount_tiyin", filter=Q(status=PaymentStatus.CONFIRMED)),
            confirmed_n=Count("id", filter=Q(status=PaymentStatus.CONFIRMED)),
            failed_n=Count("id", filter=Q(status=PaymentStatus.FAILED)),
            pending_n=Count("id", filter=Q(status=PaymentStatus.PENDING)),
            reversed_n=Count("id", filter=Q(status=PaymentStatus.REVERSED)),
        )
    }
    last_success = {
        r["provider"]: r["at"]
        for r in ProviderTransaction.objects.filter(status=ProviderTransactionStatus.SUCCEEDED)
        .values("provider").annotate(at=Max("received_at"))
    }
    day_ago = timezone.now() - timedelta(hours=24)
    callbacks = {
        r["provider"]: r
        for r in PaymentWebhookEvent.objects.filter(received_at__gte=day_ago)
        .values("provider")
        .annotate(
            total=Count("id"),
            failed=Count("id", filter=Q(processing_status__in=[
                WebhookProcessingStatus.FAILED, WebhookProcessingStatus.REJECTED,
            ])),
        )
    }
    result = []
    for provider in (PaymentProvider.CLICK, PaymentProvider.PAYME):
        row = rows.get(provider, {})
        confirmed_n = row.get("confirmed_n") or 0
        failed_n = row.get("failed_n") or 0
        cb = callbacks.get(provider, {})
        result.append({
            "provider": provider,
            "confirmed_tiyin": row.get("confirmed_t") or 0,
            "confirmed_count": confirmed_n,
            "failed_count": failed_n,
            "pending_count": row.get("pending_n") or 0,
            "reversed_count": row.get("reversed_n") or 0,
            # Muvaffaqiyat darajasi = tasdiqlangan / (tasdiqlangan + muvaffaqiyatsiz).
            # PENDING hali natijasiz — maxrajga kirmaydi.
            "success_rate": rate_pct(confirmed_n, confirmed_n + failed_n),
            "last_success_at": iso(last_success.get(provider)),
            "callbacks_24h": cb.get("total") or 0,
            "failed_callbacks_24h": cb.get("failed") or 0,
        })
    return result


def recent_financial_events(scope: AdminScope, *, limit: int = 20) -> list[dict]:
    """
    So'nggi moliyaviy hodisalar MANBA yozuvlaridan (audit jadvalini to'liq
    skanerlash o'rniga): to'lovlar, naqd e'lonlari, topshiriqlar.
    """
    events = []
    for p in metrics.payments(scope).select_related("tenant").order_by("-updated_at")[:limit]:
        events.append({
            "at": iso(p.updated_at), "kind": "PAYMENT", "status": p.status,
            "amount_tiyin": p.amount_tiyin,
            "title": p.tenant.name if p.tenant_id else "—",
            "detail": p.provider or p.method,
            "link": f"/payments/{p.public_id}",
        })
    for d in CashDeclaration.objects.filter(
        scope.entity_q("market_id", "market_place__sector_id")
    ).select_related("tenant", "collector").order_by("-updated_at")[:limit]:
        events.append({
            "at": iso(d.updated_at), "kind": "CASH", "status": d.status,
            "amount_tiyin": d.amount_tiyin, "title": d.tenant.name,
            "detail": d.collector.full_name, "link": f"/cash/{d.public_id}",
        })
    for h in CashHandover.objects.filter(market_id__in=sorted(scope.market_ids)).select_related(
        "collector"
    ).order_by("-updated_at")[:limit]:
        events.append({
            "at": iso(h.updated_at), "kind": "HANDOVER", "status": h.status,
            "amount_tiyin": h.amount_tiyin, "title": h.collector.full_name,
            "detail": h.reference, "link": f"/handovers/{h.public_id}",
        })
    events.sort(key=lambda e: e["at"] or "", reverse=True)
    return events[:limit]


# ================================================================ ATTENTION
def _alert(key, severity, title, description, *, count=0, amount=None, oldest=None, link=None):
    return {
        "key": key,
        "severity": severity,
        "title": title,
        "description": description,
        "count": count,
        "amount_tiyin": amount,
        "oldest_at": iso(oldest),
        "age_seconds": age_seconds(oldest),
        "link": link,
    }


def attention(scope: AdminScope, access) -> dict:
    """
    Operatsion ogohlantirishlar. Faqat ma'lumot bilan tasdiqlanadigan holatlar;
    hech biri bo'lmasa — bo'sh ro'yxat (soxta signal yo'q).
    """
    now = timezone.now()
    alerts = []
    pays = metrics.payments(scope)

    minutes = pending_payment_minutes()
    stale = pays.filter(status=PaymentStatus.PENDING, created_at__lt=now - timedelta(minutes=minutes)).aggregate(
        n=Count("id"), t=Sum("amount_tiyin"), oldest=Min("created_at")
    )
    if stale["n"]:
        alerts.append(_alert(
            "stale_pending_payments", "high",
            f"{stale['n']} ta to'lov {minutes} daqiqadan ortiq PENDING",
            "Provayder javobi kelmagan. Solishtirish sahifasida provayder holatini tekshiring.",
            count=stale["n"], amount=stale["t"], oldest=stale["oldest"],
            link="/reconciliation?type=STALE_PENDING",
        ))

    if scope.market_ids:
        hours = pending_handover_hours()
        old_handovers = CashHandover.objects.filter(
            market_id__in=sorted(scope.market_ids), status=HandoverStatus.PENDING,
            created_at__lt=now - timedelta(hours=hours),
        ).aggregate(n=Count("id"), t=Sum("amount_tiyin"), oldest=Min("created_at"))
        if old_handovers["n"]:
            alerts.append(_alert(
                "old_pending_handovers", "medium",
                f"{old_handovers['n']} ta topshiriq {hours} soatdan beri tasdiqlanmagan",
                "Kassir hali qabul qilmagan naqd pul. Pul pattachida band turibdi.",
                count=old_handovers["n"], amount=old_handovers["t"], oldest=old_handovers["oldest"],
                link="/handovers?status=PENDING",
            ))
        disputed_h = CashHandover.objects.filter(
            market_id__in=sorted(scope.market_ids), status=HandoverStatus.DISPUTED,
        ).aggregate(n=Count("id"), t=Sum("amount_tiyin"), oldest=Min("disputed_at"))
        if disputed_h["n"]:
            alerts.append(_alert(
                "disputed_handovers", "high",
                f"{disputed_h['n']} ta topshiriq nizoli",
                "Kassir sanagan summa e'londan farq qildi. Admin qarori kerak.",
                count=disputed_h["n"], amount=disputed_h["t"], oldest=disputed_h["oldest"],
                link="/handovers?status=DISPUTED",
            ))

        # Band joy, lekin na joyga, na sektoriga pattachi biriktirilgan — sotuvchi
        # naqd to'lovni e'lon qila olmaydi (e'lon yaratilmaydi).
        from apps.collectors.models import CollectorAssignment, PlaceCollectorAssignment
        from apps.contracts.models import ContractStatus, RentalContract

        sectors = sorted(scope.sector_ids)
        covered_sectors = CollectorAssignment.objects.active().filter(sector_id__in=sectors).values("sector_id")
        covered_places = PlaceCollectorAssignment.objects.active().values("market_place_id")
        orphan = (
            RentalContract.objects.filter(status=ContractStatus.ACTIVE, market_place__sector_id__in=sectors)
            .exclude(market_place__sector_id__in=covered_sectors)
            .exclude(market_place_id__in=covered_places)
            .values("market_place_id").distinct().count()
        )
        if orphan:
            alerts.append(_alert(
                "places_without_collector", "high",
                f"{orphan} ta band joyga pattachi biriktirilmagan",
                "Bu joylardagi sotuvchilar naqd to'lovni e'lon qila olmaydi. Pattachi 360 → Biriktirmalar orqali joy yoki sektor biriktiring.",
                count=orphan, amount=None, oldest=None,
                link="/collectors",
            ))

        limit = collector_cash_limit_tiyin()
        from apps.reports.analytics.people import _portfolios

        collector_ids = list(_portfolios(scope))
        balances = metrics.collector_cash_balances(collector_ids, scope.market_ids)
        heavy = sorted(
            ((cid, b["in_hand_tiyin"]) for cid, b in balances.items() if b["in_hand_tiyin"] >= limit),
            key=lambda x: -x[1],
        )
        if heavy:
            from apps.users.models import User

            names = dict(User.objects.filter(id__in=[c for c, _ in heavy]).values_list("id", "full_name"))
            top_id, top_amount = heavy[0]
            alerts.append(_alert(
                "collector_cash_high", "medium",
                f"{len(heavy)} ta pattachi qo'lida chegaradan ko'p naqd",
                f"Eng ko'p: {names.get(top_id, '—')}. Chegara: {limit // 100:,} so'm.".replace(",", " "),
                count=len(heavy), amount=sum(a for _, a in heavy),
                link="/collectors?sort=-cash_in_hand_tiyin",
            ))

    cash_q = scope.entity_q("market_id", "market_place__sector_id")
    disputed_c = CashDeclaration.objects.filter(cash_q, status=CashDeclarationStatus.DISPUTED).aggregate(
        n=Count("id"), t=Sum("amount_tiyin"), oldest=Min("declared_at")
    )
    if disputed_c["n"]:
        alerts.append(_alert(
            "disputed_cash", "high",
            f"{disputed_c['n']} ta naqd e'loni nizoli",
            "Sotuvchi «berdim», pattachi «olmadim» degan. Admin qarori kerak.",
            count=disputed_c["n"], amount=disputed_c["t"], oldest=disputed_c["oldest"],
            link="/cash?status=DISPUTED",
        ))
    hours = waiting_cash_hours()
    waiting = CashDeclaration.objects.filter(
        cash_q, status=CashDeclarationStatus.WAITING_COLLECTOR_CONFIRMATION,
        declared_at__lt=now - timedelta(hours=hours),
    ).aggregate(n=Count("id"), t=Sum("amount_tiyin"), oldest=Min("declared_at"))
    if waiting["n"]:
        alerts.append(_alert(
            "waiting_cash", "low",
            f"{waiting['n']} ta naqd e'loni {hours} soatdan beri pattachi tasdig'ini kutmoqda",
            "Sotuvchi to'lagan deb hisoblaydi, lekin pul hali tasdiqlanmagan.",
            count=waiting["n"], amount=waiting["t"], oldest=waiting["oldest"],
            link="/cash?status=WAITING_COLLECTOR_CONFIRMATION",
        ))

    # Kechagi kun — to'liq yakunlangan kun (bugungi foiz ertalab tabiiy past).
    from core.dates import business_today

    yesterday = business_today() - timedelta(days=1)
    threshold = low_collection_rate_pct()
    low = []
    charged = {
        r["market_place__sector_id"]: r["t"] or 0
        for r in metrics.charges(scope).filter(billing_date=yesterday)
        .values("market_place__sector_id").annotate(t=Sum("payable_amount_tiyin"))
    }
    collected = {
        r["daily_charge__market_place__sector_id"]: r["t"] or 0
        for r in metrics.confirmed_allocations(scope).filter(daily_charge__billing_date=yesterday)
        .values("daily_charge__market_place__sector_id").annotate(t=Sum("amount_tiyin"))
    }
    for sector_id, amount in charged.items():
        rate = rate_pct(collected.get(sector_id, 0), amount)
        if rate is not None and rate < threshold:
            low.append((sector_id, rate))
    if low:
        from apps.sectors.models import Sector

        codes = dict(Sector.objects.filter(id__in=[s for s, _ in low]).values_list("id", "code"))
        worst = min(low, key=lambda x: x[1])
        alerts.append(_alert(
            "low_collection_rate", "medium",
            f"{len(low)} ta sektorda kechagi undirish {threshold}% dan past",
            f"Eng past: {codes.get(worst[0], '—')} sektori — {worst[1]}%.",
            count=len(low), link="/analytics?tab=sectors&range=yesterday",
        ))

    open_tickets = SupportTicket.objects.filter(
        scope.entity_q("tenant__market_id", "market_place__sector_id"),
        status__in=TicketStatus.open_statuses(),
        last_message_at__lt=now - timedelta(hours=24),
    ).aggregate(n=Count("id"), oldest=Min("last_message_at"))
    if open_tickets["n"]:
        alerts.append(_alert(
            "support_waiting", "low",
            f"{open_tickets['n']} ta murojaat 24 soatdan beri javobsiz",
            "Sotuvchi javob kutmoqda.",
            count=open_tickets["n"], oldest=open_tickets["oldest"], link="/support?status=SUBMITTED",
        ))
    issues = CollectorIssue.objects.filter(
        scope.entity_q("market_id", "sector_id"), status=IssueStatus.OPEN,
    ).aggregate(n=Count("id"), oldest=Min("created_at"))
    if issues["n"]:
        alerts.append(_alert(
            "open_issues", "low",
            f"{issues['n']} ta pattachi muammosi ochiq",
            "Maydondan kelgan muammolar ko'rib chiqilmagan.",
            count=issues["n"], oldest=issues["oldest"], link="/issues?status=OPEN",
        ))

    # Tizim darajasidagi signallar — faqat tizim salomatligini ko'ra oladiganlarga.
    if access.has_permission(Permission.BILLING_HEALTH_VIEW):
        dead = Notification.objects.filter(telegram_status=TelegramDeliveryStatus.DEAD).aggregate(
            n=Count("id"), oldest=Min("created_at")
        )
        if dead["n"]:
            alerts.append(_alert(
                "dead_notifications", "low",
                f"{dead['n']} ta Telegram bildirishnoma yetkazilmadi (DEAD)",
                "Qayta urinishlar tugagan. Foydalanuvchi botni bloklagan bo'lishi mumkin.",
                count=dead["n"], oldest=dead["oldest"], link="/settings#notifications",
            ))
        mismatches = allocation_mismatch_count(scope)
        if mismatches:
            alerts.append(_alert(
                "allocation_mismatch", "high",
                f"{mismatches} ta to'lovda taqsimot nomuvofiqligi",
                "Σ taqsimot + Σ avans ≠ to'lov summasi. Moliyaviy tekshiruv kerak.",
                count=mismatches, link="/reconciliation?type=ALLOCATION_MISMATCH",
            ))

    order = {"high": 0, "medium": 1, "low": 2}
    alerts.sort(key=lambda a: (order[a["severity"]], -(a["age_seconds"] or 0)))
    return {"checked_at": now.isoformat(), "results": alerts, "count": len(alerts)}


def allocation_mismatch_count(scope: AdminScope) -> int:
    return len(_allocation_mismatches(scope))


# ================================================================ RECONCILIATION
ANOMALY_TYPES = {
    "STALE_PENDING": "Eskirgan PENDING to'lov",
    "PROVIDER_SUCCESS_NOT_CONFIRMED": "Provayderda muvaffaqiyatli, tizimda tasdiqlanmagan",
    "CONFIRMED_WITHOUT_PROVIDER_SUCCESS": "Tizimda tasdiqlangan, provayder muvaffaqiyati yo'q",
    "AMOUNT_MISMATCH": "Provayder summasi farq qiladi",
    "ALLOCATION_MISMATCH": "Taqsimot + avans ≠ to'lov summasi",
    "CHARGE_STATUS_MISMATCH": "Hisoblanma holati taqsimotga mos emas",
    "HANDOVER_COUNT_MISMATCH": "Kassir sanagan summa farq qilgan",
    "PENDING_HANDOVER": "Uzoq kutayotgan topshiriq",
    "DISPUTED_HANDOVER": "Nizoli topshiriq",
    "DISPUTED_CASH": "Nizoli naqd e'loni",
    "DEAD_NOTIFICATION": "Yetkazilmagan bildirishnoma",
}

SECTIONS = {
    "STALE_PENDING": "provider", "PROVIDER_SUCCESS_NOT_CONFIRMED": "provider",
    "CONFIRMED_WITHOUT_PROVIDER_SUCCESS": "provider", "AMOUNT_MISMATCH": "provider",
    "ALLOCATION_MISMATCH": "allocations", "CHARGE_STATUS_MISMATCH": "billing",
    "HANDOVER_COUNT_MISMATCH": "handovers", "PENDING_HANDOVER": "handovers",
    "DISPUTED_HANDOVER": "handovers", "DISPUTED_CASH": "cash",
    "DEAD_NOTIFICATION": "notifications",
}


def _anomaly(kind, severity, *, entity, public_id, link, amount=None, at=None, provider=None,
             reference=None, details=None):
    return {
        "type": kind,
        "label": ANOMALY_TYPES[kind],
        "section": SECTIONS[kind],
        "severity": severity,
        "entity_type": entity,
        "entity_public_id": str(public_id) if public_id else None,
        "link": link,
        "amount_tiyin": amount,
        "occurred_at": iso(at),
        "age_seconds": age_seconds(at),
        "provider": provider,
        "reference": reference,
        "details": details or {},
    }


def _allocation_mismatches(scope: AdminScope) -> list[dict]:
    """CONFIRMED to'lov: Σ taqsimot + Σ avans jurnali == summa bo'lishi SHART (F-1)."""
    # Taqqoslash SQL ichida (korrelyatsiyalangan subquery) — barcha to'lovlarni
    # Python'ga yuklamaslik uchun.
    alloc = (
        PaymentAllocation.objects.filter(payment_id=OuterRef("pk"))
        .values("payment_id").annotate(t=Sum("amount_tiyin")).values("t")
    )
    credit = (
        CreditEntry.objects.filter(payment_id=OuterRef("pk"))
        .values("payment_id").annotate(t=Sum("amount_tiyin")).values("t")
    )
    zero = Value(0, output_field=BigIntegerField())
    broken = (
        metrics.payments(scope)
        .filter(status=PaymentStatus.CONFIRMED)
        .annotate(
            allocated=Coalesce(Subquery(alloc, output_field=BigIntegerField()), zero),
            credited=Coalesce(Subquery(credit, output_field=BigIntegerField()), zero),
        )
        .exclude(amount_tiyin=F("allocated") + F("credited"))
    )
    rows = []
    for public_id, amount, provider, confirmed_at, a, c in broken.values_list(
        "public_id", "amount_tiyin", "provider", "confirmed_at", "allocated", "credited"
    )[:500]:
        rows.append(_anomaly(
            "ALLOCATION_MISMATCH", "high", entity="Payment", public_id=public_id,
            link=f"/payments/{public_id}", amount=amount, at=confirmed_at,
            provider=provider or None,
            details={"allocated_tiyin": a, "credited_tiyin": c, "difference_tiyin": amount - a - c},
        ))
    return rows


def reconciliation(scope: AdminScope, access) -> list[dict]:
    """Barcha ishonchli aniqlanadigan anomaliyalar (read-only)."""
    now = timezone.now()
    rows: list[dict] = []
    pays = metrics.payments(scope)
    online = pays.filter(method=PaymentMethod.ONLINE)

    stale_before = now - timedelta(minutes=pending_payment_minutes())
    for p in online.filter(status=PaymentStatus.PENDING, created_at__lt=stale_before)[:500]:
        rows.append(_anomaly(
            "STALE_PENDING", "medium", entity="Payment", public_id=p.public_id,
            link=f"/payments/{p.public_id}", amount=p.amount_tiyin, at=p.created_at,
            provider=p.provider or None,
        ))

    tx = ProviderTransaction.objects.filter(payment__in=online)
    for t in tx.filter(status=ProviderTransactionStatus.SUCCEEDED).exclude(
        payment__status=PaymentStatus.CONFIRMED
    ).select_related("payment")[:500]:
        rows.append(_anomaly(
            "PROVIDER_SUCCESS_NOT_CONFIRMED", "high", entity="Payment",
            public_id=t.payment.public_id, link=f"/payments/{t.payment.public_id}",
            amount=t.amount_tiyin, at=t.received_at, provider=t.provider,
            reference=t.provider_event_id, details={"payment_status": t.payment.status},
        ))
    success = ProviderTransaction.objects.filter(
        payment_id=OuterRef("pk"), status=ProviderTransactionStatus.SUCCEEDED
    )
    for p in online.filter(status=PaymentStatus.CONFIRMED).annotate(ok=Exists(success)).filter(ok=False)[:500]:
        rows.append(_anomaly(
            "CONFIRMED_WITHOUT_PROVIDER_SUCCESS", "high", entity="Payment",
            public_id=p.public_id, link=f"/payments/{p.public_id}",
            amount=p.amount_tiyin, at=p.confirmed_at, provider=p.provider or None,
        ))
    for t in tx.exclude(amount_tiyin=F("payment__amount_tiyin")).select_related("payment")[:500]:
        rows.append(_anomaly(
            "AMOUNT_MISMATCH", "high", entity="Payment", public_id=t.payment.public_id,
            link=f"/payments/{t.payment.public_id}", amount=t.payment.amount_tiyin,
            at=t.received_at, provider=t.provider, reference=t.provider_event_id,
            details={"provider_amount_tiyin": t.amount_tiyin, "payment_amount_tiyin": t.payment.amount_tiyin},
        ))

    rows.extend(_allocation_mismatches(scope))
    rows.extend(_charge_status_mismatches(scope))

    if scope.market_ids:
        handovers = CashHandover.objects.filter(market_id__in=sorted(scope.market_ids)).select_related("collector")
        for h in handovers.filter(status=HandoverStatus.CONFIRMED, counted_amount_tiyin__isnull=False).exclude(
            counted_amount_tiyin=F("amount_tiyin")
        )[:500]:
            rows.append(_anomaly(
                "HANDOVER_COUNT_MISMATCH", "medium", entity="CashHandover", public_id=h.public_id,
                link=f"/handovers/{h.public_id}", amount=h.amount_tiyin, at=h.confirmed_at,
                reference=h.reference,
                details={"counted_tiyin": h.counted_amount_tiyin, "collector": h.collector.full_name},
            ))
        hours = pending_handover_hours()
        for h in handovers.filter(
            status=HandoverStatus.PENDING, created_at__lt=now - timedelta(hours=hours)
        )[:500]:
            rows.append(_anomaly(
                "PENDING_HANDOVER", "low", entity="CashHandover", public_id=h.public_id,
                link=f"/handovers/{h.public_id}", amount=h.amount_tiyin, at=h.created_at,
                reference=h.reference, details={"collector": h.collector.full_name},
            ))
        for h in handovers.filter(status=HandoverStatus.DISPUTED)[:500]:
            rows.append(_anomaly(
                "DISPUTED_HANDOVER", "high", entity="CashHandover", public_id=h.public_id,
                link=f"/handovers/{h.public_id}", amount=h.amount_tiyin, at=h.disputed_at,
                reference=h.reference,
                details={"counted_tiyin": h.counted_amount_tiyin, "note": h.dispute_note},
            ))

    for d in CashDeclaration.objects.filter(
        scope.entity_q("market_id", "market_place__sector_id"), status=CashDeclarationStatus.DISPUTED
    ).select_related("tenant", "collector")[:500]:
        rows.append(_anomaly(
            "DISPUTED_CASH", "high", entity="CashDeclaration", public_id=d.public_id,
            link=f"/cash/{d.public_id}", amount=d.amount_tiyin, at=d.declared_at,
            details={"seller": d.tenant.name, "collector": d.collector.full_name},
        ))

    if access.has_permission(Permission.BILLING_HEALTH_VIEW):
        for n in Notification.objects.filter(telegram_status=TelegramDeliveryStatus.DEAD).order_by(
            "-created_at"
        )[:200]:
            rows.append(_anomaly(
                "DEAD_NOTIFICATION", "low", entity="Notification", public_id=n.public_id,
                link="/settings#notifications", at=n.created_at,
                details={"kind": n.kind, "attempts": n.telegram_attempt_count,
                         "error": (n.telegram_error or "")[:120]},
            ))
    return rows


def _charge_status_mismatches(scope: AdminScope) -> list[dict]:
    """
    Hisoblanma holati (hosila) taqsimotga mos kelishi SHART:
      PAID ⟺ to'langan ≥ payable; PARTIAL ⟺ 0 < to'langan < payable; UNPAID ⟺ 0.
    Faqat so'nggi 120 kun tekshiriladi (sahifa tez ochilsin).
    """
    from core.dates import business_today

    since = business_today() - timedelta(days=120)
    charges = metrics.charges(scope).filter(billing_date__gte=since)
    paid = dict(
        PaymentAllocation.objects.filter(
            payment__status=PaymentStatus.CONFIRMED, daily_charge__in=charges
        ).values("daily_charge_id").annotate(t=Sum("amount_tiyin")).values_list("daily_charge_id", "t")
    )
    rows = []
    for pk, public_id, status, payable, billing_date, code in charges.values_list(
        "id", "public_id", "status", "payable_amount_tiyin", "billing_date", "market_place_code_snapshot"
    ):
        amount = paid.get(pk, 0) or 0
        expected = (
            DailyChargeStatus.PAID if amount >= payable
            else DailyChargeStatus.PARTIAL if amount > 0
            else DailyChargeStatus.UNPAID
        )
        if expected != status:
            rows.append(_anomaly(
                "CHARGE_STATUS_MISMATCH", "high", entity="DailyCharge", public_id=public_id,
                link=f"/charges?date={billing_date.isoformat()}&q={code}", amount=payable,
                reference=code,
                details={"status": status, "expected_status": expected, "paid_tiyin": amount,
                         "billing_date": billing_date.isoformat()},
            ))
    return rows


def reconciliation_summary(rows: list[dict]) -> dict:
    counts = {key: 0 for key in ANOMALY_TYPES}
    amounts = {key: 0 for key in ANOMALY_TYPES}
    for row in rows:
        counts[row["type"]] += 1
        amounts[row["type"]] += row["amount_tiyin"] or 0
    return {
        "types": [
            {"type": key, "label": label, "section": SECTIONS[key],
             "count": counts[key], "amount_tiyin": amounts[key]}
            for key, label in ANOMALY_TYPES.items()
        ],
        "total": len(rows),
        "checked_at": timezone.now().isoformat(),
    }
