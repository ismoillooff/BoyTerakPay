"""
Naqd zanjiri: pattachi ledgeri, overview, board, topshiriq amallari.

Asosiy test: ledger yakuniy qoldig'i F-5 formulasi bilan TIYINMA-TIYIN teng —
admin qoldiq «nega aynan shu summa» ekanini hodisalardan tiklay olishi shart.
"""

from datetime import timedelta

import pytest

from apps.audit.constants import AuditAction
from apps.audit.models import AuditLog
from apps.billing.services import generate_charges_for_date
from apps.cash import services as cash_services
from apps.cashbox import services as cashbox_services
from apps.cashbox.constants import HandoverStatus
from apps.cashbox.models import CashboxEntry
from apps.payments import services as payment_services
from apps.reports import metrics
from apps.tenants.models import Tenant
from core.dates import business_today

pytestmark = pytest.mark.django_db

TODAY = business_today()


@pytest.fixture
def charged(contract):
    for offset in range(5, -1, -1):
        generate_charges_for_date(TODAY - timedelta(days=offset))
    return contract


@pytest.fixture
def owner_user(db, organization, user_factory):
    from apps.roles.constants import Role
    from apps.roles.models import RoleAssignment
    from apps.users.constants import UserStatus

    user = user_factory("+998901230009", "Egasi", status=UserStatus.ACTIVE)
    RoleAssignment.objects.create(user=user, role=Role.OWNER, organization=organization)
    return user


def collect(seller, collector, amount, key):
    return cash_services.collect_cash(
        tenant=Tenant.objects.get(user=seller), collector=collector, amount_tiyin=amount, idempotency_key=key,
    )


def in_hand(collector, market):
    return metrics.collector_cash_balances([collector.id], [market.id])[collector.id]["in_hand_tiyin"]


def test_ledger_balance_matches_formula_through_full_chain(
    authed_client, finance_admin, cashier, seller, charged, collector, market
):
    collect(seller, collector, 7_000_000, "a")
    collect(seller, collector, 3_000_000, "b")
    first = cashbox_services.create_handover(collector=collector, market=market, amount_tiyin=4_000_000, idempotency_key="h1")
    cashbox_services.confirm_handover(first, cashier=cashier)
    # Ikkinchisi PENDING — qoldiqqa ta'sir qilmaydi, faqat «band».
    cashbox_services.create_handover(collector=collector, market=market, amount_tiyin=1_000_000, idempotency_key="h2")

    body = authed_client(finance_admin).get(f"/api/v1/admin/collectors/{collector.public_id}/cash-ledger/").json()

    assert body["consistent"] is True
    assert body["current_balance_tiyin"] == in_hand(collector, market) == 6_000_000
    assert body["results"][0]["balance_after_tiyin"] == 6_000_000
    types = {r["type"] for r in body["results"]}
    assert {"CASH_COLLECTED", "HANDOVER_CREATED", "HANDOVER_CONFIRMED"} <= types
    assert body["pending_handover_tiyin"] == 1_000_000


def test_ledger_reversal_row_keeps_consistency(authed_client, owner_user, seller, charged, collector, market):
    declaration = collect(seller, collector, 5_000_000, "r")
    payment_services.reverse_payment(declaration.payment, actor=owner_user, reason="Xato kiritilgan")

    body = authed_client(owner_user).get(f"/api/v1/admin/collectors/{collector.public_id}/cash-ledger/").json()
    assert body["consistent"] is True
    assert body["current_balance_tiyin"] == 0
    assert body["results"][0]["type"] == "PAYMENT_REVERSED"


def test_ledger_opening_balance_for_date_range(authed_client, finance_admin, seller, charged, collector, market):
    collect(seller, collector, 2_000_000, "o")
    tomorrow = (TODAY + timedelta(days=1)).isoformat()
    body = authed_client(finance_admin).get(
        f"/api/v1/admin/collectors/{collector.public_id}/cash-ledger/?date_from={tomorrow}&date_to={tomorrow}"
    ).json()
    assert body["opening_balance_tiyin"] == 2_000_000
    assert body["results"] == []
    assert body["closing_balance_tiyin"] == 2_000_000


