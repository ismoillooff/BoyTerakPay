"""
Mini App'ga Telegram'siz kirish: telefon + parol (brauzer, app.boyterak.uz).

Telegram oqimi o'zgarmaydi; bu yerda parol yo'li va uning chegaralari:
token Telegram bog'lanishisiz ishlaydi, lekin parol o'zgarsa kuchsizlanadi.
"""

import pytest

from apps.audit.constants import AuditAction
from apps.audit.models import AuditLog
from apps.roles.constants import Role
from apps.roles.models import RoleAssignment
from apps.users.constants import TelegramLinkStatus, UserStatus
from apps.users.models import User

pytestmark = pytest.mark.django_db

LOGIN_URL = "/api/v1/auth/miniapp/login/"
ME_URL = "/api/v1/auth/me/"
PASSWORD = "Bozor-Parol-2026!"
NEW_PASSWORD = "Yangi-Parol-2027!"


def _set_password(user, password=PASSWORD):
    user.set_password(password)
    user.status = UserStatus.ACTIVE
    user.save()
    return user


def login(client, phone="+998907654321", password=PASSWORD):
    return client.post(LOGIN_URL, {"phone": phone, "password": password}, format="json")


@pytest.fixture
def collector_with_password(collector):
    """Telegram'ga ULANMAGAN pattachi, admin parol o'rnatgan."""
    assert not collector.is_telegram_linked
    return _set_password(collector)


# ---------------------------------------------------------------- kirish
def test_login_without_telegram_returns_miniapp_session(api_client, collector_with_password):
    response = login(api_client)
    assert response.status_code == 200, response.content
    body = response.json()
    assert body["panels"] == ["collector"]
    assert body["user"]["full_name"] == "Javlon Karimov"
    assert body["access_token"]


def test_login_accepts_local_phone_format(api_client, collector_with_password):
    assert login(api_client, phone="90 765 43 21").status_code == 200


def test_password_token_works_without_telegram_link(api_client, collector_with_password):
    token = login(api_client).json()["access_token"]
    api_client.credentials(HTTP_AUTHORIZATION=f"Bearer {token}")
    response = api_client.get(ME_URL)
    assert response.status_code == 200, response.content
    assert response.json()["panels"] == ["collector"]


def test_login_is_audited_without_secrets(api_client, collector_with_password):
    login(api_client)
    entry = AuditLog.objects.filter(action=AuditAction.MINI_APP_AUTH_OK).latest("id")
    assert entry.metadata["method"] == "password"
    assert PASSWORD not in str(entry.metadata)


def test_wrong_password_and_unknown_phone_give_same_error(api_client, collector_with_password):
    wrong = login(api_client, password="Xato-Parol-1!")
    unknown = login(api_client, phone="+998909999999")
    assert wrong.status_code == unknown.status_code == 401
    assert wrong.json()["error"]["message"] == unknown.json()["error"]["message"]


def test_user_without_password_cannot_login(api_client, collector):
    assert login(api_client, password="").status_code in (400, 401)
    assert login(api_client, password="Biror-Parol-1!").status_code == 401


def test_suspended_user_cannot_login(api_client, collector_with_password):
    collector_with_password.status = UserStatus.SUSPENDED
    collector_with_password.save()
    assert login(api_client).status_code == 403


def test_user_without_mini_app_role_cannot_login(api_client, user_factory):
    _set_password(user_factory("+998901112244", "Rolsiz"))
    assert login(api_client, phone="+998901112244").status_code == 403


def test_repeated_failures_lock_the_phone(api_client, collector_with_password):
    from apps.users.services_admin_auth import LOGIN_MAX_ATTEMPTS

    for _ in range(LOGIN_MAX_ATTEMPTS):
        assert login(api_client, password="Xato-Parol-1!").status_code == 401
    # Qulf ostida TO'G'RI parol ham o'tmaydi.
    response = login(api_client)
    assert response.status_code == 401
    assert "daqiqadan" in response.json()["error"]["message"]


# ---------------------------------------------------------------- token chegaralari
def test_password_change_invalidates_old_token(api_client, collector_with_password):
    token = login(api_client).json()["access_token"]
    collector_with_password.set_password(NEW_PASSWORD)
    collector_with_password.save()

    api_client.credentials(HTTP_AUTHORIZATION=f"Bearer {token}")
    assert api_client.get(ME_URL).status_code == 401


