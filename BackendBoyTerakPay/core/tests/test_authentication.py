"""
JWT auditoriyalarining ajratilishi.

REGRESSIYA: DRF autentifikatsiya sinflarini navbat bilan sinaydi va biror
sinf istisno ko'tarsa, keyingisiga o'tmaydi. Dastlab MiniAppJWTAuthentication
begona auditoriyali token uchun istisno ko'targani sabab, `admin` tokeni
hech qachon AdminJWTAuthentication'ga yetib bormasdi va butun admin API
401 qaytarardi. Quyidagi testlar shu xatoni qaytib kelishidan saqlaydi.
"""

import time

import jwt
import pytest
from django.conf import settings

from apps.users.services_admin_auth import issue_session_tokens
from core.tokens import AUDIENCE_ADMIN, AUDIENCE_MINIAPP, issue_token

pytestmark = pytest.mark.django_db

ADMIN_ENDPOINT = "/api/v1/billing/charges/today/"


def bearer(client, token):
    client.credentials(HTTP_AUTHORIZATION=f"Bearer {token}")
    return client


def test_admin_token_is_accepted_on_admin_endpoint(api_client, finance_admin):
    token = issue_session_tokens(finance_admin)["access_token"]
    assert bearer(api_client, token).get(ADMIN_ENDPOINT).status_code == 200


def test_admin_token_without_session_id_is_rejected(api_client, finance_admin):
    """Imzosi to'g'ri, lekin `sid` siz (eski/qo'lda yasalgan) token — 401."""
    token = issue_token(
        user_id=finance_admin.id, audience=AUDIENCE_ADMIN, ttl_seconds=600
    )
    assert bearer(api_client, token).get(ADMIN_ENDPOINT).status_code == 401


def test_admin_token_with_foreign_session_id_is_rejected(api_client, finance_admin, market_admin):
    """Boshqa foydalanuvchining sessiyasiga ishora qilgan `sid` qabul qilinmaydi."""
    other = issue_session_tokens(market_admin)
    other_sid = jwt.decode(
        other["refresh_token"], options={"verify_signature": False}
    )["jti"]
    token = issue_token(
        user_id=finance_admin.id, audience=AUDIENCE_ADMIN, ttl_seconds=600,
        extra_claims={"sid": other_sid},
    )
    assert bearer(api_client, token).get(ADMIN_ENDPOINT).status_code == 401


def test_revoked_session_kills_access_token_immediately(api_client, finance_admin):
    """
    Majburiy chiqarish: sessiya yopilgach, qo'ldagi access token TTL
    tugashini kutmasdan darhol 401 oladi.
    """
    from apps.users.models import AdminSession
    from apps.users.services_admin_auth import revoke_all_sessions

    tokens = issue_session_tokens(finance_admin)
    client = bearer(api_client, tokens["access_token"])
    assert client.get(ADMIN_ENDPOINT).status_code == 200

    revoke_all_sessions(user=finance_admin, performed_by=None)
    assert AdminSession.objects.filter(user=finance_admin, revoked_at__isnull=True).count() == 0
    assert client.get(ADMIN_ENDPOINT).status_code == 401


def test_logout_kills_access_token(api_client, finance_admin):
    tokens = issue_session_tokens(finance_admin)
    client = bearer(api_client, tokens["access_token"])
    assert client.post(
        "/api/v1/auth/admin/logout/", {"refresh_token": tokens["refresh_token"]}, format="json"
    ).status_code == 204
    assert client.get(ADMIN_ENDPOINT).status_code == 401


def test_miniapp_token_is_rejected_on_admin_endpoint(api_client, finance_admin):
    """
    Telegram identifikatsiyasi admin API uchun YETARLI EMAS (76-bo'lim).

    Token haqiqiy va imzosi to'g'ri — lekin auditoriyasi boshqa.
    """
    token = issue_token(
        user_id=finance_admin.id, audience=AUDIENCE_MINIAPP, ttl_seconds=600
    )
    assert bearer(api_client, token).get(ADMIN_ENDPOINT).status_code == 401


def test_token_signed_with_another_key_is_rejected(api_client, finance_admin):
    forged = jwt.encode(
        {
            "sub": str(finance_admin.id),
            "aud": AUDIENCE_ADMIN,
            "typ": "access",
            "iat": int(time.time()),
            "exp": int(time.time()) + 600,
        },
        "boshqa-kalit",
        algorithm="HS256",
    )
    assert bearer(api_client, forged).get(ADMIN_ENDPOINT).status_code == 401


def test_expired_token_is_rejected(api_client, finance_admin):
    expired = jwt.encode(
        {
            "sub": str(finance_admin.id),
            "aud": AUDIENCE_ADMIN,
            "typ": "access",
            "iat": int(time.time()) - 7200,
            "exp": int(time.time()) - 3600,
        },
        settings.JWT_SIGNING_KEY,
        algorithm="HS256",
    )
    assert bearer(api_client, expired).get(ADMIN_ENDPOINT).status_code == 401


def test_garbage_token_is_rejected(api_client):
    assert bearer(api_client, "aslo-token-emas").get(ADMIN_ENDPOINT).status_code == 401


def test_refresh_token_cannot_be_used_as_access(api_client, finance_admin):
    """Token turi ham tekshiriladi — refresh access o'rnida ishlamaydi."""
    from core.tokens import TOKEN_TYPE_REFRESH

    token = issue_token(
        user_id=finance_admin.id, audience=AUDIENCE_ADMIN,
        ttl_seconds=600, token_type=TOKEN_TYPE_REFRESH,
    )
    assert bearer(api_client, token).get(ADMIN_ENDPOINT).status_code == 401


def test_missing_authorization_header_is_rejected(api_client):
    assert api_client.get(ADMIN_ENDPOINT).status_code in (401, 403)
