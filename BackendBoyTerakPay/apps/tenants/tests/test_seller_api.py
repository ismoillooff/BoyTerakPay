"""
Sotuvchi kabineti API.

Eng muhim qism — EGALIK. Sotuvchi boshqa sotuvchining ma'lumotiga
hech qanday yo'l bilan yeta olmasligi kerak (42-bo'lim, IDOR).
"""

from datetime import date, timedelta

import pytest

from apps.billing.services import generate_charges_for_date
from apps.contracts.models import ContractStatus, RentalContract
from apps.roles.constants import Role
from apps.roles.models import RoleAssignment
from apps.tenants.models import Tenant
from apps.users.constants import UserStatus
from apps.users.models import User
from core.dates import business_today

pytestmark = pytest.mark.django_db

# Dashboard va kalendar BUGUNGI biznes kuniga qaraydi, shuning uchun
# testlar ham qat'iy sanadan emas, `business_today()` dan boshlanadi —
# aks holda testlar kalendar sanasi o'zgarishi bilan yiqilardi.
TODAY = business_today()


@pytest.fixture
def other_seller(db, market, other_place):
    """Boshqa sotuvchi — IDOR sinovlari uchun."""
    user = User.objects.create_user(phone="+998905550001", full_name="Begona Sotuvchi")
    tenant = Tenant.objects.create(user=user, market=market)
    contract = RentalContract.objects.create(
        tenant=tenant, market_place=other_place,
        daily_rate=9_000_000, start_date=date(2026, 1, 1),
    )
    RoleAssignment.objects.create(user=user, role=Role.SELLER)
    return {"user": user, "tenant": tenant, "contract": contract}


def days_of_charges(count: int, ending: date | None = None):
    ending = ending or TODAY
    for offset in range(count - 1, -1, -1):
        generate_charges_for_date(ending - timedelta(days=offset))


# ---------------------------------------------------------------- kirish
def test_anonymous_is_rejected(api_client):
    assert api_client.get("/api/v1/seller/dashboard/").status_code in (401, 403)


def test_admin_token_does_not_work_on_seller_api(authed_client, finance_admin):
    """
    Admin auditoriyali token sotuvchi API'sida ISHLAMAYDI.

    Auditoriyalar ajratilgan: `aud=admin` tokeni `miniapp` uchun mo'ljallangan
    endpointga kira olmaydi.
    """
    assert authed_client(finance_admin).get(
        "/api/v1/seller/dashboard/"
    ).status_code in (401, 403)


def test_collector_cannot_use_seller_api(miniapp_client, collector):
    assert miniapp_client(collector, telegram_user_id=222).get(
        "/api/v1/seller/dashboard/"
    ).status_code == 403


def test_suspended_seller_is_rejected(miniapp_client, seller, contract):
    client = miniapp_client(seller)
    assert client.get("/api/v1/seller/dashboard/").status_code == 200

    seller.status = UserStatus.SUSPENDED
    seller.save(update_fields=["status"])

    assert client.get("/api/v1/seller/dashboard/").status_code == 403


def test_revoked_seller_role_loses_access(miniapp_client, seller, contract):
    client = miniapp_client(seller)
    assert client.get("/api/v1/seller/dashboard/").status_code == 200

    RoleAssignment.objects.filter(user=seller).update(status="REVOKED")

    assert client.get("/api/v1/seller/dashboard/").status_code == 403


# ---------------------------------------------------------------- dashboard
def test_dashboard_answers_the_four_questions(miniapp_client, seller, contract):
    """
    Sotuvchi 4 savolga javob topishi kerak: bugun qancha, qancha qarz,
    to'lov qabul qilinganmi, qayerdan to'layman.
    """
    days_of_charges(3)

    body = miniapp_client(seller).get("/api/v1/seller/dashboard/").json()

    assert body["has_active_shop"] is True
    assert body["today"]["amount_tiyin"] == 5_000_000          # 1) bugun qancha
    assert body["debt"]["previous_debt_tiyin"] == 10_000_000   # 2) qancha qarz
    assert body["debt"]["total_due_tiyin"] == 15_000_000
    assert body["today"]["status"] == "UNPAID"                 # 3) qabul qilinganmi
    assert body["shop"]["market_place_code"] == "A-024"        # 4) qayerdan


