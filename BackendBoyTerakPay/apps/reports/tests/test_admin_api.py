"""Admin panel API: dashboard, foydalanuvchi boshqaruvi, qamrov, audit."""

from datetime import date

import pytest

from apps.audit.constants import AuditAction
from apps.audit.models import AuditLog
from apps.billing.services import generate_charges_for_date
from apps.contracts.models import ContractStatus, RentalContract
from apps.roles.constants import Role
from apps.roles.models import RoleAssignment
from apps.users.constants import TelegramLinkStatus, UserStatus
from apps.users.models import User
from core.dates import business_today

pytestmark = pytest.mark.django_db

DAY = date(2026, 6, 15)


@pytest.fixture
def owner(db, organization, user_factory):
    user = user_factory("+998901230009", "Egasi", status=UserStatus.ACTIVE)
    RoleAssignment.objects.create(user=user, role=Role.OWNER, organization=organization)
    return user


# ---------------------------------------------------------------- dashboard
def test_dashboard_requires_permission(authed_client, seller):
    assert authed_client(seller).get("/api/v1/admin/dashboard/").status_code == 403


def test_dashboard_reports_today_totals(authed_client, finance_admin, contract):
    generate_charges_for_date(DAY)

    body = authed_client(finance_admin).get(
        f"/api/v1/admin/dashboard/?as_of={DAY}"
    ).json()

    assert body["today"]["expected_tiyin"] == 5_000_000
    assert body["today"]["collected_tiyin"] == 0
    assert body["today"]["outstanding_tiyin"] == 5_000_000
    assert body["today"]["charge_count"] == 1
    assert body["today"]["collection_rate"] == 0.0


def test_dashboard_reports_real_payment_data(authed_client, finance_admin, contract):
    """To'lov bo'lmagan kunda barcha raqamlar nol — soxta ma'lumot yo'q."""
    body = authed_client(finance_admin).get("/api/v1/admin/dashboard/").json()

    assert body["payment_methods"]["today_cash_tiyin"] == 0
    assert body["cash_chain"]["collector_cash_in_hand_tiyin"] == 0
    assert body["cash_chain"]["collectors"] == []


def test_dashboard_shows_collector_cash_chain(
    authed_client, finance_admin, contract, collector, seller, place_a024
):
    """
    69-bo'lim: pattachining har bir muhim amali admin panelidan ko'rinadi.

    Naqd qabul qilindi → adminda «pattachi qo'lida qancha pul bor» darhol
    ko'rinishi kerak, chunki bu javobgarlik ostidagi haqiqiy pul.
    """
    from apps.cash import services as cash_services
    from apps.tenants.models import Tenant

    generate_charges_for_date(business_today())
    cash_services.collect_cash(
        tenant=Tenant.objects.get(user=seller),
        collector=collector,
        amount_tiyin=5_000_000,
        market_place=place_a024,
    )

    body = authed_client(finance_admin).get("/api/v1/admin/dashboard/").json()

    assert body["payment_methods"]["today_cash_tiyin"] == 5_000_000
    assert body["payment_methods"]["received_cash_tiyin"] == 5_000_000
    chain = body["cash_chain"]
    assert chain["collector_cash_in_hand_tiyin"] == 5_000_000
    assert chain["collectors"][0]["full_name"] == "Javlon Karimov"
    assert chain["collectors"][0]["in_hand_tiyin"] == 5_000_000


def test_dashboard_sector_breakdown(authed_client, finance_admin, contract, second_seller):
    generate_charges_for_date(DAY)

    body = authed_client(finance_admin).get(
        f"/api/v1/admin/dashboard/?as_of={DAY}"
    ).json()

    assert len(body["sectors"]) == 1
    assert body["sectors"][0]["market_place__sector__code"] == "A"
    assert body["sectors"][0]["expected_tiyin"] == 8_000_000


