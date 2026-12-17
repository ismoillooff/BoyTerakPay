"""
Pattachi panelining xavfsizlik chegarasi (51, 52, 44-bo'limlar).

Sinaladigan da'vo: pattachi FAQAT o'ziga biriktirilgan sektordagi
ma'lumotni ko'radi va boshqa hech qanday yo'l bilan — URL, so'rov
parametri yoki begona public_id orqali — undan chiqa olmaydi.
"""

from datetime import timedelta

import pytest

from apps.billing.services import generate_charges_for_date
from apps.cash import services as cash_services
from apps.cash.constants import CashDeclarationSource
from apps.collectors.models import CollectorAssignment
from apps.roles.models import RoleAssignment
from apps.shops.models import MarketPlace, MarketPlaceStatus
from apps.tenants.models import Tenant
from apps.users.constants import UserStatus
from core.dates import business_today

pytestmark = pytest.mark.django_db

TODAY = business_today()
BASE = "/api/v1/collector"


@pytest.fixture
def foreign_place(sector_b, market):
    """B sektordagi savdo joyi — A sektor pattachisiga ko'rinmasligi kerak."""
    from datetime import date

    from apps.contracts.models import RentalContract
    from apps.roles.constants import Role
    from apps.users.models import User

    place = MarketPlace.objects.create(
        sector=sector_b, code="B-007", status=MarketPlaceStatus.OCCUPIED
    )
    user = User.objects.create_user(phone="+998905559999", full_name="Begona Sotuvchi")
    tenant = Tenant.objects.create(user=user, market=market)
    RentalContract.objects.create(
        tenant=tenant, market_place=place, daily_rate=7_000_000,
        start_date=date(2026, 1, 1),
    )
    RoleAssignment.objects.create(user=user, role=Role.SELLER)
    return place


@pytest.fixture
def charged(contract, foreign_place):
    for offset in range(1, -1, -1):
        generate_charges_for_date(TODAY - timedelta(days=offset))
    return contract


# ---------------------------------------------------------------- kirish
def test_anonymous_is_rejected(api_client):
    assert api_client.get(f"{BASE}/dashboard/").status_code in (401, 403)


def test_admin_audience_token_does_not_work(authed_client, finance_admin):
    """Admin tokeni (aud=admin) Mini App endpointida ishlamaydi."""
    assert authed_client(finance_admin).get(
        f"{BASE}/dashboard/"
    ).status_code in (401, 403)


def test_seller_cannot_use_collector_api(miniapp_client, seller):
    assert miniapp_client(seller).get(f"{BASE}/dashboard/").status_code == 403


def test_suspended_collector_loses_access(miniapp_client, collector, charged):
    client = miniapp_client(collector)
    assert client.get(f"{BASE}/dashboard/").status_code == 200

    collector.status = UserStatus.SUSPENDED
    collector.save(update_fields=["status"])

    assert client.get(f"{BASE}/dashboard/").status_code == 403


def test_revoked_collector_role_loses_access(miniapp_client, collector, charged):
    """
    5-oqim (03-sequences.md): botdagi ESKI tugma vakolat emas.

    Token yaroqli bo'lsa ham rol har so'rovda bazadan o'qiladi.
    """
    client = miniapp_client(collector)
    assert client.get(f"{BASE}/dashboard/").status_code == 200

    RoleAssignment.objects.filter(user=collector).update(status="REVOKED")

    assert client.get(f"{BASE}/dashboard/").status_code == 403


def test_revoked_assignment_empties_the_scope(miniapp_client, collector, charged):
    """
    Rol qolsa-yu biriktirma bekor qilinsa — pattachi hech narsa ko'rmaydi.

    Ko'rish doirasi rol emas, `CollectorAssignment` jadvalidan olinadi.
    """
    client = miniapp_client(collector)
    assert client.get(f"{BASE}/dashboard/").status_code == 200

    CollectorAssignment.objects.filter(collector=collector).update(status="REVOKED")

    assert client.get(f"{BASE}/dashboard/").status_code == 403


# ---------------------------------------------------------------- IDOR
def test_foreign_shop_detail_returns_404(miniapp_client, collector, charged, foreign_place):
    """Begona savdo joyi ID si 404 beradi — «ruxsat yo'q» EMAS."""
    response = miniapp_client(collector).get(
        f"{BASE}/shops/{foreign_place.public_id}/"
    )
    assert response.status_code == 404


def test_foreign_shop_is_absent_from_list(miniapp_client, collector, charged, foreign_place):
    rows = miniapp_client(collector).get(f"{BASE}/shops/").json()["results"]
    assert "B-007" not in [r["market_place_code"] for r in rows]


