"""E2E ma'lumotlari: sotuvchi, pattachi, kassir + 10 kunlik hisoblanma."""
from datetime import date, timedelta

import django

django.setup()

from django.core.management import call_command  # noqa: E402

from apps.collectors.models import CollectorAssignment  # noqa: E402
from apps.contracts.models import RentalContract  # noqa: E402
from apps.markets.models import Market, Organization  # noqa: E402
from apps.roles.constants import Role  # noqa: E402
from apps.roles.models import RoleAssignment  # noqa: E402
from apps.sectors.models import Sector  # noqa: E402
from apps.shops.models import MarketPlace, MarketPlaceStatus  # noqa: E402
from apps.tenants.models import Tenant  # noqa: E402
from apps.users.constants import TelegramLinkStatus, UserStatus  # noqa: E402
from apps.users.models import User  # noqa: E402
from core.dates import business_today  # noqa: E402


def user(phone, name, tg):
    u = User.objects.create_user(phone=phone, full_name=name, status=UserStatus.ACTIVE)
    u.telegram_user_id = tg
    u.telegram_link_status = TelegramLinkStatus.LINKED
    u.save()
    return u


org = Organization.objects.create(name="Boyterak", slug="boyterak")
market = Market.objects.create(organization=org, name="Boyterak bozori", code="BT")
sector = Sector.objects.create(market=market, name="A sektor", code="A")
place = MarketPlace.objects.create(sector=sector, code="A-024", status=MarketPlaceStatus.OCCUPIED)

seller = user("+998901234567", "Ali Valiyev", 9001)
tenant = Tenant.objects.create(user=seller, market=market)
today = business_today()
RentalContract.objects.create(tenant=tenant, market_place=place, daily_rate=5_000_000,
                              start_date=today - timedelta(days=9))
RoleAssignment.objects.create(user=seller, role=Role.SELLER)

collector = user("+998907654321", "Javlon Pattachi", 9002)
RoleAssignment.objects.create(user=collector, role=Role.COLLECTOR, sector=sector)
CollectorAssignment.objects.create(collector=collector, sector=sector)

cashier = user("+998901230003", "Kassir Aliyev", 9003)
RoleAssignment.objects.create(user=cashier, role=Role.CASHIER, market=market)

call_command("generate_daily_charges", from_date=str(today - timedelta(days=9)),
             to_date=str(today), no_lock=True)
from apps.billing.models import DailyCharge  # noqa: E402

print("charges:", DailyCharge.objects.count(), "today:", today)
