"""
2026-09-23 xavfsizlik auditi — Medium/Low tuzatishlar regressiyasi.

Har bir test bitta topilmani yopadi (ADMIN_SECURITY_AND_CONTROL_AUDIT.md).
"""

from decimal import Decimal

import pytest

from apps.audit import services as audit
from apps.audit.constants import AuditAction
from apps.audit.models import AuditLog
from apps.markets.models import Market
from apps.notifications import services as notifications
from apps.notifications.constants import NotificationKind
from apps.notifications.models import Notification
from apps.reports.analytics_views import csv_safe
from apps.roles.constants import Role
from apps.roles.models import RoleAssignment
from apps.sectors.models import Sector
from apps.shops.models import MarketPlace
from apps.tenants.models import Tenant
from apps.users.constants import UserStatus
from conftest import make_user
from core.exceptions import ValidationError
from core.money import MAX_AMOUNT_TIYIN, require_tiyin

pytestmark = pytest.mark.django_db


@pytest.fixture
def market_b(organization):
    return Market.objects.create(organization=organization, name="Ikkinchi bozor", code="IB")


@pytest.fixture
def foreign_seller(market_b):
    sector = Sector.objects.create(market=market_b, name="X", code="X")
    MarketPlace.objects.create(sector=sector, code="X-001")
    user = make_user("+998901115001", "Begona sotuvchi", status=UserStatus.ACTIVE)
    Tenant.objects.create(user=user, market=market_b)
    RoleAssignment.objects.create(user=user, role=Role.SELLER)
    return user


@pytest.fixture
def sector_manager(sector_a):
    user = make_user("+998901115002", "Sektor boshlig'i", status=UserStatus.ACTIVE)
    RoleAssignment.objects.create(user=user, role=Role.SECTOR_MANAGER, sector=sector_a)
    return user


@pytest.fixture
def auditor(organization):
    user = make_user("+998901115003", "Auditor", status=UserStatus.ACTIVE)
    RoleAssignment.objects.create(user=user, role=Role.AUDITOR, organization=organization)
    return user


# ---------------------------------------------------------------- summa validatsiyasi
@pytest.mark.parametrize("bad", [True, 12.9, "1e3", "12.5", None, [], "١٢٣"])
def test_require_tiyin_rejects_non_integers(bad):
    with pytest.raises(ValidationError):
        require_tiyin(bad)


def test_require_tiyin_bounds():
    assert require_tiyin("500") == 500
    assert require_tiyin(-5, allow_negative=True) == -5
    with pytest.raises(ValidationError):
        require_tiyin(0)
    with pytest.raises(ValidationError):
        require_tiyin(-5)
    with pytest.raises(ValidationError):
        require_tiyin(MAX_AMOUNT_TIYIN + 1)


def test_huge_cash_declaration_amount_is_400_not_500(miniapp_client, seller, collector, contract):
    response = miniapp_client(seller).post(
        "/api/v1/seller/cash-declarations/",
        {"amount_tiyin": 10**20, "idempotency_key": "huge-1"},
        format="json",
    )
    assert response.status_code == 400


def test_cashbox_adjustment_rejects_float_and_bool(authed_client, market, organization):
    owner = make_user("+998901115004", "Egasi", status=UserStatus.ACTIVE)
    RoleAssignment.objects.create(user=owner, role=Role.OWNER, organization=organization)
    client = authed_client(owner)
    for bad in (12.9, True, 10**20):
        response = client.post("/api/v1/admin/cashbox/adjustments/", {
            "market_id": market.id, "confirmation": market.code, "amount_tiyin": bad,
            "reason": "sinov", "idempotency_key": f"adj-{bad}",
        }, format="json")
        assert response.status_code == 400, (bad, response.json())


# ---------------------------------------------------------------- 500 o'rniga 400
def test_non_numeric_filter_is_400_not_500(authed_client, finance_admin):
    response = authed_client(finance_admin).get("/api/v1/admin/payments/?market=abc")
    assert response.status_code in (200, 400)
    response = authed_client(finance_admin).get("/api/v1/billing/debtors/?limit=-5")
    assert response.status_code == 200
    response = authed_client(finance_admin).get("/api/v1/billing/debtors/?market_id=abc")
    assert response.status_code == 400
    assert "Traceback" not in response.content.decode()


# ---------------------------------------------------------------- CSV
def test_csv_safe_keeps_numbers_and_neutralizes_text():
    assert csv_safe(-50000) == "-50000"
    assert csv_safe(Decimal("-1.5")) == "-1.5"
    assert csv_safe("=HYPERLINK(\"x\")") == "'=HYPERLINK(\"x\")"
    assert csv_safe("-2+3") == "'-2+3"
    assert csv_safe("@SUM(A1)") == "'@SUM(A1)"
    assert csv_safe(None) == ""


