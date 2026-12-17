"""
Obyekt darajasidagi admin darvozalari (IDOR / privilege escalation).

Har bir test real hujum ssenariysini takrorlaydi: ruxsat (`Permission`) bor,
lekin nishon obyekt aktorning qamrovida emas yoki darajasi yuqori.
"""

import pytest

from apps.contracts.models import RentalContract
from apps.markets.models import Market
from apps.roles.constants import Role
from apps.roles.models import RoleAssignment, RoleAssignmentStatus
from apps.sectors.models import Sector
from apps.shops.models import MarketPlace
from apps.users.constants import UserStatus
from apps.users.models import AdminSession, User
from apps.users.services_admin_auth import issue_session_tokens
from conftest import make_user

pytestmark = pytest.mark.django_db


@pytest.fixture
def market_b(organization):
    return Market.objects.create(organization=organization, name="Ikkinchi bozor", code="IB")


@pytest.fixture
def sector_in_b(market_b):
    return Sector.objects.create(market=market_b, name="X sektor", code="X")


@pytest.fixture
def place_in_b(sector_in_b):
    return MarketPlace.objects.create(sector=sector_in_b, code="X-001")


@pytest.fixture
def owner(organization, market):
    """OWNER — qo'shimcha ravishda A bozorda kassir ham (ya'ni market admin'ga KO'RINADI)."""
    user = make_user("+998901110001", "Egasi", status=UserStatus.ACTIVE)
    RoleAssignment.objects.create(user=user, role=Role.OWNER, organization=organization)
    RoleAssignment.objects.create(user=user, role=Role.CASHIER, market=market)
    return user


# ---------------------------------------------------------------- yaratish (H-A)
def test_market_admin_cannot_create_seller_on_foreign_market_place(
    authed_client, market_admin, place_in_b
):
    response = authed_client(market_admin).post("/api/v1/admin/sellers/", {
        "full_name": "Begona sotuvchi", "phone": "+998901112233",
        "market_place_id": place_in_b.id, "daily_rate_tiyin": 1_000_000,
        "start_date": "2026-09-01",
    }, format="json")
    assert response.status_code == 404
    assert not RentalContract.objects.filter(market_place=place_in_b).exists()
    assert not User.objects.filter(phone_normalized="+998901112233").exists()


def test_market_admin_cannot_create_collector_in_foreign_market(
    authed_client, market_admin, market_b, sector_in_b
):
    response = authed_client(market_admin).post("/api/v1/admin/collectors/", {
        "full_name": "Begona pattachi", "phone": "+998901112244",
        "market_id": market_b.id, "sector_ids": [sector_in_b.id],
    }, format="json")
    assert response.status_code == 404
    assert not RoleAssignment.objects.filter(sector=sector_in_b).exists()


def test_market_admin_can_still_create_seller_in_own_market(
    authed_client, market_admin, other_place
):
    response = authed_client(market_admin).post("/api/v1/admin/sellers/", {
        "full_name": "Yangi sotuvchi", "phone": "+998901112255",
        "market_place_id": other_place.id, "daily_rate_tiyin": 1_000_000,
        "start_date": "2026-09-01",
    }, format="json")
    assert response.status_code == 201, response.json()


# ---------------------------------------------------------------- hisobni tortib olish (H-B)
def test_cannot_attach_role_to_owner_by_phone(authed_client, market_admin, market, organization):
    owner_only = make_user("+998901110009", "Faqat egasi", status=UserStatus.ACTIVE)
    RoleAssignment.objects.create(user=owner_only, role=Role.OWNER, organization=organization)

    response = authed_client(market_admin).post("/api/v1/admin/cashiers/", {
        "full_name": "Kassir", "phone": owner_only.phone_normalized, "market_id": market.id,
    }, format="json")

    assert response.status_code == 409
    # Javobda begona hisob haqida ma'lumot yo'q.
    assert "Faqat egasi" not in response.content.decode()
    assert not RoleAssignment.objects.filter(user=owner_only, role=Role.CASHIER).exists()


