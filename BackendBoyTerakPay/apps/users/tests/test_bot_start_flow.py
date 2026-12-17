"""
`/start` va kontakt orqali bog'lanish oqimi.

Bu testlar spetsifikatsiyaning 13–24 va 79-bo'limlaridagi xavfsizlik
qadamlarini qamrab oladi. Har biri BITTA qoidani tekshiradi.
"""

import pytest

from apps.audit.constants import AuditAction
from apps.audit.models import AuditLog
from apps.roles.constants import Role
from apps.roles.models import RoleAssignment, RoleAssignmentStatus
from apps.users import services
from apps.users.constants import TelegramLinkStatus, UserStatus
from apps.users.models import User
from apps.users.services import BotState

TG_ALI = 111_111
TG_JAVLON = 222_222
TG_STRANGER = 999_999

pytestmark = pytest.mark.django_db


def link(*, from_id, phone, contact_id=None, profile=None):
    return services.link_telegram_by_contact(
        from_user_id=from_id,
        contact_user_id=from_id if contact_id is None else contact_id,
        contact_phone=phone,
        telegram_profile=profile or {"username": "user", "first_name": "Test"},
    )


# ---------------------------------------------------------------- /start
def test_start_for_unknown_telegram_user_asks_for_contact():
    result = services.resolve_bot_start(telegram_user_id=TG_STRANGER)
    assert result["state"] == BotState.NEED_CONTACT


def test_start_is_audited():
    services.resolve_bot_start(telegram_user_id=TG_STRANGER)
    assert AuditLog.objects.filter(action=AuditAction.BOT_START).exists()


def test_start_for_linked_seller_does_not_ask_phone_again(seller):
    link(from_id=TG_ALI, phone="+998901234567")
    result = services.resolve_bot_start(telegram_user_id=TG_ALI)
    assert result["state"] == BotState.LINKED
    assert result["panels"] == ["seller"]
    assert result["seller"]["primary"]["market_place_code"] == "A-024"


def test_start_for_linked_collector_returns_collector_panel(collector):
    link(from_id=TG_JAVLON, phone="+998907654321")
    result = services.resolve_bot_start(telegram_user_id=TG_JAVLON)
    assert result["panels"] == ["collector"]
    assert result["collector"]["sectors"][0]["sector_code"] == "A"


# ---------------------------------------------------------------- kontakt
def test_foreign_contact_is_rejected(seller):
    """Boshqa odamning kontaktini yuborib hisobni egallab bo'lmaydi (15-bo'lim)."""
    from core.exceptions import ValidationError

    with pytest.raises(ValidationError):
        link(from_id=TG_STRANGER, contact_id=TG_ALI, phone="+998901234567")

    seller.refresh_from_db()
    assert seller.telegram_user_id is None
    assert AuditLog.objects.filter(
        action=AuditAction.CONTACT_REJECTED_FOREIGN
    ).exists()


def test_contact_without_user_id_is_rejected(seller):
    from core.exceptions import ValidationError

    with pytest.raises(ValidationError):
        services.link_telegram_by_contact(
            from_user_id=TG_ALI,
            contact_user_id=None,
            contact_phone="+998901234567",
            telegram_profile={},
        )


def test_unknown_phone_creates_no_account():
    before = User.objects.count()
    result = link(from_id=TG_STRANGER, phone="+998900000001")
    assert result["state"] == BotState.PHONE_NOT_FOUND
    assert User.objects.count() == before  # avto-registratsiya YO'Q
    assert AuditLog.objects.filter(action=AuditAction.PHONE_NOT_FOUND).exists()


@pytest.mark.parametrize(
    "raw_phone", ["+998901234567", "998901234567", "90 123 45 67", "+998 90 123 45 67"]
)
def test_any_phone_format_finds_the_same_seller(seller, raw_phone):
    result = link(from_id=TG_ALI, phone=raw_phone)
    assert result["state"] == BotState.LINKED


def test_successful_link_binds_telegram_and_activates(seller):
    result = link(
        from_id=TG_ALI,
        phone="+998901234567",
        profile={"username": "ali", "first_name": "Ali", "last_name": "Valiyev"},
    )
    seller.refresh_from_db()

    assert result["state"] == BotState.LINKED
    assert seller.telegram_user_id == TG_ALI
    assert seller.telegram_username == "ali"
    assert seller.telegram_link_status == TelegramLinkStatus.LINKED
    assert seller.status == UserStatus.ACTIVE  # INVITED -> ACTIVE
    assert seller.telegram_linked_at is not None
    assert AuditLog.objects.filter(action=AuditAction.TELEGRAM_LINKED).exists()


