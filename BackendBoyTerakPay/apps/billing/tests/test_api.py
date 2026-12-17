"""
Billing API: ruxsatlar, qamrov va sahifalash.

Asosiy tekshiruv — tugma yoki marshrutning mavjudligi vakolat EMAS.
Har bir so'rovda ruxsat bazadan qayta hisoblanadi.
"""

from datetime import date, timedelta

import pytest

from apps.billing.models import DailyCharge
from apps.billing.services import generate_charges_for_date
from apps.roles.models import RoleAssignment, RoleAssignmentStatus

pytestmark = pytest.mark.django_db

DAY = date(2026, 6, 15)


def generate_days(count: int, ending: date = DAY):
    for offset in range(count - 1, -1, -1):
        generate_charges_for_date(ending - timedelta(days=offset))


# ---------------------------------------------------------------- ruxsatlar
def test_anonymous_is_rejected(api_client, contract):
    response = api_client.get("/api/v1/billing/charges/today/")
    assert response.status_code in (401, 403)


def test_seller_cannot_read_billing_list(authed_client, seller, contract):
    """SELLER da billing.view ruxsati yo'q — u faqat o'z panelini ko'radi."""
    response = authed_client(seller).get("/api/v1/billing/charges/today/")

    assert response.status_code == 403
    assert response.json()["error"]["code"] == "permission_denied"


def test_finance_admin_can_read_charges(authed_client, finance_admin, contract):
    generate_charges_for_date(DAY)

    response = authed_client(finance_admin).get(f"/api/v1/billing/charges/?date={DAY}")

    assert response.status_code == 200
    assert response.json()["count"] == 1


def test_market_admin_cannot_create_manual_charge(authed_client, market_admin, contract):
    """4-talab: qo'lda hisoblanma faqat FINANCE_ADMIN va SUPER_ADMIN uchun."""
    response = authed_client(market_admin).post(
        "/api/v1/billing/charges/manual/",
        {
            "contract_public_id": str(contract.public_id),
            "billing_date": str(DAY),
            "reason": "Sinov",
        },
        format="json",
    )

    assert response.status_code == 403


def test_finance_admin_can_create_manual_charge(authed_client, finance_admin, contract):
    response = authed_client(finance_admin).post(
        "/api/v1/billing/charges/manual/",
        {
            "contract_public_id": str(contract.public_id),
            "billing_date": str(DAY),
            "reason": "Scheduler ishlamagan kun",
        },
        format="json",
    )

    assert response.status_code == 201
    assert response.json()["payable_amount_tiyin"] == 5_000_000
    assert DailyCharge.objects.count() == 1


def test_manual_charge_without_reason_is_rejected(authed_client, finance_admin, contract):
    response = authed_client(finance_admin).post(
        "/api/v1/billing/charges/manual/",
        {
            "contract_public_id": str(contract.public_id),
            "billing_date": str(DAY),
            "reason": "",
        },
        format="json",
    )

    assert response.status_code == 400
    assert response.json()["error"]["code"] == "validation_error"


def test_cancel_requires_reason_via_api(authed_client, finance_admin, contract):
    generate_charges_for_date(DAY)
    charge = DailyCharge.objects.get()

    response = authed_client(finance_admin).post(
        f"/api/v1/billing/charges/{charge.public_id}/cancel/", {}, format="json"
    )

    assert response.status_code == 400


def test_cancel_via_api_keeps_record(authed_client, finance_admin, contract):
    generate_charges_for_date(DAY)
    charge = DailyCharge.objects.get()

    response = authed_client(finance_admin).post(
        f"/api/v1/billing/charges/{charge.public_id}/cancel/",
        {"reason": "Xato stavka"},
        format="json",
    )

    assert response.status_code == 200
    assert response.json()["status"] == "CANCELLED"
    assert DailyCharge.objects.count() == 1


def test_revoked_role_loses_access_immediately(authed_client, finance_admin, contract):
    """
    24-bo'lim: rol bekor qilinsa, MAVJUD token ham darhol kuchsiz bo'ladi.

    Token o'zgarmaydi — rol har so'rovda bazadan qayta o'qilgani uchun
    keyingi so'rov 403 oladi.
    """
    client = authed_client(finance_admin)
    assert client.get("/api/v1/billing/charges/today/").status_code == 200

    RoleAssignment.objects.filter(user=finance_admin).update(
        status=RoleAssignmentStatus.REVOKED
    )

    assert client.get("/api/v1/billing/charges/today/").status_code == 403


