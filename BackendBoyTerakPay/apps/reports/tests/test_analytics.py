"""
Admin Panel 2.0 analitikasi — formulalar, qamrov, RBAC va moliyaviy saqlanish.

Ssenariy real domen servislari orqali quriladi (FIFO taqsimot, naqd, topshiriq,
reversal, avans) — analitika raqamlari shu servislar natijasiga mos kelishi
SHART. Asosiy saqlanish tekshiruvi: dashboard qarzi == Σ compute_debt(ijarachi).
"""

from __future__ import annotations

import csv
import io
from datetime import date, timedelta

import pytest
from django.db import connection
from django.test.utils import CaptureQueriesContext

from apps.billing.debt import compute_debt
from apps.billing.models import DailyCharge
from apps.billing.services import generate_charges_for_date
from apps.cashbox import services as cashbox_services
from apps.cashbox.selectors import collector_cash_balance
from apps.contracts.models import RentalContract
from apps.markets.models import Market
from apps.notifications.models import Notification
from apps.payments import services as payment_services
from apps.payments.constants import (
    PaymentMethod,
    PaymentSource,
    ProviderTransactionStatus,
)
from apps.payments.models import Payment, ProviderTransaction
from apps.reports import metrics
from apps.reports.periods import (
    change_pct,
    compare_bounds,
    preset_bounds,
    rate_pct,
    resolve_period,
    shift_months,
)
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

TODAY = business_today()
BASE = "/api/v1/admin"


# ---------------------------------------------------------------- ssenariy
def _online(tenant, amount, provider, *, place=None):
    payment = payment_services.create_payment(
        tenant=tenant, amount_tiyin=amount, method=PaymentMethod.ONLINE,
        source=PaymentSource.SELLER_ONLINE, market_place=place,
    )
    Payment.objects.filter(pk=payment.pk).update(provider=provider)
    payment.refresh_from_db()
    ProviderTransaction.objects.create(
        payment=payment, provider=provider, provider_event_id=f"evt-{payment.pk}",
        status=ProviderTransactionStatus.SUCCEEDED, amount_tiyin=amount,
    )
    return payment_services.confirm_payment(payment)


@pytest.fixture
def owner(organization):
    user = make_user("+998901230010", "Egasi", status=UserStatus.ACTIVE)
    RoleAssignment.objects.create(user=user, role=Role.OWNER, organization=organization)
    return user


@pytest.fixture
def sector_manager(sector_a):
    user = make_user("+998901230011", "Sektor boshqaruvchisi", status=UserStatus.ACTIVE)
    RoleAssignment.objects.create(user=user, role=Role.SECTOR_MANAGER, sector=sector_a)
    return user


@pytest.fixture
def world(seller, second_seller, collector, collector_b, cashier, sector_b, market):
    """
    A sektor: Ali (A-024, 50 000/kun), Hasan (A-025, 30 000/kun).
    B sektor: Bek (B-001, 40 000/kun). 5 kunlik hisoblanma.
    """
    bek_user = make_user("+998901235555", "Bek Nurov")
    bek_place = MarketPlace.objects.create(sector=sector_b, code="B-001")
    bek = Tenant.objects.create(user=bek_user, market=market)
    RentalContract.objects.create(
        tenant=bek, market_place=bek_place, daily_rate=4_000_000, start_date=date(2026, 1, 1)
    )
    for offset in range(4, -1, -1):
        generate_charges_for_date(TODAY - timedelta(days=offset))

    ali = Tenant.objects.get(user=seller)
    hasan = Tenant.objects.get(user=second_seller)
    ali_place = RentalContract.objects.get(tenant=ali).market_place
    hasan_place = RentalContract.objects.get(tenant=hasan).market_place

    # Ali: naqd 50 000 (eng eski kun yopiladi) + CLICK 20 000 (qisman).
    payment_services.create_confirmed_cash_payment(
        tenant=ali, amount_tiyin=5_000_000, collector=collector, market_place=ali_place
    )
    _online(ali, 2_000_000, "CLICK", place=ali_place)
    # Hasan: PAYME 90 000 (3 kun) + bekor qilingan naqd 30 000.
    _online(hasan, 9_000_000, "PAYME", place=hasan_place)
    reversed_payment = payment_services.create_confirmed_cash_payment(
        tenant=hasan, amount_tiyin=3_000_000, collector=collector, market_place=hasan_place
    )
    payment_services.reverse_payment(reversed_payment, actor=None, reason="Test reversal")
    # Bek: ortiqcha naqd 250 000 (5 × 40 000 = 200 000 → 50 000 avans).
    payment_services.create_confirmed_cash_payment(
        tenant=bek, amount_tiyin=25_000_000, collector=collector_b, market_place=bek_place
    )
    # Topshiriq: Javlon 50 000 ni topshiradi (tasdiqlanadi), Begona 100 000 kutmoqda.
    handover = cashbox_services.create_handover(collector=collector, market=market, amount_tiyin=5_000_000)
    cashbox_services.confirm_handover(handover, cashier=cashier)
    cashbox_services.create_handover(collector=collector_b, market=market, amount_tiyin=10_000_000)
    return {"ali": ali, "hasan": hasan, "bek": bek}


