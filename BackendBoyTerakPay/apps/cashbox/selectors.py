"""
Naqd qoldiqlarini hisoblash.

F-5 invarianti: `collector.balance` kabi o'zgaruvchan maydon YO'Q.

    qo'ldagi naqd = Σ(tasdiqlangan naqd qabul) − Σ(tasdiqlangan topshiriq)

PENDING topshiriq qoldiqni KAMAYTIRMAYDI — pul hali kassir tomonidan
qabul qilinmagan (35-bo'lim). U alohida ko'rsatiladi, shunda pattachi
«yo'ldagi» pulni ham ko'radi.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date

from django.db.models import Count, Sum

from apps.cashbox.constants import CashboxEntryType, HandoverStatus
from apps.cashbox.models import CashboxEntry, CashHandover
from apps.payments.constants import PaymentMethod, PaymentStatus
from apps.payments.models import Payment


@dataclass(frozen=True)
class CollectorCashBalance:
    """Pattachining naqd holati. Barcha summalar TIYINda."""

    collector_id: int
    received_tiyin: int
    handed_over_tiyin: int
    in_hand_tiyin: int
    pending_handover_tiyin: int
    available_to_hand_over_tiyin: int
    disputed_handover_tiyin: int
    received_today_tiyin: int
    handed_over_today_tiyin: int
    unhanded_payment_count: int

    def as_dict(self) -> dict:
        return {
            "received_tiyin": self.received_tiyin,
            "handed_over_tiyin": self.handed_over_tiyin,
            "in_hand_tiyin": self.in_hand_tiyin,
            "pending_handover_tiyin": self.pending_handover_tiyin,
            "available_to_hand_over_tiyin": self.available_to_hand_over_tiyin,
            "disputed_handover_tiyin": self.disputed_handover_tiyin,
            "received_today_tiyin": self.received_today_tiyin,
            "handed_over_today_tiyin": self.handed_over_today_tiyin,
            "unhanded_payment_count": self.unhanded_payment_count,
        }


def collector_cash_balance(
    collector_id: int, *, market_ids=None, today: date | None = None
) -> CollectorCashBalance:
    """
    Pattachining naqd qoldig'i — YAGONA manba.

    Frontend bu raqamni o'zi hisoblamaydi; barcha ekranlar (Bosh sahifa,
    Kassa, Kunni yakunlash) shu funksiyaning natijasini ko'rsatadi.
    """
    payments = Payment.objects.filter(
        collected_by_id=collector_id,
        method=PaymentMethod.CASH,
        status=PaymentStatus.CONFIRMED,
    )
    handovers = CashHandover.objects.filter(collector_id=collector_id)
    if market_ids is not None:
        market_ids = list(market_ids)
        payments = payments.filter(market_id__in=market_ids)
        handovers = handovers.filter(market_id__in=market_ids)

    received = payments.aggregate(
        total=Sum("amount_tiyin"), count=Count("id")
    )
    handover_totals = handovers.aggregate(
        confirmed=Sum(
            "amount_tiyin", filter=_status_filter(HandoverStatus.CONFIRMED)
        ),
        pending=Sum("amount_tiyin", filter=_status_filter(HandoverStatus.PENDING)),
        disputed=Sum("amount_tiyin", filter=_status_filter(HandoverStatus.DISPUTED)),
    )

    # Bekor qilingan (reversal) naqd kassadan qaytarilgan bo'lsa, u pattachi
    # «topshirgan» summadan ayriladi (REVERSAL yozuvlari manfiy).
    returns = CashboxEntry.objects.filter(
        entry_type=CashboxEntryType.REVERSAL, handover__collector_id=collector_id
    )
    if market_ids is not None:
        returns = returns.filter(market_id__in=market_ids)
    returned_total = returns.aggregate(t=Sum("amount_tiyin"))["t"] or 0

    received_total = received["total"] or 0
    confirmed_handovers = (handover_totals["confirmed"] or 0) + returned_total
    pending_handovers = handover_totals["pending"] or 0
    disputed_handovers = handover_totals["disputed"] or 0

    in_hand = received_total - confirmed_handovers

    # Yo'lda turgan (PENDING/DISPUTED) topshiriq summasini ikkinchi marta
    # topshirib bo'lmaydi — aks holda bir pul ikki marta hisoblanardi.
    available = in_hand - pending_handovers - disputed_handovers

    today_payments = 0
    today_handovers = 0
    if today is not None:
        today_payments = (
            payments.filter(business_date=today).aggregate(t=Sum("amount_tiyin"))["t"]
            or 0
        )
        today_handovers = (
            handovers.filter(
                business_date=today, status=HandoverStatus.CONFIRMED
            ).aggregate(t=Sum("amount_tiyin"))["t"]
            or 0
        )

    return CollectorCashBalance(
        collector_id=collector_id,
        received_tiyin=received_total,
        handed_over_tiyin=confirmed_handovers,
        in_hand_tiyin=in_hand,
        pending_handover_tiyin=pending_handovers,
        disputed_handover_tiyin=disputed_handovers,
        available_to_hand_over_tiyin=max(available, 0),
        received_today_tiyin=today_payments,
        handed_over_today_tiyin=today_handovers,
        unhanded_payment_count=received["count"] or 0,
    )


def _status_filter(status: str):
    from django.db.models import Q

    return Q(status=status)


def cashbox_balance(market_id: int) -> int:
    """Kassadagi naqd — jurnal yig'indisi (saqlanadigan maydon yo'q)."""
    return (
        CashboxEntry.objects.filter(market_id=market_id).aggregate(
            total=Sum("amount_tiyin")
        )["total"]
        or 0
    )


def cashbox_entry_types() -> list[str]:
    return list(CashboxEntryType.values)
