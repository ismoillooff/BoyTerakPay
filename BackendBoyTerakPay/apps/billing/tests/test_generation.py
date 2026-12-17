"""Kunlik hisoblanma yaratish oqimi."""

from datetime import date, timedelta

import pytest
from django.core.management import call_command
from django.db import IntegrityError, transaction

from apps.billing.constants import ChargeSource, DailyChargeStatus, SkipReason
from apps.billing.models import BillingRun, ContractBillingPause, DailyCharge
from apps.billing.services import generate_charges_for_date
from apps.contracts.models import ContractStatus, RentalContract
from apps.tenants.models import Tenant
from apps.users.models import User

pytestmark = pytest.mark.django_db

DAY = date(2026, 6, 15)


# ---------------------------------------------------------------- asosiy
def test_creates_one_charge_for_active_contract(contract):
    result = generate_charges_for_date(DAY)

    assert result.charges_created == 1
    charge = DailyCharge.objects.get()
    assert charge.billing_date == DAY
    assert charge.contract_id == contract.id
    assert charge.status == DailyChargeStatus.UNPAID
    assert charge.source == ChargeSource.AUTO_DAILY


def test_amount_comes_from_contract_rate(contract):
    generate_charges_for_date(DAY)
    charge = DailyCharge.objects.get()

    assert charge.rate_snapshot_tiyin == 5_000_000
    assert charge.original_amount_tiyin == 5_000_000
    assert charge.discount_amount_tiyin == 0
    assert charge.payable_amount_tiyin == 5_000_000


def test_snapshots_are_captured(contract):
    generate_charges_for_date(DAY)
    charge = DailyCharge.objects.get()

    assert charge.market_place_code_snapshot == "A-024"
    assert charge.tenant_name_snapshot == "Ali Valiyev"


# ---------------------------------------------------------------- idempotentlik
def test_second_run_creates_no_duplicate(contract):
    generate_charges_for_date(DAY)
    result = generate_charges_for_date(DAY)

    assert result.charges_created == 0
    assert result.skip_breakdown[SkipReason.ALREADY_EXISTS] == 1
    assert DailyCharge.objects.count() == 1


def test_management_command_twice_is_idempotent(contract):
    call_command("generate_daily_charges", f"--date={DAY}", "--no-lock")
    call_command("generate_daily_charges", f"--date={DAY}", "--no-lock")

    assert DailyCharge.objects.count() == 1
    assert BillingRun.objects.count() == 2  # ikkala yugurish ham jurnalda


def test_database_constraint_blocks_duplicate(contract):
    """
    Yagona kafolat — DB indeksi.

    Servis mantig'i chetlab o'tilsa ham (to'g'ridan-to'g'ri INSERT) baza
    dublikatni qabul qilmaydi. 28-talab shu yerda tekshiriladi.
    """
    generate_charges_for_date(DAY)
    existing = DailyCharge.objects.get()

    with pytest.raises(IntegrityError), transaction.atomic():
        DailyCharge.objects.create(
            contract=existing.contract,
            tenant=existing.tenant,
            market_place=existing.market_place,
            market_place_code_snapshot="A-024",
            billing_date=DAY,
            rate_snapshot_tiyin=5_000_000,
            original_amount_tiyin=5_000_000,
            discount_amount_tiyin=0,
            payable_amount_tiyin=5_000_000,
        )


def test_cancelled_charge_allows_a_corrected_one(contract, finance_admin):
    """
    Yagona indeks CANCELLED ni chiqaradi — aks holda to'g'rilangan yozuv
    yaratib bo'lmasdi (6-talab: rewrite emas, cancel + yangi yozuv).
    """
    from apps.billing import services

    generate_charges_for_date(DAY)
    original = DailyCharge.objects.get()
    services.cancel_charge(charge=original, actor=finance_admin, reason="Noto'g'ri stavka")

    corrected = services.create_manual_charge(
        contract=contract,
        billing_date=DAY,
        actor=finance_admin,
        reason="To'g'rilangan summa",
        amount_tiyin=4_000_000,
        replaces=original,
    )

    assert DailyCharge.objects.count() == 2
    assert corrected.replaces_id == original.id
    assert DailyCharge.objects.billable().count() == 1


# ---------------------------------------------------------------- shartnoma oralig'i
def test_future_contract_is_not_charged(contract):
    contract.start_date = DAY + timedelta(days=10)
    contract.save(update_fields=["start_date"])

    result = generate_charges_for_date(DAY)

    assert result.charges_created == 0
    assert DailyCharge.objects.count() == 0


def test_expired_contract_is_not_charged(contract):
    contract.end_date = DAY - timedelta(days=1)
    contract.save(update_fields=["end_date"])

    result = generate_charges_for_date(DAY)

    assert result.charges_created == 0
    assert DailyCharge.objects.count() == 0


def test_last_day_of_contract_is_charged(contract):
    """end_date — OXIRGI hisoblanadigan kun (chegara kiradi)."""
    contract.end_date = DAY
    contract.save(update_fields=["end_date"])

    assert generate_charges_for_date(DAY).charges_created == 1


def test_first_day_of_contract_is_charged(contract):
    contract.start_date = DAY
    contract.save(update_fields=["start_date"])

    assert generate_charges_for_date(DAY).charges_created == 1


