"""
Kassaga topshirish — F-5 invarianti.

    qo'ldagi naqd = Σ(tasdiqlangan qabul) − Σ(tasdiqlangan topshiriq)

Hech qanday saqlanadigan qoldiq maydoni yo'q. Testlar aynan shu formulani
va uning chegaralarini tekshiradi.
"""

from datetime import timedelta

import pytest

from apps.billing.services import generate_charges_for_date
from apps.cash import services as cash_services
from apps.cashbox import selectors, services
from apps.cashbox.constants import CashboxEntryType, HandoverStatus
from apps.cashbox.models import CashboxEntry, CashHandover
from apps.payments import services as payment_services
from apps.tenants.models import Tenant
from core.dates import business_today
from core.exceptions import InvalidStateTransition, ValidationError

pytestmark = pytest.mark.django_db

TODAY = business_today()


@pytest.fixture
def charged(contract):
    for offset in range(5, -1, -1):
        generate_charges_for_date(TODAY - timedelta(days=offset))
    return contract


def collect(seller, collector, amount, place=None, key=""):
    return cash_services.collect_cash(
        tenant=Tenant.objects.get(user=seller),
        collector=collector,
        amount_tiyin=amount,
        market_place=place,
        idempotency_key=key,
    )


def balance_of(collector, market):
    return selectors.collector_cash_balance(
        collector.id, market_ids=[market.id], today=TODAY
    )


# ---------------------------------------------------------------- qoldiq
def test_balance_is_zero_before_any_cash(collector, market):
    assert balance_of(collector, market).in_hand_tiyin == 0


def test_confirmed_cash_increases_collector_balance(seller, charged, collector, market):
    collect(seller, collector, 7_000_000)

    balance = balance_of(collector, market)
    assert balance.received_tiyin == 7_000_000
    assert balance.in_hand_tiyin == 7_000_000
    assert balance.available_to_hand_over_tiyin == 7_000_000


def test_online_payment_does_not_touch_cash_balance(seller, charged, collector, market):
    """Online to'lov pattachining qo'liga tushmaydi."""
    from apps.payments.constants import PaymentMethod, PaymentSource

    payment = payment_services.create_payment(
        tenant=Tenant.objects.get(user=seller),
        amount_tiyin=5_000_000,
        method=PaymentMethod.ONLINE,
        source=PaymentSource.QR_SESSION,
        collected_by=collector,
    )
    payment_services.confirm_payment(payment)

    assert balance_of(collector, market).in_hand_tiyin == 0


# ---------------------------------------------------------------- topshirish
def test_cannot_hand_over_more_than_in_hand(seller, charged, collector, market):
    """Server mijozning hisobiga ishonmaydi."""
    collect(seller, collector, 5_000_000)

    with pytest.raises(ValidationError):
        services.create_handover(
            collector=collector, market=market, amount_tiyin=9_000_000
        )


def test_pending_handover_does_not_reduce_balance(seller, charged, collector, market):
    """35-bo'lim: qoldiq faqat kassir tasdig'idan keyin kamayadi."""
    collect(seller, collector, 10_000_000)
    services.create_handover(
        collector=collector, market=market, amount_tiyin=10_000_000
    )

    balance = balance_of(collector, market)
    assert balance.in_hand_tiyin == 10_000_000
    assert balance.pending_handover_tiyin == 10_000_000
    # Lekin uni IKKINCHI marta topshirib bo'lmaydi.
    assert balance.available_to_hand_over_tiyin == 0


def test_second_handover_of_same_cash_is_blocked(seller, charged, collector, market):
    collect(seller, collector, 10_000_000)
    services.create_handover(
        collector=collector, market=market, amount_tiyin=10_000_000
    )

    with pytest.raises(ValidationError):
        services.create_handover(
            collector=collector, market=market, amount_tiyin=1_000_000
        )


