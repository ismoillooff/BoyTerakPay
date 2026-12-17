"""
Admin web autentifikatsiyasi — Telegram'dan ALOHIDA xavfsizlik chegarasi.
"""

import pytest
from django.conf import settings

from apps.audit.constants import AuditAction
from apps.audit.models import AuditLog
from apps.roles.constants import Role
from apps.roles.models import RoleAssignment
from apps.users.constants import UserStatus
from apps.users.models import AdminSession, User

pytestmark = pytest.mark.django_db

LOGIN_URL = "/api/v1/auth/admin/login/"
REFRESH_URL = "/api/v1/auth/admin/refresh/"
ME_URL = "/api/v1/auth/admin/me/"
PASSWORD = "TestParol-2026!"


@pytest.fixture
def admin_user(db, market):
    user = User.objects.create_user(
        phone="+998901230001", full_name="Moliya administratori",
        password=PASSWORD, status=UserStatus.ACTIVE,
    )
    RoleAssignment.objects.create(user=user, role=Role.FINANCE_ADMIN, market=market)
    return user


def login(client, login_id=None, password=PASSWORD):
    return client.post(
        LOGIN_URL,
        {"login": login_id or "+998901230001", "password": password},
        format="json",
    )


# ---------------------------------------------------------------- kirish
def test_login_returns_tokens_and_permissions(api_client, admin_user):
    response = login(api_client)
    body = response.json()

    assert response.status_code == 200
    assert body["access_token"]
    assert body["refresh_token"]
    assert body["user"]["full_name"] == "Moliya administratori"
    assert "FINANCE_ADMIN" in body["roles"]
    assert "billing.view" in body["permissions"]


def test_login_accepts_unnormalized_phone(api_client, admin_user):
    """«90 123 00 01» ham ishlashi kerak — admin qanday yozsa, shunday."""
    assert login(api_client, "90 123 00 01").status_code == 200


def test_login_creates_session_record(api_client, admin_user):
    login(api_client)

    session = AdminSession.objects.get()
    assert session.user_id == admin_user.id
    assert session.is_active
    assert session.revoked_at is None


def test_login_is_audited(api_client, admin_user):
    login(api_client)
    assert AuditLog.objects.filter(action=AuditAction.ADMIN_LOGIN_OK).exists()


# ---------------------------------------------------------------- rad etish
def test_wrong_password_is_rejected(api_client, admin_user):
    response = login(api_client, password="notogri")

    assert response.status_code == 401
    entry = AuditLog.objects.get(action=AuditAction.ADMIN_LOGIN_FAILED)
    assert entry.metadata["reason"] == "bad_credentials"


def test_unknown_login_gives_the_same_error(api_client, admin_user):
    """
    Xato xabari mavjud va mavjud bo'lmagan login uchun BIR XIL bo'lishi kerak —
    aks holda bot orqali mavjud loginlarni sanab chiqish mumkin bo'lardi.
    """
    unknown = login(api_client, "+998909999999")
    wrong_password = login(api_client, password="notogri")

    assert unknown.status_code == wrong_password.status_code == 401
    assert unknown.json()["error"]["message"] == wrong_password.json()["error"]["message"]


def test_suspended_user_cannot_login(api_client, admin_user):
    admin_user.status = UserStatus.SUSPENDED
    admin_user.save(update_fields=["status"])

    assert login(api_client).status_code == 403


def test_seller_cannot_login_to_admin_panel(api_client, seller):
    """
    SELLER roli admin panelga kirmaydi.

    Telegram identifikatsiyasi admin uchun yetarli emas, parol ham yetarli
    emas — boshqaruv roli TALAB QILINADI (76-bo'lim).
    """
    seller.set_password(PASSWORD)
    seller.status = UserStatus.ACTIVE
    seller.save()

    response = login(api_client, "+998901234567")

    assert response.status_code == 403
    entry = AuditLog.objects.filter(action=AuditAction.ADMIN_LOGIN_FAILED).first()
    assert entry.metadata["reason"] == "no_admin_role"


def test_user_without_password_cannot_login(api_client, seller):
    """Sotuvchilar parolsiz yaratiladi — ular faqat Telegram orqali kiradi."""
    assert login(api_client, "+998901234567", password="").status_code in (400, 401)


