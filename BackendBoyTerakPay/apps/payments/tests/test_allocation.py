"""
To'lov taqsimoti — moliyaviy yadroning eng muhim qismi.

Bu yerda F-1 (pul yo'qolmaydi), F-3 (yozuv o'chirilmaydi), F-4 (qarz
hisoblanadi) va F-11 (holat o'tishlari cheklangan) invariantlari sinaladi.
"""

from datetime import timedelta

import pytest

from apps.billing.constants import DailyChargeStatus
from apps.billing.debt import compute_debt
from apps.billing.models import DailyCharge
from apps.billing.services import generate_charges_for_date
from apps.payments import services as payment_services
from apps.payments.allocation import allocate_payment, available_credit
from apps.payments.constants import (
    CreditEntryKind,
    PaymentMethod,
    PaymentSource,
    PaymentStatus,
)
from apps.payments.exceptions import PaymentTransitionNotAllowed
from apps.payments.models import CreditEntry, Payment, PaymentAllocation
from apps.tenants.models import Tenant
from core.dates import business_today

pytestmark = pytest.mark.django_db

TODAY = business_today()


def charges_for(days: int):
    """Bugundan orqaga `days` kunlik hisoblanma yaratadi."""
    for offset in range(days - 1, -1, -1):
        generate_charges_for_date(TODAY - timedelta(days=offset))


def tenant_of(seller) -> Tenant:
    return Tenant.objects.get(user=seller)


def pay(tenant, amount, collector, *, key=""):
    return payment_services.create_confirmed_cash_payment(
        tenant=tenant, amount_tiyin=amount, collector=collector, idempotency_key=key
    )


# ---------------------------------------------------------------- FIFO
def test_payment_closes_oldest_charge_first(seller, contract, collector):
    """Eng ESKI qarz birinchi yopiladi — qarzdorlik yoshi ma'noli qolishi uchun."""
    charges_for(3)  # 3 kun × 50 000 = 150 000
    tenant = tenant_of(seller)

    pay(tenant, 5_000_000, collector)  # bitta kunga yetadi

    rows = list(
        DailyCharge.objects.filter(contract=contract).order_by("billing_date")
    )
    assert [c.status for c in rows] == [
        DailyChargeStatus.PAID,
        DailyChargeStatus.UNPAID,
        DailyChargeStatus.UNPAID,
    ]


def test_partial_payment_marks_charge_partial(seller, contract, collector):
    charges_for(1)
    tenant = tenant_of(seller)

    pay(tenant, 2_000_000, collector)  # 50 000 dan 20 000

    charge = DailyCharge.objects.get(contract=contract)
    assert charge.status == DailyChargeStatus.PARTIAL
    assert compute_debt(tenant.id).total_due_tiyin == 3_000_000


def test_payment_spans_multiple_days(seller, contract, collector):
    charges_for(3)
    tenant = tenant_of(seller)

    pay(tenant, 12_000_000, collector)  # 120 000: 2 kun to'liq + 20 000

    statuses = list(
        DailyCharge.objects.filter(contract=contract)
        .order_by("billing_date")
        .values_list("status", flat=True)
    )
    assert statuses == [
        DailyChargeStatus.PAID,
        DailyChargeStatus.PAID,
        DailyChargeStatus.PARTIAL,
    ]
    assert compute_debt(tenant.id).total_due_tiyin == 3_000_000


def test_overpayment_goes_to_credit_not_lost(seller, contract, collector):
    """F-1: ortiqcha pul yo'qolmaydi — avans jurnaliga tushadi."""
    charges_for(1)
    tenant = tenant_of(seller)

    payment = pay(tenant, 8_000_000, collector)  # 80 000, kerak 50 000

    assert available_credit(tenant.id) == 3_000_000
    assert CreditEntry.objects.get(
        payment=payment, kind=CreditEntryKind.OVERPAYMENT
    ).amount_tiyin == 3_000_000
    # Taqsimot + avans = to'lov summasi. Bir tiyin ham yo'qolmadi.
    allocated = sum(
        a.amount_tiyin for a in PaymentAllocation.objects.filter(payment=payment)
    )
    assert allocated + 3_000_000 == payment.amount_tiyin


def test_credit_is_applied_to_new_charges(seller, contract, collector):
    """Avansi bor ijarachi ertasi kuni qarzdor bo'lib turmasligi kerak."""
    from apps.payments.allocation import apply_available_credit

    charges_for(1)
    tenant = tenant_of(seller)
    pay(tenant, 8_000_000, collector)  # 30 000 avans qoladi

    generate_charges_for_date(TODAY + timedelta(days=1))
    apply_available_credit(tenant.id)

    tomorrow = DailyCharge.objects.get(
        contract=contract, billing_date=TODAY + timedelta(days=1)
    )
    assert tomorrow.status == DailyChargeStatus.PARTIAL
    assert available_credit(tenant.id) == 0


