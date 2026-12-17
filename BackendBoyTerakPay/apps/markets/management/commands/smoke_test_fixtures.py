"""
Productionda XAVFSIZ smoke test uchun ajratilgan ma'lumotlar.

Nima uchun kerak: «Naqd berdim → pattachiga Telegram xabar → TASDIQLASH /
BEKOR QILISH» oqimini jonli tizimda ko'z bilan tekshirish kerak, lekin bu
oqim HAQIQIY pul yozuvlarini yaratadi — haqiqiy sotuvchining qarzini
kamaytiradi va unga haqiqiy xabar yuboradi. Shuning uchun test uchun
butunlay ALOHIDA tashkilot ishlatiladi.

Nima uchun aynan Organization (Market emas): admin hisobotlarining qamrovi
rol biriktirmasidan chiqadi (`apps.reports.scope._full_market_ids`) —
tashkilot darajasidagi grant FAQAT o'sha tashkilotning bozorlarini beradi.
Ya'ni real tashkilotga biriktirilgan admin bu yerdagi hisoblanma, to'lov va
qarzni hisobotlarida UMUMAN ko'rmaydi. Alohida bozor bunday kafolat bermaydi.

Buyruq hech qachon smoke-test tashkiloti TASHQARISIDAGI biror obyektni
yaratmaydi yoki o'zgartirmaydi; telefon raqami allaqachon haqiqiy
ijarachi/rolga tegishli bo'lsa — ishni RAD ETADI.

    manage.py smoke_test_fixtures --status
    manage.py smoke_test_fixtures --create \
        --seller-phone +998901112233 --collector-phone +998901112244 \
        [--seller-telegram 123456789] [--collector-telegram 987654321] \
        [--daily-rate 1000]
    manage.py smoke_test_fixtures --teardown
"""

from __future__ import annotations

from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.db.models import Count
from django.utils import timezone

from apps.billing.models import DailyCharge
from apps.cash.constants import CashDeclarationStatus
from apps.cash.models import CashDeclaration
from apps.collectors.models import CollectorAssignment, CollectorAssignmentStatus
from apps.contracts.models import ContractStatus, RentalContract
from apps.markets.models import Market, Organization
from apps.payments.constants import PaymentStatus
from apps.payments.models import Payment
from apps.roles.constants import Role
from apps.roles.models import RoleAssignment
from apps.sectors.models import Sector
from apps.shops.models import MarketPlace, MarketPlaceStatus
from apps.tenants.models import Tenant
from apps.users.constants import TelegramLinkStatus, UserStatus
from apps.users.models import User
from core.dates import business_today
from core.money import MoneyError, format_sum, to_tiyin
from core.phone import PhoneError, normalize_phone

#: Belgi — barcha obyekt nomlarida va izohlarida turadi, shunda jonli
#: bazada test yozuvlarini bir qarashda ajratib olish mumkin.
MARK = "SMOKE_TEST"
ORG_SLUG = "smoke-test"
MARKET_CODE = "ZZSMOKE"
SECTOR_CODE = "ZZ"
PLACE_CODE = "TEST-001"


