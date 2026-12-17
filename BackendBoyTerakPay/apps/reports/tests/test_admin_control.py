"""
Admin nazorat imkoniyatlari: Sotuvchi 360 nazorat bloki, Pattachi 360 bugungi
reja, sotuvchi filtrlari/eksporti, global qidiruv havolalari, yangi risk
qoidalari va audit kanali.
"""

from datetime import date, timedelta

import pytest

from apps.audit import services as audit
from apps.audit.constants import AuditAction
from apps.audit.models import AuditLog
from apps.billing.models import DailyCharge
from apps.cash import services as cash_services
from apps.cash.constants import CashDeclarationSource
from apps.contracts.models import RentalContract
from apps.markets.models import Market
from apps.payments import services as payment_services
from apps.payments.constants import PaymentSource
from apps.reports import operations_center
from apps.reports.scope import build_admin_scope
from apps.roles.constants import Role
from apps.roles.models import RoleAssignment
from apps.roles.selectors import build_access_context
from apps.sectors.models import Sector
from apps.shops.models import MarketPlace
from apps.tenants.models import Tenant
from apps.users.constants import UserStatus
from conftest import make_user
from core.dates import business_today

pytestmark = pytest.mark.django_db


def _charge(contract, day, amount):
    return DailyCharge.objects.create(
        contract=contract, tenant=contract.tenant, market_place=contract.market_place,
        market_place_code_snapshot=contract.market_place.code, rate_snapshot_tiyin=amount,
        billing_date=day, original_amount_tiyin=amount, discount_amount_tiyin=0,
        payable_amount_tiyin=amount,
    )


# ---------------------------------------------------------------- Sotuvchi 360
def test_seller_360_control_block(authed_client, market_admin, seller, collector, contract, place_a024):
    tenant = seller.tenants.get()
    _charge(contract, business_today(), 5_000_000)
    payment_services.create_confirmed_cash_payment(
        tenant=tenant, collector=collector, market_place=place_a024, amount_tiyin=300_000,
        source=PaymentSource.COLLECTOR_CASH, idempotency_key="c1",
    )
    cash_services.declare_cash(
        tenant=tenant, collector=collector, amount_tiyin=200_000, declared_by=seller,
        source=CashDeclarationSource.SELLER, market_place=place_a024, idempotency_key="d1",
    )

    body = authed_client(market_admin).get(f"/api/v1/admin/users/{seller.public_id}/").json()
    control = body["seller_control"]
    assert control["today_charge_tiyin"] == 5_000_000
    assert control["places"][0]["market_place"] == "A-024"
    assert control["places"][0]["collector"]["public_id"] == str(collector.public_id)
    assert control["payments"]["by_channel"]["cash"]["confirmed_tiyin"] == 300_000
    assert control["cash_declarations"]["WAITING_COLLECTOR_CONFIRMATION"]["count"] == 1


def test_seller_360_hides_other_market_tenancy(authed_client, market_admin, seller, organization):
    other = Market.objects.create(organization=organization, name="Boshqa", code="BQ")
    sector = Sector.objects.create(market=other, code="Q", name="Q")
    place = MarketPlace.objects.create(sector=sector, code="Q-001")
    foreign_tenant = Tenant.objects.create(user=seller, market=other)
    RentalContract.objects.create(tenant=foreign_tenant, market_place=place, daily_rate=9_000_000,
                                  start_date=date(2026, 1, 1))

    body = authed_client(market_admin).get(f"/api/v1/admin/users/{seller.public_id}/").json()
    assert {c["market_place"] for c in body["contracts"]} == {"A-024"}
    assert {t["market_id"] for t in body["tenants"]} == {seller.tenants.exclude(pk=foreign_tenant.pk).get().market_id}
    assert all(p["market_place"] != "Q-001" for p in body["seller_control"]["places"])


# ---------------------------------------------------------------- Pattachi 360
def test_collector_overview_today_plan_and_declaration_counts(
    authed_client, market_admin, seller, collector, contract, place_a024
):
    _charge(contract, business_today(), 5_000_000)
    tenant = seller.tenants.get()
    cash_services.collect_cash(tenant=tenant, collector=collector, amount_tiyin=2_000_000,
                               market_place=place_a024, idempotency_key="cc1")
    decl = cash_services.declare_cash(
        tenant=tenant, collector=collector, amount_tiyin=100_000, declared_by=seller,
        source=CashDeclarationSource.SELLER, market_place=place_a024, idempotency_key="cd1",
    )
    cash_services.cancel_declaration(decl, seller=seller)

    kpis = authed_client(market_admin).get(
        f"/api/v1/admin/collectors/{collector.public_id}/overview/"
    ).json()["kpis"]
    assert kpis["today_plan_tiyin"] == 5_000_000
    assert kpis["collected_today_tiyin"] == 2_000_000
    assert kpis["today_remaining_tiyin"] == 3_000_000
    assert kpis["confirmed_declaration_count"] == 1
    assert kpis["cancelled_declaration_count"] == 1