def _total_debt(tenants) -> int:
    return sum(compute_debt(t.id).total_remaining_tiyin for t in tenants)


# ---------------------------------------------------------------- davrlar
def test_period_presets_and_comparison():
    today = date(2026, 3, 31)
    assert preset_bounds("7d", today) == (date(2026, 3, 25), today)
    assert preset_bounds("last_month", today) == (date(2026, 2, 1), date(2026, 2, 28))
    assert preset_bounds("this_month", today) == (date(2026, 3, 1), today)
    assert shift_months(date(2026, 3, 31), -1) == date(2026, 2, 28)
    assert compare_bounds("previous_period", date(2026, 3, 25), today) == (date(2026, 3, 18), date(2026, 3, 24))
    assert compare_bounds("previous_year", date(2026, 3, 1), today) == (date(2025, 3, 1), date(2025, 3, 31))
    period = resolve_period({"range": "1y"}, today=today)
    assert period.granularity == "month"
    assert resolve_period({"range": "30d"}, today=today).granularity == "day"


def test_zero_denominators_never_fake_growth():
    assert change_pct(500, 0) is None
    assert change_pct(0, None) is None
    assert rate_pct(10, 0) is None
    assert change_pct(150, 100) == 50.0


def test_invalid_period_is_rejected(authed_client, owner):
    client = authed_client(owner)
    assert client.get(f"{BASE}/analytics/overview/?range=custom&date_from=2026-02-01").status_code == 400
    assert client.get(f"{BASE}/analytics/overview/?range=nonsense").status_code == 400
    assert client.get(
        f"{BASE}/analytics/overview/?range=custom&date_from=2026-03-01&date_to=2026-02-01"
    ).status_code == 400


# ---------------------------------------------------------------- saqlanish
def test_overview_totals_match_domain_services(authed_client, owner, world):
    data = authed_client(owner).get(f"{BASE}/analytics/overview/?range=7d").json()
    k = data["kpis"]
    # 5 kun × (50 000 + 30 000 + 40 000) = 600 000 so'm
    assert k["charged"]["value"] == 60_000_000
    # Tushum: naqd 50 000 + 250 000 (bekor qilingan 30 000 KIRMAYDI) + online 20 000 + 90 000
    assert k["received"]["value"] == 41_000_000
    assert k["cash"]["value"] == 30_000_000
    assert k["online"]["value"] == 11_000_000
    # Undirildi = taqsimotlar: Ali 70 000, Hasan 90 000, Bek 200 000 (avans 50 000 kirmaydi).
    assert k["collected"]["value"] == 36_000_000
    assert k["remaining"]["value"] == 24_000_000
    assert k["collection_rate"]["value"] == 60.0
    # Qarz = Σ compute_debt — PARTIAL ikki marta sanalmaydi, reversal qarzni qaytaradi.
    assert k["debt"]["value"] == _total_debt(world.values()) == 24_000_000
    assert k["debtor_count"]["value"] == 2
    mix = {c["key"]: c for c in data["payment_mix"]["channels"]}
    assert mix["CLICK"]["amount_tiyin"] == 2_000_000
    assert mix["PAYME"]["amount_tiyin"] == 9_000_000
    assert mix["CASH"]["count"] == 2
    assert sum(b["amount_tiyin"] for b in data["debt_aging"]) == k["debt"]["value"]