def test_telegram_token_still_requires_link(miniapp_client, collector):
    client = miniapp_client(collector)
    assert client.get(ME_URL).status_code == 200
    collector.telegram_link_status = TelegramLinkStatus.REVOKED
    collector.save()
    assert client.get(ME_URL).status_code == 401


def test_forged_password_claim_without_fingerprint_is_rejected(api_client, collector_with_password):
    """Telegram'ga ulanmagan foydalanuvchi uchun `amr=pwd` belgisi o'zi yetmaydi."""
    from django.conf import settings

    from core.tokens import AUDIENCE_MINIAPP, issue_token

    token = issue_token(
        user_id=collector_with_password.id, audience=AUDIENCE_MINIAPP,
        ttl_seconds=settings.JWT_MINIAPP_ACCESS_TTL_SECONDS,
        extra_claims={"amr": "pwd", "pwh": "0" * 24},
    )
    api_client.credentials(HTTP_AUTHORIZATION=f"Bearer {token}")
    assert api_client.get(ME_URL).status_code == 401


# ---------------------------------------------------------------- admin: parol o'rnatish
def _set_password_url(user):
    return f"/api/v1/admin/users/{user.public_id}/set-password/"


def test_admin_sets_password_and_activates_invited_user(
    authed_client, api_client, market_admin, collector
):
    assert collector.status == UserStatus.INVITED
    response = authed_client(market_admin).post(
        _set_password_url(collector), {"password": PASSWORD}, format="json"
    )
    assert response.status_code == 200, response.content
    assert response.json()["has_password"] is True

    collector.refresh_from_db()
    assert collector.status == UserStatus.ACTIVE
    assert collector.check_password(PASSWORD)

    entry = AuditLog.objects.filter(action=AuditAction.USER_UPDATED).latest("id")
    assert entry.metadata["field"] == "password"
    assert PASSWORD not in str(entry.after) + str(entry.metadata)

    api_client.credentials()
    assert login(api_client).status_code == 200


def test_weak_password_is_rejected(authed_client, market_admin, collector):
    response = authed_client(market_admin).post(
        _set_password_url(collector), {"password": "12345678"}, format="json"
    )
    assert response.status_code == 400
    assert not User.objects.get(pk=collector.pk).has_usable_password()


def test_cannot_set_password_for_suspended_user(authed_client, market_admin, collector):
    collector.status = UserStatus.SUSPENDED
    collector.save()
    response = authed_client(market_admin).post(
        _set_password_url(collector), {"password": PASSWORD}, format="json"
    )
    assert response.status_code == 400


def test_cannot_set_own_password_here(authed_client, market_admin):
    response = authed_client(market_admin).post(
        _set_password_url(market_admin), {"password": PASSWORD}, format="json"
    )
    assert response.status_code == 400


def test_cannot_set_password_for_higher_ranked_user(authed_client, market_admin, organization):
    owner = User.objects.create_user(
        phone="+998901110009", full_name="Egasi", status=UserStatus.ACTIVE,
    )
    RoleAssignment.objects.create(user=owner, role=Role.OWNER, organization=organization)
    response = authed_client(market_admin).post(
        _set_password_url(owner), {"password": PASSWORD}, format="json"
    )
    assert response.status_code in (403, 404)
    owner.refresh_from_db()
    assert not owner.has_usable_password()


def test_seller_without_user_update_permission_cannot_set_passwords(
    miniapp_client, seller, collector
):
    response = miniapp_client(seller).post(
        _set_password_url(collector), {"password": PASSWORD}, format="json"
    )
    assert response.status_code in (401, 403)


def test_non_phone_login_works_for_demo_account(api_client, seller):
    """Demo hisob: login telefon emas (`user`) — normallashtirilmay qidiriladi."""
    seller.phone_normalized = "user"
    _set_password(seller, "user1234")
    response = login(api_client, phone="user", password="user1234")
    assert response.status_code == 200, response.content
    assert response.json()["panels"] == ["seller"]
    assert login(api_client, phone="User", password="user1234").status_code == 401