def test_cannot_attach_user_from_foreign_market_by_phone(
    authed_client, market_admin, market, market_b
):
    foreign = make_user("+998901110010", "Begona kassir", status=UserStatus.ACTIVE)
    RoleAssignment.objects.create(user=foreign, role=Role.CASHIER, market=market_b)

    response = authed_client(market_admin).post("/api/v1/admin/cashiers/", {
        "full_name": "Kassir", "phone": foreign.phone_normalized, "market_id": market.id,
    }, format="json")
    assert response.status_code == 409
    assert RoleAssignment.objects.filter(user=foreign).count() == 1


def test_orphan_existing_user_can_still_be_reused(authed_client, market_admin, market):
    """Rolsiz, ijarasiz hisob (masalan, eski taklif) — qayta ishlatiladi."""
    orphan = make_user("+998901110011", "Rolsiz odam")
    response = authed_client(market_admin).post("/api/v1/admin/cashiers/", {
        "full_name": "Rolsiz odam", "phone": orphan.phone_normalized, "market_id": market.id,
    }, format="json")
    assert response.status_code == 201, response.json()
    assert response.json()["created"] is False


# ---------------------------------------------------------------- ierarxiya
def test_market_admin_cannot_suspend_visible_owner(authed_client, market_admin, owner):
    response = authed_client(market_admin).post(
        f"/api/v1/admin/users/{owner.public_id}/suspend/", {"reason": "hujum"}, format="json"
    )
    assert response.status_code == 403
    owner.refresh_from_db()
    assert owner.status == UserStatus.ACTIVE


def test_market_admin_cannot_suspend_peer(authed_client, market_admin, finance_admin):
    response = authed_client(market_admin).post(
        f"/api/v1/admin/users/{finance_admin.public_id}/suspend/", {"reason": "tengdosh"},
        format="json",
    )
    assert response.status_code == 403


def test_market_admin_can_suspend_collector(authed_client, market_admin, collector):
    response = authed_client(market_admin).post(
        f"/api/v1/admin/users/{collector.public_id}/suspend/", {"reason": "intizom"},
        format="json",
    )
    assert response.status_code == 200, response.json()


def test_market_admin_cannot_unlink_owner_telegram(authed_client, market_admin, owner):
    response = authed_client(market_admin).post(
        f"/api/v1/admin/users/{owner.public_id}/telegram-unlink/", {"reason": "hujum"},
        format="json",
    )
    assert response.status_code == 403


def test_market_admin_cannot_force_logout_owner(authed_client, market_admin, owner):
    import jwt

    sid = jwt.decode(
        issue_session_tokens(owner)["refresh_token"], options={"verify_signature": False}
    )["jti"]
    response = authed_client(market_admin).post(
        f"/api/v1/admin/sessions/{sid}/revoke/", {"reason": "hujum"}, format="json"
    )
    assert response.status_code == 403
    assert AdminSession.objects.get(jti=sid).revoked_at is None


# ---------------------------------------------------------------- rol bekor qilish qamrovi (F3)
def test_cannot_revoke_role_held_in_another_market(
    authed_client, market_admin, market, market_b
):
    """Foydalanuvchi A da ko'rinadi, lekin uning B dagi roli A admini qo'lida emas."""
    person = make_user("+998901110020", "Ikki bozorli", status=UserStatus.ACTIVE)
    RoleAssignment.objects.create(user=person, role=Role.SECTOR_MANAGER, market=None,
                                  sector=Sector.objects.create(market=market, code="Z", name="Z"))
    foreign = RoleAssignment.objects.create(user=person, role=Role.MARKET_ADMIN, market=market_b)

    client = authed_client(market_admin)
    listed = client.get(f"/api/v1/admin/users/{person.public_id}/roles/").json()["results"]
    assert foreign.id not in {row["id"] for row in listed}

    response = client.post(
        f"/api/v1/admin/users/{person.public_id}/roles/{foreign.id}/revoke/",
        {"reason": "begona bozor"}, format="json",
    )
    assert response.status_code == 404
    foreign.refresh_from_db()
    assert foreign.status == RoleAssignmentStatus.ACTIVE


def test_non_numeric_scope_id_is_validation_error(authed_client, market_admin, collector):
    response = authed_client(market_admin).post(
        f"/api/v1/admin/users/{collector.public_id}/roles/",
        {"role": "SECTOR_MANAGER", "sector_id": "abc"}, format="json",
    )
    assert response.status_code == 400