def test_ledger_requires_cashbox_view(authed_client, user_factory, sector_a, collector):
    from apps.roles.constants import Role
    from apps.roles.models import RoleAssignment
    from apps.users.constants import UserStatus

    manager = user_factory("+998901230055", "Sektor boshlig'i", status=UserStatus.ACTIVE)
    RoleAssignment.objects.create(user=manager, role=Role.SECTOR_MANAGER, sector=sector_a)
    response = authed_client(manager).get(f"/api/v1/admin/collectors/{collector.public_id}/cash-ledger/")
    assert response.status_code == 403


def test_ledger_csv_export(authed_client, finance_admin, seller, charged, collector):
    collect(seller, collector, 1_000_000, "c")
    response = authed_client(finance_admin).get(f"/api/v1/admin/collectors/{collector.public_id}/cash-ledger/?export=csv")
    assert response.status_code == 200
    assert response["Content-Type"].startswith("text/csv")


def test_collector_outside_scope_is_404(authed_client, finance_admin, collector_b):
    from apps.markets.models import Market, Organization
    from apps.roles.constants import Role
    from apps.roles.models import RoleAssignment
    from apps.users.constants import UserStatus
    from apps.users.models import User

    other = Market.objects.create(organization=Organization.objects.create(name="X", slug="x"), name="X", code="X")
    outsider = User.objects.create_user(phone="+998901119900", full_name="Begona", status=UserStatus.ACTIVE)
    RoleAssignment.objects.create(user=outsider, role=Role.FINANCE_ADMIN, market=other)
    assert authed_client(outsider).get(f"/api/v1/admin/collectors/{collector_b.public_id}/overview/").status_code == 404


def test_overview_kpis(authed_client, finance_admin, seller, charged, collector, market):
    collect(seller, collector, 3_000_000, "k")
    body = authed_client(finance_admin).get(f"/api/v1/admin/collectors/{collector.public_id}/overview/").json()
    assert body["kpis"]["collected_today_tiyin"] == 3_000_000
    assert body["kpis"]["in_hand_tiyin"] == 3_000_000
    assert body["kpis"]["rank"] == 1
    assert body["collector"]["sectors"][0]["code"] == "A"


def test_cash_collected_includes_allocations(authed_client, finance_admin, seller, charged, collector):
    collect(seller, collector, 10_000_000, "al")
    body = authed_client(finance_admin).get(f"/api/v1/admin/collectors/{collector.public_id}/cash-collected/").json()
    row = body["results"][0]
    assert row["amount_tiyin"] == 10_000_000
    assert len(row["allocations"]) == 2  # FIFO: eng eski ikki kun (har biri 50 000 so'm)


def test_visits_route_lists_portfolio(authed_client, finance_admin, collector, contract):
    body = authed_client(finance_admin).get(f"/api/v1/admin/collectors/{collector.public_id}/visits/").json()
    assert body["total"] == 1
    assert body["route"][0]["code"] == "A-024"
    assert body["location_tracking"] is False


# ---------------------------------------------------------------- topshiriq amallari
def test_admin_cashier_accepts_handover(authed_client, cashier, seller, charged, collector, market):
    collect(seller, collector, 4_000_000, "x")
    handover = cashbox_services.create_handover(collector=collector, market=market, amount_tiyin=4_000_000, idempotency_key="acc")
    client = authed_client(cashier)
    assert client.post(f"/api/v1/admin/handovers/{handover.public_id}/accept/", {"confirmation": "XX"}, format="json").status_code == 400
    response = client.post(f"/api/v1/admin/handovers/{handover.public_id}/accept/", {"confirmation": handover.reference}, format="json")
    assert response.status_code == 200
    assert response.json()["status"] == HandoverStatus.CONFIRMED
    assert CashboxEntry.objects.filter(handover=handover).exists()
    assert in_hand(collector, market) == 0


