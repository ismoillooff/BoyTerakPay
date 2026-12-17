"""
Naqd zanjirining uchdan-uchgacha invariantlari.

Alohida modullardagi testlar har bir bo'g'inni tekshiradi; bu yerda ZANJIR
butunligicha yuriladi: sotuvchi «berdim» → pattachi tasdiqladi → kassaga
topshirdi → kassir qabul qildi → bankka topshirildi. Har bosqichda pul
QAYERDA turganini tekshiramiz, chunki bitta bo'g'indagi xato faqat shu
ketma-ketlikda ko'rinadi.
"""

import pytest

from apps.cash import services as cash_services
from apps.cash.constants import CashDeclarationSource, CashDeclarationStatus
from apps.cashbox import selectors, services
from apps.cashbox.constants import HandoverStatus
from apps.payments import services as payment_services
from apps.payments.constants import PaymentStatus
from apps.roles.constants import Role
from apps.roles.models import RoleAssignment
from apps.tenants.models import Tenant
from apps.users.constants import UserStatus
from core.exceptions import ConflictError, ValidationError


@pytest.fixture
def finance_admin_org(db, organization):
    from apps.users.models import User

    user = User.objects.create_user(
        phone="+998900000009", full_name="Moliya administratori", status=UserStatus.ACTIVE
    )
    RoleAssignment.objects.create(
        user=user, role=Role.FINANCE_ADMIN, organization=organization
    )
    return user


def _tenant(seller):
    return Tenant.objects.get(user=seller)


def test_chain_from_seller_declaration_to_cashbox(
    seller, collector, cashier, market, place_a024, contract
):
    declaration = cash_services.declare_cash(
        tenant=_tenant(seller),
        collector=collector,
        amount_tiyin=1_000_000,
        declared_by=seller,
        source=CashDeclarationSource.SELLER,
        market_place=place_a024,
        idempotency_key="chain-1",
    )
    # F-10: e'lon to'lov emas — pattachi qo'lidagi naqd o'zgarmaydi.
    assert selectors.collector_cash_balance(collector.id).in_hand_tiyin == 0

    declaration = cash_services.confirm_declaration(declaration, collector=collector)
    assert declaration.payment.status == PaymentStatus.CONFIRMED
    assert selectors.collector_cash_balance(collector.id).in_hand_tiyin == 1_000_000

    # Takroriy tasdiq — ikkinchi to'lov YARATILMAYDI.
    repeated = cash_services.confirm_declaration(declaration, collector=collector)
    assert repeated.payment_id == declaration.payment_id
    assert selectors.collector_cash_balance(collector.id).in_hand_tiyin == 1_000_000

    handover = services.create_handover(
        collector=collector, market=market, amount_tiyin=1_000_000, idempotency_key="chain-h1"
    )
    balance = selectors.collector_cash_balance(collector.id)
    assert balance.in_hand_tiyin == 1_000_000, "kutilayotgan topshiriq qo'ldagini kamaytirmaydi"
    assert balance.available_to_hand_over_tiyin == 0, "o'sha pulni ikkinchi marta topshirib bo'lmaydi"
    assert selectors.cashbox_balance(market.id) == 0, "kassir tasdiqlamaguncha kassa bo'sh"

    handover = services.confirm_handover(handover, cashier=cashier)
    assert handover.status == HandoverStatus.CONFIRMED
    assert selectors.collector_cash_balance(collector.id).in_hand_tiyin == 0
    assert selectors.cashbox_balance(market.id) == 1_000_000

    # Takroriy qabul — kassaga ikkinchi kirim yozilmaydi.
    services.confirm_handover(handover, cashier=cashier)
    assert selectors.cashbox_balance(market.id) == 1_000_000


def test_handover_cannot_exceed_cash_in_hand(seller, collector, market, place_a024, contract):
    cash_services.collect_cash(
        tenant=_tenant(seller), collector=collector, amount_tiyin=500_000,
        market_place=place_a024, idempotency_key="chain-2",
    )
    with pytest.raises(services.InsufficientCash):
        services.create_handover(collector=collector, market=market, amount_tiyin=600_000)


