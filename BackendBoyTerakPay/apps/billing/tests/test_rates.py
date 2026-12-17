"""Stavkani aniqlash — moliyaviy to'g'rilikning ildizi."""

from datetime import date, timedelta

import pytest

from apps.billing import rates, services
from apps.billing.constants import CalendarExceptionKind
from apps.billing.exceptions import (
    AmbiguousRate,
    InvalidRate,
    OverlappingRatePeriod,
    RateNotFound,
)
from apps.billing.models import BillingCalendarException, DailyCharge, RentalRate
from apps.billing.rates import RateSource
from apps.billing.services import generate_charges_for_date

pytestmark = pytest.mark.django_db

DAY = date(2026, 6, 15)


# ---------------------------------------------------------------- manba tartibi
def test_falls_back_to_contract_base_rate(contract):
    """Stavka jadvali umuman bo'lmasa — shartnomaning o'z stavkasi ishlatiladi."""
    resolved = rates.get_effective_rate(contract, DAY)

    assert resolved.amount_tiyin == 5_000_000
    assert resolved.source == RateSource.CONTRACT_BASE


def test_rate_period_overrides_contract_rate(contract, finance_admin):
    services.create_rate_period(
        contract=contract, amount_tiyin=7_000_000,
        valid_from=date(2026, 6, 1), actor=finance_admin,
    )

    resolved = rates.get_effective_rate(contract, DAY)

    assert resolved.amount_tiyin == 7_000_000
    assert resolved.source == RateSource.RATE_PERIOD


def test_calendar_exception_overrides_everything(contract, market, finance_admin):
    services.create_rate_period(
        contract=contract, amount_tiyin=7_000_000,
        valid_from=date(2026, 6, 1), actor=finance_admin,
    )
    BillingCalendarException.objects.create(
        market=market, date=DAY, kind=CalendarExceptionKind.ALTERNATE_RATE,
        alternate_rate_tiyin=1_000_000, reason="Bayram chegirmasi",
    )

    resolved = rates.get_effective_rate(contract, DAY)

    assert resolved.amount_tiyin == 1_000_000
    assert resolved.source == RateSource.CALENDAR_EXCEPTION


# ---------------------------------------------------------------- xatolar
def test_gap_in_rate_schedule_raises_instead_of_silent_fallback(contract, finance_admin):
    """
    Jadval BOR, lekin kerakli kunni qoplamaydi — bu teshik, jim o'tib bo'lmaydi.

    Aynan shu holatda bazaviy stavkaga qaytish eng xavfli xatti-harakat
    bo'lardi: noto'g'ri summa bilan hisoblanma yaratilib, uni keyin topish
    deyarli imkonsiz.
    """
    services.create_rate_period(
        contract=contract, amount_tiyin=7_000_000,
        valid_from=date(2026, 7, 1), actor=finance_admin,
    )

    with pytest.raises(RateNotFound):
        rates.get_effective_rate(contract, DAY)


def test_overlapping_periods_raise_ambiguous(contract):
    """Kesishuv servisdan chetlab o'tib yaratilsa ham aniqlanadi."""
    RentalRate.objects.create(
        contract=contract, amount_tiyin=5_000_000,
        valid_from=date(2026, 6, 1), valid_to=date(2026, 6, 30),
    )
    RentalRate.objects.create(
        contract=contract, amount_tiyin=6_000_000,
        valid_from=date(2026, 6, 10), valid_to=date(2026, 7, 10),
    )

    with pytest.raises(AmbiguousRate):
        rates.get_effective_rate(contract, DAY)


def test_contract_rate_cannot_be_zero_in_database(contract):
    """
    Nol stavka bazaga UMUMAN yozilmaydi.

    `ck_contract_rate_positive` CHECK constraint xom SQL'ni ham rad etadi —
    ya'ni nol stavkali shartnoma tizimda mavjud bo'la olmaydi.
    """
    from django.db import IntegrityError, connection, transaction

    with pytest.raises(IntegrityError), transaction.atomic():
        with connection.cursor() as cursor:
            cursor.execute(
                "UPDATE contracts_rental_contract SET daily_rate = 0 WHERE id = %s",
                [contract.id],
            )


def test_resolve_rate_rejects_non_positive_amount(contract):
    """
    Servis darajasidagi ikkinchi himoya qatlami.

    DB nol stavkani saqlashga yo'l qo'ymaydi, lekin stavka HISOBLANIB
    chiqadigan yo'llar ham bor (kalendar istisnosi, kelajakdagi manbalar).
    Shuning uchun tekshiruv baribir kerak.
    """
    from apps.contracts.models import RentalContract

    unsaved = RentalContract(
        tenant=contract.tenant,
        market_place=contract.market_place,
        daily_rate=0,
        start_date=contract.start_date,
    )
    with pytest.raises(InvalidRate):
        rates.resolve_rate(unsaved, DAY, periods=[])


