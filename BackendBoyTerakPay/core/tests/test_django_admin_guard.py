"""
/django-admin/login/ — API bilan bir xil hisob qulfi.

Regressiya: standart Django admin login'da throttle ham, qulf ham yo'q edi,
ya'ni API'dagi 5 urinish / 15 daqiqa qulfi shu yo'l bilan aylanib o'tilardi.
"""

import pytest

from apps.audit.constants import AuditAction
from apps.audit.models import AuditLog
from apps.users.constants import UserStatus
from apps.users.models import User
from apps.users.services_admin_auth import LOGIN_MAX_ATTEMPTS

pytestmark = pytest.mark.django_db

URL = "/django-admin/login/"
PHONE = "+998901239999"
PASSWORD = "Juda-Kuchli-Parol-2026!"


@pytest.fixture
def superuser(db):
    return User.objects.create_superuser(
        phone=PHONE, full_name="Texnik admin", password=PASSWORD, status=UserStatus.ACTIVE
    )


def _post(client, password):
    return client.post(URL, {"username": PHONE, "password": password, "next": "/django-admin/"})


def test_correct_password_logs_in(client, superuser):
    response = _post(client, PASSWORD)
    assert response.status_code == 302


def test_wrong_passwords_lock_the_account(client, superuser):
    for _ in range(LOGIN_MAX_ATTEMPTS):
        assert _post(client, "xato-parol").status_code == 200  # forma xato bilan

    # Qulf: TO'G'RI parol ham o'tmaydi.
    locked = _post(client, PASSWORD)
    assert locked.status_code == 429
    assert AuditLog.objects.filter(
        action=AuditAction.ADMIN_LOGIN_LOCKED
    ).exists()
    assert AuditLog.objects.filter(
        action=AuditAction.ADMIN_LOGIN_FAILED, metadata__channel="django_admin"
    ).count() >= LOGIN_MAX_ATTEMPTS


def test_lock_is_shared_with_api_login(client, api_client, superuser):
    """API'da yig'ilgan urinishlar django-admin'ni ham qulflaydi (va aksincha)."""
    for _ in range(LOGIN_MAX_ATTEMPTS):
        api_client.post(
            "/api/v1/auth/admin/login/",
            {"login": PHONE, "password": "xato-parol"},
            format="json",
        )
    assert _post(client, PASSWORD).status_code == 429


def test_failed_attempt_does_not_leak_full_phone(client, superuser):
    _post(client, "xato-parol")
    row = AuditLog.objects.filter(action=AuditAction.ADMIN_LOGIN_FAILED).latest("id")
    assert PHONE not in str(row.metadata)
