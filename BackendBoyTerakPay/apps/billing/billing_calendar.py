"""
Kun hisoblanadimi — kalendar va siyosat qarori.

Hozirgi sukut xatti-harakat: HAR KUNI hisoblanadi. Dam olish kunlari,
bayramlar va bozor yopilishi uchun kengaytirish nuqtalari tayyor, lekin
ular yoqilmaguncha natija o'zgarmaydi — mavjud ma'lumot bilan mos qolish
uchun ataylab shunday.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date

from apps.billing.constants import CalendarExceptionKind, SkipReason
from apps.billing.models import (
    BillingCalendarException,
    BillingPolicy,
    ContractBillingPause,
)
from apps.contracts.models import ContractStatus, RentalContract


@dataclass(frozen=True)
class BillingDecision:
    should_charge: bool
    skip_reason: str | None = None
    detail: str = ""


BILL = BillingDecision(should_charge=True)


def evaluate(
    contract: RentalContract,
    day: date,
    *,
    policy: BillingPolicy | None = None,
    calendar_exception: BillingCalendarException | None = None,
    pauses: list[ContractBillingPause] | None = None,
) -> BillingDecision:
    """
    Ushbu shartnoma uchun shu kunda hisoblanma yaratilishi kerakmi.

    Oldindan yuklangan `policy`, `calendar_exception` va `pauses` berilsa
    DB'ga murojaat qilinmaydi (ommaviy hisoblashda N+1 dan himoya).
    """
    # 1 — shartnoma faolmi
    if contract.status != ContractStatus.ACTIVE:
        return BillingDecision(False, SkipReason.CONTRACT_NOT_ACTIVE, contract.status)

    # 2 — kun shartnoma oralig'iga kiradimi
    if not contract.covers(day):
        return BillingDecision(
            False,
            SkipReason.OUT_OF_CONTRACT_RANGE,
            f"{contract.start_date}…{contract.end_date or '∞'}",
        )

    # 3 — hisoblash to'xtatilganmi
    if pauses is None:
        pauses = list(contract.billing_pauses.all())
    for pause in pauses:
        if pause.covers(day):
            return BillingDecision(False, SkipReason.BILLING_PAUSED, pause.reason)

    # 4 — kalendar istisnosi
    if calendar_exception is None:
        calendar_exception = BillingCalendarException.objects.filter(
            market_id=contract.market_place.sector.market_id, date=day
        ).first()
    if calendar_exception is not None:
        if calendar_exception.kind == CalendarExceptionKind.MARKET_CLOSED:
            return BillingDecision(False, SkipReason.MARKET_CLOSED, calendar_exception.reason)
        if calendar_exception.kind == CalendarExceptionKind.NO_CHARGE:
            return BillingDecision(False, SkipReason.NON_BILLABLE_DAY, calendar_exception.reason)
        # ALTERNATE_RATE — kun hisoblanadi, faqat stavka boshqacha (rates.py).

    # 5 — hafta kuni siyosati
    if policy is None:
        policy = BillingPolicy.objects.filter(
            market_id=contract.market_place.sector.market_id
        ).first()
    if policy is not None and not policy.is_billable_weekday(day):
        return BillingDecision(
            False, SkipReason.NON_BILLABLE_DAY, f"ISO hafta kuni {day.isoweekday()}"
        )

    return BILL


def load_policies(market_ids) -> dict[int, BillingPolicy]:
    return {p.market_id: p for p in BillingPolicy.objects.filter(market_id__in=market_ids)}


def load_calendar_exceptions(market_ids, day: date) -> dict[int, BillingCalendarException]:
    return {
        e.market_id: e
        for e in BillingCalendarException.objects.filter(
            market_id__in=market_ids, date=day
        )
    }


def load_pauses(contract_ids) -> dict[int, list[ContractBillingPause]]:
    grouped: dict[int, list[ContractBillingPause]] = {}
    for pause in ContractBillingPause.objects.filter(contract_id__in=contract_ids):
        grouped.setdefault(pause.contract_id, []).append(pause)
    return grouped
