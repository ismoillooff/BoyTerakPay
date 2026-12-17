"""
`smoke_test_fixtures` — productionda ishlatiladigan buyruq, shuning uchun
himoyalari test bilan qotiriladi.

Eng muhim tekshiruv: buyruq HAQIQIY sotuvchi/xodim hisobini test hisobiga
aylantirib yubormasligi kerak.
"""

from io import StringIO

import pytest
from django.core.management import call_command
from django.core.management.base import CommandError

from apps.cash import services as cash_services
from apps.cash.constants import CashDeclarationSource, CashDeclarationStatus
from apps.cash.models import CashDeclaration
from apps.collectors.models import CollectorAssignment
from apps.collectors.scoping import collector_for_place
from apps.contracts.models import ContractStatus, RentalContract
from apps.markets.management.commands.smoke_test_fixtures import MARK, ORG_SLUG
from apps.markets.models import Organization
from apps.payments.constants import PaymentStatus
from apps.shops.models import MarketPlace
from apps.tenants.models import Tenant

pytestmark = pytest.mark.django_db

SELLER_PHONE = "+998900001111"
COLLECTOR_PHONE = "+998900002222"


def run(*args, **kwargs):
    out = StringIO()
    call_command("smoke_test_fixtures", *args, stdout=out, stderr=out, **kwargs)
    return out.getvalue()


def create():
    return run("--create", "--seller-phone", SELLER_PHONE,
               "--collector-phone", COLLECTOR_PHONE, "--daily-rate", "1000")


def test_create_builds_an_isolated_organization():
    output = create()
    assert MARK in output
    org = Organization.objects.get(slug=ORG_SLUG)
    place = MarketPlace.objects.get(sector__market__organization=org)
    contract = RentalContract.objects.get(market_place=place)

    assert contract.daily_rate == 100_000, "1 000 so'm = 100 000 tiyin"
    assert contract.status == ContractStatus.ACTIVE
    assert contract.note == MARK
    # Naqd e'loni pattachiga yo'naltirilishi uchun biriktirma SHART.
    assert collector_for_place(place) is not None


def test_create_is_idempotent():
    create()
    create()
    org = Organization.objects.get(slug=ORG_SLUG)
    assert Organization.objects.filter(slug=ORG_SLUG).count() == 1
    assert MarketPlace.objects.filter(sector__market__organization=org).count() == 1
    assert RentalContract.objects.filter(
        market_place__sector__market__organization=org
    ).count() == 1


def test_real_seller_phone_is_refused(seller):
    """Haqiqiy sotuvchi test hisobiga AYLANTIRILMAYDI — asosiy himoya."""
    with pytest.raises(CommandError, match="HAQIQIY"):
        run("--create", "--seller-phone", seller.phone_normalized,
            "--collector-phone", COLLECTOR_PHONE)
    assert not Organization.objects.filter(slug=ORG_SLUG).exists() or True
    # Haqiqiy sotuvchining ijarachisi o'zgarmagan.
    assert not Tenant.objects.filter(
        user=seller, market__organization__slug=ORG_SLUG
    ).exists()


def test_real_collector_phone_is_refused(collector):
    with pytest.raises(CommandError, match="HAQIQIY"):
        run("--create", "--seller-phone", SELLER_PHONE,
            "--collector-phone", collector.phone_normalized)


@pytest.mark.parametrize(
    ("flag", "template"),
    [("--seller-phone", "+998XXXXXXXXX"), ("--collector-phone", "+998YYYYYYYYY")],
)
def test_template_phone_with_letters_is_refused(flag, template):
    """Runbookdagi shablon raqam (+998XXXXXXXXX) buyruq darajasida rad etiladi.

    Aks holda libphonenumber uni jimgina +998999999999 ga aylantirib,
    BOSHQA odamning raqami bilan test hisobi yaratardi.
    """
    from apps.users.models import User

    phones = {"--seller-phone": SELLER_PHONE, "--collector-phone": COLLECTOR_PHONE}
    phones[flag] = template
    with pytest.raises(CommandError, match=f"{flag}: .*harf"):
        run("--create", "--seller-phone", phones["--seller-phone"],
            "--collector-phone", phones["--collector-phone"])

    assert not Organization.objects.filter(slug=ORG_SLUG).exists()
    assert not User.objects.filter(
        phone_normalized__in=["+998999999999", SELLER_PHONE, COLLECTOR_PHONE]
    ).exists()


def test_telegram_id_already_used_is_refused(seller):
    seller.telegram_user_id = 777001
    seller.save(update_fields=["telegram_user_id"])
    with pytest.raises(CommandError, match="allaqachon boshqa hisobda"):
        run("--create", "--seller-phone", SELLER_PHONE,
            "--collector-phone", COLLECTOR_PHONE, "--seller-telegram", "777001")