def test_dashboard_without_charge_says_no_charge(miniapp_client, seller, contract):
    """
    Hisoblanma yo'q kun — `NO_CHARGE`, nol summa EMAS.

    «0 so'm to'lang» yozuvi «bugun to'lov olinmaydi» dan butunlay boshqa
    ma'no beradi.
    """
    body = miniapp_client(seller).get("/api/v1/seller/dashboard/").json()

    assert body["today"]["status"] == "NO_CHARGE"
    assert body["today"]["has_charge"] is False


def test_dashboard_without_contract(miniapp_client, seller, contract):
    RentalContract.objects.filter(tenant__user=seller).update(
        status=ContractStatus.ENDED
    )
    body = miniapp_client(seller).get("/api/v1/seller/dashboard/").json()

    assert body["has_active_shop"] is False
    assert body["shops"] == []


def test_dashboard_includes_unread_notifications(miniapp_client, seller, contract):
    from apps.notifications import services as notifications
    from apps.notifications.constants import NotificationKind

    notifications.notify(
        recipient=seller, kind=NotificationKind.DEBT, title="Qarzdorlik"
    )
    body = miniapp_client(seller).get("/api/v1/seller/dashboard/").json()

    assert body["unread_notifications"] == 1


# ---------------------------------------------------------------- IDOR
def test_seller_cannot_read_another_sellers_shop(miniapp_client, seller, contract, other_seller):
    """IDOR: begona shartnoma public_id → 404, ma'lumot emas."""
    response = miniapp_client(seller).get(
        f"/api/v1/seller/shops/{other_seller['contract'].public_id}/"
    )
    assert response.status_code == 404


def test_seller_cannot_scope_dashboard_to_another_contract(
    miniapp_client, seller, contract, other_seller
):
    response = miniapp_client(seller).get(
        f"/api/v1/seller/dashboard/?contract={other_seller['contract'].public_id}"
    )
    assert response.status_code == 404


def test_seller_cannot_read_another_sellers_debt(
    miniapp_client, seller, contract, other_seller
):
    response = miniapp_client(seller).get(
        f"/api/v1/seller/debt/?contract={other_seller['contract'].public_id}"
    )
    assert response.status_code == 404


def test_seller_charges_never_include_foreign_rows(
    miniapp_client, seller, contract, other_seller
):
    days_of_charges(2)

    body = miniapp_client(seller).get("/api/v1/seller/charges/").json()
    codes = {row["market_place_code"] for row in body["results"]}

    assert codes == {"A-024"}
    assert "A-025" not in codes


def test_shops_list_contains_only_own_shops(miniapp_client, seller, contract, other_seller):
    body = miniapp_client(seller).get("/api/v1/seller/shops/").json()

    assert [s["market_place_code"] for s in body["results"]] == ["A-024"]


# ---------------------------------------------------------------- ko'p savdo joyi
def test_multiple_shops_keep_finances_separate(miniapp_client, seller, contract, market, sector_a):
    """
    58-oqim: ikkita savdo joyi moliyaviy jihatdan ARALASHMAYDI.
    """
    from apps.shops.models import MarketPlace

    second_place = MarketPlace.objects.create(sector=sector_a, code="A-099")
    second = RentalContract.objects.create(
        tenant=contract.tenant, market_place=second_place,
        daily_rate=7_000_000, start_date=date(2026, 1, 1),
    )
    generate_charges_for_date(TODAY)
    client = miniapp_client(seller)

    first_body = client.get(
        f"/api/v1/seller/dashboard/?contract={contract.public_id}"
    ).json()
    second_body = client.get(
        f"/api/v1/seller/dashboard/?contract={second.public_id}"
    ).json()

    assert len(first_body["shops"]) == 2
    assert first_body["shop"]["market_place_code"] == "A-024"
    assert first_body["today"]["amount_tiyin"] == 5_000_000
    assert second_body["shop"]["market_place_code"] == "A-099"
    assert second_body["today"]["amount_tiyin"] == 7_000_000


