"""
Qarz izi (debt trace) — qarz QANDAY hosil bo'lganini kunma-kun ko'rsatadi.

Har bir kun uchun: hisoblangan summa → qaysi to'lovlar undan qancha yopdi
(FIFO taqsimot) → qolgan qarz. Hisoblanmagan kunlar ham ko'rsatiladi va
sababi aytiladi (pauza, bozor yopiq, hisoblanmaydigan kun) — «nega bu kun
uchun to'lov yo'q?» degan savolga javob.

Qarz alohida formula bilan hisoblanmaydi: to'langan qism faqat TASDIQLANGAN
to'lovlar taqsimotidan (`metrics.confirmed_allocations` bilan bir xil shart).
"""

from __future__ import annotations

from datetime import date, timedelta

from django.db.models import Q

from apps.billing.constants import DailyChargeStatus
from apps.billing.models import BillingCalendarException, ContractBillingPause, DailyCharge
from apps.contracts.models import RentalContract
from apps.payments.constants import PaymentStatus
from apps.payments.models import PaymentAllocation
from apps.reports import metrics
from apps.reports.scope import AdminScope
from core.dates import business_today

MAX_GAP_DAYS = 400


def _allocations(charge_ids) -> dict[int, list[dict]]:
    grouped: dict[int, list[dict]] = {}
    for a in (
        PaymentAllocation.objects.filter(daily_charge_id__in=charge_ids)
        .select_related("payment", "payment__collected_by")
        .order_by("created_at")
    ):
        p = a.payment
        grouped.setdefault(a.daily_charge_id, []).append({
            "payment_public_id": str(p.public_id),
            "amount_tiyin": a.amount_tiyin,
            "counted": p.status == PaymentStatus.CONFIRMED,
            "payment_status": p.status,
            "method": p.method,
            "provider": p.provider or None,
            "source": p.source,
            "collector": p.collected_by.full_name if p.collected_by_id else None,
            "paid_at": p.paid_at.isoformat() if p.paid_at else None,
        })
    return grouped


def charge_rows(charges, today: date) -> list[dict]:
    charges = list(charges)
    allocations = _allocations([c.id for c in charges])
    rows = []
    for c in charges:
        allocs = allocations.get(c.id, [])
        billable = c.status in DailyChargeStatus.counts_toward_debt()
        paid = sum(a["amount_tiyin"] for a in allocs if a["counted"])
        remaining = max(c.payable_amount_tiyin - paid, 0) if billable else 0
        rows.append({
            "public_id": str(c.public_id),
            "billing_date": c.billing_date.isoformat(),
            "contract_public_id": str(c.contract.public_id),
            "place": c.market_place_code_snapshot,
            "rate_tiyin": c.rate_snapshot_tiyin,
            "discount_tiyin": c.discount_amount_tiyin,
            "payable_tiyin": c.payable_amount_tiyin,
            "paid_tiyin": paid,
            "remaining_tiyin": remaining,
            "status": c.status,
            "source": c.source,
            "age_days": (today - c.billing_date).days if remaining else None,
            "note": c.cancel_reason or c.exempt_reason or c.manual_reason or "",
            "allocations": allocs,
        })
    return rows


def contract_gaps(contract: RentalContract, date_from: date, date_to: date) -> list[dict]:
    """Shartnoma davridagi hisoblanmagan kunlar va sababi."""
    start = max(date_from, contract.start_date)
    end = min(date_to, contract.end_date or date_to, business_today())
    if start > end or (end - start).days > MAX_GAP_DAYS:
        return []
    charged = set(
        DailyCharge.objects.filter(contract=contract, billing_date__range=(start, end))
        .exclude(status=DailyChargeStatus.CANCELLED).values_list("billing_date", flat=True)
    )
    pauses = list(ContractBillingPause.objects.filter(contract=contract))
    market_id = contract.market_place.sector.market_id
    exceptions = {
        e.date: e for e in BillingCalendarException.objects.filter(market_id=market_id, date__range=(start, end))
    }
    policy = getattr(contract.market_place.sector.market, "billing_policy", None)
    gaps = []
    day = start
    while day <= end:
        if day not in charged:
            pause = next((p for p in pauses if p.covers(day)), None)
            exception = exceptions.get(day)
            if pause:
                reason, detail = "BILLING_PAUSED", pause.reason
            elif exception and exception.kind != "ALTERNATE_RATE":
                reason, detail = "MARKET_CLOSED", exception.reason
            elif policy and not policy.is_billable_weekday(day):
                reason, detail = "NON_BILLABLE_DAY", "Hisoblanmaydigan hafta kuni"
            else:
                reason, detail = "MISSING", "Hisoblanma yaratilmagan — hisoblash yugurishini tekshiring"
            gaps.append({"date": day.isoformat(), "reason": reason, "detail": detail})
        day += timedelta(days=1)
    return gaps


def debt_trace(scope: AdminScope, *, tenant_ids=None, contract: RentalContract | None = None, params) -> dict:
    from apps.reports.periods import _parse_date

    today = business_today()
    qs = DailyCharge.objects.filter(scope.sectors_q()).select_related("contract")
    if contract is not None:
        qs = qs.filter(contract=contract)
        extra = Q(contract_id=contract.id)
    else:
        qs = qs.filter(tenant_id__in=list(tenant_ids))
        extra = Q(tenant_id__in=list(tenant_ids))
    date_from = _parse_date(params.get("date_from"), "date_from")
    date_to = _parse_date(params.get("date_to"), "date_to")
    if date_from:
        qs = qs.filter(billing_date__gte=date_from)
    if date_to:
        qs = qs.filter(billing_date__lte=date_to)
    status = (params.get("status") or "").upper()
    if status == "OPEN":
        qs = qs.filter(status__in=DailyChargeStatus.open_statuses())
    elif status:
        qs = qs.filter(status=status)

    total = metrics.outstanding_by(scope, today, None, extra=extra).get("_all", {})
    return {
        "as_of": today.isoformat(),
        "queryset": qs.order_by("-billing_date"),
        "summary": {
            "outstanding_tiyin": total.get("outstanding_tiyin", 0),
            "open_charges": total.get("open_charges", 0),
        },
        "aging": metrics.debt_aging(scope, today, extra=extra),
    }
