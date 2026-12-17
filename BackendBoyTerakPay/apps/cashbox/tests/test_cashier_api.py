"""Cashier Mini App API and end-to-end cash-chain proofs."""
from datetime import timedelta
from concurrent.futures import ThreadPoolExecutor

import pytest

from apps.audit.constants import AuditAction
from apps.audit.models import AuditLog
from apps.billing.debt import compute_debt
from apps.billing.services import generate_charges_for_date
from apps.cash import services as cash_services
from apps.cashbox import selectors, services
from apps.cashbox.constants import HandoverStatus
from apps.cashbox.models import CashboxEntry, CashHandover
from apps.markets.models import Market
from apps.notifications.models import Notification
from apps.roles.constants import Role
from apps.roles.models import RoleAssignment
from apps.tenants.models import Tenant
from django.db import close_old_connections
from core.dates import business_today

pytestmark = pytest.mark.django_db
BASE = "/api/v1/cashier"
TODAY = business_today()


@pytest.fixture
def charged(contract):
    for offset in range(2, -1, -1):
        generate_charges_for_date(TODAY - timedelta(days=offset))
    return contract


@pytest.fixture
def handover(seller, collector, cashier, charged, market, place_a024):
    cash_services.collect_cash(
        tenant=Tenant.objects.get(user=seller), collector=collector,
        amount_tiyin=10_000_000, market_place=place_a024,
    )
    return services.create_handover(
        collector=collector, market=market, amount_tiyin=10_000_000,
        idempotency_key="cashier-api-fixture",
    )


def test_me_and_dashboard_are_scoped(miniapp_client, cashier, handover):
    client = miniapp_client(cashier, telegram_user_id=601)
    me = client.get(f"{BASE}/me/")
    dashboard = client.get(f"{BASE}/dashboard/")
    assert me.status_code == dashboard.status_code == 200
    assert me.json()["role"] == "CASHIER"
    assert me.json()["user"]["phone_masked"] != cashier.phone_normalized
    assert dashboard.json()["pending"] == {"amount_tiyin": 10_000_000, "count": 1}


def test_pending_oldest_first_search_and_detail(miniapp_client, cashier, handover):
    client = miniapp_client(cashier, telegram_user_id=602)
    rows = client.get(f"{BASE}/handovers/?search={handover.reference}").json()["results"]
    assert [row["public_id"] for row in rows] == [str(handover.public_id)]
    assert rows[0]["sector_name"] == "A sektor"
    detail = client.get(f"{BASE}/handovers/{handover.public_id}/")
    assert detail.status_code == 200
    assert "phone_normalized" not in detail.json()


def test_confirm_exactly_once_and_preserves_seller_debt(
    miniapp_client, cashier, collector, seller, market, handover
):
    client = miniapp_client(cashier, telegram_user_id=603)
    before_debt = compute_debt(Tenant.objects.get(user=seller).id).total_due_tiyin
    body = {"counted_amount_tiyin": 10_000_000, "idempotency_key": "confirm-tap-1"}
    first = client.post(f"{BASE}/handovers/{handover.public_id}/confirm/", body)
    second = client.post(f"{BASE}/handovers/{handover.public_id}/confirm/", body)
    assert first.status_code == second.status_code == 200
    assert CashboxEntry.objects.filter(handover=handover).count() == 1
    assert selectors.cashbox_balance(market.id) == 10_000_000
    assert selectors.collector_cash_balance(collector.id, market_ids=[market.id]).in_hand_tiyin == 0
    assert compute_debt(Tenant.objects.get(user=seller).id).total_due_tiyin == before_debt
    assert AuditLog.objects.filter(action=AuditAction.HANDOVER_CONFIRMED,
                                   entity_id=str(handover.id)).count() == 1


def test_dispute_has_no_cashbox_effect_and_is_audited(
    miniapp_client, cashier, collector, market, handover
):
    response = miniapp_client(cashier, telegram_user_id=604).post(
        f"{BASE}/handovers/{handover.public_id}/dispute/",
        {"counted_amount_tiyin": 9_000_000, "reason": "AMOUNT_MISMATCH", "note": "Kam"},
    )
    assert response.status_code == 200
    handover.refresh_from_db()
    assert handover.status == HandoverStatus.DISPUTED
    assert selectors.cashbox_balance(market.id) == 0
    assert selectors.collector_cash_balance(collector.id, market_ids=[market.id]).in_hand_tiyin == 10_000_000
    assert AuditLog.objects.filter(action=AuditAction.HANDOVER_DISPUTED,
                                   entity_id=str(handover.id)).exists()


