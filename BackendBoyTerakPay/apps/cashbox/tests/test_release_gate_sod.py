"""
Release gate (2026-09-23): vazifalar ajratilishi (segregation of duties).

Pattachi O'Z topshirig'ini kassir sifatida qabul qila olmasligi kerak — aks
holda naqd kassaga mustaqil tekshiruvsiz «tushgan» deb yoziladi. Qoida
2026-09-23 da qo'shildi (`cashbox.services._ensure_not_own_handover`), shu
sabab avvalgi `xfail(strict=True)` belgisi olib tashlandi.
"""

import pytest

from apps.cash import services as cash_services
from apps.cashbox import services as cashbox_services
from apps.cashbox.constants import HandoverStatus
from apps.roles.constants import Role
from apps.roles.models import RoleAssignment
from apps.users.constants import UserStatus

pytestmark = pytest.mark.django_db


def test_collector_cannot_accept_own_handover_as_cashier(
    authed_client, seller, collector, market, place_a024, contract
):
    collector.status = UserStatus.ACTIVE
    collector.save(update_fields=["status"])
    RoleAssignment.objects.create(user=collector, role=Role.CASHIER, market=market)

    cash_services.collect_cash(
        tenant=seller.tenants.get(), collector=collector, amount_tiyin=100_000,
        market_place=place_a024, idempotency_key="sod-1",
    )
    handover = cashbox_services.create_handover(
        collector=collector, market=market, amount_tiyin=100_000, idempotency_key="sod-h1"
    )

    response = authed_client(collector).post(
        f"/api/v1/cashier/handovers/{handover.public_id}/accept/", {}, format="json"
    )

    handover.refresh_from_db()
    assert response.status_code in (403, 409), response.content
    assert handover.status == HandoverStatus.PENDING


def test_collector_cannot_dispute_or_resolve_own_handover(
    seller, collector, market, place_a024, contract, cashier
):
    """Nizo ochish va nizoni hal qilish ham mustaqil shaxs zimmasida."""
    from apps.cashbox.services import OwnHandoverNotAllowed

    cash_services.collect_cash(
        tenant=seller.tenants.get(), collector=collector, amount_tiyin=100_000,
        market_place=place_a024, idempotency_key="sod-2",
    )
    handover = cashbox_services.create_handover(
        collector=collector, market=market, amount_tiyin=100_000, idempotency_key="sod-h2"
    )
    with pytest.raises(OwnHandoverNotAllowed):
        cashbox_services.dispute_handover(
            handover, cashier=collector, counted_amount_tiyin=50_000, note="kam"
        )

    cashbox_services.dispute_handover(
        handover, cashier=cashier, counted_amount_tiyin=50_000, note="kam chiqdi"
    )
    with pytest.raises(OwnHandoverNotAllowed):
        cashbox_services.resolve_handover_dispute(
            handover, actor=collector, outcome="CONFIRM_DECLARED", reason="o'zim"
        )
    handover.refresh_from_db()
    assert handover.status == HandoverStatus.DISPUTED


def test_independent_cashier_still_accepts(seller, collector, market, place_a024, contract, cashier):
    cash_services.collect_cash(
        tenant=seller.tenants.get(), collector=collector, amount_tiyin=100_000,
        market_place=place_a024, idempotency_key="sod-3",
    )
    handover = cashbox_services.create_handover(
        collector=collector, market=market, amount_tiyin=100_000, idempotency_key="sod-h3"
    )
    cashbox_services.confirm_handover(handover, cashier=cashier)
    handover.refresh_from_db()
    assert handover.status == HandoverStatus.CONFIRMED