def test_link_records_role_resolution(seller):
    link(from_id=TG_ALI, phone="+998901234567")
    entry = AuditLog.objects.filter(action=AuditAction.ROLE_RESOLVED).first()
    assert entry is not None
    assert entry.metadata["panels"] == ["seller"]


# ---------------------------------------------------------------- himoyalar
def test_suspended_account_gets_no_panel(seller):
    seller.status = UserStatus.SUSPENDED
    seller.save(update_fields=["status"])

    result = link(from_id=TG_ALI, phone="+998901234567")
    assert result["state"] == BotState.BLOCKED
    seller.refresh_from_db()
    assert seller.telegram_user_id is None


def test_terminated_account_gets_no_panel(seller):
    seller.status = UserStatus.TERMINATED
    seller.save(update_fields=["status"])
    assert link(from_id=TG_ALI, phone="+998901234567")["state"] == BotState.BLOCKED


def test_rebind_to_another_telegram_account_is_blocked(seller):
    """Hisob boshqa Telegram profilga ulangan bo'lsa avtomatik ko'chirilmaydi."""
    link(from_id=TG_ALI, phone="+998901234567")

    result = link(from_id=TG_STRANGER, phone="+998901234567")

    assert result["state"] == BotState.REBIND_BLOCKED
    seller.refresh_from_db()
    assert seller.telegram_user_id == TG_ALI  # o'zgarmadi
    assert AuditLog.objects.filter(action=AuditAction.ACCOUNT_REBIND_ATTEMPT).exists()


def test_same_telegram_account_relink_is_idempotent(seller):
    link(from_id=TG_ALI, phone="+998901234567")
    result = link(from_id=TG_ALI, phone="+998901234567")
    assert result["state"] == BotState.LINKED


def test_telegram_id_already_used_by_another_user(seller, collector):
    link(from_id=TG_ALI, phone="+998901234567")
    result = link(from_id=TG_ALI, phone="+998907654321")  # Javlon, Alining TG si bilan
    assert result["state"] == BotState.TELEGRAM_TAKEN


def test_user_without_active_role_gets_no_panel(user_factory, market):
    user_factory("+998901112233", "Rolsiz Foydalanuvchi")
    result = link(from_id=333_333, phone="+998901112233")
    assert result["state"] == BotState.NO_ROLE
    assert result["panels"] == []


def test_multi_role_user_gets_both_panels(seller, sector_b):
    from apps.collectors.models import CollectorAssignment

    RoleAssignment.objects.create(user=seller, role=Role.COLLECTOR, sector=sector_b)
    CollectorAssignment.objects.create(collector=seller, sector=sector_b)

    result = link(from_id=TG_ALI, phone="+998901234567")
    assert result["panels"] == ["seller", "collector"]


def test_revoked_role_disappears_from_start(seller):
    link(from_id=TG_ALI, phone="+998901234567")
    RoleAssignment.objects.filter(user=seller).update(
        status=RoleAssignmentStatus.REVOKED
    )

    result = services.resolve_bot_start(telegram_user_id=TG_ALI)
    assert result["state"] == BotState.NO_ROLE
    assert result["panels"] == []


def test_seller_without_active_contract_has_no_place(seller):
    from apps.contracts.models import ContractStatus, RentalContract

    RentalContract.objects.filter(tenant__user=seller).update(
        status=ContractStatus.ENDED
    )
    result = link(from_id=TG_ALI, phone="+998901234567")
    assert result["panels"] == ["seller"]
    assert result["seller"] is None  # «Faol savdo joyi topilmadi» holati


# ---------------------------------------------------------------- unlink
def test_admin_unlink_forces_phone_verification_again(seller, user_factory):
    link(from_id=TG_ALI, phone="+998901234567")
    admin = user_factory("+998909998877", "Admin", status=UserStatus.ACTIVE)

    services.unlink_telegram(user=seller, performed_by=admin, reason="test")

    seller.refresh_from_db()
    assert seller.telegram_link_status == TelegramLinkStatus.REVOKED
    assert seller.telegram_user_id is None
    assert services.resolve_bot_start(telegram_user_id=TG_ALI)["state"] == (
        BotState.NEED_CONTACT
    )
    assert AuditLog.objects.filter(action=AuditAction.TELEGRAM_UNLINKED).exists()
