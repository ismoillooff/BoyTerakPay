"""
Naqd zanjiri — F-10 invarianti.

Asosiy savol: sotuvchining «berdim» degani qachon PULGA aylanadi?
Javob: faqat pattachi tasdiqlagach va faqat o'sha lahzada.
"""

from datetime import timedelta

import pytest

from apps.billing.constants import DailyChargeStatus
from apps.billing.debt import compute_debt
from apps.billing.models import DailyCharge
from apps.billing.services import generate_charges_for_date
from apps.cash import services as cash_services
from apps.cash.constants import (
    CashDeclarationSource,
    CashDeclarationStatus,
    CashRejectionReason,
)
from apps.cash.models import CashDeclaration
from apps.payments.constants import PaymentMethod, PaymentStatus
from apps.payments.models import Payment
from apps.tenants.models import Tenant
from core.dates import business_today
from core.exceptions import ConflictError

pytestmark = pytest.mark.django_db

TODAY = business_today()


@pytest.fixture
def charged(contract):
    """Bugungi va kechagi hisoblanma: jami 100 000."""
    generate_charges_for_date(TODAY - timedelta(days=1))
    generate_charges_for_date(TODAY)
    return contract


def declare(seller, collector, amount, place=None, key=""):
    return cash_services.declare_cash(
        tenant=Tenant.objects.get(user=seller),
        collector=collector,
        amount_tiyin=amount,
        declared_by=seller,
        source=CashDeclarationSource.SELLER,
        market_place=place,
        idempotency_key=key,
    )


# ---------------------------------------------------------------- e'lon
def test_declaration_does_not_reduce_debt(seller, charged, collector):
    """F-10: «berdim» degani to'lov EMAS."""
    declaration = declare(seller, collector, 5_000_000)

    assert declaration.status == CashDeclarationStatus.WAITING_COLLECTOR_CONFIRMATION
    assert declaration.payment is None
    assert Payment.objects.count() == 0
    tenant = Tenant.objects.get(user=seller)
    assert compute_debt(tenant.id).total_due_tiyin == 10_000_000


def test_confirmation_creates_confirmed_cash_payment(seller, charged, collector):
    declaration = declare(seller, collector, 5_000_000)

    declaration = cash_services.confirm_declaration(declaration, collector=collector)

    assert declaration.status == CashDeclarationStatus.COLLECTOR_CONFIRMED
    payment = declaration.payment
    assert payment.method == PaymentMethod.CASH
    assert payment.status == PaymentStatus.CONFIRMED
    assert payment.collected_by_id == collector.id
    # Eng eski kun yopildi (FIFO).
    oldest = DailyCharge.objects.order_by("billing_date").first()
    assert oldest.status == DailyChargeStatus.PAID


def test_double_confirmation_is_idempotent(seller, charged, collector):
    """Ikki marta bosilgan «QABUL QILDIM» ikkinchi to'lov yaratmaydi."""
    declaration = declare(seller, collector, 5_000_000)

    first = cash_services.confirm_declaration(declaration, collector=collector)
    second = cash_services.confirm_declaration(declaration, collector=collector)

    assert first.payment_id == second.payment_id
    assert Payment.objects.count() == 1


def test_other_collector_cannot_confirm(seller, charged, collector, collector_b):
    """Boshqa pattachiga yo'naltirilgan e'lonni tasdiqlab bo'lmaydi."""
    declaration = declare(seller, collector, 5_000_000)

    with pytest.raises(ConflictError):
        cash_services.confirm_declaration(declaration, collector=collector_b)

    declaration.refresh_from_db()
    assert declaration.status == CashDeclarationStatus.WAITING_COLLECTOR_CONFIRMATION


def test_rejecting_seller_declaration_creates_dispute(seller, charged, collector):
    """
    Sotuvchi «berdim», pattachi «olmadim» — bu NIZO.

    Yozuv o'chirilmaydi: admin ikkala tomonning da'vosini ko'radi.
    """
    declaration = declare(seller, collector, 5_000_000)

    declaration = cash_services.reject_declaration(
        declaration,
        collector=collector,
        reason=CashRejectionReason.NOT_RECEIVED,
        note="Bugun bormadim",
    )

    assert declaration.status == CashDeclarationStatus.DISPUTED
    assert declaration.rejection_reason == CashRejectionReason.NOT_RECEIVED
    assert Payment.objects.count() == 0
    assert CashDeclaration.objects.filter(pk=declaration.pk).exists()


def test_confirmed_declaration_cannot_be_rejected(seller, charged, collector):
    from core.exceptions import InvalidStateTransition

    declaration = declare(seller, collector, 5_000_000)
    cash_services.confirm_declaration(declaration, collector=collector)
    declaration.refresh_from_db()

    with pytest.raises(InvalidStateTransition):
        cash_services.reject_declaration(
            declaration, collector=collector, reason=CashRejectionReason.OTHER
        )


def test_declaration_idempotency_key(seller, charged, collector):
    first = declare(seller, collector, 5_000_000, key="tap-1")
    second = declare(seller, collector, 5_000_000, key="tap-1")

    assert first.id == second.id
    assert CashDeclaration.objects.count() == 1


# ---------------------------------------------------------------- pattachi qabul qilishi
def test_collector_collect_creates_confirmed_chain(seller, charged, collector, place_a024):
    """Pattachi naqd olganda e'lon ham, to'lov ham bir amalda yoziladi."""
    declaration = cash_services.collect_cash(
        tenant=Tenant.objects.get(user=seller),
        collector=collector,
        amount_tiyin=10_000_000,
        market_place=place_a024,
    )

    assert declaration.source == CashDeclarationSource.COLLECTOR
    assert declaration.status == CashDeclarationStatus.COLLECTOR_CONFIRMED
    assert declaration.payment.status == PaymentStatus.CONFIRMED
    tenant = Tenant.objects.get(user=seller)
    assert compute_debt(tenant.id).total_due_tiyin == 0


def test_collector_collect_is_idempotent(seller, charged, collector, place_a024):
    tenant = Tenant.objects.get(user=seller)
    kwargs = {
        "tenant": tenant,
        "collector": collector,
        "amount_tiyin": 5_000_000,
        "market_place": place_a024,
        "idempotency_key": "tap-9",
    }

    first = cash_services.collect_cash(**kwargs)
    second = cash_services.collect_cash(**kwargs)

    assert first.id == second.id
    assert Payment.objects.count() == 1
