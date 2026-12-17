"""Umumiy test fixture'lari."""

from datetime import date

import pytest

from apps.collectors.models import CollectorAssignment
from apps.contracts.models import RentalContract
from apps.markets.models import Market, Organization
from apps.roles.constants import Role
from apps.roles.models import RoleAssignment
from apps.sectors.models import Sector
from apps.shops.models import MarketPlace, MarketPlaceStatus
from apps.tenants.models import Tenant
from apps.users.constants import UserStatus
from apps.users.models import User


@pytest.fixture(autouse=True)
def _isolate_cache():
    """
    Har bir test toza kesh bilan boshlansin.

    Kesh testlar orasida SAQLANADI va throttling holati ham o'sha yerda.
    Izolyatsiyasiz oldingi testlarning login urinishlari keyingilarini
    429 bilan yiqitadi — bu esa haqiqiy xatoni yashiradigan soxta
    muvaffaqiyatsizlik beradi.
    """
    from django.core.cache import cache

    cache.clear()
    yield
    cache.clear()


@pytest.fixture
def organization(db):
    return Organization.objects.create(name="Boyterak", slug="boyterak")


@pytest.fixture
def market(organization):
    return Market.objects.create(organization=organization, name="Boyterak bozori", code="BT")


@pytest.fixture
def sector_a(market):
    return Sector.objects.create(market=market, name="A sektor", code="A")


@pytest.fixture
def sector_b(market):
    return Sector.objects.create(market=market, name="B sektor", code="B")


@pytest.fixture
def place_a024(sector_a):
    return MarketPlace.objects.create(
        sector=sector_a, code="A-024", status=MarketPlaceStatus.OCCUPIED
    )


def make_user(phone: str, name: str, status: str = UserStatus.INVITED) -> User:
    return User.objects.create_user(phone=phone, full_name=name, status=status)


@pytest.fixture
def user_factory(db):
    """Testlarda ixtiyoriy foydalanuvchi yaratish uchun."""
    return make_user


@pytest.fixture
def seller(db, market, place_a024):
    """Ali — A-024 savdo joyi, kuniga 50 000 UZS."""
    user = make_user("+998901234567", "Ali Valiyev")
    tenant = Tenant.objects.create(user=user, market=market)
    RentalContract.objects.create(
        tenant=tenant,
        market_place=place_a024,
        daily_rate=5_000_000,  # 50 000 UZS tiyinda
        start_date=date(2026, 1, 1),
    )
    RoleAssignment.objects.create(user=user, role=Role.SELLER)
    return user


@pytest.fixture
def collector(db, sector_a):
    """Javlon — A sektor pattachisi."""
    user = make_user("+998907654321", "Javlon Karimov")
    RoleAssignment.objects.create(user=user, role=Role.COLLECTOR, sector=sector_a)
    CollectorAssignment.objects.create(collector=user, sector=sector_a)
    return user


# ---------------------------------------------------------------- billing
@pytest.fixture
def contract(seller):
    """Ali / A-024 / 50 000 UZS kuniga, 2026-01-01 dan muddatsiz."""
    return RentalContract.objects.get(tenant__user=seller)


@pytest.fixture
def other_place(sector_a):
    return MarketPlace.objects.create(sector=sector_a, code="A-025")


@pytest.fixture
def second_seller(db, market, other_place):
    """Hasan — A-025, kuniga 30 000 UZS."""
    user = make_user("+998901239999", "Hasan Tursunov")
    tenant = Tenant.objects.create(user=user, market=market)
    RentalContract.objects.create(
        tenant=tenant,
        market_place=other_place,
        daily_rate=3_000_000,
        start_date=date(2026, 1, 1),
    )
    RoleAssignment.objects.create(user=user, role=Role.SELLER)
    return user


@pytest.fixture
def finance_admin(db, market):
    user = make_user("+998901230001", "Moliya administratori", status=UserStatus.ACTIVE)
    RoleAssignment.objects.create(user=user, role=Role.FINANCE_ADMIN, market=market)
    return user


@pytest.fixture
def market_admin(db, market):
    user = make_user("+998901230002", "Bozor administratori", status=UserStatus.ACTIVE)
    RoleAssignment.objects.create(user=user, role=Role.MARKET_ADMIN, market=market)
    return user


@pytest.fixture
def miniapp_client(api_client):
    """
    Mini App tokeni (aud=miniapp) bilan mijoz.

    Telegram bog'lanishi ham talab qilinadi — `MiniAppJWTAuthentication`
    uni har so'rovda tekshiradi.
    """
    from django.conf import settings

    from apps.users.constants import TelegramLinkStatus, UserStatus
    from core.tokens import AUDIENCE_MINIAPP, issue_token

    def _make(user, *, telegram_user_id=100_000):
        if not user.is_telegram_linked:
            user.telegram_user_id = telegram_user_id
            user.telegram_link_status = TelegramLinkStatus.LINKED
            user.status = UserStatus.ACTIVE
            user.save()
        token = issue_token(
            user_id=user.id,
            audience=AUDIENCE_MINIAPP,
            ttl_seconds=settings.JWT_MINIAPP_ACCESS_TTL_SECONDS,
        )
        api_client.credentials(HTTP_AUTHORIZATION=f"Bearer {token}")
        return api_client

    return _make


@pytest.fixture
def api_client():
    from rest_framework.test import APIClient

    return APIClient()


@pytest.fixture
def authed_client(api_client):
    """Berilgan foydalanuvchi nomidan `admin` auditoriyali token bilan mijoz."""
    from apps.users.services_admin_auth import issue_session_tokens

    def _make(user):
        # Haqiqiy oqim kabi: AdminSession + unga `sid` bilan bog'langan access.
        token = issue_session_tokens(user)["access_token"]
        api_client.credentials(HTTP_AUTHORIZATION=f"Bearer {token}")
        return api_client

    return _make


@pytest.fixture
def cashier(db, market):
    """Kassir — bozor darajasidagi rol (sektor emas)."""
    user = make_user("+998901230003", "Kassir Aliyev", status=UserStatus.ACTIVE)
    RoleAssignment.objects.create(user=user, role=Role.CASHIER, market=market)
    return user


@pytest.fixture
def collector_b(db, sector_b):
    """B sektor pattachisi — IDOR sinovlari uchun."""
    user = make_user("+998907654322", "Begona Pattachi")
    RoleAssignment.objects.create(user=user, role=Role.COLLECTOR, sector=sector_b)
    CollectorAssignment.objects.create(collector=user, sector=sector_b)
    return user
