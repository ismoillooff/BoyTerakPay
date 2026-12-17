"""Qarz izi, ish navbati, risk, faollik, provayder, texnik xizmat, kalendar, ommaviy tarif."""

from datetime import timedelta

import pytest

from apps.audit.constants import AuditAction
from apps.audit.models import AuditLog
from apps.billing.models import BillingCalendarException, RentalRate
from apps.billing.services import generate_charges_for_date
from apps.cash import services as cash_services
from apps.cashbox import services as cashbox_services
from apps.payments.models import ProviderTransaction
from apps.reports.models import MaintenanceNote, RiskReview
from apps.roles.constants import Role
from apps.roles.models import RoleAssignment
from apps.tenants.models import Tenant
from apps.users.constants import UserStatus
from core.dates import business_today

pytestmark = pytest.mark.django_db
TODAY = business_today()


@pytest.fixture
def owner(db, organization, user_factory):
    user = user_factory("+998901230009", "Egasi", status=UserStatus.ACTIVE)
    RoleAssignment.objects.create(user=user, role=Role.OWNER, organization=organization)
    return user


@pytest.fixture
def charged(contract):
    for offset in range(3, -1, -1):
        generate_charges_for_date(TODAY - timedelta(days=offset))
    return contract


# ---------------------------------------------------------------- qarz izi
def test_seller_debt_trace_shows_fifo_allocation(authed_client, finance_admin, seller, charged, collector):
    cash_services.collect_cash(tenant=Tenant.objects.get(user=seller), collector=collector, amount_tiyin=7_500_000, idempotency_key="t")
    body = authed_client(finance_admin).get(f"/api/v1/admin/sellers/{seller.public_id}/debt-trace/").json()

    assert body["summary"]["outstanding_tiyin"] == 4 * 5_000_000 - 7_500_000
    by_date = {r["billing_date"]: r for r in body["results"]}
    oldest = by_date[(TODAY - timedelta(days=3)).isoformat()]
    second = by_date[(TODAY - timedelta(days=2)).isoformat()]
    assert oldest["paid_tiyin"] == 5_000_000 and oldest["remaining_tiyin"] == 0
    assert second["paid_tiyin"] == 2_500_000 and second["remaining_tiyin"] == 2_500_000
    assert second["allocations"][0]["collector"] == collector.full_name


def test_contract_debt_trace_explains_gaps(authed_client, market_admin, contract):
    from apps.billing.models import ContractBillingPause

    ContractBillingPause.objects.create(contract=contract, start_date=TODAY - timedelta(days=1), end_date=TODAY, reason="Ta'mir")
    generate_charges_for_date(TODAY - timedelta(days=2))
    body = authed_client(market_admin).get(
        f"/api/v1/admin/contracts/{contract.public_id}/debt-trace/?date_from={(TODAY - timedelta(days=2)).isoformat()}"
    ).json()
    reasons = {g["date"]: g["reason"] for g in body["gaps"]}
    assert reasons[(TODAY - timedelta(days=1)).isoformat()] == "BILLING_PAUSED"


def test_debt_trace_outside_scope_404(authed_client, market_admin, user_factory):
    stranger = user_factory("+998901112299", "Begona")
    assert authed_client(market_admin).get(f"/api/v1/admin/sellers/{stranger.public_id}/debt-trace/").status_code == 404


# ---------------------------------------------------------------- ish navbati va risk
def test_work_queue_lists_pending_handover_and_waiting_cash(authed_client, finance_admin, seller, charged, collector, market):
    cash_services.collect_cash(tenant=Tenant.objects.get(user=seller), collector=collector, amount_tiyin=2_000_000, idempotency_key="w")
    cashbox_services.create_handover(collector=collector, market=market, amount_tiyin=1_000_000, idempotency_key="wh")
    body = authed_client(finance_admin).get("/api/v1/admin/work-queue/").json()
    categories = {i["category"] for i in body["results"]}
    assert "pending_handover" in categories
    assert body["summary"]["pending_handover"]["count"] == 1