# ---------------------------------------------------------------- audit append-only
def test_audit_log_bulk_update_and_delete_are_blocked():
    audit.record(AuditAction.ADMIN_LOGIN_OK, entity_type="User", entity_id=1)
    with pytest.raises(RuntimeError):
        AuditLog.objects.all().delete()
    with pytest.raises(RuntimeError):
        AuditLog.objects.all().update(action="X")
    assert AuditLog.objects.count() == 1


# ---------------------------------------------------------------- qamrov (IDOR)
def test_notification_queue_hides_foreign_recipients(authed_client, market_admin, foreign_seller, seller):
    notifications.notify(recipient=foreign_seller, kind=NotificationKind.CASH, title="x",
                         dedupe_key="foreign-1")
    notifications.notify(recipient=seller, kind=NotificationKind.CASH, title="y",
                         dedupe_key="own-1")
    rows = authed_client(market_admin).get("/api/v1/admin/notifications/queue/").json()["results"]
    names = {row["recipient"] for row in rows}
    assert "Begona sotuvchi" not in names


def test_notification_retry_requires_write_permission_and_scope(
    authed_client, auditor, market_admin, foreign_seller
):
    item = notifications.notify(recipient=foreign_seller, kind=NotificationKind.CASH,
                                title="x", dedupe_key="foreign-2")
    Notification.objects.filter(pk=item.pk).update(telegram_status="DEAD")
    # AUDITOR — faqat o'qish roli: mutatsiya 403.
    assert authed_client(auditor).post(
        f"/api/v1/admin/notifications/{item.public_id}/retry/"
    ).status_code == 403
    # Bozor admini — qamrovdan tashqari qabul qiluvchi: 404.
    assert authed_client(market_admin).post(
        f"/api/v1/admin/notifications/{item.public_id}/retry/"
    ).status_code == 404


def test_security_overview_is_scoped_for_market_admin(authed_client, market_admin, organization):
    audit.record(
        AuditAction.ADMIN_LOGIN_FAILED, entity_type="AdminLogin",
        metadata={"login_masked": "***"}, ip_address="203.0.113.9",
    )
    body = authed_client(market_admin).get("/api/v1/admin/security/overview/").json()
    assert body["failed_logins"] == []
    assert body["failed_login_by_ip"] == []
    assert body["rejected_webhooks"] == []


def test_billing_health_is_scoped_to_sectors(authed_client, market_admin, contract, foreign_seller):
    body = authed_client(market_admin).get("/api/v1/billing/health/").json()
    codes = {row["market_place_code"] for row in body["missing_charges"]}
    assert "X-001" not in codes


def test_sector_manager_cannot_read_other_sector_tenant_debt(
    authed_client, sector_manager, second_seller, seller, sector_b, other_place
):
    # second_seller joyi A sektorda; B sektordagi ijarachini yaratamiz.
    place_b = MarketPlace.objects.create(sector=sector_b, code="B-001")
    b_user = make_user("+998901115009", "B sotuvchi")
    b_tenant = Tenant.objects.create(user=b_user, market=sector_b.market)
    from datetime import date

    from apps.contracts.models import RentalContract

    RentalContract.objects.create(tenant=b_tenant, market_place=place_b, daily_rate=100_000,
                                  start_date=date(2026, 1, 1))
    client = authed_client(sector_manager)
    assert client.get(f"/api/v1/billing/debt/{b_tenant.id}/").status_code == 404
    own = seller.tenants.get()
    assert client.get(f"/api/v1/billing/debt/{own.id}/").status_code == 200


def test_contract_catalog_masks_phone_without_user_view(authed_client, cashier, contract):
    rows = authed_client(cashier).get("/api/v1/admin/contracts/").json()["results"]
    assert rows, "kassir o'z bozoridagi shartnomalarni ko'rishi kerak"
    assert all("*" in (row["tenant_phone"] or "*") for row in rows)


def test_manual_charge_cannot_replace_charge_of_another_contract(
    authed_client, finance_admin, contract, second_seller
):
    from datetime import date

    from apps.billing.models import DailyCharge
    from apps.contracts.models import RentalContract

    other = RentalContract.objects.get(tenant__user=second_seller)
    foreign = DailyCharge.objects.create(
        contract=other, tenant=other.tenant, market_place=other.market_place,
        market_place_code_snapshot=other.market_place.code, billing_date=date(2026, 8, 1),
        rate_snapshot_tiyin=3_000_000, original_amount_tiyin=3_000_000,
        discount_amount_tiyin=0, payable_amount_tiyin=3_000_000,
    )
    response = authed_client(finance_admin).post("/api/v1/billing/charges/manual/", {
        "contract_public_id": str(contract.public_id), "billing_date": "2026-08-02",
        "reason": "sinov", "replaces_public_id": str(foreign.public_id),
    }, format="json")
    assert response.status_code == 404