def test_debt_series_today_equals_current_debt(owner, world):
    scope = build_admin_scope(build_access_context(owner))
    series = metrics.debt_series(scope, [TODAY, TODAY - timedelta(days=10)])
    assert series[TODAY] == _total_debt(world.values())
    assert series[TODAY - timedelta(days=10)] == 0
    current = metrics.outstanding_by(scope, TODAY, None)["_all"]["outstanding_tiyin"]
    assert current == series[TODAY]


def test_timeseries_buckets_sum_to_overview(authed_client, owner, world):
    client = authed_client(owner)
    ts = client.get(f"{BASE}/analytics/timeseries/?range=7d").json()
    ov = client.get(f"{BASE}/analytics/overview/?range=7d").json()["kpis"]
    assert sum(b["received"]["total"] for b in ts["buckets"]) == ov["received"]["value"]
    assert sum(b["charged_tiyin"] for b in ts["buckets"]) == ov["charged"]["value"]
    assert ts["buckets"][-1]["debt_tiyin"] == ov["debt"]["value"]
    assert len(ts["buckets"]) == 7


def test_collector_cash_batch_matches_authoritative_service(owner, world, collector, collector_b, market):
    batch = metrics.collector_cash_balances([collector.id, collector_b.id], [market.id])
    for user in (collector, collector_b):
        single = collector_cash_balance(user.id, market_ids=[market.id])
        assert batch[user.id]["in_hand_tiyin"] == single.in_hand_tiyin
        assert batch[user.id]["available_to_hand_over_tiyin"] == single.available_to_hand_over_tiyin
        assert batch[user.id]["pending_handover_tiyin"] == single.pending_handover_tiyin
    # Javlon: 50 000 qabul (30 000 bekor qilingan), 50 000 topshirgan → qo'lida 0.
    assert batch[collector.id]["in_hand_tiyin"] == 0
    # Begona: 250 000 qabul, 100 000 yo'lda — qo'lda 250 000, topshirish mumkin 150 000.
    assert batch[collector_b.id]["in_hand_tiyin"] == 25_000_000
    assert batch[collector_b.id]["available_to_hand_over_tiyin"] == 15_000_000


def test_cash_chain_on_overview(authed_client, owner, world):
    k = authed_client(owner).get(f"{BASE}/analytics/overview/?range=7d").json()["kpis"]
    assert k["collector_cash_in_hand"]["value"] == 25_000_000
    assert k["pending_handovers"] == {"value": 10_000_000, "count": 1}
    assert k["cashbox_balance"]["value"] == 5_000_000
    assert k["handed_over"]["value"] == 5_000_000


# ---------------------------------------------------------------- pattachi / kassir
def test_collector_list_metrics(authed_client, finance_admin, world, collector, collector_b):
    rows = {
        r["id"]: r
        for r in authed_client(finance_admin).get(f"{BASE}/analytics/collectors/?range=7d").json()["results"]
    }
    javlon = rows[collector.id]
    assert javlon["expected_tiyin"] == 40_000_000  # A sektori: 5 × 80 000
    assert javlon["collected_tiyin"] == 16_000_000  # Ali 70 000 + Hasan 90 000
    assert javlon["cash_collected_tiyin"] == 5_000_000
    assert javlon["online_portfolio_tiyin"] == 11_000_000
    assert javlon["assigned_shops"] == 2
    assert rows[collector_b.id]["pending_handover_count"] == 1


def test_collector_detail_and_shops(authed_client, finance_admin, world, collector):
    client = authed_client(finance_admin)
    detail = client.get(f"{BASE}/analytics/collectors/{collector.public_id}/?range=7d").json()
    assert detail["collector"]["full_name"] == collector.full_name
    assert detail["cash"]["in_hand_tiyin"] == 0
    assert len(detail["series"]) == 7
    shops = client.get(f"{BASE}/analytics/collectors/{collector.public_id}/shops/").json()
    codes = {r["code"]: r for r in shops["results"]}
    assert set(codes) == {"A-024", "A-025"}
    assert codes["A-024"]["debt_tiyin"] == compute_debt(world["ali"].id).total_remaining_tiyin


