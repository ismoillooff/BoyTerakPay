"""
Demo tuzilma va sinov hisoblarini yaratadi.

Idempotent: qayta ishga tushirilganda dublikat yaratmaydi.
Faqat development uchun — productionda ishlatilmasin.
"""

from __future__ import annotations

from datetime import date

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from apps.collectors.models import CollectorAssignment
from apps.contracts.models import ContractStatus, RentalContract
from apps.markets.models import Market, Organization
from apps.roles.constants import Role
from apps.roles.models import RoleAssignment
from apps.sectors.models import Sector
from apps.shops.models import MarketPlace, MarketPlaceStatus
from apps.tenants.models import Tenant
from apps.users.constants import UserStatus
from apps.users.models import User
from core.money import to_tiyin
from core.phone import PhoneError, normalize_phone


class Command(BaseCommand):
    help = "Demo bozor tuzilmasi va sinov hisoblarini yaratadi."

    def add_arguments(self, parser):
        parser.add_argument("--seller-phone", required=True, help="Sotuvchi telefoni")
        parser.add_argument("--collector-phone", help="Pattachi telefoni")
        parser.add_argument("--cashier-phone", help="Kassir telefoni")
        parser.add_argument("--admin-phone", help="Bozor administratori telefoni")
        parser.add_argument("--seller-name", default="Ali Valiyev")
        parser.add_argument("--collector-name", default="Javlon Karimov")
        parser.add_argument("--daily-rate", default="50000", help="Kunlik ijara, UZS")

    @transaction.atomic
    def handle(self, *args, **options):
        if not settings.DEBUG:
            raise CommandError("seed_demo faqat DEBUG rejimida ishlaydi.")

        org, _ = Organization.objects.get_or_create(
            slug="boyterak", defaults={"name": "Boyterak Savdo"}
        )
        market, _ = Market.objects.get_or_create(
            organization=org, code="BT",
            defaults={"name": "Boyterak bozori", "address": "Toshkent"},
        )
        sector_a, _ = Sector.objects.get_or_create(
            market=market, code="A", defaults={"name": "A sektor"}
        )
        sector_b, _ = Sector.objects.get_or_create(
            market=market, code="B", defaults={"name": "B sektor"}
        )

        # Savdo joylari: A-001..A-030, B-001..B-020
        created_places = 0
        for sector, count in ((sector_a, 30), (sector_b, 20)):
            for i in range(1, count + 1):
                _, made = MarketPlace.objects.get_or_create(
                    sector=sector, code=f"{sector.code}-{i:03d}"
                )
                created_places += int(made)

        self.stdout.write(f"Tuzilma: {market.name} / 2 sektor / {created_places} yangi savdo joyi")

        # --- Sotuvchi
        seller = self._upsert_user(options["seller_phone"], options["seller_name"])
        place = MarketPlace.objects.get(sector=sector_a, code="A-024")
        place.status = MarketPlaceStatus.OCCUPIED
        place.save(update_fields=["status"])

        tenant, _ = Tenant.objects.get_or_create(user=seller, market=market)
        contract = RentalContract.objects.filter(
            market_place=place, status=ContractStatus.ACTIVE
        ).first()
        if contract is None:
            RentalContract.objects.create(
                tenant=tenant,
                market_place=place,
                daily_rate=to_tiyin(options["daily_rate"]),
                start_date=date.today(),
            )
        self._grant(seller, Role.SELLER)
        self.stdout.write(
            f"Sotuvchi: {seller.full_name} / A-024 / {options['daily_rate']} UZS kuniga"
        )

        # --- Pattachi
        if options.get("collector_phone"):
            collector = self._upsert_user(
                options["collector_phone"], options["collector_name"]
            )
            self._grant(collector, Role.COLLECTOR, sector=sector_a)
            CollectorAssignment.objects.get_or_create(
                collector=collector, sector=sector_a,
                defaults={"status": "ACTIVE"},
            )
            self.stdout.write(f"Pattachi: {collector.full_name} / A sektor")

        # --- Kassir
        if options.get("cashier_phone"):
            cashier = self._upsert_user(options["cashier_phone"], "Kassir")
            self._grant(cashier, Role.CASHIER, market=market)
            self.stdout.write(f"Kassir: {cashier.full_name}")

        # --- Bozor administratori
        if options.get("admin_phone"):
            admin = self._upsert_user(options["admin_phone"], "Bozor administratori")
            self._grant(admin, Role.MARKET_ADMIN, market=market)
            self.stdout.write(f"Administrator: {admin.full_name}")

        self.stdout.write(self.style.SUCCESS("Demo ma'lumotlar tayyor."))

    # ------------------------------------------------------------------
    def _upsert_user(self, phone: str, name: str) -> User:
        try:
            normalized = normalize_phone(phone)
        except PhoneError as exc:
            raise CommandError(f"{phone}: {exc}") from exc

        user = User.objects.filter(phone_normalized=normalized).first()
        if user is None:
            user = User.objects.create_user(
                phone=normalized, full_name=name, status=UserStatus.INVITED
            )
        return user

    def _grant(self, user: User, role: str, *, market=None, sector=None) -> None:
        RoleAssignment.objects.get_or_create(
            user=user, role=role, market=market, sector=sector,
            organization=None, status="ACTIVE",
        )