class Command(BaseCommand):
    help = "Productionda xavfsiz smoke test uchun ajratilgan tashkilot/sotuvchi/pattachi."

    def add_arguments(self, parser):
        mode = parser.add_mutually_exclusive_group()
        mode.add_argument("--create", action="store_true", help="Yaratadi (idempotent).")
        mode.add_argument("--teardown", action="store_true",
                          help="Shartnomani yopadi — keyingi kunlik hisoblanmalar to'xtaydi.")
        mode.add_argument("--status", action="store_true", help="Holatni ko'rsatadi (standart).")
        mode.add_argument(
            "--generate-charge", action="store_true",
            help="Bugungi hisoblanmani FAQAT smoke test bozori uchun yaratadi.",
        )
        parser.add_argument("--seller-phone", help="Test sotuvchi telefoni (+998...).")
        parser.add_argument("--collector-phone", help="Test pattachi telefoni (+998...).")
        parser.add_argument("--seller-telegram", type=int,
                            help="Telegram user id — berilsa darhol ulanadi.")
        parser.add_argument("--collector-telegram", type=int,
                            help="Telegram user id — berilsa darhol ulanadi.")
        parser.add_argument("--daily-rate", default="1000",
                            help="Kunlik ijara, UZS (standart 1000 — eng kichik sinov summasi).")

    def handle(self, *args, **options):
        if options["create"]:
            return self._create(options)
        if options["generate_charge"]:
            return self._generate_charge()
        if options["teardown"]:
            return self._teardown()
        return self._status()

    # ------------------------------------------------------------------ yaratish
    @transaction.atomic
    def _create(self, options):
        seller_phone = self._phone(options.get("seller_phone"), "--seller-phone")
        collector_phone = self._phone(options.get("collector_phone"), "--collector-phone")
        if seller_phone == collector_phone:
            raise CommandError("Sotuvchi va pattachi telefoni bir xil bo'lmasligi kerak.")
        try:
            daily_rate = to_tiyin(options["daily_rate"])
        except MoneyError as exc:
            raise CommandError(f"--daily-rate noto'g'ri: {exc}") from exc
        if daily_rate <= 0:
            raise CommandError("--daily-rate musbat bo'lishi kerak.")

        org, created_org = Organization.objects.get_or_create(
            slug=ORG_SLUG, defaults={"name": f"{MARK} ORG"}
        )
        market, _ = Market.objects.get_or_create(
            organization=org, code=MARKET_CODE,
            defaults={"name": f"{MARK} MARKET", "address": MARK},
        )
        sector, _ = Sector.objects.get_or_create(
            market=market, code=SECTOR_CODE, defaults={"name": f"{MARK} SEKTOR"}
        )
        place, _ = MarketPlace.objects.get_or_create(
            sector=sector, code=PLACE_CODE,
            defaults={"status": MarketPlaceStatus.OCCUPIED},
        )

        seller = self._ensure_user(seller_phone, f"{MARK} SELLER", org,
                                   options.get("seller_telegram"))
        collector = self._ensure_user(collector_phone, f"{MARK} COLLECTOR", org,
                                      options.get("collector_telegram"))

        tenant, _ = Tenant.objects.get_or_create(
            user=seller, market=market,
            defaults={"display_name": f"{MARK} SELLER", "notes": MARK},
        )
        self._ensure_role(seller, Role.SELLER, organization=None)
        self._ensure_role(collector, Role.COLLECTOR, sector=sector)

        if not CollectorAssignment.objects.active().filter(
            collector=collector, sector=sector
        ).exists():
            CollectorAssignment.objects.create(collector=collector, sector=sector)

        contract = RentalContract.objects.filter(
            market_place=place, status=ContractStatus.ACTIVE
        ).first()
        if contract is None:
            contract = RentalContract.objects.create(
                tenant=tenant, market_place=place, daily_rate=daily_rate,
                start_date=business_today(), note=MARK,
            )
        elif contract.tenant_id != tenant.id:
            raise CommandError(
                f"{PLACE_CODE} da begona amaldagi shartnoma bor (id={contract.id}) — to'xtatildi."
            )

        self.stdout.write(self.style.SUCCESS(f"{MARK} tayyor."))
        if created_org:
            self.stdout.write(f"  Tashkilot YARATILDI: {org.name} (slug={org.slug})")
        self.stdout.write(f"  Bozor:     {market.name} [{market.code}] · id={market.id}")
        self.stdout.write(f"  Savdo joyi: {place.code}")
        self.stdout.write(f"  Sotuvchi:  {seller.full_name} · {seller.phone_normalized} · "
                          f"telegram={seller.telegram_user_id or 'ULANMAGAN'}")
        self.stdout.write(f"  Pattachi:  {collector.full_name} · {collector.phone_normalized} · "
                          f"telegram={collector.telegram_user_id or 'ULANMAGAN'}")
        self.stdout.write(f"  Kunlik ijara: {format_sum(contract.daily_rate)}")
        self.stdout.write("")
        self.stdout.write("Keyingi qadam: bugungi hisoblanmani FAQAT shu bozor uchun yaratish —")
        self.stdout.write("  manage.py smoke_test_fixtures --generate-charge")
        self.stdout.write("Test tugagach ALBATTA:  manage.py smoke_test_fixtures --teardown")

    def _phone(self, raw, flag):
        if not raw:
            raise CommandError(f"{flag} majburiy.")
        try:
            return normalize_phone(raw)
        except PhoneError as exc:
            raise CommandError(f"{flag}: {exc}") from exc

    def _ensure_user(self, phone, name, org, telegram_id):
        """Foydalanuvchini oladi yoki yaratadi — HAQIQIY hisobga tegmasdan."""
        user = User.objects.filter(phone_normalized=phone).first()
        if user is None:
            user = User.objects.create_user(
                phone=phone, full_name=name, status=UserStatus.ACTIVE
            )
        else:
            self._refuse_if_real(user, org)
            if user.status != UserStatus.ACTIVE:
                user.status = UserStatus.ACTIVE
                user.save(update_fields=["status", "updated_at"])
        if telegram_id and user.telegram_user_id != telegram_id:
            clash = User.objects.filter(telegram_user_id=telegram_id).exclude(pk=user.pk).first()
            if clash is not None:
                raise CommandError(
                    f"telegram id {telegram_id} allaqachon boshqa hisobda "
                    f"(id={clash.id}) — to'xtatildi."
                )
            user.telegram_user_id = telegram_id
            user.telegram_link_status = TelegramLinkStatus.LINKED
            user.save(update_fields=["telegram_user_id", "telegram_link_status", "updated_at"])
        return user

    def _refuse_if_real(self, user, org):
        """Haqiqiy sotuvchi/xodimni test hisobiga AYLANTIRMAYMIZ."""
        foreign_tenant = (
            Tenant.objects.filter(user=user)
            .exclude(market__organization=org)
            .exists()
        )
        foreign_role = (
            RoleAssignment.objects.active()
            .filter(user=user)
            .exclude(sector__market__organization=org)
            .exclude(market__organization=org)
            .exclude(organization=org)
            .exclude(organization__isnull=True, market__isnull=True, sector__isnull=True)
            .exists()
        )
        if foreign_tenant or foreign_role:
            raise CommandError(
                f"{user.phone_normalized} HAQIQIY tizim hisobi "
                f"(ijarachi/rol boshqa tashkilotda) — smoke test uchun ishlatilmaydi. "
                "Boshqa telefon bering."
            )

    def _ensure_role(self, user, role, *, organization=None, market=None, sector=None):
        exists = RoleAssignment.objects.active().filter(
            user=user, role=role, organization=organization, market=market, sector=sector
        ).exists()
        if not exists:
            RoleAssignment.objects.create(
                user=user, role=role, organization=organization,
                market=market, sector=sector, note=MARK,
            )

    # ------------------------------------------------------- hisoblanma
    def _generate_charge(self):
        """Bugungi hisoblanma — FAQAT smoke test bozori uchun.

        Nima uchun alohida flag: `generate_daily_charges --market-id NN` da
        raqamni xato tersa HAQIQIY bozorga hisoblanma yaratiladi. Bu yerda
        bozor id si smoke-test tashkilotidan olinadi, ya'ni xato bozorni
        ko'rsatish imkoni YO'Q.
        """
        from django.core.management import call_command

        market = Market.objects.filter(organization__slug=ORG_SLUG).first()
        if market is None:
            raise CommandError(
                f"{MARK} bozori topilmadi — avval --create qiling."
            )
        contract = RentalContract.objects.filter(
            market_place__sector__market=market, status=ContractStatus.ACTIVE
        ).first()
        if contract is None:
            raise CommandError(
                f"{MARK} da amaldagi shartnoma yo'q — avval --create qiling "
                "(yoki --teardown dan keyin qayta --create)."
            )

        today = business_today()
        self.stdout.write(f"Bozor: {market.name} (id={market.id}) · biznes kuni: {today}")
        self.stdout.write("--- quruq yugurish ---")
        call_command("generate_daily_charges", market_id=[market.id], dry_run=True,
                     stdout=self.stdout)
        self.stdout.write("--- yozish ---")
        call_command("generate_daily_charges", market_id=[market.id], stdout=self.stdout)

        charges = DailyCharge.objects.filter(
            tenant__market=market, billing_date=today
        ).values_list("status", "payable_amount_tiyin")
        self.stdout.write("")
        if charges:
            for status, payable in charges:
                self.stdout.write(self.style.SUCCESS(
                    f"  Hisoblanma: {status} · {format_sum(payable)}"
                ))
        else:
            self.stdout.write(self.style.WARNING("  Hisoblanma yaratilmadi."))

    # ------------------------------------------------------------------ yopish
    @transaction.atomic
    def _teardown(self):
        org = Organization.objects.filter(slug=ORG_SLUG).first()
        if org is None:
            raise CommandError(f"{MARK} tashkiloti topilmadi — yopish uchun narsa yo'q.")
        today = business_today()

        # 1) Shartnomani yopamiz — keyingi kunlik hisoblanmalar TO'XTAYDI
        #    (generate_charges faqat ACTIVE va sanani qamrab olganlarni oladi).
        contracts = RentalContract.objects.filter(
            market_place__sector__market__organization=org, status=ContractStatus.ACTIVE
        )
        ended = 0
        for contract in contracts:
            contract.status = ContractStatus.ENDED
            contract.end_date = today
            contract.save(update_fields=["status", "end_date", "updated_at"])
            ended += 1

        # 2) Ochiq naqd e'lonlari pattachining navbatida osilib qolmasin.
        waiting = CashDeclaration.objects.filter(
            tenant__market__organization=org,
            status=CashDeclarationStatus.WAITING_COLLECTOR_CONFIRMATION,
        )
        cancelled = waiting.update(status=CashDeclarationStatus.CANCELLED, resolved_at=None)

        # 3) Pattachi biriktirmasini bekor qilamiz.
        # `valid_to` — DateTimeField: `date` berilsa naive datetime bo'lib
        # ketadi (vaqt mintaqasi ogohlantirishi va noto'g'ri chegaralar).
        revoked = CollectorAssignment.objects.active().filter(
            sector__market__organization=org
        ).update(status=CollectorAssignmentStatus.REVOKED, valid_to=timezone.now())

        self.stdout.write(self.style.SUCCESS(f"{MARK} yopildi."))
        self.stdout.write(f"  Yopilgan shartnoma: {ended} (keyingi hisoblanmalar to'xtadi)")
        self.stdout.write(f"  Bekor qilingan kutilayotgan e'lon: {cancelled}")
        self.stdout.write(f"  Bekor qilingan pattachi biriktirmasi: {revoked}")

        # 4) Moliyaviy yozuvlar O'CHIRILMAYDI (F-3). Reversal — admin qaroriga.
        payments = Payment.objects.filter(
            tenant__market__organization=org, status=PaymentStatus.CONFIRMED
        ).values_list("public_id", "amount_tiyin")
        if payments:
            self.stdout.write("")
            self.stdout.write(self.style.WARNING(
                "Tasdiqlangan test to'lovlari bor — ular O'CHIRILMAYDI. "
                "Kerak bo'lsa admin panelda reversal qiling "
                "(/payments/<id> → «Reversal qilish»; `payment.reverse` ruxsati "
                "OWNER yoki FINANCE_ADMIN da):"
            ))
            for public_id, amount in payments:
                self.stdout.write(f"  - {public_id}  {format_sum(amount)}")

    # ------------------------------------------------------------------ holat
    def _status(self):
        org = Organization.objects.filter(slug=ORG_SLUG).first()
        if org is None:
            self.stdout.write(self.style.WARNING(
                f"{MARK} tashkiloti YO'Q. Yaratish uchun: --create "
                "--seller-phone ... --collector-phone ..."
            ))
            self._warn_global_admins()
            return

        market = Market.objects.filter(organization=org).first()
        place = MarketPlace.objects.filter(sector__market__organization=org).first()
        contract = RentalContract.objects.filter(
            market_place__sector__market__organization=org
        ).order_by("-id").first()
        tenants = Tenant.objects.filter(market__organization=org).select_related("user")
        collectors = CollectorAssignment.objects.active().filter(
            sector__market__organization=org
        ).select_related("collector")

        self.stdout.write(self.style.SUCCESS(f"{MARK} mavjud: {org.name}"))
        self.stdout.write(
            f"  Bozor:      {market.name if market else '—'}"
            + (f" · id={market.id}" if market else "")
        )
        self.stdout.write(f"  Savdo joyi: {place.code if place else '—'}")
        for tenant in tenants:
            user = tenant.user
            self.stdout.write(
                f"  Sotuvchi:   {user.full_name} · {user.phone_normalized} · "
                f"telegram={user.telegram_user_id or 'ULANMAGAN'} · {user.status}"
            )
        for assignment in collectors:
            user = assignment.collector
            self.stdout.write(
                f"  Pattachi:   {user.full_name} · {user.phone_normalized} · "
                f"telegram={user.telegram_user_id or 'ULANMAGAN'} · {user.status}"
            )
        if contract is not None:
            self.stdout.write(
                f"  Shartnoma:  {contract.status} · {format_sum(contract.daily_rate)}/kun · "
                f"{contract.start_date} → {contract.end_date or 'muddatsiz'}"
            )
            if contract.status == ContractStatus.ACTIVE:
                self.stdout.write(self.style.WARNING(
                    "  DIQQAT: shartnoma AMALDA — har kuni yangi hisoblanma yaratiladi. "
                    "Test tugagach --teardown qiling."
                ))

        
        self.stdout.write("")
        self.stdout.write("  Hisoblanmalar: " + str(
            DailyCharge.objects.filter(tenant__market__organization=org).count()
        ))
        declarations = CashDeclaration.objects.filter(tenant__market__organization=org)
        self.stdout.write("  Naqd e'lonlari: " + (", ".join(
            f"{row['status']}={row['n']}" for row in
            declarations.values("status").annotate(n=Count("id"))
        ) or "0"))
        payments = Payment.objects.filter(tenant__market__organization=org)
        self.stdout.write("  To'lovlar: " + (", ".join(
            f"{p.status}={format_sum(p.amount_tiyin)}" for p in payments
        ) or "0"))
        self._warn_global_admins()

    def _warn_global_admins(self):
        """Qamrovsiz (global) rol test ma'lumotini hisobotlarda KO'RADI."""
        global_grants = RoleAssignment.objects.active().filter(
            organization__isnull=True, market__isnull=True, sector__isnull=True
        ).exclude(role__in=[Role.SELLER]).select_related("user")
        if not global_grants:
            return
        self.stdout.write("")
        self.stdout.write(self.style.WARNING(
            "Qamrovi belgilanmagan (global) rollar bor — bu hisoblar test "
            "ma'lumotini O'Z hisobotlarida ko'rishi mumkin:"
        ))
        for grant in global_grants:
            self.stdout.write(f"  - {grant.user.full_name}: {grant.role}")