def test_dashboard_trend_has_no_gaps(authed_client, finance_admin, contract):
    generate_charges_for_date(DAY)

    body = authed_client(finance_admin).get(
        f"/api/v1/admin/dashboard/?as_of={DAY}"
    ).json()

    # Hisoblanmasi yo'q kunlar ham qatorda bo'lishi kerak — grafik teshik
    # qolmasligi uchun.
    assert len(body["trend"]) == 7
    assert body["trend"][-1]["date"] == DAY.isoformat()
    assert body["trend"][-1]["expected_tiyin"] == 5_000_000
    assert body["trend"][0]["expected_tiyin"] == 0


def test_dashboard_people_summary(authed_client, finance_admin, contract, collector):
    body = authed_client(finance_admin).get("/api/v1/admin/dashboard/").json()

    assert body["people"]["sellers"] >= 1
    assert body["people"]["collectors"] >= 1
    assert body["people"]["awaiting_telegram"] >= 1


# ---------------------------------------------------------------- foydalanuvchilar
def test_user_list_search_by_phone(authed_client, finance_admin, seller):
    body = authed_client(finance_admin).get(
        "/api/v1/admin/users/?search=901234567"
    ).json()

    assert body["count"] == 1
    assert body["results"][0]["full_name"] == "Ali Valiyev"


def test_user_list_search_by_shop_code(authed_client, finance_admin, contract):
    body = authed_client(finance_admin).get("/api/v1/admin/users/?search=A-024").json()

    assert body["count"] == 1
    assert body["results"][0]["places"] == ["A-024"]


def test_user_list_includes_roles_and_places(authed_client, finance_admin, contract):
    body = authed_client(finance_admin).get("/api/v1/admin/users/?search=Ali").json()
    row = body["results"][0]

    assert row["roles"] == ["SELLER"]
    assert row["places"] == ["A-024"]
    assert row["telegram_link_status"] == TelegramLinkStatus.UNLINKED


def test_user_list_is_paginated(authed_client, owner, user_factory):
    """OWNER hammani ko'radi — sahifalash shu yerda tekshiriladi."""
    for i in range(40):
        user_factory(f"+99890100{i:04d}", f"Foydalanuvchi {i}")

    body = authed_client(owner).get("/api/v1/admin/users/").json()

    assert body["count"] >= 40
    assert len(body["results"]) == 25
    assert body["next"] is not None


def test_scoped_admin_does_not_see_unrelated_users(
    authed_client, finance_admin, user_factory
):
    """
    Bozor darajasidagi admin qamroviga kirmagan hisoblarni KO'RMAYDI.

    Rolsiz yoki boshqa bozordagi foydalanuvchi ro'yxatga tushmaydi — bu
    qamrov filtri to'g'ri ishlayotganining isboti.
    """
    for i in range(5):
        user_factory(f"+99890100{i:04d}", f"Rolsiz {i}")

    body = authed_client(finance_admin).get("/api/v1/admin/users/").json()
    names = [r["full_name"] for r in body["results"]]

    assert not any(n.startswith("Rolsiz") for n in names)


def test_user_list_filters_by_telegram_status(authed_client, finance_admin, seller):
    body = authed_client(finance_admin).get(
        "/api/v1/admin/users/?telegram=unlinked"
    ).json()

    assert all(r["telegram_link_status"] != "LINKED" for r in body["results"])


# ---------------------------------------------------------------- sotuvchi yaratish
def test_create_seller_builds_the_whole_chain(authed_client, owner, sector_a, other_place):
    response = authed_client(owner).post(
        "/api/v1/admin/sellers/",
        {
            "full_name": "Yangi Sotuvchi",
            "phone": "90 555 44 33",
            "market_place_id": other_place.id,
            "daily_rate_tiyin": 4_500_000,
            "start_date": str(DAY),
        },
        format="json",
    )

    assert response.status_code == 201
    user = User.objects.get(phone_normalized="+998905554433")
    assert user.status == UserStatus.INVITED  # Telegram hali ulanmagan
    assert user.tenants.count() == 1
    contract = RentalContract.objects.get(tenant__user=user)
    assert contract.daily_rate == 4_500_000
    assert contract.market_place_id == other_place.id
    assert RoleAssignment.objects.active().filter(user=user, role=Role.SELLER).exists()
    assert AuditLog.objects.filter(action=AuditAction.SELLER_CREATED).exists()


