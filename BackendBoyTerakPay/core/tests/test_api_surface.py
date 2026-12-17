"""
API yuzasi: har bir panel O'Z endpointlarini ko'radi, BOSHQASINI ko'rmaydi.

Nima uchun alohida test: bo'lim qo'shilganda odatda faqat «ishlaydimi»
tekshiriladi. Bu yerda TESKARI savol ham so'raladi — yangi endpoint
begona rolga ochilib qolmadimi. URL jadvalidan avtomatik yurganimiz uchun
yangi endpoint qo'shilishi bilan darhol shu tekshiruv ostiga tushadi.
"""

import pytest
from django.urls import get_resolver

from apps.roles.constants import Role
from apps.roles.models import RoleAssignment
from apps.users.constants import UserStatus

#: Panel prefikslari — shu ro'yxat bo'yicha ham «ishlaydi», ham «yopiq»
#: tekshiruvi quriladi.
ADMIN = "api/v1/admin/"
SELLER = "api/v1/seller/"
COLLECTOR = "api/v1/collector/"
CASHIER = "api/v1/cashier/"


def _get_urls(prefix: str) -> list[str]:
    """Berilgan prefiksdagi PARAMETRSIZ GET yo'llari."""
    found: list[str] = []

    def walk(resolver, base=""):
        for pattern in resolver.url_patterns:
            path = base + str(pattern.pattern)
            if hasattr(pattern, "url_patterns"):
                walk(pattern, path)
            elif path.startswith(prefix) and "<" not in path:
                found.append("/" + path)

    walk(get_resolver())
    assert found, f"{prefix} uchun yo'l topilmadi — prefiks o'zgargan?"
    return sorted(found)


def _sweep(client, prefix: str) -> list[tuple[int, str]]:
    return [(client.get(url).status_code, url) for url in _get_urls(prefix)]


@pytest.fixture
def super_admin(db, organization):
    from apps.users.models import User

    user = User.objects.create_user(
        phone="+998900000001", full_name="Bosh administrator", status=UserStatus.ACTIVE
    )
    RoleAssignment.objects.create(
        user=user, role=Role.SUPER_ADMIN, organization=organization
    )
    return user


def test_every_admin_endpoint_answers(super_admin, authed_client, seller, collector, cashier, contract):
    """Admin panelidagi har bir ro'yxat/hisobot endpointi javob beradi.

    Kutilgan javoblar: 200 (GET bor), 405 (faqat POST) yoki 403 (vazifalar
    ajratilishi — masalan `cashbox.adjust` bosh adminda ATAYLAB yo'q).
    5xx esa sahifaning ishlamasligi — bu test aynan shuni tutadi.
    """
    rows = _sweep(authed_client(super_admin), ADMIN)
    broken = [row for row in rows if row[0] >= 500]
    assert not broken, broken
    unexpected = [row for row in rows if row[0] in (400, 401, 404)]
    assert not unexpected, unexpected


@pytest.mark.parametrize(
    "role_fixture,prefix,telegram_id",
    [
        ("seller", SELLER, 900_001),
        ("collector", COLLECTOR, 900_002),
        ("cashier", CASHIER, 900_003),
    ],
)
def test_panel_owner_sees_own_endpoints(request, miniapp_client, role_fixture, prefix, telegram_id):
    user = request.getfixturevalue(role_fixture)
    if role_fixture == "seller":
        request.getfixturevalue("contract")
    rows = _sweep(miniapp_client(user, telegram_user_id=telegram_id), prefix)
    denied = [row for row in rows if row[0] in (401, 403) or row[0] >= 500]
    assert not denied, denied


@pytest.mark.parametrize("prefix", [COLLECTOR, CASHIER, ADMIN])
def test_seller_token_opens_nothing_else(miniapp_client, seller, contract, prefix):
    leaked = [row for row in _sweep(miniapp_client(seller), prefix) if row[0] < 400]
    assert not leaked, leaked


@pytest.mark.parametrize("prefix", [SELLER, CASHIER, ADMIN])
def test_collector_token_opens_nothing_else(miniapp_client, collector, prefix):
    client = miniapp_client(collector, telegram_user_id=900_004)
    leaked = [row for row in _sweep(client, prefix) if row[0] < 400]
    assert not leaked, leaked


@pytest.mark.parametrize("prefix", [SELLER, COLLECTOR, ADMIN])
def test_cashier_token_opens_nothing_else(miniapp_client, cashier, prefix):
    client = miniapp_client(cashier, telegram_user_id=900_005)
    leaked = [row for row in _sweep(client, prefix) if row[0] < 400]
    assert not leaked, leaked


def test_anonymous_sees_only_health(api_client):
    for prefix in (ADMIN, SELLER, COLLECTOR, CASHIER):
        for status, url in _sweep(api_client, prefix):
            assert status in (401, 403), f"{url} anonim uchun {status}"