# ---------------------------------------------------------------- sessiya
def test_repeated_wrong_passwords_are_rate_limited(api_client, admin_user):
    """Parolni ko'r-ko'rona sinash CHEKLANADI.

    Hisob qulflanmaydi (aks holda begona odam adminni ataylab «bloklab»
    qo'yishi mumkin edi) — cheklov `admin_login` chelagi bo'yicha, manba
    IP uchun ishlaydi. Limit sozlamada: `DEFAULT_THROTTLE_RATES`.
    """
    limit = int(
        settings.REST_FRAMEWORK["DEFAULT_THROTTLE_RATES"]["admin_login"].split("/")[0]
    )
    statuses = [
        login(api_client, password="Xato-Parol-1!").status_code
        for _ in range(limit + 1)
    ]
    assert set(statuses[:limit]) == {401}, statuses
    assert statuses[limit] == 429, statuses
    # Chelak to'lgach TO'G'RI parol ham o'tmaydi: hujumchi navbatni band
    # qiladi, lekin hisobning o'zi buzilmaydi — limit vaqt bilan tiklanadi.
    assert login(api_client).status_code == 429


def test_me_returns_fresh_permissions(api_client, admin_user):
    token = login(api_client).json()["access_token"]
    api_client.credentials(HTTP_AUTHORIZATION=f"Bearer {token}")

    body = api_client.get(ME_URL).json()

    assert body["user"]["full_name"] == "Moliya administratori"
    assert "billing.view" in body["permissions"]


def test_role_revocation_takes_effect_on_next_request(api_client, admin_user):
    token = login(api_client).json()["access_token"]
    api_client.credentials(HTTP_AUTHORIZATION=f"Bearer {token}")
    assert api_client.get(ME_URL).status_code == 200

    RoleAssignment.objects.filter(user=admin_user).update(status="REVOKED")

    body = api_client.get(ME_URL).json()
    assert body["permissions"] == []  # ruxsatlar yo'qoldi


def test_refresh_issues_new_access_token(api_client, admin_user):
    refresh = login(api_client).json()["refresh_token"]

    response = api_client.post(REFRESH_URL, {"refresh_token": refresh}, format="json")

    assert response.status_code == 200
    assert response.json()["access_token"]


def test_revoked_session_cannot_refresh(api_client, admin_user):
    """
    Bekor qilingan sessiya bilan yangi token OLIB BO'LMAYDI — token imzosi
    to'g'ri bo'lsa ham. Aynan shu narsa xodim ketganda sessiyani darhol
    yopish imkonini beradi.
    """
    refresh = login(api_client).json()["refresh_token"]
    AdminSession.objects.update(revoked_at="2026-01-01T00:00:00Z")

    response = api_client.post(REFRESH_URL, {"refresh_token": refresh}, format="json")

    assert response.status_code == 401


def test_access_token_cannot_be_used_as_refresh(api_client, admin_user):
    access = login(api_client).json()["access_token"]

    response = api_client.post(REFRESH_URL, {"refresh_token": access}, format="json")

    assert response.status_code == 401


def test_logout_revokes_the_session(api_client, admin_user):
    body = login(api_client).json()
    api_client.credentials(HTTP_AUTHORIZATION=f"Bearer {body['access_token']}")

    response = api_client.post(
        "/api/v1/auth/admin/logout/", {"refresh_token": body["refresh_token"]},
        format="json",
    )

    assert response.status_code == 204
    assert AdminSession.objects.get().revoked_at is not None
    assert api_client.post(
        REFRESH_URL, {"refresh_token": body["refresh_token"]}, format="json"
    ).status_code == 401


def test_suspending_a_user_kills_their_sessions(api_client, admin_user, user_factory):
    """Bloklangan xodim mavjud token bilan ishlashda davom eta olmasligi kerak."""
    from apps.roles.constants import Role as R
    from apps.users import services_admin

    body = login(api_client).json()
    assert AdminSession.objects.get().is_active

    owner = user_factory("+998901239998", "Egasi", status=UserStatus.ACTIVE)
    RoleAssignment.objects.create(user=owner, role=R.OWNER)
    services_admin.suspend_user(user=admin_user, actor=owner, reason="Ishdan bo'shadi")

    assert AdminSession.objects.get().revoked_at is not None
    assert api_client.post(
        REFRESH_URL, {"refresh_token": body["refresh_token"]}, format="json"
    ).status_code == 401