def test_suspended_user_loses_access_immediately(authed_client, finance_admin, contract):
    from apps.users.constants import UserStatus

    client = authed_client(finance_admin)
    assert client.get("/api/v1/billing/charges/today/").status_code == 200

    finance_admin.status = UserStatus.SUSPENDED
    finance_admin.save(update_fields=["status"])

    assert client.get("/api/v1/billing/charges/today/").status_code == 403


# ---------------------------------------------------------------- sahifalash
def test_charge_list_is_paginated(authed_client, finance_admin, contract):
    generate_days(60)

    response = authed_client(finance_admin).get("/api/v1/billing/charges/")
    body = response.json()

    assert body["count"] == 60
    assert len(body["results"]) == 25  # sukut sahifa hajmi
    assert body["next"] is not None


def test_page_size_is_capped(authed_client, finance_admin, contract):
    generate_days(60)

    response = authed_client(finance_admin).get(
        "/api/v1/billing/charges/?page_size=10000"
    )

    assert len(response.json()["results"]) <= 200  # max_page_size


def test_unpaid_list_is_paginated(authed_client, finance_admin, contract):
    generate_days(30)

    body = authed_client(finance_admin).get("/api/v1/billing/charges/unpaid/").json()

    assert body["count"] == 30
    assert len(body["results"]) == 25


# ---------------------------------------------------------------- qarz
def test_debt_endpoint_returns_split(authed_client, finance_admin, contract):
    generate_days(3)

    body = authed_client(finance_admin).get(
        f"/api/v1/billing/debt/{contract.tenant_id}/?as_of={DAY}"
    ).json()

    assert body["today_due_tiyin"] == 5_000_000
    assert body["previous_debt_tiyin"] == 10_000_000
    assert body["total_due_tiyin"] == 15_000_000
    assert body["unpaid_charge_count"] == 3


def test_debtors_endpoint(authed_client, finance_admin, contract, second_seller):
    generate_days(2)

    body = authed_client(finance_admin).get(
        f"/api/v1/billing/debtors/?as_of={DAY}"
    ).json()

    assert body["count"] == 2
    assert body["results"][0]["outstanding_tiyin"] == 10_000_000


# ---------------------------------------------------------------- salomatlik
def test_health_endpoint_requires_permission(authed_client, seller, contract):
    assert authed_client(seller).get("/api/v1/billing/health/").status_code == 403


def test_health_endpoint_for_market_admin(authed_client, market_admin, contract):
    generate_charges_for_date(DAY)

    body = authed_client(market_admin).get(
        f"/api/v1/billing/health/?as_of={DAY}"
    ).json()

    assert body["today_generated_charges"] == 1
    assert body["healthy"] is True


# ---------------------------------------------------------------- qamrov
def test_market_admin_sees_only_own_market(
    authed_client, market_admin, contract, organization
):
    """
    Boshqa bozordagi hisoblanmalar ko'rinmasligi kerak.

    Bu URL parametri bilan emas, rol qamrovi bilan cheklanadi.
    """
    from apps.contracts.models import RentalContract
    from apps.markets.models import Market
    from apps.sectors.models import Sector
    from apps.shops.models import MarketPlace
    from apps.tenants.models import Tenant
    from apps.users.models import User

    other_market = Market.objects.create(
        organization=organization, name="Boshqa bozor", code="OTH"
    )
    other_sector = Sector.objects.create(market=other_market, name="C", code="C")
    other_place = MarketPlace.objects.create(sector=other_sector, code="C-001")
    other_user = User.objects.create_user(phone="+998901236666", full_name="Begona")
    other_tenant = Tenant.objects.create(user=other_user, market=other_market)
    RentalContract.objects.create(
        tenant=other_tenant, market_place=other_place,
        daily_rate=1_000_000, start_date=date(2026, 1, 1),
    )
    generate_charges_for_date(DAY)
    assert DailyCharge.objects.count() == 2

    body = authed_client(market_admin).get(f"/api/v1/billing/charges/?date={DAY}").json()

    assert body["count"] == 1
    assert body["results"][0]["market_place_code"] == "A-024"


def test_invalid_date_format_returns_clean_error(authed_client, finance_admin):
    response = authed_client(finance_admin).get("/api/v1/billing/charges/?date=31-08-2026")

    assert response.status_code == 400
    body = response.json()["error"]
    assert body["code"] == "validation_error"
    assert "request_id" in body
