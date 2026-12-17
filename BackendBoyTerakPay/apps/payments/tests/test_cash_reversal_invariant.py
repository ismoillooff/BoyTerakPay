"""
Kassaga topshirilgan naqd to'lov reversal'i (admin endpointi).

  * ONGLI tasdiq (`acknowledge_handed_over_cash: true`) talab qilinadi;
  * pul yo'lda bo'lsa (PENDING/DISPUTED topshiriq) — 409 `cash_in_transit`;
  * tasdiq bilan: reversal + kassadan qaytarish (REVERSAL) BIR tranzaksiyada,
    pattachi qoldig'i 0 ga qaytadi (manfiy emas), kassa qoldig'i kamayadi.

Servisning o'zi (`reverse_payment`) o'zgarmagan: to'g'ridan-to'g'ri chaqiruv
hali ham manfiy qoldiq beradi va risk monitoringida ko'rinadi
(apps/cashbox/tests/test_cash_chain_invariants.py).
"""

import pytest

from apps.audit.constants import AuditAction
from apps.audit.models import AuditLog
from apps.cashbox import services as cashbox_services
from apps.cashbox.constants import CashboxEntryType
from apps.cashbox.models import CashboxEntry
from apps.cashbox.selectors import cashbox_balance, collector_cash_balance
from apps.payments import services as payment_services
from apps.payments.constants import PaymentSource, PaymentStatus

pytestmark = pytest.mark.django_db


@pytest.fixture
def owner_admin(organization, user_factory):
    from apps.roles.constants import Role
    from apps.roles.models import RoleAssignment
    from apps.users.constants import UserStatus

    user = user_factory("+998901119001", "Egasi", status=UserStatus.ACTIVE)
    RoleAssignment.objects.create(user=user, role=Role.OWNER, organization=organization)
    return user


def _cash(seller, collector, place, amount=100_000, key="k1"):
    return payment_services.create_confirmed_cash_payment(
        tenant=seller.tenants.get(), collector=collector, market_place=place,
        amount_tiyin=amount, source=PaymentSource.COLLECTOR_CASH, idempotency_key=key,
    )


def _handed_over(seller, collector, place, market, cashier):
    payment = _cash(seller, collector, place)
    handover = cashbox_services.create_handover(
        collector=collector, market=market, amount_tiyin=100_000, idempotency_key="h1"
    )
    cashbox_services.confirm_handover(handover, cashier=cashier)
    return payment


def _reverse(client, payment, **extra):
    return client.post(
        f"/api/v1/admin/payments/{payment.public_id}/reverse/",
        {"confirmation": str(payment.public_id), "reason": "sinov", **extra}, format="json",
    )


def test_shortfall_is_zero_while_cash_in_hand(seller, collector, place_a024):
    assert payment_services.cash_reversal_shortfall(_cash(seller, collector, place_a024)) == 0


def test_shortfall_counts_pending_handover(seller, collector, place_a024, market):
    payment = _cash(seller, collector, place_a024)
    cashbox_services.create_handover(
        collector=collector, market=market, amount_tiyin=100_000, idempotency_key="h2"
    )
    assert payment_services.cash_reversal_shortfall(payment) == 100_000


def test_handed_over_cash_requires_explicit_acknowledgement(
    authed_client, owner_admin, seller, collector, place_a024, market, cashier
):
    payment = _handed_over(seller, collector, place_a024, market, cashier)
    client = authed_client(owner_admin)

    response = _reverse(client, payment)
    assert response.status_code == 409
    assert response.json()["error"]["code"] == "cash_already_handed_over"
    assert response.json()["error"]["details"]["shortfall_tiyin"] == 100_000
    payment.refresh_from_db()
    assert payment.status == PaymentStatus.CONFIRMED

    # Faqat bool `true` qabul qilinadi — "1"/"yes" kabi satr emas.
    assert _reverse(client, payment, acknowledge_handed_over_cash="true").status_code == 409

    ok = _reverse(client, payment, acknowledge_handed_over_cash=True)
    assert ok.status_code == 200, ok.json()
    row = AuditLog.objects.filter(action=AuditAction.PAYMENT_REVERSED).latest("id")
    assert row.metadata["handed_over_cash_acknowledged"] is True
    assert row.metadata["cashbox_return_tiyin"] == 100_000

    # Kassadan qaytarish yozuvi va izchil qoldiqlar.
    entry = CashboxEntry.objects.get(entry_type=CashboxEntryType.REVERSAL)
    assert entry.amount_tiyin == -100_000
    assert collector_cash_balance(collector.id).in_hand_tiyin == 0
    assert cashbox_balance(market.id) == 0

    # Takroriy so'rov ikkinchi qaytarish yozmaydi.
    assert _reverse(client, payment, acknowledge_handed_over_cash=True).status_code == 200
    assert CashboxEntry.objects.filter(entry_type=CashboxEntryType.REVERSAL).count() == 1


def test_cash_in_pending_handover_is_blocked_until_resolved(
    authed_client, owner_admin, seller, collector, place_a024, market
):
    payment = _cash(seller, collector, place_a024)
    cashbox_services.create_handover(
        collector=collector, market=market, amount_tiyin=100_000, idempotency_key="h9"
    )
    response = _reverse(authed_client(owner_admin), payment, acknowledge_handed_over_cash=True)
    assert response.status_code == 409
    assert response.json()["error"]["code"] == "cash_in_transit"
    payment.refresh_from_db()
    assert payment.status == PaymentStatus.CONFIRMED


def test_collector_ledger_stays_consistent_after_return(
    authed_client, owner_admin, seller, collector, place_a024, market, cashier
):
    payment = _handed_over(seller, collector, place_a024, market, cashier)
    client = authed_client(owner_admin)
    assert _reverse(client, payment, acknowledge_handed_over_cash=True).status_code == 200
    ledger = client.get(f"/api/v1/admin/collectors/{collector.public_id}/cash-ledger/").json()
    assert ledger["consistent"] is True
    assert ledger["current_balance_tiyin"] == 0
    assert "CASH_RETURNED" in {row["type"] for row in ledger["results"]}


def test_cash_in_hand_reverses_without_extra_flag(
    authed_client, owner_admin, seller, collector, place_a024
):
    payment = _cash(seller, collector, place_a024)
    assert _reverse(authed_client(owner_admin), payment).status_code == 200