def test_rate_error_does_not_stop_other_contracts(contract, second_seller, finance_admin):
    """
    Qisman muvaffaqiyatsizlik: bitta shartnomadagi xato butun yugurishni
    to'xtatmaydi va boshqa hisoblanmalarni bekor qilmaydi.

    Ali'ning stavka jadvalida teshik bor (iyul'dan boshlanadi), Hasan'da esa
    jadval yo'q — u bazaviy stavka bilan hisoblanadi.
    """
    services.create_rate_period(
        contract=contract, amount_tiyin=7_000_000,
        valid_from=date(2026, 7, 1), actor=finance_admin,
    )

    result = generate_charges_for_date(DAY)

    assert result.charges_created == 1  # Hasan uchun yaratildi
    assert len(result.errors) == 1
    assert result.errors[0]["code"] == "rate_not_found"
    assert result.errors[0]["contract_id"] == contract.id
    assert DailyCharge.objects.count() == 1
    assert DailyCharge.objects.get().tenant.user_id == second_seller.id


# ---------------------------------------------------------------- kesishuv himoyasi
def test_service_rejects_overlapping_period(contract, finance_admin):
    services.create_rate_period(
        contract=contract, amount_tiyin=5_000_000,
        valid_from=date(2026, 6, 1), valid_to=date(2026, 6, 30), actor=finance_admin,
    )

    with pytest.raises(OverlappingRatePeriod):
        services.create_rate_period(
            contract=contract, amount_tiyin=6_000_000,
            valid_from=date(2026, 6, 15), valid_to=date(2026, 7, 15),
            actor=finance_admin,
        )


def test_service_rejects_overlap_with_open_ended_period(contract, finance_admin):
    services.create_rate_period(
        contract=contract, amount_tiyin=5_000_000,
        valid_from=date(2026, 6, 1), actor=finance_admin,  # ochiq oxir
    )

    with pytest.raises(OverlappingRatePeriod):
        services.create_rate_period(
            contract=contract, amount_tiyin=6_000_000,
            valid_from=date(2026, 12, 1), actor=finance_admin,
        )


def test_adjacent_periods_are_allowed(contract, finance_admin):
    """Yonma-yon davrlar (kesishmagan) ruxsat etiladi."""
    services.create_rate_period(
        contract=contract, amount_tiyin=5_000_000,
        valid_from=date(2026, 6, 1), valid_to=date(2026, 6, 30), actor=finance_admin,
    )
    services.create_rate_period(
        contract=contract, amount_tiyin=6_000_000,
        valid_from=date(2026, 7, 1), actor=finance_admin,
    )

    assert RentalRate.objects.count() == 2
    assert rates.get_effective_rate(contract, date(2026, 6, 15)).amount_tiyin == 5_000_000
    assert rates.get_effective_rate(contract, date(2026, 7, 15)).amount_tiyin == 6_000_000


def test_only_one_open_ended_period_per_contract(contract):
    from django.db import IntegrityError, transaction

    RentalRate.objects.create(
        contract=contract, amount_tiyin=5_000_000, valid_from=date(2026, 6, 1)
    )
    with pytest.raises(IntegrityError), transaction.atomic():
        RentalRate.objects.create(
            contract=contract, amount_tiyin=6_000_000, valid_from=date(2026, 7, 1)
        )


# ---------------------------------------------------------------- snapshot
def test_rate_change_does_not_affect_existing_charge(contract, finance_admin):
    """F-7 invarianti: stavka o'zgarishi o'tmishga ta'sir qilmaydi."""
    generate_charges_for_date(DAY)
    charge = DailyCharge.objects.get()
    assert charge.payable_amount_tiyin == 5_000_000

    # Stavka ikki barobar oshirildi
    contract.daily_rate = 10_000_000
    contract.save(update_fields=["daily_rate"])
    services.create_rate_period(
        contract=contract, amount_tiyin=10_000_000,
        valid_from=DAY + timedelta(days=1), actor=finance_admin,
    )

    charge.refresh_from_db()
    assert charge.rate_snapshot_tiyin == 5_000_000
    assert charge.payable_amount_tiyin == 5_000_000

    # Yangi kun yangi stavka bilan
    generate_charges_for_date(DAY + timedelta(days=1))
    new_charge = DailyCharge.objects.get(billing_date=DAY + timedelta(days=1))
    assert new_charge.payable_amount_tiyin == 10_000_000


def test_rerun_does_not_rewrite_existing_amount(contract):
    """Takroriy yugurish eski summani QAYTA YOZMAYDI."""
    generate_charges_for_date(DAY)
    contract.daily_rate = 9_000_000
    contract.save(update_fields=["daily_rate"])

    generate_charges_for_date(DAY)

    charge = DailyCharge.objects.get()
    assert charge.payable_amount_tiyin == 5_000_000  # o'zgarmadi
