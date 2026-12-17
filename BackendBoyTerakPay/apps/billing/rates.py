"""
Amaldagi stavkani aniqlash.

YAGONA kirish nuqtasi: `get_effective_rate(contract, billing_date)`.

Ustuvorlik tartibi:
  1. Kalendar istisnosi (ALTERNATE_RATE) — bayram/aksiya stavkasi;
  2. Shartnomaning stavka davrlari (`RentalRate`);
  3. Shartnomaning bazaviy stavkasi (`RentalContract.daily_rate`).

Muhim farq: 3-qadam «jim fallback» EMAS. Agar shartnomada stavka jadvali
umuman bo'lmasa — bazaviy stavka aynan shu shartnoma uchun belgilangan
qiymatdir. Ammo jadval MAVJUD bo'lib, kerakli kunni qoplamasa — bu jadvaldagi
teshik, ya'ni xato: `RateNotFound` ko'tariladi. Bunday holatda nol yoki
taxminiy qiymat bilan davom etish keyinchalik topib bo'lmaydigan moliyaviy
xatoga olib keladi.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date

from django.db.models import Q

from apps.billing.constants import CalendarExceptionKind
from apps.billing.exceptions import AmbiguousRate, InvalidRate, RateNotFound
from apps.billing.models import BillingCalendarException, RentalRate
from apps.contracts.models import RentalContract


class RateSource:
    CONTRACT_BASE = "CONTRACT_BASE"
    RATE_PERIOD = "RATE_PERIOD"
    CALENDAR_EXCEPTION = "CALENDAR_EXCEPTION"


@dataclass(frozen=True)
class ResolvedRate:
    amount_tiyin: int
    source: str
    rate_period_id: int | None = None


def resolve_rate(
    contract: RentalContract,
    day: date,
    *,
    periods: list[RentalRate] | None = None,
    calendar_exception: BillingCalendarException | None = None,
) -> ResolvedRate:
    """
    Stavkani aniqlaydi. `periods` va `calendar_exception` oldindan yuklangan
    bo'lsa DB'ga murojaat qilmaydi — bu ommaviy hisoblashda N+1 ni yo'q qiladi.
    """
    # 1 — kalendar istisnosi
    if (
        calendar_exception is not None
        and calendar_exception.kind == CalendarExceptionKind.ALTERNATE_RATE
    ):
        amount = calendar_exception.alternate_rate_tiyin
        _assert_positive(amount, contract, day)
        return ResolvedRate(amount_tiyin=amount, source=RateSource.CALENDAR_EXCEPTION)

    # 2 — stavka davrlari
    if periods is None:
        periods = list(contract.rate_periods.all())

    if periods:
        matching = [period for period in periods if period.covers(day)]
        if len(matching) > 1:
            raise AmbiguousRate(
                f"{day} sanasiga {len(matching)} ta stavka davri to'g'ri keldi "
                f"(shartnoma {contract.id}). Davrlar kesishgan.",
                details={
                    "contract_id": contract.id,
                    "billing_date": str(day),
                    "rate_period_ids": [p.id for p in matching],
                },
            )
        if len(matching) == 1:
            period = matching[0]
            _assert_positive(period.amount_tiyin, contract, day)
            return ResolvedRate(
                amount_tiyin=period.amount_tiyin,
                source=RateSource.RATE_PERIOD,
                rate_period_id=period.id,
            )
        # Jadval bor, lekin bu kunni qoplamaydi — teshik, jim o'tib bo'lmaydi.
        raise RateNotFound(
            f"Shartnoma {contract.id} uchun {day} sanasini qoplaydigan stavka "
            "davri yo'q. Stavka jadvalidagi bo'shliqni to'ldiring.",
            details={"contract_id": contract.id, "billing_date": str(day)},
        )

    # 3 — bazaviy stavka
    _assert_positive(contract.daily_rate, contract, day)
    return ResolvedRate(
        amount_tiyin=contract.daily_rate, source=RateSource.CONTRACT_BASE
    )


def get_effective_rate(contract: RentalContract, billing_date: date) -> ResolvedRate:
    """DB'dan o'qib stavkani aniqlaydi (bittalik chaqiruvlar uchun)."""
    exception = (
        BillingCalendarException.objects.filter(
            market_id=contract.market_place.sector.market_id, date=billing_date
        ).first()
    )
    return resolve_rate(contract, billing_date, calendar_exception=exception)


def load_rate_periods(contract_ids) -> dict[int, list[RentalRate]]:
    """Ommaviy hisoblash uchun stavka davrlarini oldindan yuklaydi."""
    grouped: dict[int, list[RentalRate]] = {}
    for period in RentalRate.objects.filter(contract_id__in=contract_ids):
        grouped.setdefault(period.contract_id, []).append(period)
    return grouped


def assert_no_overlap(
    contract: RentalContract,
    valid_from: date,
    valid_to: date | None,
    *,
    exclude_id: int | None = None,
) -> None:
    """
    Yangi stavka davri mavjudlari bilan kesishmasligini tekshiradi.

    SQLite'da EXCLUDE constraint yo'q, shuning uchun bu tekshiruv servis
    darajasida. U `transaction.atomic` (IMMEDIATE) ichida chaqirilishi kerak —
    shundagina tekshiruv va yozuv orasida boshqa yozuv kira olmaydi.
    """
    queryset = RentalRate.objects.filter(contract=contract)
    if exclude_id is not None:
        queryset = queryset.exclude(pk=exclude_id)

    # Ikki oraliq kesishadi <=> a.start <= b.end AND b.start <= a.end
    # (ochiq oxir cheksizlik sifatida qaraladi)
    overlapping = queryset.filter(
        Q(valid_to__isnull=True) | Q(valid_to__gte=valid_from)
    )
    if valid_to is not None:
        overlapping = overlapping.filter(valid_from__lte=valid_to)

    conflict = overlapping.first()
    if conflict is not None:
        from apps.billing.exceptions import OverlappingRatePeriod

        raise OverlappingRatePeriod(
            f"Yangi davr ({valid_from}…{valid_to or '∞'}) mavjud davr bilan "
            f"kesishadi ({conflict.valid_from}…{conflict.valid_to or '∞'}).",
            details={"conflicting_rate_period_id": conflict.id},
        )


def _assert_positive(amount, contract: RentalContract, day: date) -> None:
    if amount is None or amount <= 0:
        raise InvalidRate(
            f"Shartnoma {contract.id} uchun {day} sanasidagi stavka musbat emas.",
            details={
                "contract_id": contract.id,
                "billing_date": str(day),
                "amount_tiyin": amount,
            },
        )