def test_foreign_shop_search_finds_nothing(miniapp_client, collector, charged, foreign_place):
    rows = miniapp_client(collector).get(f"{BASE}/shops/?search=B-007").json()["results"]
    assert rows == []


def test_cannot_take_cash_for_foreign_shop(miniapp_client, collector, charged, foreign_place):
    response = miniapp_client(collector).post(
        f"{BASE}/cash-payments/",
        {"market_place": str(foreign_place.public_id), "preset": "total",
         "amount_tiyin": 1_000_000},
    )
    assert response.status_code == 404


def test_cannot_create_qr_for_foreign_shop(miniapp_client, collector, charged, foreign_place):
    response = miniapp_client(collector).post(
        f"{BASE}/payment-sessions/",
        {"market_place": str(foreign_place.public_id), "preset": "total",
         "amount_tiyin": 1_000_000},
    )
    assert response.status_code == 404


def test_cannot_visit_foreign_shop(miniapp_client, collector, charged, foreign_place):
    response = miniapp_client(collector).post(
        f"{BASE}/shops/{foreign_place.public_id}/visit/", {"result": "PAID"}
    )
    assert response.status_code == 404


def test_cannot_confirm_another_collectors_cash(
    miniapp_client, collector, collector_b, seller, charged, place_a024
):
    declaration = cash_services.declare_cash(
        tenant=Tenant.objects.get(user=seller),
        collector=collector,
        amount_tiyin=5_000_000,
        declared_by=seller,
        source=CashDeclarationSource.SELLER,
        market_place=place_a024,
    )

    response = miniapp_client(collector_b, telegram_user_id=333).post(
        f"{BASE}/cash-confirmations/{declaration.public_id}/confirm/"
    )

    assert response.status_code == 404
    declaration.refresh_from_db()
    assert declaration.status == "WAITING_COLLECTOR_CONFIRMATION"


def test_cannot_read_another_collectors_payment(
    miniapp_client, collector, collector_b, seller, charged, place_a024
):
    declaration = cash_services.collect_cash(
        tenant=Tenant.objects.get(user=seller),
        collector=collector,
        amount_tiyin=5_000_000,
        market_place=place_a024,
    )
    payment_id = declaration.payment.public_id

    response = miniapp_client(collector_b, telegram_user_id=444).get(
        f"{BASE}/collections/{payment_id}/"
    )
    assert response.status_code == 404


def test_cannot_read_another_collectors_handover(
    miniapp_client, collector, collector_b, seller, charged, place_a024, market
):
    from apps.cashbox import services as cashbox_services

    cash_services.collect_cash(
        tenant=Tenant.objects.get(user=seller),
        collector=collector,
        amount_tiyin=5_000_000,
        market_place=place_a024,
    )
    handover = cashbox_services.create_handover(
        collector=collector, market=market, amount_tiyin=5_000_000
    )

    response = miniapp_client(collector_b, telegram_user_id=555).get(
        f"{BASE}/handovers/{handover.public_id}/"
    )
    assert response.status_code == 404


# ---------------------------------------------------------------- sektor tanlash
def test_sector_parameter_cannot_widen_scope(
    miniapp_client, collector, charged, sector_b
):
    """
    So'rovdagi `sector` doirani faqat TORAYTIRA oladi.

    Biriktirilmagan sektor so'ralsa 404 — bo'sh ro'yxat ham, boshqa
    sektorning ma'lumoti ham qaytmaydi.
    """
    response = miniapp_client(collector).get(
        f"{BASE}/shops/?sector={sector_b.public_id}"
    )
    assert response.status_code == 404


def test_sector_parameter_narrows_within_scope(
    miniapp_client, collector, collector_b, charged, sector_a, sector_b, foreign_place
):
    """Ikki sektorli pattachi bittasini tanlay oladi."""
    CollectorAssignment.objects.create(collector=collector, sector=sector_b)
    client = miniapp_client(collector)

    everything = client.get(f"{BASE}/shops/").json()["results"]
    only_b = client.get(f"{BASE}/shops/?sector={sector_b.public_id}").json()["results"]

    assert {"A-024", "B-007"} <= {r["market_place_code"] for r in everything}
    assert {r["market_place_code"] for r in only_b} == {"B-007"}


def test_assignments_endpoint_lists_only_own_sectors(
    miniapp_client, collector, charged, sector_b
):
    rows = miniapp_client(collector).get(f"{BASE}/assignments/").json()["results"]
    assert [r["sector_code"] for r in rows] == ["A"]
