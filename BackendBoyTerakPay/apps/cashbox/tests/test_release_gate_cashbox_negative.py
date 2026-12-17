"""
Release gate (2026-09-23): reversal kassa qoldig'ini manfiy qilmasligi.

Ack bilan reversal kassadan `REVERSAL` (manfiy) yozuvi bilan pul qaytaradi.
Agar kassa shu pulni allaqachon BANKKA topshirgan bo'lsa (DEPOSIT), kassada
qaytaradigan pul yo'q — yozuv kassa qoldig'ini manfiy qilmasligi kerak
(`create_deposit` ham xuddi shu qoidaga amal qiladi).
"""

import pytest

from apps.cash import services as cash_services
from apps.cashbox import selectors
from apps.cashbox import services as cashbox_services
from apps.payments.constants import PaymentStatus

pytestmark = pytest.mark.django_db


def test_acknowledged_reversal_never_makes_cashbox_negative(
    authed_client, seller, collector, cashier, market, place_a024, contract, finance_admin
):
    declaration = cash_services.collect_cash(
        tenant=seller.tenants.get(), collector=collector, amount_tiyin=400_000,
        market_place=place_a024, idempotency_key="neg-1",
    )
    handover = cashbox_services.create_handover(
        collector=collector, market=market, amount_tiyin=400_000, idempotency_key="neg-h1"
    )
    cashbox_services.confirm_handover(handover, cashier=cashier)
    cashbox_services.create_deposit(
        market=market, actor=finance_admin, amount_tiyin=400_000,
        document_reference="BANK-1", reason="", idempotency_key="neg-d1",
    )
    assert selectors.cashbox_balance(market.id) == 0

    payment = declaration.payment
    response = authed_client(finance_admin).post(
        f"/api/v1/admin/payments/{payment.public_id}/reverse/",
        {"confirmation": str(payment.public_id), "reason": "xato to'lov",
         "acknowledge_handed_over_cash": True},
        format="json",
    )

    payment.refresh_from_db()
    # Qaysi yo'l tanlansa ham (rad etish yoki boshqa mexanizm) — kassa manfiy emas,
    # pattachi ham manfiy emas.
    assert selectors.cashbox_balance(market.id) >= 0, (response.status_code, response.content)
    assert selectors.collector_cash_balance(collector.id).in_hand_tiyin >= 0
    if response.status_code != 200:
        assert payment.status == PaymentStatus.CONFIRMED
    assert response.status_code == 409
    assert response.json()["error"]["code"] == "cashbox_insufficient_for_return"