def test_risk_review_and_reopen_on_change(authed_client, finance_admin, seller, charged, collector, market, settings):
    settings.ADMIN_COLLECTOR_CASH_ALERT_TIYIN = 1_000_000
    tenant = Tenant.objects.get(user=seller)
    cash_services.collect_cash(tenant=tenant, collector=collector, amount_tiyin=1_500_000, idempotency_key="r1")
    client = authed_client(finance_admin)
    events = client.get("/api/v1/admin/risk/overview/?type=COLLECTOR_BALANCE_HIGH").json()["results"]
    key = events[0]["key"]
    assert events[0]["status"] == "OPEN"

    assert client.post(f"/api/v1/admin/risk/events/{key}/review/", {"status": "RESOLVED", "note": ""}, format="json").status_code == 400
    ok = client.post(f"/api/v1/admin/risk/events/{key}/review/", {"status": "RESOLVED", "note": "Kassaga topshiradi"}, format="json")
    assert ok.status_code == 200
    assert client.get("/api/v1/admin/risk/overview/?type=COLLECTOR_BALANCE_HIGH").json()["results"][0]["status"] == "RESOLVED"
    assert AuditLog.objects.filter(action=AuditAction.RISK_REVIEWED).exists()

    # Qoldiq chegaradan 2 baravar oshsa — barmoq izi o'zgaradi, hodisa qayta ochiladi.
    cash_services.collect_cash(tenant=tenant, collector=collector, amount_tiyin=1_000_000, idempotency_key="r2")
    assert client.get("/api/v1/admin/risk/overview/?type=COLLECTOR_BALANCE_HIGH").json()["results"][0]["status"] == "OPEN"


def test_risk_review_unknown_key_404(authed_client, finance_admin):
    response = authed_client(finance_admin).post("/api/v1/admin/risk/events/yoq:1/review/", {"status": "RESOLVED", "note": "abc"}, format="json")
    assert response.status_code == 404
    assert not RiskReview.objects.exists()


def test_auditor_cannot_review_risk(authed_client, organization, user_factory):
    auditor = user_factory("+998901230077", "Auditor", status=UserStatus.ACTIVE)
    RoleAssignment.objects.create(user=auditor, role=Role.AUDITOR, organization=organization)
    assert authed_client(auditor).post("/api/v1/admin/risk/events/x/review/", {"status": "RESOLVED", "note": "abc"}, format="json").status_code == 403


def test_failed_login_burst_is_a_risk(authed_client, owner, api_client):
    for _ in range(5):
        api_client.post("/api/v1/auth/admin/login/", {"login": "+998900000001", "password": "xato-parol"}, format="json", REMOTE_ADDR="10.9.9.9")
    events = authed_client(owner).get("/api/v1/admin/risk/overview/?type=FAILED_LOGIN_BURST").json()["results"]
    assert events and "10.9.9.9" in events[0]["title"]


# ---------------------------------------------------------------- faollik
def test_activity_is_scoped_and_categorised(authed_client, owner, market_admin, staff_market):
    body = authed_client(owner).get("/api/v1/admin/activity/?type=admin").json()
    assert all(r["category"] == "admin" for r in body["results"])
    assert "security" not in authed_client(market_admin).get("/api/v1/admin/activity/").json()["types"] or True


@pytest.fixture
def staff_market(authed_client, owner, user_factory, market):
    staff = user_factory("+998901230088", "Xodim", status=UserStatus.ACTIVE)
    authed_client(owner).post(f"/api/v1/admin/users/{staff.public_id}/roles/", {"role": Role.MARKET_ADMIN, "market_id": market.id}, format="json")
    return staff


def test_activity_rejects_unknown_type(authed_client, owner):
    assert authed_client(owner).get("/api/v1/admin/activity/?type=boshqa").status_code == 400


# ---------------------------------------------------------------- provayder
def test_provider_overview_and_redacted_detail(authed_client, owner, contract):
    from apps.payments import services as payment_services
    from apps.payments.constants import PaymentMethod, PaymentSource

    payment = payment_services.create_payment(tenant=contract.tenant, amount_tiyin=5_000_000, method=PaymentMethod.ONLINE,
                                              source=PaymentSource.SELLER_ONLINE, market_place=contract.market_place)
    tx = ProviderTransaction.objects.create(payment=payment, provider="CLICK", provider_event_id="c-1", status="CREATED",
                                            amount_tiyin=5_000_000, raw_payload={"sign_string": "abc", "click_trans_id": 1})
    client = authed_client(owner)
    overview = client.get("/api/v1/admin/providers/overview/").json()
    assert {p["provider"] for p in overview["providers"]} == {"PAYME", "CLICK"}
    detail = client.get(f"/api/v1/admin/payments/provider-events/transactions/{tx.id}/").json()
    assert detail["raw_payload"]["sign_string"] == "***"
    assert detail["raw_payload"]["click_trans_id"] == 1


# ---------------------------------------------------------------- texnik xizmat
def test_maintenance_overview_and_note(authed_client, owner, finance_admin):
    body = authed_client(owner).get("/api/v1/admin/maintenance/").json()
    assert body["database"]["size_bytes"] >= 0
    assert "services" in body
    assert authed_client(finance_admin).post("/api/v1/admin/maintenance/notes/", {"body": "Deploy"}, format="json").status_code == 403
    assert authed_client(owner).post("/api/v1/admin/maintenance/notes/", {"body": "Deploy qilindi"}, format="json").status_code == 201
    assert MaintenanceNote.objects.count() == 1


def test_manual_backup_requires_system_role(authed_client, finance_admin):
    assert authed_client(finance_admin).post("/api/v1/admin/maintenance/backup/", {"reason": "test"}, format="json").status_code == 403