def test_cashier_metrics(authed_client, finance_admin, world, cashier):
    rows = authed_client(finance_admin).get(f"{BASE}/analytics/cashiers/?range=7d").json()["results"]
    assert rows[0]["received_tiyin"] == 5_000_000
    assert rows[0]["confirmed_count"] == 1
    assert rows[0]["market_pending_count"] == 1
    detail = authed_client(finance_admin).get(f"{BASE}/analytics/cashiers/{cashier.public_id}/").json()
    assert detail["timeline"][0]["status"] == "CONFIRMED"
    assert detail["kpis"]["cashbox_balance"]["value"] == 5_000_000


# ---------------------------------------------------------------- qamrov
def test_sector_manager_sees_only_own_sector(authed_client, sector_manager, world, collector, collector_b):
    client = authed_client(sector_manager)
    rows = client.get(f"{BASE}/analytics/collectors/").json()["results"]
    assert [r["id"] for r in rows] == [collector.id]
    # Kassa ruxsati yo'q — naqd raqamlari yashirin.
    assert rows[0]["cash_in_hand_tiyin"] is None
    overview = client.get(f"{BASE}/analytics/overview/?range=7d").json()
    assert overview["kpis"]["charged"]["value"] == 40_000_000
    assert overview["cash_chain_available"] is False
    assert overview["kpis"]["cashbox_balance"] is None
    # Eski endpointlar ham sektor bo'yicha: B sektori to'lovlari ko'rinmaydi.
    payments = client.get(f"{BASE}/payments/?page_size=100").json()["results"]
    assert {p["market_place_code"] for p in payments} <= {"A-024", "A-025"}
    assert client.get(f"{BASE}/analytics/cashiers/").status_code == 403


def test_market_admin_of_other_market_sees_nothing(authed_client, organization, world):
    other = Market.objects.create(organization=organization, name="Boshqa", code="OT")
    Sector.objects.create(market=other, name="X", code="X")
    admin = make_user("+998901239876", "Boshqa admin", status=UserStatus.ACTIVE)
    RoleAssignment.objects.create(user=admin, role=Role.FINANCE_ADMIN, market=other)
    client = authed_client(admin)
    k = client.get(f"{BASE}/analytics/overview/?range=7d").json()["kpis"]
    assert k["charged"]["value"] == 0 and k["received"]["value"] == 0 and k["debt"]["value"] == 0
    assert client.get(f"{BASE}/analytics/collectors/").json()["count"] == 0
    assert client.get(f"{BASE}/debtors/").json()["count"] == 0
    assert client.get("/api/v1/billing/debtors/").json()["count"] == 0


def test_scope_parameter_cannot_widen(authed_client, sector_manager, world, sector_b, market):
    client = authed_client(sector_manager)
    k = client.get(f"{BASE}/analytics/overview/?range=7d&sector={sector_b.id}").json()["kpis"]
    assert k["charged"]["value"] == 0
    narrowed = authed_client(sector_manager).get(
        f"{BASE}/analytics/overview/?range=7d&market={market.id}"
    ).json()["kpis"]
    assert narrowed["charged"]["value"] == 40_000_000


def test_sector_filter_narrows_owner_view(authed_client, owner, world, sector_b):
    k = authed_client(owner).get(f"{BASE}/analytics/overview/?range=7d&sector={sector_b.id}").json()["kpis"]
    assert k["charged"]["value"] == 20_000_000
    assert k["debt"]["value"] == 0  # Bek avans bilan to'liq yopgan


def test_sector_performance_rows(authed_client, owner, world, sector_a, sector_b):
    rows = {r["code"]: r for r in authed_client(owner).get(f"{BASE}/analytics/sectors/?range=7d").json()["results"]}
    assert rows["A"]["charged_tiyin"] == 40_000_000
    assert rows["A"]["debt_tiyin"] == 24_000_000
    assert rows["A"]["debtor_count"] == 2
    assert rows["B"]["collection_rate"] == 100.0


# ---------------------------------------------------------------- RBAC / auditoriya
def test_miniapp_tokens_cannot_reach_admin_api(miniapp_client, cashier, collector):
    cashier_client = miniapp_client(cashier)
    for path in (f"{BASE}/analytics/overview/", f"{BASE}/dashboard/", f"{BASE}/payments/",
                 f"{BASE}/cashbox/", "/api/v1/billing/debtors/", "/api/v1/auth/admin/me/"):
        assert cashier_client.get(path).status_code == 401, path
    collector_client = miniapp_client(collector, telegram_user_id=200_001)
    for path in (f"{BASE}/payments/", f"{BASE}/qr/", f"{BASE}/cash/", "/api/v1/billing/charges/"):
        assert collector_client.get(path).status_code == 401, path


