"""
Bot 2.0 — delegatsiya tokeni (`/internal/bot/session/`) va `aud=bot` darvozalari.

Bot Mini App bilan AYNAN bir xil /seller/, /collector/, /cashier/ endpointlaridan
foydalanadi. Bu testlar bot tokeni hech qachon ko'proq huquq bermasligini
tekshiradi.
"""

import jwt
import pytest
from django.conf import settings
from rest_framework.test import APIClient

from apps.audit.constants import AuditAction
from apps.audit.models import AuditLog
from apps.roles.models import RoleAssignment, RoleAssignmentStatus
from apps.users.constants import TelegramLinkStatus, UserStatus
from apps.users.services import BotState

pytestmark = pytest.mark.django_db

TG = 424_242
SESSION_URL = "/api/v1/internal/bot/session/"
BOT = "/api/v1/internal/bot/api"  # bot uchun ichki (nginx 404) rol marshrutlari


def _link(user, tg=TG):
    user.telegram_user_id = tg
    user.telegram_link_status = TelegramLinkStatus.LINKED
    user.status = UserStatus.ACTIVE
    user.save()
    return user


def _internal():
    client = APIClient()
    client.credentials(HTTP_X_INTERNAL_TOKEN=settings.BOT_INTERNAL_API_TOKEN)
    return client


def _session(tg=TG):
    return _internal().post(SESSION_URL, {"telegram_user_id": tg}, format="json")


def _bot_client(token, *, internal=True):
    client = APIClient()
    headers = {"HTTP_AUTHORIZATION": f"Bearer {token}"}
    if internal:
        headers["HTTP_X_INTERNAL_TOKEN"] = settings.BOT_INTERNAL_API_TOKEN
    client.credentials(**headers)
    return client


# ---------------------------------------------------------------- session
def test_session_requires_internal_token():
    response = APIClient().post(SESSION_URL, {"telegram_user_id": TG}, format="json")
    assert response.status_code in (401, 403)


def test_session_unknown_user_needs_contact():
    assert _session().json() == {"state": BotState.NEED_CONTACT}


def test_session_linked_seller_gets_short_bot_token(seller):
    _link(seller)
    body = _session().json()
    assert body["state"] == BotState.LINKED
    assert body["panels"] == ["seller"]
    claims = jwt.decode(body["access_token"], settings.JWT_SIGNING_KEY,
                        algorithms=["HS256"], audience="bot")
    assert claims["tg"] == str(TG) and claims["sub"] == str(seller.id)
    assert claims["exp"] - claims["iat"] == settings.JWT_BOT_ACCESS_TTL_SECONDS
    assert "role" not in claims and "panels" not in claims  # rol tokenga yozilmaydi


def test_session_blocked_user_gets_no_token_and_is_audited(seller):
    _link(seller)
    seller.status = UserStatus.SUSPENDED
    seller.save()
    body = _session().json()
    assert body["state"] == BotState.BLOCKED and "access_token" not in body
    assert AuditLog.objects.filter(action=AuditAction.ACCESS_DENIED_SUSPENDED).exists()


def test_session_without_role_gets_no_token(seller):
    _link(seller)
    RoleAssignment.objects.filter(user=seller).update(status=RoleAssignmentStatus.REVOKED)
    body = _session().json()
    assert body["state"] == BotState.NO_ROLE and "access_token" not in body


# ---------------------------------------------------------------- aud=bot darvozalari
def _token_for(user):
    _link(user)
    return _session().json()["access_token"]


def test_bot_token_opens_same_seller_endpoint(seller):
    token = _token_for(seller)
    response = _bot_client(token).get(f"{BOT}/seller/dashboard/")
    assert response.status_code == 200
    assert response.json()["shop"]["market_place_code"] == "A-024"


def test_bot_token_without_internal_token_is_rejected(seller):
    token = _token_for(seller)
    response = _bot_client(token, internal=False).get(f"{BOT}/seller/dashboard/")
    assert response.status_code == 401


def test_bot_token_from_non_loopback_is_rejected(seller):
    token = _token_for(seller)
    client = _bot_client(token)
    response = client.get(f"{BOT}/seller/dashboard/", REMOTE_ADDR="203.0.113.7")
    assert response.status_code == 403


def test_admin_without_panel_role_gets_no_bot_token(finance_admin):
    _link(finance_admin)
    assert "access_token" not in _session().json()


@pytest.mark.parametrize("header", ["HTTP_X_FORWARDED_PROTO", "HTTP_X_FORWARDED_FOR",
                                    "HTTP_X_REAL_IP"])
def test_bot_token_via_public_proxy_is_rejected(seller, header):
    """nginx orqali kelgan so'rov ham 127.0.0.1 dan ko'rinadi — proxy sarlavhasi bo'lsa rad."""
    token = _token_for(seller)
    response = _bot_client(token).get(f"{BOT}/seller/dashboard/", **{header: "https"})
    assert response.status_code == 403


def test_bot_token_rejected_on_public_role_routes(seller):
    """Ommaviy /api/v1/seller/ (nginx orqali ochiq) bot tokenini QABUL QILMAYDI."""
    token = _token_for(seller)
    assert _bot_client(token).get("/api/v1/seller/dashboard/").status_code == 403