# ---------------------------------------------------------------- qarz
def test_debt_lists_unpaid_days(miniapp_client, seller, contract):
    days_of_charges(3)

    body = miniapp_client(seller).get("/api/v1/seller/debt/").json()

    assert body["summary"]["total_due_tiyin"] == 15_000_000
    assert len(body["unpaid_days"]) == 3
    # Eng eski kun birinchi — sotuvchi qaysi kundan qarzdorligini ko'radi
    assert body["unpaid_days"][0]["billing_date"] == (
        TODAY - timedelta(days=2)
    ).isoformat()


def test_debt_excludes_cancelled_charges(miniapp_client, seller, contract, finance_admin):
    from apps.billing import services
    from apps.billing.models import DailyCharge

    days_of_charges(2)
    services.cancel_charge(
        charge=DailyCharge.objects.first(), actor=finance_admin, reason="Xato"
    )

    body = miniapp_client(seller).get("/api/v1/seller/debt/").json()
    assert body["summary"]["total_due_tiyin"] == 5_000_000


# ---------------------------------------------------------------- kalendar
def test_calendar_marks_each_day(miniapp_client, seller, contract):
    """Kalendar bugungi oyni to'g'ri belgilaydi."""
    import calendar as py_calendar

    generate_charges_for_date(TODAY)

    body = miniapp_client(seller).get(
        f"/api/v1/seller/calendar/?year={TODAY.year}&month={TODAY.month}"
    ).json()

    days_in_month = py_calendar.monthrange(TODAY.year, TODAY.month)[1]
    assert len(body["days"]) == days_in_month

    by_date = {d["date"]: d for d in body["days"]}
    assert by_date[TODAY.isoformat()]["status"] == "UNPAID"
    assert by_date[TODAY.isoformat()]["amount_tiyin"] == 5_000_000
    assert by_date[TODAY.isoformat()]["is_today"] is True

    # Hisoblanma yo'q kun — «to'lov olinmaydi», to'lanmagan EMAS.
    # Bu ikki holat sotuvchi uchun butunlay boshqa ma'no beradi.
    other = next(d for d in body["days"] if d["date"] != TODAY.isoformat())
    assert other["status"] == "NO_CHARGE"
    assert body["totals"]["charged_days"] == 1


def test_calendar_rejects_invalid_month(miniapp_client, seller, contract):
    response = miniapp_client(seller).get(
        "/api/v1/seller/calendar/?year=2026&month=13"
    )
    assert response.status_code == 400


# ---------------------------------------------------------------- savdo joyi
def test_shop_detail_includes_contract_and_rate_history(
    miniapp_client, seller, contract, finance_admin
):
    from apps.billing import services

    services.create_rate_period(
        contract=contract, amount_tiyin=6_000_000,
        valid_from=TODAY + timedelta(days=30), actor=finance_admin,
        reason="Yangi tarif",
    )

    body = miniapp_client(seller).get(
        f"/api/v1/seller/shops/{contract.public_id}/"
    ).json()

    assert body["market_place_code"] == "A-024"
    assert body["daily_rate_tiyin"] == 5_000_000
    assert body["contract_status"] == "ACTIVE"
    assert len(body["rate_history"]) == 1
    assert body["rate_history"][0]["amount_tiyin"] == 6_000_000


def test_shop_detail_shows_base_rate_when_no_schedule(miniapp_client, seller, contract):
    """Stavka jadvali bo'lmasa ham tarif ko'rinishi kerak."""
    body = miniapp_client(seller).get(
        f"/api/v1/seller/shops/{contract.public_id}/"
    ).json()

    assert len(body["rate_history"]) == 1
    assert body["rate_history"][0]["amount_tiyin"] == 5_000_000
    assert body["rate_history"][0]["is_current"] is True


def test_shop_shows_assigned_collector(miniapp_client, seller, contract, collector):
    body = miniapp_client(seller).get("/api/v1/seller/shops/").json()

    assert body["results"][0]["collector"]["full_name"] == "Javlon Karimov"
