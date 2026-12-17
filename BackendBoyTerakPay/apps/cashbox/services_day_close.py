"""
Kassirning kunlik hisoboti va kun yopish.

Barcha raqamlar JURNALDAN hisoblanadi (kassa qoldig'i saqlanmaydi, F-4).
Yopish — o'sha lahzadagi holatning o'zgarmas surati: bir kassir · bir bozor ·
bir kun uchun bitta yozuv. Ochiq topshiriqlar (kutilayotgan yoki nizoli) bo'lsa
yopish TAQIQLANMAYDI, lekin kassir ularni ko'rganini aniq tasdiqlashi kerak.
"""

from __future__ import annotations

from django.db import IntegrityError, transaction
from django.db.models import Count, Q, Sum

from apps.audit import services as audit
from apps.audit.constants import AuditAction
from apps.cashbox import selectors
from apps.cashbox.constants import CashboxEntryType, HandoverStatus
from apps.cashbox.models import CashboxEntry, CashHandover, CashierDayClose
from core.dates import business_today
from core.exceptions import ConflictError, ValidationError


def day_summary(*, market, cashier, day=None) -> dict:
    """Bozorning kunlik kassa holati + shu kassirning ulushi."""
    day = day or business_today()
    entries = CashboxEntry.objects.filter(market=market, business_date=day)
    received = entries.filter(entry_type=CashboxEntryType.HANDOVER).aggregate(
        t=Sum("amount_tiyin"), n=Count("id"),
        mine=Sum("amount_tiyin", filter=Q(created_by=cashier)),
        mine_n=Count("id", filter=Q(created_by=cashier)),
    )
    deposited = -(entries.filter(entry_type=CashboxEntryType.DEPOSIT).aggregate(t=Sum("amount_tiyin"))["t"] or 0)
    open_rows = CashHandover.objects.filter(market=market, status__in=HandoverStatus.open_statuses())
    open_totals = open_rows.aggregate(
        pending_n=Count("id", filter=Q(status=HandoverStatus.PENDING)),
        pending_t=Sum("amount_tiyin", filter=Q(status=HandoverStatus.PENDING)),
        disputed_n=Count("id", filter=Q(status=HandoverStatus.DISPUTED)),
        disputed_t=Sum("amount_tiyin", filter=Q(status=HandoverStatus.DISPUTED)),
    )
    return {
        "business_date": day.isoformat(),
        "market": {"public_id": str(market.public_id), "name": market.name, "code": market.code},
        "received_tiyin": received["t"] or 0,
        "received_count": received["n"] or 0,
        "received_by_me_tiyin": received["mine"] or 0,
        "received_by_me_count": received["mine_n"] or 0,
        "deposited_tiyin": deposited,
        "ending_balance_tiyin": selectors.cashbox_balance(market.id),
        "pending_count": open_totals["pending_n"] or 0,
        "pending_tiyin": open_totals["pending_t"] or 0,
        "disputed_count": open_totals["disputed_n"] or 0,
        "disputed_tiyin": open_totals["disputed_t"] or 0,
    }


@transaction.atomic
def close_day(*, market, cashier, acknowledge_open: bool = False, note: str = "") -> CashierDayClose:
    """
    Kunni yopadi. Takroriy yopish — 409 (yozuv o'zgartirilmaydi).
    Ochiq topshiriqlar bo'lsa `acknowledge_open=True` talab qilinadi.
    """
    day = business_today()
    if CashierDayClose.objects.filter(cashier=cashier, market=market, business_date=day).exists():
        raise ConflictError("Bu kun allaqachon yopilgan.")
    summary = day_summary(market=market, cashier=cashier, day=day)
    has_open = summary["pending_count"] or summary["disputed_count"]
    if has_open and not acknowledge_open:
        raise ValidationError(
            f"Ochiq topshiriqlar bor: {summary['pending_count']} ta kutilmoqda, "
            f"{summary['disputed_count']} ta nizoli. Ko'rib chiqqaningizni tasdiqlang."
        )
    try:
        with transaction.atomic():
            record = CashierDayClose.objects.create(
                cashier=cashier,
                market=market,
                business_date=day,
                received_tiyin=summary["received_tiyin"],
                received_count=summary["received_count"],
                deposited_tiyin=summary["deposited_tiyin"],
                ending_balance_tiyin=summary["ending_balance_tiyin"],
                pending_count=summary["pending_count"],
                pending_tiyin=summary["pending_tiyin"],
                disputed_count=summary["disputed_count"],
                disputed_tiyin=summary["disputed_tiyin"],
                acknowledged_open=bool(has_open),
                note=(note or "").strip()[:300],
            )
    except IntegrityError as exc:  # parallel ikkinchi so'rov
        raise ConflictError("Bu kun allaqachon yopilgan.") from exc
    audit.record(
        AuditAction.CASHIER_DAY_CLOSED,
        actor=cashier,
        entity_type="CashierDayClose",
        entity_id=record.id,
        after={k: v for k, v in summary.items() if k != "market"},
        metadata={"market_id": market.id, "acknowledged_open": bool(has_open),
                  **({"note": record.note} if record.note else {})},
    )
    return record


def day_close_row(record: CashierDayClose) -> dict:
    return {
        "public_id": str(record.public_id),
        "business_date": record.business_date.isoformat(),
        "market_name": record.market.name,
        "received_tiyin": record.received_tiyin,
        "received_count": record.received_count,
        "deposited_tiyin": record.deposited_tiyin,
        "ending_balance_tiyin": record.ending_balance_tiyin,
        "pending_count": record.pending_count,
        "pending_tiyin": record.pending_tiyin,
        "disputed_count": record.disputed_count,
        "disputed_tiyin": record.disputed_tiyin,
        "acknowledged_open": record.acknowledged_open,
        "note": record.note,
        "closed_at": record.closed_at.isoformat(),
    }