def test_create_seller_rejects_occupied_place(authed_client, owner, contract):
    """Band savdo joyiga ikkinchi shartnoma ochilmaydi."""
    response = authed_client(owner).post(
        "/api/v1/admin/sellers/",
        {
            "full_name": "Ikkinchi",
            "phone": "+998905554400",
            "market_place_id": contract.market_place_id,
            "daily_rate_tiyin": 4_000_000,
            "start_date": str(DAY),
        },
        format="json",
    )

    assert response.status_code == 409
    assert "band" in response.json()["error"]["message"].lower()


def test_create_seller_rolls_back_on_failure(authed_client, owner, contract):
    """Xato bo'lsa yarim yaratilgan foydalanuvchi qolmasligi kerak."""
    before = User.objects.count()

    authed_client(owner).post(
        "/api/v1/admin/sellers/",
        {
            "full_name": "Ikkinchi", "phone": "+998905554400",
            "market_place_id": contract.market_place_id,
            "daily_rate_tiyin": 4_000_000, "start_date": str(DAY),
        },
        format="json",
    )

    assert User.objects.count() == before


def test_create_seller_rejects_invalid_phone(authed_client, owner, other_place):
    response = authed_client(owner).post(
        "/api/v1/admin/sellers/",
        {
            "full_name": "Test", "phone": "123",
            "market_place_id": other_place.id,
            "daily_rate_tiyin": 4_000_000, "start_date": str(DAY),
        },
        format="json",
    )
    assert response.status_code == 400


def test_market_admin_cannot_create_users_without_permission(
    authed_client, collector, other_place
):
    assert authed_client(collector).post(
        "/api/v1/admin/sellers/", {}, format="json"
    ).status_code == 403


# ---------------------------------------------------------------- pattachi
def test_create_collector_assigns_sectors(authed_client, owner, market, sector_a, sector_b):
    response = authed_client(owner).post(
        "/api/v1/admin/collectors/",
        {
            "full_name": "Yangi Pattachi",
            "phone": "+998907771122",
            "market_id": market.id,
            "sector_ids": [sector_a.id, sector_b.id],
        },
        format="json",
    )

    assert response.status_code == 201
    user = User.objects.get(phone_normalized="+998907771122")
    assert user.collector_assignments.count() == 2
    assert RoleAssignment.objects.active().filter(user=user, role=Role.COLLECTOR).count() == 2
    assert AuditLog.objects.filter(action=AuditAction.COLLECTOR_CREATED).exists()


def test_create_collector_rejects_foreign_sector(authed_client, owner, market, organization):
    from apps.markets.models import Market
    from apps.sectors.models import Sector

    other_market = Market.objects.create(
        organization=organization, name="Boshqa", code="OTH"
    )
    foreign = Sector.objects.create(market=other_market, name="X", code="X")

    response = authed_client(owner).post(
        "/api/v1/admin/collectors/",
        {
            "full_name": "Test", "phone": "+998907771133",
            "market_id": market.id, "sector_ids": [foreign.id],
        },
        format="json",
    )

    assert response.status_code == 400


# ---------------------------------------------------------------- amallar
def test_suspend_requires_reason(authed_client, owner, seller):
    assert authed_client(owner).post(
        f"/api/v1/admin/users/{seller.public_id}/suspend/", {}, format="json"
    ).status_code == 400


def test_suspend_and_reactivate(authed_client, owner, seller):
    client = authed_client(owner)

    response = client.post(
        f"/api/v1/admin/users/{seller.public_id}/suspend/",
        {"reason": "Qoidabuzarlik"}, format="json",
    )
    assert response.status_code == 200
    seller.refresh_from_db()
    assert seller.status == UserStatus.SUSPENDED

    client.post(f"/api/v1/admin/users/{seller.public_id}/reactivate/", {}, format="json")
    seller.refresh_from_db()
    assert seller.status == UserStatus.INVITED  # Telegram ulanmagan