def test_admin_dispute_requires_note(authed_client, cashier, seller, charged, collector, market):
    collect(seller, collector, 4_000_000, "d")
    handover = cashbox_services.create_handover(collector=collector, market=market, amount_tiyin=4_000_000, idempotency_key="dis")
    client = authed_client(cashier)
    bad = client.post(f"/api/v1/admin/handovers/{handover.public_id}/dispute/", {"counted_amount_tiyin": 3_900_000, "note": ""}, format="json")
    assert bad.status_code == 400
    ok = client.post(f"/api/v1/admin/handovers/{handover.public_id}/dispute/", {"counted_amount_tiyin": 3_900_000, "note": "100 ming kam"}, format="json")
    assert ok.status_code == 200
    assert AuditLog.objects.filter(action=AuditAction.HANDOVER_DISPUTED).exists()
    assert in_hand(collector, market) == 4_000_000  # nizo qoldiqni o'zgartirmaydi


def test_market_admin_cannot_accept_handover(authed_client, market_admin, seller, charged, collector, market):
    collect(seller, collector, 1_000_000, "m")
    handover = cashbox_services.create_handover(collector=collector, market=market, amount_tiyin=1_000_000, idempotency_key="ma")
    response = authed_client(market_admin).post(
        f"/api/v1/admin/handovers/{handover.public_id}/accept/", {"confirmation": handover.reference}, format="json"
    )
    assert response.status_code == 403


def test_cancel_pending_handover(authed_client, market_admin, seller, charged, collector, market):
    collect(seller, collector, 1_000_000, "cn")
    handover = cashbox_services.create_handover(collector=collector, market=market, amount_tiyin=1_000_000, idempotency_key="can")
    response = authed_client(market_admin).post(
        f"/api/v1/admin/handovers/{handover.public_id}/cancel/", {"confirmation": handover.reference, "reason": "Xato summa"}, format="json"
    )
    assert response.status_code == 200
    assert response.json()["status"] == HandoverStatus.CANCELLED


# ---------------------------------------------------------------- board va ledger
def test_board_stages(authed_client, finance_admin, cashier, seller, charged, collector, market):
    collect(seller, collector, 5_000_000, "b1")
    handover = cashbox_services.create_handover(collector=collector, market=market, amount_tiyin=2_000_000, idempotency_key="b2")
    cashbox_services.confirm_handover(handover, cashier=cashier)
    body = authed_client(finance_admin).get("/api/v1/admin/cash-chain/board/").json()
    stages = {s["key"]: s for s in body["stages"]}
    assert stages["collected"]["amount_tiyin"] == 5_000_000
    assert stages["holding"]["amount_tiyin"] == 3_000_000
    assert stages["accepted"]["amount_tiyin"] == 2_000_000
    assert stages["cashbox"]["amount_tiyin"] == 2_000_000


def test_global_ledger_filters_and_range_limit(authed_client, finance_admin, seller, charged, collector, market):
    collect(seller, collector, 1_000_000, "g")
    client = authed_client(finance_admin)
    body = client.get("/api/v1/admin/cash-chain/ledger/?type=CASH_COLLECTED").json()
    assert body["count"] == 1
    too_long = client.get("/api/v1/admin/cash-chain/ledger/?date_from=2025-01-01&date_to=2026-01-01")
    assert too_long.status_code == 400


def test_user_audit_includes_money_events(authed_client, owner_user, cashier, seller, charged, collector, market):
    collect(seller, collector, 1_000_000, "au")
    handover = cashbox_services.create_handover(collector=collector, market=market, amount_tiyin=1_000_000, idempotency_key="au1")
    cashbox_services.confirm_handover(handover, cashier=cashier)
    body = authed_client(owner_user).get(f"/api/v1/admin/users/{collector.public_id}/audit/?category=money").json()
    assert any(r["action"] == "HANDOVER_CONFIRMED" for r in body["results"])