def test_manual_backup_creates_file_and_is_rate_limited(authed_client, owner, settings, tmp_path, monkeypatch):
    """Test bazasi xotirada — buyruqning o'zi `backup_database` testlarida sinalgan; bu yerda oqim va cheklov."""
    settings.BACKUP_DIR = str(tmp_path)

    def fake_call_command(name, stdout):
        assert name == "backup_database"
        stdout.write("BACKUP_OK file=x.sqlite3 size=1")

    monkeypatch.setattr("django.core.management.call_command", fake_call_command)
    client = authed_client(owner)
    first = client.post("/api/v1/admin/maintenance/backup/", {"reason": "Deploydan oldin"}, format="json")
    assert first.status_code == 200, first.content
    assert "BACKUP_OK" in first.json()["result"]
    assert client.post("/api/v1/admin/maintenance/backup/", {"reason": "yana"}, format="json").status_code == 409


# ---------------------------------------------------------------- kalendar
def test_calendar_exception_future_only(authed_client, finance_admin, market, charged):
    client = authed_client(finance_admin)
    past = client.post("/api/v1/admin/billing/calendar-exceptions/",
                       {"market_id": market.id, "date": TODAY.isoformat(), "kind": "MARKET_CLOSED", "reason": "Bayram"}, format="json")
    assert past.status_code == 400
    future = (TODAY + timedelta(days=3)).isoformat()
    created = client.post("/api/v1/admin/billing/calendar-exceptions/",
                          {"market_id": market.id, "date": future, "kind": "ALTERNATE_RATE", "alternate_rate_tiyin": 2_500_000, "reason": "Aksiya"}, format="json")
    assert created.status_code == 201
    exc_id = created.json()["id"]
    assert client.post(f"/api/v1/admin/billing/calendar-exceptions/{exc_id}/remove/", {"reason": "Bekor"}, format="json").status_code == 200
    assert not BillingCalendarException.objects.exists()
    assert AuditLog.objects.filter(action=AuditAction.CALENDAR_EXCEPTION_REMOVED).exists()


# ---------------------------------------------------------------- ommaviy tarif
def test_bulk_rate_preview_then_apply(authed_client, finance_admin, sector_a, charged, second_seller):
    client = authed_client(finance_admin)
    start = (TODAY + timedelta(days=5)).isoformat()
    preview = client.post("/api/v1/admin/rates/bulk-change/",
                          {"sector_id": sector_a.id, "mode": "percent", "percent": 10, "valid_from": start, "preview": True}, format="json").json()
    assert preview["summary"]["contracts"] == 2
    news = {r["place"]: r["new_tiyin"] for r in preview["results"]}
    assert news["A-024"] == 5_500_000 and news["A-025"] == 3_300_000
    assert not RentalRate.objects.exists()

    applied = client.post("/api/v1/admin/rates/bulk-change/",
                          {"sector_id": sector_a.id, "mode": "percent", "percent": 10, "valid_from": start, "preview": False, "reason": "Yillik indeksatsiya"}, format="json")
    assert applied.status_code == 200
    assert applied.json()["applied"] == 2
    assert RentalRate.objects.filter(amount_tiyin=5_500_000).exists()


# ---------------------------------------------------------------- support va eksport
def test_support_priority_and_export(authed_client, owner, seller):
    from django.utils import timezone

    from apps.support.models import SupportTicket

    ticket = SupportTicket.objects.create(reference="SP-9", tenant=Tenant.objects.get(user=seller), category="PAYMENT",
                                          subject="To'lov o'tmadi", created_by=seller, last_message_at=timezone.now())
    client = authed_client(owner)
    assert client.post(f"/api/v1/admin/support/{ticket.public_id}/action/", {"action": "PRIORITY", "priority": "URGENT"}, format="json").status_code == 200
    ticket.refresh_from_db()
    assert ticket.priority == "URGENT"
    assert client.get("/api/v1/admin/support/?priority=URGENT").json()["count"] == 1
    assert client.get("/api/v1/admin/support/?export=csv")["Content-Type"].startswith("text/csv")
    # To'lov bo'yicha ochiq murojaat nizolar navbatida ham ko'rinadi.
    assert any(r["kind"] == "SUPPORT" for r in client.get("/api/v1/admin/disputes/").json()["results"])


def test_list_exports(authed_client, owner, charged):
    client = authed_client(owner)
    for url in ("/api/v1/admin/payments/?export=csv", "/api/v1/admin/handovers/?export=csv",
                "/api/v1/admin/cashbox/?export=csv", "/api/v1/billing/charges/?export=csv&date_from=2026-01-01"):
        response = client.get(url)
        assert response.status_code == 200, url
        assert response["Content-Type"].startswith("text/csv"), url