def test_disputed_handover_freezes_the_amount(
    seller, collector, cashier, market, place_a024, contract
):
    cash_services.collect_cash(
        tenant=_tenant(seller), collector=collector, amount_tiyin=300_000,
        market_place=place_a024, idempotency_key="chain-3",
    )
    handover = services.create_handover(
        collector=collector, market=market, amount_tiyin=300_000, idempotency_key="chain-h3"
    )
    with pytest.raises(ValidationError):
        services.dispute_handover(
            handover, cashier=cashier, counted_amount_tiyin=200_000, note=""
        )

    handover.refresh_from_db()
    handover = services.dispute_handover(
        handover, cashier=cashier, counted_amount_tiyin=200_000, note="Kam chiqdi"
    )
    balance = selectors.collector_cash_balance(collector.id)
    assert handover.status == HandoverStatus.DISPUTED
    assert balance.in_hand_tiyin == 300_000, "nizo pulni kassaga o'tkazmaydi"
    assert balance.available_to_hand_over_tiyin == 0, "nizoli summa band turadi"
    assert selectors.cashbox_balance(market.id) == 0


def test_bank_deposit_cannot_exceed_cashbox_balance(
    seller, collector, cashier, market, place_a024, contract, finance_admin_org
):
    cash_services.collect_cash(
        tenant=_tenant(seller), collector=collector, amount_tiyin=500_000,
        market_place=place_a024, idempotency_key="chain-4",
    )
    handover = services.create_handover(
        collector=collector, market=market, amount_tiyin=500_000, idempotency_key="chain-h4"
    )
    services.confirm_handover(handover, cashier=cashier)

    with pytest.raises(ConflictError):
        services.create_deposit(
            market=market, actor=finance_admin_org, amount_tiyin=600_000,
            document_reference="BD-1", reason="", idempotency_key="chain-d1",
        )
    services.create_deposit(
        market=market, actor=finance_admin_org, amount_tiyin=500_000,
        document_reference="BD-1", reason="", idempotency_key="chain-d2",
    )
    assert selectors.cashbox_balance(market.id) == 0


def test_reversal_of_handed_over_cash_shows_as_negative_balance(
    seller, collector, cashier, market, place_a024, contract, finance_admin_org
):
    """Topshirilgan naqd to'lov bekor qilinsa, pattachi qoldig'i MANFIY bo'ladi.

    Bu yashirilmaydi: pul jismonan kassada, lekin to'lov endi hisoblanmaydi —
    ya'ni zanjirda tushuntirilishi kerak bo'lgan farq bor. Risk monitoringi
    shu holatni `COLLECTOR_BALANCE_NEGATIVE` sifatida ko'rsatadi.
    """
    declaration = cash_services.collect_cash(
        tenant=_tenant(seller), collector=collector, amount_tiyin=400_000,
        market_place=place_a024, idempotency_key="chain-5",
    )
    handover = services.create_handover(
        collector=collector, market=market, amount_tiyin=400_000, idempotency_key="chain-h5"
    )
    services.confirm_handover(handover, cashier=cashier)
    assert selectors.collector_cash_balance(collector.id).in_hand_tiyin == 0

    payment_services.reverse_payment(
        declaration.payment, actor=finance_admin_org, reason="Provayder qaytardi"
    )
    balance = selectors.collector_cash_balance(collector.id)
    assert balance.in_hand_tiyin == -400_000
    # Qayta topshirish taklif qilinmaydi (manfiydan «mavjud» chiqmaydi).
    assert balance.available_to_hand_over_tiyin == 0
    # Kassadagi pul o'z joyida qoladi — yozuv o'chirilmaydi (F-3).
    assert selectors.cashbox_balance(market.id) == 400_000


def test_seller_can_take_back_only_a_waiting_declaration(
    seller, collector, place_a024, contract
):
    declaration = cash_services.declare_cash(
        tenant=_tenant(seller), collector=collector, amount_tiyin=200_000,
        declared_by=seller, source=CashDeclarationSource.SELLER,
        market_place=place_a024, idempotency_key="chain-6",
    )
    declaration = cash_services.cancel_declaration(declaration, seller=seller)
    assert declaration.status == CashDeclarationStatus.CANCELLED
    # Takroriy bekor qilish — idempotent.
    assert cash_services.cancel_declaration(declaration, seller=seller).status == (
        CashDeclarationStatus.CANCELLED
    )
    # Pattachi endi uni tasdiqlay olmaydi.
    with pytest.raises(cash_services.DeclarationTransitionNotAllowed):
        cash_services.confirm_declaration(declaration, collector=collector)