def test_cannot_suspend_yourself(authed_client, owner):
    response = authed_client(owner).post(
        f"/api/v1/admin/users/{owner.public_id}/suspend/",
        {"reason": "test"}, format="json",
    )
    assert response.status_code == 400


def test_telegram_unlink_via_api(authed_client, owner, seller):
    from apps.users import services

    services.link_telegram_by_contact(
        from_user_id=111111, contact_user_id=111111,
        contact_phone="+998901234567", telegram_profile={},
    )
    seller.refresh_from_db()
    assert seller.is_telegram_linked

    response = authed_client(owner).post(
        f"/api/v1/admin/users/{seller.public_id}/telegram-unlink/",
        {"reason": "Telefon almashtirdi"}, format="json",
    )

    assert response.status_code == 200
    seller.refresh_from_db()
    assert seller.telegram_link_status == TelegramLinkStatus.REVOKED
    assert AuditLog.objects.filter(action=AuditAction.TELEGRAM_UNLINKED).exists()


# ---------------------------------------------------------------- qamrov
def test_market_admin_sees_only_own_market_users(
    authed_client, market_admin, contract, organization
):
    from apps.markets.models import Market
    from apps.sectors.models import Sector
    from apps.shops.models import MarketPlace
    from apps.tenants.models import Tenant

    other_market = Market.objects.create(
        organization=organization, name="Boshqa", code="OTH"
    )
    other_sector = Sector.objects.create(market=other_market, name="C", code="C")
    other_place = MarketPlace.objects.create(sector=other_sector, code="C-001")
    outsider = User.objects.create_user(phone="+998906660000", full_name="Begona")
    tenant = Tenant.objects.create(user=outsider, market=other_market)
    RentalContract.objects.create(
        tenant=tenant, market_place=other_place,
        daily_rate=1_000_000, start_date=DAY, status=ContractStatus.ACTIVE,
    )
    RoleAssignment.objects.create(user=outsider, role=Role.SELLER)

    body = authed_client(market_admin).get("/api/v1/admin/users/").json()
    names = [r["full_name"] for r in body["results"]]

    assert "Ali Valiyev" in names
    assert "Begona" not in names


def test_owner_sees_all_markets(authed_client, owner, contract, second_seller):
    body = authed_client(owner).get("/api/v1/admin/users/").json()
    assert body["count"] >= 2


def test_structure_endpoint_lists_free_places(authed_client, owner, contract, other_place):
    body = authed_client(owner).get("/api/v1/admin/structure/").json()

    sector = body["markets"][0]["sectors"][0]
    codes = {p["code"]: p["is_occupied"] for p in sector["places"]}
    assert codes["A-024"] is True   # band
    assert codes["A-025"] is False  # bo'sh


# ---------------------------------------------------------------- audit
def test_audit_endpoint_requires_permission(authed_client, collector):
    assert authed_client(collector).get("/api/v1/admin/audit/").status_code == 403


def test_audit_endpoint_lists_and_filters(authed_client, owner, seller):
    from apps.users import services

    services.resolve_bot_start(telegram_user_id=999999)

    body = authed_client(owner).get("/api/v1/admin/audit/?action=BOT_START").json()

    assert body["count"] >= 1
    assert body["results"][0]["action"] == "BOT_START"


def test_audit_masks_phone_numbers(authed_client, owner, seller):
    from apps.users import services

    services.link_telegram_by_contact(
        from_user_id=111111, contact_user_id=111111,
        contact_phone="+998901234567", telegram_profile={},
    )

    body = authed_client(owner).get(
        "/api/v1/admin/audit/?action=CONTACT_RECEIVED"
    ).json()

    masked = body["results"][0]["metadata"]["phone_masked"]
    assert masked == "+99890*****67"
    assert "1234567" not in masked