# ---------------------------------------------------------------- filtrlar va eksport
def test_seller_filters(authed_client, market_admin, seller, second_seller, collector, contract, sector_b):
    RentalContract.objects.filter(pk=contract.pk).update(trade_type="Kiyim-kechak")
    _charge(contract, business_today(), 5_000_000)
    client = authed_client(market_admin)

    def names(query):
        return {r["full_name"] for r in client.get(f"/api/v1/admin/users/?role=SELLER&{query}").json()["results"]}

    assert names("trade_type=kiyim") == {"Ali Valiyev"}
    assert names("debt=has") == {"Ali Valiyev"}
    assert names("debt=none") == {"Hasan Tursunov"}
    assert names(f"collector={collector.public_id}") == {"Ali Valiyev", "Hasan Tursunov"}
    assert names(f"sector={sector_b.id}") == set()
    assert names("collector=not-a-uuid") == set()


def test_sellers_csv_export_is_formula_safe(authed_client, cashier, market_admin, seller):
    seller.full_name = "=HYPERLINK(\"http://evil\")"
    seller.save(update_fields=["full_name"])
    response = authed_client(market_admin).get("/api/v1/admin/users/?role=SELLER&export=csv")
    assert response.status_code == 200
    text = response.content.decode("utf-8-sig")
    assert "'=HYPERLINK" in text


def test_global_search_links_to_360_pages(authed_client, market_admin, seller, contract):
    groups = authed_client(market_admin).get("/api/v1/admin/search/?q=Ali").json()["groups"]
    links = {r["link"] for g in groups for r in g["results"]}
    assert f"/sellers/{seller.public_id}" in links
    assert f"/contracts/{contract.public_id}" in links


# ---------------------------------------------------------------- risk qoidalari
def test_debt_spike_rule(market_admin, seller, contract):
    today = business_today()
    for offset in range(5):  # so'nggi 5 kunda 5 × 50 000 so'm = 250 000 so'm
        _charge(contract, today - timedelta(days=offset), 5_000_000)
    access = build_access_context(market_admin)
    events = operations_center._debt_spike_events(build_admin_scope(access))
    assert [e["type"] for e in events] == ["DEBT_SPIKE"]


def test_rate_outlier_rule(market_admin, market, sector_a):
    for i in range(4):
        place = MarketPlace.objects.create(sector=sector_a, code=f"R-{i}")
        user = make_user(f"+99890111600{i}", f"Sotuvchi {i}")
        tenant = Tenant.objects.create(user=user, market=market)
        RentalContract.objects.create(tenant=tenant, market_place=place, start_date=date(2026, 1, 1),
                                      daily_rate=5_000_000 if i else 50_000_000)  # 10× farq
    access = build_access_context(market_admin)
    events = operations_center._rate_outlier_events(build_admin_scope(access))
    assert [e["entity"] for e in events] == ["R-0"]


def test_failed_login_burst_hidden_from_market_admin(authed_client, market_admin):
    for _ in range(6):
        audit.record(AuditAction.ADMIN_LOGIN_FAILED, entity_type="AdminLogin", ip_address="203.0.113.5")
    access = build_access_context(market_admin)
    types = {e["type"] for e in operations_center.risk_events(build_admin_scope(access), access)}
    assert "FAILED_LOGIN_BURST" not in types


# ---------------------------------------------------------------- audit kanali
def test_admin_actions_are_tagged_with_admin_channel(authed_client, market_admin, collector):
    authed_client(market_admin).post(
        f"/api/v1/admin/users/{collector.public_id}/suspend/", {"reason": "sinov"}, format="json"
    )
    row = AuditLog.objects.filter(action=AuditAction.USER_SUSPENDED).latest("id")
    assert row.metadata["channel"] == "admin"


def test_miniapp_actions_are_tagged_with_miniapp_channel(miniapp_client, seller, collector, contract):
    miniapp_client(seller).post(
        "/api/v1/seller/cash-declarations/", {"amount_tiyin": 100_000, "idempotency_key": "ch-1"},
        format="json",
    )
    row = AuditLog.objects.filter(action=AuditAction.CASH_DECLARED).latest("id")
    assert row.metadata["channel"] == "miniapp"


def test_background_actions_are_tagged_system():
    audit.record(AuditAction.ADMIN_LOGIN_OK, entity_type="User", entity_id=1)
    assert AuditLog.objects.latest("id").metadata["channel"] == "system"


def test_audit_list_filters_by_channel(authed_client, organization, market_admin, collector):
    owner = make_user("+998901117001", "Egasi", status=UserStatus.ACTIVE)
    RoleAssignment.objects.create(user=owner, role=Role.OWNER, organization=organization)
    audit.record(AuditAction.ADMIN_LOGIN_OK, entity_type="User", entity_id=collector.id)  # system
    client = authed_client(owner)
    client.post(f"/api/v1/admin/users/{collector.public_id}/suspend/", {"reason": "x1"}, format="json")

    rows = client.get("/api/v1/admin/audit/?channel=admin").json()["results"]
    assert rows and all(r["channel"] == "admin" for r in rows)
    assert client.get("/api/v1/admin/audit/?channel=nope").status_code == 400