@pytest.mark.parametrize("status", [ContractStatus.ENDED, ContractStatus.CANCELLED])
def test_non_active_contract_is_not_charged(contract, status):
    contract.status = status
    contract.save(update_fields=["status"])

    assert generate_charges_for_date(DAY).charges_created == 0


# ---------------------------------------------------------------- pauza
def test_paused_contract_is_skipped(contract, finance_admin):
    ContractBillingPause.objects.create(
        contract=contract,
        start_date=DAY - timedelta(days=2),
        end_date=DAY + timedelta(days=2),
        reason="Ta'mir",
        created_by=finance_admin,
    )

    result = generate_charges_for_date(DAY)

    assert result.charges_created == 0
    assert result.skip_breakdown[SkipReason.BILLING_PAUSED] == 1


def test_charge_resumes_after_pause_ends(contract, finance_admin):
    ContractBillingPause.objects.create(
        contract=contract,
        start_date=DAY - timedelta(days=5),
        end_date=DAY - timedelta(days=1),
        reason="Ta'mir",
        created_by=finance_admin,
    )

    assert generate_charges_for_date(DAY).charges_created == 1


# ---------------------------------------------------------------- ijarachi almashishi
def test_tenant_change_does_not_mix_charges(contract, market, sector_a):
    """
    A-024 egasi almashadi. Eski va yangi ijarachining hisoblanmalari
    ARALASHMASLIGI kerak (F-12 invarianti).
    """
    place = contract.market_place

    # Ali 14-iyungacha
    generate_charges_for_date(DAY - timedelta(days=1))
    contract.end_date = DAY - timedelta(days=1)
    contract.status = ContractStatus.ENDED
    contract.save(update_fields=["end_date", "status"])

    # Hasan 15-iyundan
    hasan = User.objects.create_user(phone="+998901238888", full_name="Hasan Tursunov")
    hasan_tenant = Tenant.objects.create(user=hasan, market=market)
    RentalContract.objects.create(
        tenant=hasan_tenant, market_place=place,
        daily_rate=6_000_000, start_date=DAY,
    )

    generate_charges_for_date(DAY)

    ali_charges = DailyCharge.objects.filter(tenant=contract.tenant)
    hasan_charges = DailyCharge.objects.filter(tenant=hasan_tenant)

    assert ali_charges.count() == 1
    assert ali_charges.first().billing_date == DAY - timedelta(days=1)
    assert hasan_charges.count() == 1
    assert hasan_charges.first().billing_date == DAY
    # Hasanga Alining qarzi o'tmadi
    assert hasan_charges.first().payable_amount_tiyin == 6_000_000


# ---------------------------------------------------------------- dry-run
def test_dry_run_writes_nothing(contract):
    result = generate_charges_for_date(DAY, dry_run=True)

    assert result.charges_created == 1  # hisoblab beradi
    assert DailyCharge.objects.count() == 0  # lekin yozmaydi
    assert BillingRun.objects.count() == 0  # jurnalga ham yozmaydi


def test_dry_run_reports_existing_as_skipped(contract):
    generate_charges_for_date(DAY)
    result = generate_charges_for_date(DAY, dry_run=True)

    assert result.charges_created == 0
    assert result.skip_breakdown[SkipReason.ALREADY_EXISTS] == 1


def test_dry_run_command_writes_nothing(contract):
    call_command("generate_daily_charges", f"--date={DAY}", "--dry-run")

    assert DailyCharge.objects.count() == 0
    assert BillingRun.objects.count() == 0


# ---------------------------------------------------------------- backfill
def test_backfill_creates_one_charge_per_day(contract):
    call_command(
        "generate_daily_charges",
        "--from-date=2026-06-10", "--to-date=2026-06-14", "--no-lock",
    )

    assert DailyCharge.objects.count() == 5
    assert set(DailyCharge.objects.values_list("billing_date", flat=True)) == {
        date(2026, 6, 10), date(2026, 6, 11), date(2026, 6, 12),
        date(2026, 6, 13), date(2026, 6, 14),
    }


def test_backfill_is_idempotent(contract):
    args = ["--from-date=2026-06-10", "--to-date=2026-06-14", "--no-lock"]
    call_command("generate_daily_charges", *args)
    call_command("generate_daily_charges", *args)

    assert DailyCharge.objects.count() == 5


def test_backfill_respects_contract_start(contract):
    contract.start_date = date(2026, 6, 12)
    contract.save(update_fields=["start_date"])

    call_command(
        "generate_daily_charges",
        "--from-date=2026-06-10", "--to-date=2026-06-14", "--no-lock",
    )

    assert DailyCharge.objects.count() == 3  # 12, 13, 14


# ---------------------------------------------------------------- yugurish jurnali
def test_billing_run_records_counters(contract, second_seller):
    generate_charges_for_date(DAY)
    run = BillingRun.objects.get()

    assert run.contracts_scanned == 2
    assert run.charges_created == 2
    assert run.charges_skipped == 0
    assert run.errors_count == 0
    assert run.finished_at is not None
    assert run.is_successful


def test_billing_run_records_skip_breakdown(contract):
    generate_charges_for_date(DAY)
    generate_charges_for_date(DAY)

    run = BillingRun.objects.order_by("-id").first()
    assert run.skip_breakdown == {SkipReason.ALREADY_EXISTS: 1}