def test_cashier_confirmation_clears_balance_and_credits_cashbox(
    seller, charged, collector, market, cashier
):
    collect(seller, collector, 10_000_000)
    handover = services.create_handover(
        collector=collector, market=market, amount_tiyin=10_000_000
    )

    services.confirm_handover(handover, cashier=cashier)

    assert balance_of(collector, market).in_hand_tiyin == 0
    assert selectors.cashbox_balance(market.id) == 10_000_000
    entry = CashboxEntry.objects.get(handover=handover)
    assert entry.entry_type == CashboxEntryType.HANDOVER
    assert entry.amount_tiyin == 10_000_000


def test_partial_handover_leaves_remainder_in_hand(
    seller, charged, collector, market, cashier
):
    collect(seller, collector, 10_000_000)
    handover = services.create_handover(
        collector=collector, market=market, amount_tiyin=6_000_000
    )
    services.confirm_handover(handover, cashier=cashier)

    balance = balance_of(collector, market)
    assert balance.in_hand_tiyin == 4_000_000
    assert balance.available_to_hand_over_tiyin == 4_000_000


def test_double_confirmation_credits_cashbox_once(
    seller, charged, collector, market, cashier
):
    collect(seller, collector, 10_000_000)
    handover = services.create_handover(
        collector=collector, market=market, amount_tiyin=10_000_000
    )

    services.confirm_handover(handover, cashier=cashier)
    services.confirm_handover(handover, cashier=cashier)

    assert CashboxEntry.objects.filter(handover=handover).count() == 1
    assert selectors.cashbox_balance(market.id) == 10_000_000


def test_mismatch_requires_dispute_not_confirmation(
    seller, charged, collector, market, cashier
):
    """Kassir boshqa summa sanasa, tasdiqlash O'TMAYDI."""
    collect(seller, collector, 10_000_000)
    handover = services.create_handover(
        collector=collector, market=market, amount_tiyin=10_000_000
    )

    with pytest.raises(ValidationError):
        services.confirm_handover(
            handover, cashier=cashier, counted_amount_tiyin=9_000_000
        )


def test_dispute_keeps_cash_with_collector(seller, charged, collector, market, cashier):
    """37-bo'lim: nizoda pul kassaga tushmaydi va qayta topshirilmaydi."""
    collect(seller, collector, 10_000_000)
    handover = services.create_handover(
        collector=collector, market=market, amount_tiyin=10_000_000
    )

    services.dispute_handover(
        handover, cashier=cashier, counted_amount_tiyin=9_000_000, note="1 000 000 kam"
    )

    handover.refresh_from_db()
    assert handover.status == HandoverStatus.DISPUTED
    assert handover.mismatch_tiyin == -1_000_000
    assert selectors.cashbox_balance(market.id) == 0

    balance = balance_of(collector, market)
    assert balance.in_hand_tiyin == 10_000_000
    assert balance.available_to_hand_over_tiyin == 0


def test_confirmed_handover_cannot_be_cancelled(
    seller, charged, collector, market, cashier
):
    collect(seller, collector, 10_000_000)
    handover = services.create_handover(
        collector=collector, market=market, amount_tiyin=10_000_000
    )
    services.confirm_handover(handover, cashier=cashier)
    handover.refresh_from_db()

    with pytest.raises(InvalidStateTransition):
        services.cancel_handover(handover, actor=collector, reason="Kerak emas")


def test_handover_cannot_be_deleted(seller, charged, collector, market):
    """F-3: moliyaviy yozuv o'chirilmaydi."""
    collect(seller, collector, 5_000_000)
    handover = services.create_handover(
        collector=collector, market=market, amount_tiyin=5_000_000
    )

    with pytest.raises(RuntimeError):
        handover.delete()


def test_handover_idempotency_key(seller, charged, collector, market):
    kwargs = {
        "collector": collector,
        "market": market,
        "amount_tiyin": 5_000_000,
        "idempotency_key": "tap-7",
    }
    collect(seller, collector, 5_000_000)

    first = services.create_handover(**kwargs)
    second = services.create_handover(**kwargs)

    assert first.id == second.id
    assert CashHandover.objects.count() == 1


def test_reference_is_human_readable(seller, charged, collector, market):
    collect(seller, collector, 5_000_000)
    handover = services.create_handover(
        collector=collector, market=market, amount_tiyin=5_000_000
    )
    assert handover.reference.startswith("HO-")
