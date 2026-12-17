"""
Qarz hisoblash.

F-4 invarianti: qarz o'zgaruvchan maydonda saqlanmaydi, u har doim
hisoblanadi. Shu sabab bu testlar «qaysi hisoblanma qarzga kiradi va
qaysisi kirmaydi» degan savolga javob beradi.
"""

from datetime import date, timedelta

import pytest

from apps.billing import debt as debt_service
from apps.billing import services
from apps.billing.constants import DailyChargeStatus
from apps.billing.models import DailyCharge
from apps.billing.services import generate_charges_for_date

pytestmark = pytest.mark.django_db

DAY = date(2026, 6, 15)


def generate_days(count: int, *, ending: date = DAY):
    """[ending-count+1 … ending] oralig'ida hisoblanmalar yaratadi."""
    for offset in range(count - 1, -1, -1):
        generate_charges_for_date(ending - timedelta(days=offset))


# ---------------------------------------------------------------- asosiy
def test_no_charges_means_no_debt(contract):
    summary = debt_service.compute_debt(contract.tenant_id, as_of=DAY)

    assert summary.total_payable_tiyin == 0
    assert summary.total_remaining_tiyin == 0
    assert summary.unpaid_charge_count == 0
    assert summary.oldest_unpaid_date is None
    assert summary.overdue_days == 0


def test_debt_sums_unpaid_charges(contract):
    generate_days(3)  # 13, 14, 15-iyun × 50 000

    summary = debt_service.compute_debt(contract.tenant_id, as_of=DAY)

    assert summary.total_payable_tiyin == 15_000_000
    assert summary.total_paid_tiyin == 0
    assert summary.total_remaining_tiyin == 15_000_000
    assert summary.unpaid_charge_count == 3


def test_today_and_previous_debt_are_separated(contract):
    """
    12-talab: Mini App aynan shu uchtasini ko'rsatadi.

    Bugungi to'lov va oldingi qarz aralashmasligi kerak — sotuvchi «bugun
    qancha to'layman» va «qancha qarzim bor» ni ajratib ko'rishi shart.
    """
    generate_days(3)

    summary = debt_service.compute_debt(contract.tenant_id, as_of=DAY)

    assert summary.today_due_tiyin == 5_000_000       # faqat bugungi
    assert summary.previous_debt_tiyin == 10_000_000  # oldingi ikki kun
    assert summary.total_due_tiyin == 15_000_000


def test_future_charges_are_not_counted(contract):
    generate_days(2)
    generate_charges_for_date(DAY + timedelta(days=1))  # ertangi kun

    summary = debt_service.compute_debt(contract.tenant_id, as_of=DAY)

    assert summary.total_payable_tiyin == 10_000_000  # ertangi kirmadi


def test_overdue_days_measured_from_oldest_unpaid(contract):
    generate_days(5)

    summary = debt_service.compute_debt(contract.tenant_id, as_of=DAY)

    assert summary.oldest_unpaid_date == DAY - timedelta(days=4)
    assert summary.overdue_days == 4


# ---------------------------------------------------------------- chiqarib tashlash
def test_cancelled_charge_is_excluded_from_debt(contract, finance_admin):
    generate_days(3)
    charge = DailyCharge.objects.order_by("billing_date").first()

    services.cancel_charge(charge=charge, actor=finance_admin, reason="Xato kiritildi")

    summary = debt_service.compute_debt(contract.tenant_id, as_of=DAY)

    assert summary.total_payable_tiyin == 10_000_000  # 15 emas
    assert summary.unpaid_charge_count == 2
    # Yozuv bazada QOLDI — faqat qarzga kirmaydi
    assert DailyCharge.objects.count() == 3


def test_exempt_charge_is_excluded_from_debt(contract, finance_admin):
    generate_days(3)
    charge = DailyCharge.objects.order_by("billing_date").first()

    services.exempt_charge(charge=charge, actor=finance_admin, reason="Bayram imtiyozi")

    summary = debt_service.compute_debt(contract.tenant_id, as_of=DAY)

    assert summary.total_payable_tiyin == 10_000_000
    assert summary.unpaid_charge_count == 2


def test_paid_charge_reduces_remaining_but_not_payable(contract):
    generate_days(3)
    charge = DailyCharge.objects.order_by("billing_date").first()
    charge.status = DailyChargeStatus.PAID
    charge.save(update_fields=["status"])

    summary = debt_service.compute_debt(contract.tenant_id, as_of=DAY)

    assert summary.total_payable_tiyin == 15_000_000  # hisoblangan summa o'zgarmadi
    assert summary.total_paid_tiyin == 5_000_000
    assert summary.total_remaining_tiyin == 10_000_000
    assert summary.unpaid_charge_count == 2