# ---------------------------------------------------------------- idempotentlik
def test_double_allocation_does_not_double_pay(seller, contract, collector):
    charges_for(2)
    tenant = tenant_of(seller)
    payment = pay(tenant, 5_000_000, collector)

    allocate_payment(payment)  # ikkinchi marta — hech narsa qo'shilmasligi kerak

    total = sum(
        a.amount_tiyin for a in PaymentAllocation.objects.filter(payment=payment)
    )
    assert total == 5_000_000
    assert compute_debt(tenant.id).total_due_tiyin == 5_000_000


def test_idempotency_key_prevents_duplicate_payment(seller, contract, collector):
    """48-bo'lim: ikki marta bosilgan tugma ikkinchi to'lov yaratmaydi."""
    charges_for(2)
    tenant = tenant_of(seller)

    first = pay(tenant, 5_000_000, collector, key="tap-1")
    second = pay(tenant, 5_000_000, collector, key="tap-1")

    assert first.id == second.id
    assert Payment.objects.filter(tenant=tenant).count() == 1


# ---------------------------------------------------------------- holat mashinasi
def test_pending_payment_does_not_reduce_debt(seller, contract, collector):
    """F-9/F-10: tasdiqlanmagan to'lov qarzni kamaytirmaydi."""
    charges_for(1)
    tenant = tenant_of(seller)

    payment_services.create_payment(
        tenant=tenant,
        amount_tiyin=5_000_000,
        method=PaymentMethod.ONLINE,
        source=PaymentSource.QR_SESSION,
    )

    assert compute_debt(tenant.id).total_due_tiyin == 5_000_000
    assert DailyCharge.objects.get(contract=contract).status == DailyChargeStatus.UNPAID


def test_reversed_payment_cannot_be_confirmed_again(seller, contract, collector):
    charges_for(1)
    tenant = tenant_of(seller)
    payment = pay(tenant, 5_000_000, collector)

    payment_services.reverse_payment(
        payment, actor=collector, reason="Xato kiritildi"
    )
    payment.refresh_from_db()

    with pytest.raises(PaymentTransitionNotAllowed):
        payment_services.confirm_payment(payment, actor=collector)


def test_reversal_reopens_debt_without_deleting_allocations(seller, contract, collector):
    """F-3: taqsimot qatorlari qoladi, lekin «to'langan» deb sanalmaydi."""
    charges_for(1)
    tenant = tenant_of(seller)
    payment = pay(tenant, 5_000_000, collector)
    assert DailyCharge.objects.get(contract=contract).status == DailyChargeStatus.PAID

    payment_services.reverse_payment(payment, actor=collector, reason="Nizo")

    assert DailyCharge.objects.get(contract=contract).status == DailyChargeStatus.UNPAID
    assert compute_debt(tenant.id).total_due_tiyin == 5_000_000
    # Yozuv o'chirilmadi — tarix saqlandi.
    assert PaymentAllocation.objects.filter(payment=payment).exists()
    assert Payment.objects.get(pk=payment.pk).status == PaymentStatus.REVERSED


def test_reversal_requires_reason(seller, contract, collector):
    from core.exceptions import ValidationError

    charges_for(1)
    payment = pay(tenant_of(seller), 5_000_000, collector)

    with pytest.raises(ValidationError):
        payment_services.reverse_payment(payment, actor=collector, reason="  ")


def test_reversal_removes_unused_credit(seller, contract, collector):
    charges_for(1)
    tenant = tenant_of(seller)
    payment = pay(tenant, 8_000_000, collector)
    assert available_credit(tenant.id) == 3_000_000

    payment_services.reverse_payment(payment, actor=collector, reason="Qaytarildi")

    assert available_credit(tenant.id) == 0


# ---------------------------------------------------------------- qarz hisobi
def test_debt_is_computed_not_stored(seller, contract, collector):
    """F-4: hech qanday `debt` maydoni yo'q — raqam har safar hisoblanadi."""
    charges_for(4)
    tenant = tenant_of(seller)
    assert compute_debt(tenant.id).total_due_tiyin == 20_000_000

    pay(tenant, 15_000_000, collector)

    assert compute_debt(tenant.id).total_due_tiyin == 5_000_000
    assert not hasattr(tenant, "debt")