def test_cashbox_history_notifications_and_deep_link(miniapp_client, cashier, handover):
    client = miniapp_client(cashier, telegram_user_id=605)
    notification = Notification.objects.get(recipient=cashier, title="Yangi topshiriq")
    assert notification.link == {"screen": "cashier_handover", "public_id": str(handover.public_id)}
    assert client.get(f"{BASE}/notifications/").json()["unread_count"] == 1
    assert client.post(f"{BASE}/notifications/{notification.public_id}/read/").json()["changed"] is True
    client.post(f"{BASE}/handovers/{handover.public_id}/confirm/", {"counted_amount_tiyin": 10_000_000})
    cashbox = client.get(f"{BASE}/cashbox/").json()
    assert cashbox["balance_tiyin"] == 10_000_000
    assert cashbox["entries"][0]["actor_name"] == cashier.full_name
    entry_id = cashbox["entries"][0]["public_id"]
    assert client.get(f"{BASE}/cashbox/{entry_id}/").status_code == 200
    history = client.get(f"{BASE}/history/?status=ALL").json()
    assert history["summary"]["confirmed_count"] == 1


def test_wrong_roles_and_anonymous_are_denied(api_client, miniapp_client, seller, collector):
    assert api_client.get(f"{BASE}/dashboard/").status_code in (401, 403)
    assert miniapp_client(seller, telegram_user_id=606).get(f"{BASE}/dashboard/").status_code == 403
    assert miniapp_client(collector, telegram_user_id=607).get(f"{BASE}/dashboard/").status_code == 403


def test_foreign_market_is_safe_404(
    miniapp_client, cashier, organization, user_factory, collector, handover
):
    foreign_market = Market.objects.create(organization=organization, name="Boshqa bozor", code="X")
    foreign_cashier = user_factory("+998909991122", "Boshqa kassir")
    RoleAssignment.objects.create(user=foreign_cashier, role=Role.CASHIER, market=foreign_market)
    # Existing cashier cannot use a public UUID from outside their market.
    client = miniapp_client(foreign_cashier, telegram_user_id=608)
    assert client.get(f"{BASE}/handovers/{handover.public_id}/").status_code == 404
    assert client.post(f"{BASE}/handovers/{handover.public_id}/confirm/", {}).status_code == 404


def test_stale_second_cashier_has_no_second_effect(
    miniapp_client, cashier, user_factory, market, handover
):
    second = user_factory("+998909991133", "Ikkinchi kassir")
    RoleAssignment.objects.create(user=second, role=Role.CASHIER, market=market)
    first_client = miniapp_client(cashier, telegram_user_id=609)
    assert first_client.get(f"{BASE}/handovers/{handover.public_id}/").json()["status"] == "PENDING"
    assert miniapp_client(second, telegram_user_id=610).post(
        f"{BASE}/handovers/{handover.public_id}/confirm/", {}
    ).status_code == 200
    assert miniapp_client(cashier, telegram_user_id=609).post(
        f"{BASE}/handovers/{handover.public_id}/confirm/", {}
    ).status_code == 200
    assert CashboxEntry.objects.filter(handover=handover).count() == 1


@pytest.mark.django_db(transaction=True)
def test_two_concurrent_confirms_have_one_effect(cashier, handover):
    # Both requests have already resolved the same resource, then reach the
    # financial service simultaneously (the real API's stale-view scenario).
    stale_objects = [CashHandover(pk=handover.pk), CashHandover(pk=handover.pk)]

    def confirm_once(local):
        close_old_connections()
        try:
            return services.confirm_handover(local, cashier=cashier).status
        finally:
            close_old_connections()

    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(confirm_once, stale_objects))
    assert results == [HandoverStatus.CONFIRMED, HandoverStatus.CONFIRMED]
    assert CashboxEntry.objects.filter(handover_id=handover.id).count() == 1
