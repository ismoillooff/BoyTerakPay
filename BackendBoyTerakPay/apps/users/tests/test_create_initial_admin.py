"""
`create_initial_admin` buyrug'i.

Asosiy talab: parol manba kodida bo'lmasin va buyruq idempotent bo'lsin.
"""

import pytest
from django.core.management import call_command
from django.core.management.base import CommandError

from apps.roles.constants import Role
from apps.roles.models import RoleAssignment
from apps.users.constants import UserStatus
from apps.users.models import User

pytestmark = pytest.mark.django_db

LOGIN = "+998901112200"
PASSWORD = "Juda-Kuchli-Parol-2026" # gitleaks:allow -- synthetic test fixture


@pytest.fixture
def admin_env(settings):
    """Buyruq qiymatlarni settings dan o'qiydi (yagona manba)."""
    settings.INITIAL_ADMIN_LOGIN = LOGIN
    settings.INITIAL_ADMIN_PASSWORD = PASSWORD
    settings.INITIAL_ADMIN_FULL_NAME = "Bosh admin"
    settings.INITIAL_ADMIN_EMAIL = ""
    return settings


def test_creates_admin_from_environment(admin_env):
    call_command("create_initial_admin")

    user = User.objects.get(phone_normalized=LOGIN)
    assert user.full_name == "Bosh admin"
    assert user.status == UserStatus.ACTIVE
    assert user.is_staff
    assert user.check_password(PASSWORD)
    assert RoleAssignment.objects.active().filter(
        user=user, role=Role.SUPER_ADMIN
    ).count() == 1


def test_is_idempotent(admin_env):
    call_command("create_initial_admin")
    call_command("create_initial_admin")

    assert User.objects.filter(phone_normalized=LOGIN).count() == 1
    user = User.objects.get(phone_normalized=LOGIN)
    assert RoleAssignment.objects.active().filter(user=user).count() == 1


def test_does_not_change_existing_password(admin_env):
    """
    Buyruqni tasodifan qayta ishga tushirish ishlayotgan hisobning parolini
    ALMASHTIRMASLIGI kerak.
    """
    call_command("create_initial_admin")
    admin_env.INITIAL_ADMIN_PASSWORD = "Boshqa-Parol-2026-Yangi"

    call_command("create_initial_admin")

    user = User.objects.get(phone_normalized=LOGIN)
    assert user.check_password(PASSWORD)  # eskisi qoldi


def test_reset_password_flag_updates_it(admin_env):
    call_command("create_initial_admin")
    admin_env.INITIAL_ADMIN_PASSWORD = "Boshqa-Parol-2026-Yangi"

    call_command("create_initial_admin", "--reset-password")

    user = User.objects.get(phone_normalized=LOGIN)
    assert user.check_password("Boshqa-Parol-2026-Yangi")


def test_does_not_duplicate_role_granted_at_another_scope(admin_env, market):
    """
    REGRESSIYA: rol avval tashkilot/bozor qamrovi bilan berilgan bo'lsa,
    `get_or_create(organization=None)` mos kelmay ikkinchi biriktirma
    yaratardi. Savol «rol BORMI», qamrov emas.
    """
    user = User.objects.create_user(phone=LOGIN, full_name="Bor admin", password=PASSWORD)
    RoleAssignment.objects.create(user=user, role=Role.SUPER_ADMIN, organization=market.organization)

    call_command("create_initial_admin")

    assert RoleAssignment.objects.active().filter(
        user=user, role=Role.SUPER_ADMIN
    ).count() == 1


@pytest.mark.parametrize("missing", ["INITIAL_ADMIN_LOGIN", "INITIAL_ADMIN_PASSWORD"])
def test_fails_without_required_env(admin_env, missing):
    setattr(admin_env, missing, "")

    with pytest.raises(CommandError, match="environment"):
        call_command("create_initial_admin")


def test_rejects_weak_password(admin_env):
    admin_env.INITIAL_ADMIN_PASSWORD = "12345"

    with pytest.raises(CommandError, match="Parol"):
        call_command("create_initial_admin")


def test_rejects_invalid_login(admin_env):
    admin_env.INITIAL_ADMIN_LOGIN = "salom"

    with pytest.raises(CommandError, match="noto'g'ri"):
        call_command("create_initial_admin")


def test_password_is_never_printed(admin_env, capsys):
    call_command("create_initial_admin")

    output = capsys.readouterr().out
    assert PASSWORD not in output
    assert LOGIN not in output  # telefon ham niqoblangan
    assert "+99890*****00" in output


def test_owner_role_can_be_requested(admin_env):
    call_command("create_initial_admin", "--role", Role.OWNER)

    user = User.objects.get(phone_normalized=LOGIN)
    assert user.is_superuser
    assert RoleAssignment.objects.active().filter(user=user, role=Role.OWNER).exists()
