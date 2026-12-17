"""
Nazorat: yo'qolgan hisoblanmalarni aniqlash va salomatlik.

Bu testlar eng muhim moliyaviy xavfni qoplaydi: scheduler JIM QOLIB
ishlamay qolsa, hech qanday xato chiqmaydi — daromad shunchaki yo'qoladi.
"""

from datetime import date, timedelta

import pytest
from django.core.management import call_command

from apps.billing import selectors, services
from apps.billing.constants import CalendarExceptionKind
from apps.billing.models import (
    BillingCalendarException,
    BillingPolicy,
    ContractBillingPause,
    DailyCharge,
)
from apps.billing.services import generate_charges_for_date

pytestmark = pytest.mark.django_db

DAY = date(2026, 6, 15)  # dushanba


# ---------------------------------------------------------------- yo'qolganlar
def test_missing_charge_is_detected(contract):
    missing = selectors.find_missing_charges(DAY)

    assert len(missing) == 1
    assert missing[0].market_place_code == "A-024"
    assert missing[0].contract_id == contract.id


def test_no_missing_after_generation(contract):
    generate_charges_for_date(DAY)

    assert selectors.find_missing_charges(DAY) == []


def test_expired_contract_is_not_reported_as_missing(contract):
    contract.end_date = DAY - timedelta(days=1)
    contract.save(update_fields=["end_date"])

    assert selectors.find_missing_charges(DAY) == []


def test_paused_contract_is_not_reported_as_missing(contract, finance_admin):
    """Ataylab hisoblanmagan kun «yo'qolgan» emas."""
    ContractBillingPause.objects.create(
        contract=contract, start_date=DAY, end_date=DAY,
        reason="Ta'mir", created_by=finance_admin,
    )

    assert selectors.find_missing_charges(DAY) == []


def test_market_closed_day_is_not_reported_as_missing(contract, market):
    BillingCalendarException.objects.create(
        market=market, date=DAY, kind=CalendarExceptionKind.MARKET_CLOSED,
        reason="Sanitariya kuni",
    )

    assert selectors.find_missing_charges(DAY) == []


def test_cancelled_charge_makes_the_day_missing_again(contract, finance_admin):
    """
    Bekor qilingan hisoblanma «mavjud» hisoblanmaydi.

    Bu to'g'ri: yozuv bekor qilingan bo'lsa, o'sha kun uchun haqiqiy
    hisoblanma yo'q va uni qayta yaratish kerak bo'lishi mumkin.
    """
    generate_charges_for_date(DAY)
    services.cancel_charge(
        charge=DailyCharge.objects.get(), actor=finance_admin, reason="Xato"
    )

    assert len(selectors.find_missing_charges(DAY)) == 1


# ---------------------------------------------------------------- kalendar
def test_weekend_policy_skips_the_day(contract, market):
    """DAY = 2026-06-15, dushanba (ISO 1)."""
    BillingPolicy.objects.create(market=market, non_billable_weekdays=[1])

    result = generate_charges_for_date(DAY)

    assert result.charges_created == 0
    assert DailyCharge.objects.count() == 0


def test_inactive_policy_is_ignored(contract, market):
    BillingPolicy.objects.create(
        market=market, non_billable_weekdays=[1], is_active=False
    )

    assert generate_charges_for_date(DAY).charges_created == 1


def test_no_charge_exception_skips_the_day(contract, market):
    BillingCalendarException.objects.create(
        market=market, date=DAY, kind=CalendarExceptionKind.NO_CHARGE,
        reason="Milliy bayram",
    )

    assert generate_charges_for_date(DAY).charges_created == 0


def test_alternate_rate_still_charges(contract, market):
    BillingCalendarException.objects.create(
        market=market, date=DAY, kind=CalendarExceptionKind.ALTERNATE_RATE,
        alternate_rate_tiyin=2_000_000, reason="Yarim kun",
    )

    result = generate_charges_for_date(DAY)

    assert result.charges_created == 1
    assert DailyCharge.objects.get().payable_amount_tiyin == 2_000_000


# ---------------------------------------------------------------- salomatlik
def test_health_reports_missing_before_run(contract):
    health = selectors.billing_health(as_of=DAY)

    assert health["today_expected_contracts"] == 1
    assert health["today_generated_charges"] == 0
    assert health["missing_charges_count"] == 1
    assert health["healthy"] is False
    assert health["last_successful_run"] is None


def test_health_is_green_after_run(contract):
    generate_charges_for_date(DAY)

    health = selectors.billing_health(as_of=DAY)

    assert health["today_generated_charges"] == 1
    assert health["missing_charges_count"] == 0
    assert health["today_total_payable_tiyin"] == 5_000_000
    assert health["healthy"] is True
    assert health["last_successful_run"]["charges_created"] == 1


def test_health_counts_errors(contract, second_seller, finance_admin):
    services.create_rate_period(
        contract=contract, amount_tiyin=7_000_000,
        valid_from=date(2026, 7, 1), actor=finance_admin,
    )
    generate_charges_for_date(DAY)

    health = selectors.billing_health(as_of=DAY)

    assert health["generation_errors"] == 1
    assert health["missing_charges_count"] == 1  # Ali uchun yaratilmadi
    assert health["healthy"] is False


# ---------------------------------------------------------------- solishtirish
def test_reconcile_reports_missing_without_fixing(contract, capsys):
    call_command("reconcile_daily_charges", f"--date={DAY}")

    output = capsys.readouterr().out
    assert "YO'QOLGAN HISOBLANMALAR" in output
    assert "A-024" in output
    assert DailyCharge.objects.count() == 0  # HECH NARSA tuzatilmadi


def test_reconcile_is_clean_after_generation(contract, capsys):
    generate_charges_for_date(DAY)

    call_command("reconcile_daily_charges", f"--date={DAY}")

    assert "anomaliya yo'q" in capsys.readouterr().out


def test_reconcile_can_fail_on_anomaly(contract):
    with pytest.raises(SystemExit):
        call_command("reconcile_daily_charges", f"--date={DAY}", "--fail-on-anomaly")


def test_no_duplicate_anomalies_exist(contract):
    generate_charges_for_date(DAY)
    generate_charges_for_date(DAY)

    assert selectors.find_duplicate_anomalies(DAY) == []
    assert selectors.find_invalid_rate_snapshots(DAY) == []