def test_internal_mirror_serves_identical_payload(seller, miniapp_client):
    """Bot va Mini App bir xil view'dan bir xil javob oladi (bitta haqiqat manbai)."""
    token = _token_for(seller)
    via_bot = _bot_client(token).get(f"{BOT}/seller/debt/").json()
    via_app = miniapp_client(seller).get("/api/v1/seller/debt/").json()
    assert via_bot == via_app


def test_public_reverse_names_unchanged():
    from django.urls import reverse

    assert reverse("seller-dashboard") == "/api/v1/seller/dashboard/"
    assert reverse("botapi:seller-dashboard") == f"{BOT}/seller/dashboard/"


def test_bot_token_cannot_open_admin_or_other_prefixes(finance_admin, market):
    """Kassir + moliya admini: admin ruxsatlari bo'lsa ham bot tokeni admin API'ni ochmaydi."""
    from apps.roles.constants import Role

    RoleAssignment.objects.create(user=finance_admin, role=Role.CASHIER, market=market)
    token = _token_for(finance_admin)
    assert _bot_client(token).get(f"{BOT}/cashier/dashboard/").status_code == 200
    for path in ("/api/v1/admin/dashboard/", "/api/v1/billing/charges/",
                 "/api/v1/admin/payments/", "/api/v1/auth/me/"):
        response = _bot_client(token).get(path)
        assert response.status_code in (401, 403), path


def test_bot_token_does_not_grant_other_role(seller):
    token = _token_for(seller)
    assert _bot_client(token).get(f"{BOT}/collector/dashboard/").status_code == 403
    assert _bot_client(token).get(f"{BOT}/cashier/dashboard/").status_code == 403


def test_rebind_invalidates_old_bot_token(seller):
    token = _token_for(seller)
    seller.telegram_user_id = TG + 1  # admin boshqa Telegramga ko'chirdi
    seller.save()
    assert _bot_client(token).get(f"{BOT}/seller/dashboard/").status_code == 401


def test_unlink_invalidates_bot_token(seller):
    token = _token_for(seller)
    seller.telegram_link_status = TelegramLinkStatus.UNLINKED
    seller.telegram_user_id = None
    seller.save()
    assert _bot_client(token).get(f"{BOT}/seller/dashboard/").status_code == 401


def test_blocking_user_blocks_existing_bot_token(seller):
    token = _token_for(seller)
    seller.status = UserStatus.SUSPENDED
    seller.save()
    assert _bot_client(token).get(f"{BOT}/seller/dashboard/").status_code == 403


def test_revoked_role_blocks_existing_bot_token(collector):
    token = _token_for(collector)
    assert _bot_client(token).get(f"{BOT}/collector/dashboard/").status_code == 200
    RoleAssignment.objects.filter(user=collector).update(status=RoleAssignmentStatus.REVOKED)
    assert _bot_client(token).get(f"{BOT}/collector/dashboard/").status_code == 403


def test_bot_token_is_not_a_miniapp_token(seller):
    """Bot tokeni Mini App auditoriyasiga o'tmaydi va aksincha."""
    token = _token_for(seller)
    claims = jwt.decode(token, options={"verify_signature": False})
    assert claims["aud"] == "bot"
    forged = jwt.encode({**claims, "aud": "miniapp"}, "wrong-key", algorithm="HS256")
    assert _bot_client(forged).get(f"{BOT}/seller/dashboard/").status_code == 401


def _prod_redirect_exempt() -> list[str]:
    """prod.py dagi SECURE_REDIRECT_EXEMPT ni import qilmasdan o'qiydi (prod env talab qilmaydi)."""
    import ast
    from pathlib import Path

    source = (Path(settings.BASE_DIR) / "config" / "settings" / "prod.py").read_text()
    for node in ast.parse(source).body:
        if isinstance(node, ast.Assign) and getattr(node.targets[0], "id", "") == "SECURE_REDIRECT_EXEMPT":
            return ast.literal_eval(node.value)
    raise AssertionError("SECURE_REDIRECT_EXEMPT topilmadi")


def test_bot_routes_not_ssl_redirected_in_production_config(seller, settings):
    """Bot 127.0.0.1:8102 ga HTTP bilan boradi — prod SSL redirect uni buzmasligi shart."""
    settings.SECURE_SSL_REDIRECT = True
    settings.SECURE_REDIRECT_EXEMPT = _prod_redirect_exempt()
    token = _token_for(seller)
    response = _bot_client(token).get(f"{BOT}/seller/dashboard/")
    assert response.status_code == 200, response.status_code
    session = _session()
    assert session.status_code == 200


def test_session_throttle_is_per_telegram_user(seller, settings):
    """Bir foydalanuvchi limitga yetsa ham boshqalar ishlashda davom etadi."""
    from django.core.cache import cache

    rates = dict(settings.REST_FRAMEWORK["DEFAULT_THROTTLE_RATES"], bot_session="2/min")
    settings.REST_FRAMEWORK = {**settings.REST_FRAMEWORK, "DEFAULT_THROTTLE_RATES": rates}
    from apps.users.views_internal import PerTelegramUserThrottle

    PerTelegramUserThrottle.THROTTLE_RATES = rates
    try:
        cache.clear()
        assert _session(tg=1).status_code == 200
        assert _session(tg=1).status_code == 200
        assert _session(tg=1).status_code == 429
        assert _session(tg=2).status_code == 200  # boshqa foydalanuvchi — alohida chelak
    finally:
        from rest_framework.settings import api_settings

        PerTelegramUserThrottle.THROTTLE_RATES = api_settings.DEFAULT_THROTTLE_RATES