def test_admin_token_still_works_for_cashier(authed_client, cashier):
    assert authed_client(cashier).get(f"{BASE}/analytics/overview/").status_code == 200


def test_every_admin_route_accepts_only_admin_audience():
    """Yangi admin endpoint qo'shilsa ham Mini App tokeni ochiq qolmasligi kerak."""
    from django.urls import get_resolver

    from core.authentication import AdminJWTAuthentication

    checked = 0

    def walk(patterns, prefix=""):
        nonlocal checked
        for pattern in patterns:
            route = prefix + str(pattern.pattern)
            if hasattr(pattern, "url_patterns"):
                walk(pattern.url_patterns, route)
                continue
            if not (route.startswith("api/v1/admin/") or route.startswith("api/v1/billing/")):
                continue
            view = getattr(pattern.callback, "view_class", None) or getattr(pattern.callback, "cls", None)
            assert view is not None, route
            assert list(view.authentication_classes) == [AdminJWTAuthentication], route
            checked += 1

    walk(get_resolver().url_patterns)
    assert checked > 40


def test_permission_gates(authed_client, world, sector_manager, user_factory, market):
    auditor = make_user("+998901230012", "Auditor", status=UserStatus.ACTIVE)
    RoleAssignment.objects.create(user=auditor, role=Role.AUDITOR, organization=market.organization)
    client = authed_client(auditor)
    assert client.get(f"{BASE}/analytics/finance-control/").status_code == 200
    assert client.get(f"{BASE}/analytics/reconciliation/").status_code == 200
    manager = authed_client(sector_manager)
    assert manager.get(f"{BASE}/analytics/finance-control/").status_code == 200
    assert manager.get(f"{BASE}/analytics/export/cashiers.csv").status_code == 403


# ---------------------------------------------------------------- qarzdorlar
def test_debtors_are_paginated_without_hard_cap(authed_client, owner, sector_a, market):
    contracts = []
    for i in range(210):
        user = make_user(f"+99890300{i:04d}", f"Sotuvchi {i:03d}")
        tenant = Tenant.objects.create(user=user, market=market)
        place = MarketPlace.objects.create(sector=sector_a, code=f"Z-{i:03d}")
        contracts.append(RentalContract.objects.create(
            tenant=tenant, market_place=place, daily_rate=100_000, start_date=date(2026, 1, 1)
        ))
    generate_charges_for_date(TODAY)
    client = authed_client(owner)
    page = client.get(f"{BASE}/debtors/?page_size=50&page=5").json()
    assert page["count"] == 210
    assert len(page["results"]) == 10
    assert page["summary"]["outstanding_tiyin"] == 210 * 100_000


def test_debtors_aging_filter_and_partial(authed_client, owner, world):
    client = authed_client(owner)
    rows = client.get(f"{BASE}/debtors/").json()["results"]
    by_name = {r["name"]: r for r in rows}
    assert by_name[world["ali"].name]["outstanding_tiyin"] == compute_debt(world["ali"].id).total_remaining_tiyin
    today_only = client.get(f"{BASE}/debtors/?aging=today").json()
    assert today_only["count"] == 2
    assert client.get(f"{BASE}/debtors/?aging=d30_plus").json()["count"] == 0
    assert client.get(f"{BASE}/debtors/?aging=bad").status_code == 400


# ---------------------------------------------------------------- reconciliation
def test_reconciliation_is_clean_and_read_only(authed_client, owner, world):
    client = authed_client(owner)
    data = client.get(f"{BASE}/analytics/reconciliation/").json()
    types = {t["type"]: t["count"] for t in data["summary"]["types"]}
    assert types["ALLOCATION_MISMATCH"] == 0
    assert types["CHARGE_STATUS_MISMATCH"] == 0
    assert types["PENDING_HANDOVER"] == 0  # hali 12 soat o'tmagan

    charge = DailyCharge.objects.filter(status="UNPAID").first()
    DailyCharge.objects.filter(pk=charge.pk).update(status="PAID")  # qo'lda buzilgan holat
    data = client.get(f"{BASE}/analytics/reconciliation/?type=CHARGE_STATUS_MISMATCH").json()
    assert data["count"] == 1
    assert data["results"][0]["details"]["expected_status"] == "UNPAID"
    charge.refresh_from_db()
    assert charge.status == "PAID"  # sahifa hech narsani «tuzatmadi»


