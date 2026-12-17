"""
Release gate (2026-09-23): topshirilgan naqd reversal'idan keyingi zanjir.

`PaymentReverseView` endi `acknowledge_handed_over_cash: true` bilan kassaga
topshirilgan naqd to'lovni bekor qilishga ruxsat beradi (admin UI'da checkbox).
Natijada pattachi qoldig'i manfiy bo'ladi va uni nolga qaytaradigan mexanizm
yo'q: kassa tuzatishi (ADJUSTMENT) faqat kassa jurnaliga ta'sir qiladi,
pattachi qoldig'i esa Σ(naqd to'lov) − Σ(tasdiqlangan topshiriq).

Oqibat: pattachining KEYINGI haqiqiy naqdi manfiy qoldiqni «to'ldiradi» va
uni kassaga topshirib bo'lmaydi — jismoniy pul pattachi qo'lida qolib ketadi.

Tuzatish (2026-09-23): ack bilan reversal endi bir tranzaksiyada kassadan
qaytarish (`CashboxEntry.REVERSAL`) yozadi va pattachi qoldig'i formulasi uni
hisobga oladi (`cashbox.services.record_reversed_cash_return`). Shu sabab
avvalgi `xfail(strict=True)` belgisi olib tashlandi.
"""

import pytest

from apps.cash import services as cash_services
from apps.cashbox import selectors
from apps.cashbox import services as cashbox_services

pytestmark = pytest.mark.django_db


def test_acknowledged_reversal_does_not_block_next_real_handover(
    authed_client, seller, collector, cashier, market, place_a024, contract, finance_admin
):
    first = cash_services.collect_cash(
        tenant=seller.tenants.get(), collector=collector, amount_tiyin=400_000,
        market_place=place_a024, idempotency_key="jam-1",
    )
    handover = cashbox_services.create_handover(
        collector=collector, market=market, amount_tiyin=400_000, idempotency_key="jam-h1"
    )
    cashbox_services.confirm_handover(handover, cashier=cashier)

    response = authed_client(finance_admin).post(
        f"/api/v1/admin/payments/{first.payment.public_id}/reverse/",
        {"confirmation": str(first.payment.public_id), "reason": "xato to'lov",
         "acknowledge_handed_over_cash": True},
        format="json",
    )
    assert response.status_code == 200, response.content

    # Ertasi kuni pattachi yana 400 000 haqiqiy naqd oldi — bu pul qo'lida.
    cash_services.collect_cash(
        tenant=seller.tenants.get(), collector=collector, amount_tiyin=400_000,
        market_place=place_a024, idempotency_key="jam-2",
    )
    # U shu naqdni kassaga topshira olishi kerak.
    balance = selectors.collector_cash_balance(collector.id)
    assert balance.available_to_hand_over_tiyin == 400_000, balance