# ---------------------------------------------------------------- taqsimot manbai
def test_partial_charge_uses_allocation_source(contract, settings):
    """
    PHASE 8 ulanish nuqtasi ishlayotganini tekshiradi.

    Soxta manba PARTIAL hisoblanma uchun 20 000 to'langan deydi; qarz
    xizmati shuni hisobga olishi kerak.
    """
    generate_days(1)
    charge = DailyCharge.objects.get()
    charge.status = DailyChargeStatus.PARTIAL
    charge.save(update_fields=["status"])

    settings.BILLING_ALLOCATION_SOURCE = (
        "apps.billing.tests.test_debt.FakeAllocationSource"
    )
    FakeAllocationSource.paid = {charge.id: 2_000_000}

    summary = debt_service.compute_debt(contract.tenant_id, as_of=DAY)

    assert summary.total_payable_tiyin == 5_000_000
    assert summary.total_paid_tiyin == 2_000_000
    assert summary.total_remaining_tiyin == 3_000_000
    assert summary.today_due_tiyin == 3_000_000


def test_default_allocation_source_assumes_nothing_paid(contract):
    """
    Sukut manba «hech narsa to'lanmagan» deydi.

    Bu ataylab xato tomonga — qarzni KAM emas, KO'P ko'rsatadi. Teskarisi
    moliyaviy jihatdan xavfli bo'lardi.
    """
    generate_days(1)
    summary = debt_service.compute_debt(contract.tenant_id, as_of=DAY)

    assert summary.total_paid_tiyin == 0
    assert summary.available_credit_tiyin == 0


class FakeAllocationSource:
    """Test uchun soxta to'lov manbai."""

    paid: dict[int, int] = {}

    def paid_amounts(self, charge_ids):
        return {cid: self.paid.get(cid, 0) for cid in charge_ids}

    def available_credit(self, tenant_id):
        return 0


# ---------------------------------------------------------------- ijarachi ajratish
def test_debt_is_isolated_per_tenant(contract, second_seller):
    generate_days(2)

    ali = debt_service.compute_debt(contract.tenant_id, as_of=DAY)
    hasan_tenant_id = second_seller.tenants.first().id
    hasan = debt_service.compute_debt(hasan_tenant_id, as_of=DAY)

    assert ali.total_payable_tiyin == 10_000_000   # 2 × 50 000
    assert hasan.total_payable_tiyin == 6_000_000  # 2 × 30 000


def test_new_tenant_does_not_inherit_previous_debt(contract, market):
    """F-12 invarianti: savdo joyi egasi almashganda qarz meros bo'lmaydi."""
    from apps.contracts.models import ContractStatus, RentalContract
    from apps.tenants.models import Tenant
    from apps.users.models import User

    generate_days(3)  # Ali 3 kun qarzdor
    place = contract.market_place
    contract.end_date = DAY
    contract.status = ContractStatus.ENDED
    contract.save(update_fields=["end_date", "status"])

    hasan = User.objects.create_user(phone="+998901237777", full_name="Hasan")
    hasan_tenant = Tenant.objects.create(user=hasan, market=market)
    RentalContract.objects.create(
        tenant=hasan_tenant, market_place=place,
        daily_rate=5_000_000, start_date=DAY + timedelta(days=1),
    )
    generate_charges_for_date(DAY + timedelta(days=1))

    ali = debt_service.compute_debt(contract.tenant_id, as_of=DAY + timedelta(days=1))
    hasan_debt = debt_service.compute_debt(hasan_tenant.id, as_of=DAY + timedelta(days=1))

    assert ali.total_remaining_tiyin == 15_000_000  # Alida qoldi
    assert hasan_debt.total_remaining_tiyin == 5_000_000  # Hasanda faqat o'ziniki


# ---------------------------------------------------------------- qarzdorlar
def test_debtors_list_is_ordered_by_outstanding(contract, second_seller):
    generate_days(3)

    rows = debt_service.debtors(as_of=DAY)

    assert len(rows) == 2
    assert rows[0]["outstanding_tiyin"] == 15_000_000  # Ali birinchi
    assert rows[1]["outstanding_tiyin"] == 9_000_000
    assert rows[0]["unpaid_charge_count"] == 3


def test_debtors_excludes_cancelled(contract, finance_admin):
    generate_days(2)
    services.cancel_charge(
        charge=DailyCharge.objects.first(), actor=finance_admin, reason="Xato"
    )

    rows = debt_service.debtors(as_of=DAY)

    assert rows[0]["outstanding_tiyin"] == 5_000_000