def test_attention_reports_real_evidence_only(authed_client, owner, world, collector_b, market, settings):
    client = authed_client(owner)
    keys = {a["key"] for a in client.get(f"{BASE}/analytics/attention/").json()["results"]}
    assert "stale_pending_payments" not in keys
    settings.ADMIN_COLLECTOR_CASH_ALERT_TIYIN = 20_000_000
    alerts = {a["key"]: a for a in client.get(f"{BASE}/analytics/attention/").json()["results"]}
    assert alerts["collector_cash_high"]["count"] == 1
    assert alerts["collector_cash_high"]["amount_tiyin"] == 25_000_000


def test_finance_control_totals(authed_client, owner, world):
    data = authed_client(owner).get(f"{BASE}/analytics/finance-control/?range=7d").json()
    t = data["totals"]
    assert t["reversed_count"] == 1 and t["reversed_tiyin"] == 3_000_000
    assert t["credit_balance_tiyin"] == 5_000_000
    assert t["debt_tiyin"] == _total_debt(world.values())
    assert {p["provider"] for p in data["providers"]} == {"CLICK", "PAYME"}
    assert data["recent_events"]


# ---------------------------------------------------------------- eksport / bildirishnoma / qidiruv
def test_csv_export_blocks_formula_injection(authed_client, owner, world):
    Tenant.objects.filter(pk=world["ali"].pk).update(display_name="=HYPERLINK(\"http://x\")")
    response = authed_client(owner).get(f"{BASE}/analytics/export/debtors.csv")
    assert response.status_code == 200
    rows = list(csv.reader(io.StringIO(response.content.decode("utf-8-sig"))))
    names = [r[0] for r in rows[1:]]
    assert "'=HYPERLINK(\"http://x\")" in names


def test_notifications_are_private_to_recipient(authed_client, owner, finance_admin):
    mine = Notification.objects.create(recipient=owner, kind="SYSTEM", title="Men uchun")
    Notification.objects.create(recipient=finance_admin, kind="SYSTEM", title="Boshqa")
    client = authed_client(owner)
    data = client.get(f"{BASE}/notifications/").json()
    assert [n["title"] for n in data["results"]] == ["Men uchun"]
    assert data["unread_count"] == 1
    assert client.post(f"{BASE}/notifications/read/", {"public_ids": ["bad"]}, format="json").status_code == 400
    assert client.post(f"{BASE}/notifications/read/", {"public_ids": [str(mine.public_id)]}, format="json").json() == {"updated": 1}
    assert client.get(f"{BASE}/notifications/?unread=1").json()["results"] == []


def test_global_search_respects_permissions(authed_client, owner, world, cashier):
    groups = {g["key"] for g in authed_client(owner).get(f"{BASE}/search/?q=Ali").json()["groups"]}
    assert "sellers" in groups
    # Kassirda user.view yo'q — sotuvchilar guruhi umuman qaytmaydi.
    cashier_groups = {g["key"] for g in authed_client(cashier).get(f"{BASE}/search/?q=Ali").json()["groups"]}
    assert "sellers" not in cashier_groups


# ---------------------------------------------------------------- samaradorlik
def _count_queries(client, path) -> int:
    with CaptureQueriesContext(connection) as ctx:
        assert client.get(path).status_code == 200
    return len(ctx.captured_queries)


def test_collector_list_query_count_is_constant(authed_client, owner, world, sector_a):
    client = authed_client(owner)
    before = _count_queries(client, f"{BASE}/analytics/collectors/")
    for i in range(6):
        extra = make_user(f"+99890444{i:04d}", f"Pattachi {i}")
        RoleAssignment.objects.create(user=extra, role=Role.COLLECTOR, sector=sector_a)
        from apps.collectors.models import CollectorAssignment

        CollectorAssignment.objects.create(collector=extra, sector=sector_a)
    after = _count_queries(client, f"{BASE}/analytics/collectors/")
    assert after == before


def test_overview_query_budget(authed_client, owner, world):
    assert _count_queries(authed_client(owner), f"{BASE}/analytics/overview/?range=30d") <= 40