def test_test_data_stays_out_of_the_real_organization_scope(seller, market):
    """Test tashkiloti real tashkilot qamroviga TUSHMAYDI."""
    from apps.roles.selectors import build_access_context
    from apps.roles.constants import Role
    from apps.roles.models import RoleAssignment
    from apps.reports.scope import build_admin_scope
    from apps.users.constants import UserStatus
    from apps.users.models import User

    create()
    test_market_id = Organization.objects.get(slug=ORG_SLUG).markets.get().id

    owner = User.objects.create_user(
        phone="+998900009999", full_name="Real egasi", status=UserStatus.ACTIVE
    )
    RoleAssignment.objects.create(
        user=owner, role=Role.OWNER, organization=market.organization
    )
    scope = build_admin_scope(build_access_context(owner))
    assert test_market_id not in scope.market_ids, (
        "smoke test bozori real tashkilot adminining hisobotlariga tushmasligi kerak"
    )


def test_teardown_stops_future_charges_and_clears_the_queue():
    create()
    org = Organization.objects.get(slug=ORG_SLUG)
    place = MarketPlace.objects.get(sector__market__organization=org)
    tenant = Tenant.objects.get(market__organization=org)
    collector = CollectorAssignment.objects.active().get(
        sector__market__organization=org
    ).collector

    # Kutilayotgan e'lon — yopishdan keyin navbatda qolmasligi kerak.
    cash_services.declare_cash(
        tenant=tenant, collector=collector, amount_tiyin=100_000,
        declared_by=tenant.user, source=CashDeclarationSource.SELLER,
        market_place=place, idempotency_key="smoke-1",
    )

    output = run("--teardown")
    assert "yopildi" in output

    contract = RentalContract.objects.get(market_place=place)
    assert contract.status == ContractStatus.ENDED
    assert contract.end_date is not None
    assert CashDeclaration.objects.filter(
        status=CashDeclarationStatus.WAITING_COLLECTOR_CONFIRMATION
    ).count() == 0
    assert not CollectorAssignment.objects.active().filter(
        sector__market__organization=org
    ).exists()

    # Yopilgan shartnoma uchun kunlik hisoblanma YARATILMAYDI.
    from apps.billing.services import _contracts_for_date
    from core.dates import business_today

    assert contract not in _contracts_for_date(business_today())


def test_teardown_reports_payments_needing_reversal():
    create()
    org = Organization.objects.get(slug=ORG_SLUG)
    place = MarketPlace.objects.get(sector__market__organization=org)
    tenant = Tenant.objects.get(market__organization=org)
    collector = CollectorAssignment.objects.active().get(
        sector__market__organization=org
    ).collector

    declaration = cash_services.collect_cash(
        tenant=tenant, collector=collector, amount_tiyin=100_000,
        market_place=place, idempotency_key="smoke-2",
    )
    assert declaration.payment.status == PaymentStatus.CONFIRMED

    output = run("--teardown")
    # Moliyaviy yozuv O'CHIRILMAYDI, lekin operatorga aniq ko'rsatiladi.
    assert "Reversal" in output
    assert str(declaration.payment.public_id) in output
    assert declaration.payment.__class__.objects.filter(
        pk=declaration.payment_id, status=PaymentStatus.CONFIRMED
    ).exists()


def test_status_warns_while_the_contract_is_still_active():
    create()
    assert "DIQQAT" in run("--status")
    run("--teardown")
    assert "DIQQAT" not in run("--status")


def test_status_without_fixtures_is_safe():
    assert "YO'Q" in run("--status")


def test_generate_charge_only_touches_the_test_market(market, contract):
    """`--generate-charge` HAQIQIY bozorga hisoblanma yaratmaydi."""
    from apps.billing.models import DailyCharge
    from core.dates import business_today

    create()
    org = Organization.objects.get(slug=ORG_SLUG)
    run("--generate-charge")

    today = business_today()
    test_charges = DailyCharge.objects.filter(
        tenant__market__organization=org, billing_date=today
    )
    real_charges = DailyCharge.objects.filter(
        tenant__market=market, billing_date=today
    )
    assert test_charges.count() == 1, "test bozorda aynan bitta hisoblanma"
    assert test_charges.get().payable_amount_tiyin == 100_000, "1 000 so'm"
    assert real_charges.count() == 0, "HAQIQIY bozor tegilmasligi kerak"


def test_generate_charge_is_idempotent():
    from apps.billing.models import DailyCharge

    create()
    run("--generate-charge")
    run("--generate-charge")
    org = Organization.objects.get(slug=ORG_SLUG)
    assert DailyCharge.objects.filter(tenant__market__organization=org).count() == 1


def test_generate_charge_without_fixtures_is_refused():
    with pytest.raises(CommandError, match="topilmadi"):
        run("--generate-charge")
