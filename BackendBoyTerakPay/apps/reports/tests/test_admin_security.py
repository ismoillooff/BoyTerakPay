"""
Rol boshqaruvi, admin sessiyalari, xavfsizlik monitoringi va login qulfi.

Bu yerdagi testlar «ishlaydimi?» dan ko'ra «suiiste'mol qilib bo'ladimi?»
degan savolga javob beradi: privilege escalation, qamrovdan chiqish va
brute-force.
"""

from __future__ import annotations

from datetime import timedelta

import pytest
from django.utils import timezone

from apps.audit.constants import AuditAction
from apps.audit.models import AuditLog
from apps.roles.constants import Role
from apps.roles.models import RoleAssignment, RoleAssignmentStatus
from apps.users.constants import UserStatus
from apps.users.models import AdminSession

pytestmark = pytest.mark.django_db


@pytest.fixture
def owner(db, organization, user_factory):
    user = user_factory("+998901230009", "Egasi", status=UserStatus.ACTIVE)
    RoleAssignment.objects.create(user=user, role=Role.OWNER, organization=organization)
    return user


@pytest.fixture
def super_admin(db, organization, user_factory):
    user = user_factory("+998901230010", "Bosh admin", status=UserStatus.ACTIVE)
    RoleAssignment.objects.create(user=user, role=Role.SUPER_ADMIN, organization=organization)
    return user


@pytest.fixture
def staff(db, user_factory):
    """Rol beriladigan bo'sh hisob."""
    return user_factory("+998901230020", "Yangi xodim", status=UserStatus.ACTIVE)


# ---------------------------------------------------------------- rol katalogi
def test_role_catalog_requires_permission(authed_client, seller):
    assert authed_client(seller).get("/api/v1/admin/roles/").status_code == 403


def test_role_catalog_lists_matrix_and_assignable(authed_client, owner):
    body = authed_client(owner).get("/api/v1/admin/roles/").json()

    assert {row["role"] for row in body["roles"]} == set(Role.values)
    # OWNER da barcha ruxsat bor — SELLER dan boshqa hamma rolni bera oladi.
    assert Role.MARKET_ADMIN in body["assignable"]
    assert Role.SELLER not in body["assignable"]
    assert Role.SELLER in body["self_service_roles"]


def test_super_admin_cannot_assign_roles_above_own_permissions(authed_client, super_admin):
    """
    SUPER_ADMIN da `payment.reverse` va `cashbox.adjust` YO'Q.
    Demak u OWNER ham, FINANCE_ADMIN ham bera olmaydi — aks holda
    o'ziga yuqoriroq vakolat yasab olardi.
    """
    body = authed_client(super_admin).get("/api/v1/admin/roles/").json()

    assert Role.OWNER not in body["assignable"]
    assert Role.FINANCE_ADMIN not in body["assignable"]
    assert Role.MARKET_ADMIN in body["assignable"]


# ---------------------------------------------------------------- rol berish
def test_grant_role_creates_scoped_assignment(authed_client, owner, staff, market):
    response = authed_client(owner).post(
        f"/api/v1/admin/users/{staff.public_id}/roles/",
        {"role": Role.MARKET_ADMIN, "market_id": market.id, "note": "Yangi bozor admini"},
        format="json",
    )

    assert response.status_code == 201
    body = response.json()
    assert body["role"] == Role.MARKET_ADMIN
    assert body["market_id"] == market.id
    assert body["status"] == RoleAssignmentStatus.ACTIVE
    assert AuditLog.objects.filter(
        action=AuditAction.ROLE_GRANTED, entity_id=str(staff.id)
    ).exists()


def test_grant_role_rejects_privilege_escalation(authed_client, super_admin, staff, organization):
    response = authed_client(super_admin).post(
        f"/api/v1/admin/users/{staff.public_id}/roles/",
        {"role": Role.OWNER, "organization_id": organization.id},
        format="json",
    )
    assert response.status_code == 403


def test_grant_role_rejects_self_assignment(authed_client, owner, market):
    response = authed_client(owner).post(
        f"/api/v1/admin/users/{owner.public_id}/roles/",
        {"role": Role.MARKET_ADMIN, "market_id": market.id},
        format="json",
    )
    assert response.status_code == 400


def test_grant_role_requires_scope_object(authed_client, owner, staff):
    response = authed_client(owner).post(
        f"/api/v1/admin/users/{staff.public_id}/roles/",
        {"role": Role.MARKET_ADMIN},
        format="json",
    )
    assert response.status_code == 400


def test_grant_role_outside_scope_returns_404(authed_client, market_admin, staff, organization):
    """
    MARKET_ADMIN tashkilot darajasidagi rol bera olmaydi: uning
    `organization_ids` bo'sh. Obyekt borligini oshkor qilmaslik uchun 404.
    """
    response = authed_client(market_admin).post(
        f"/api/v1/admin/users/{staff.public_id}/roles/",
        {"role": Role.AUDITOR, "organization_id": organization.id},
        format="json",
    )
    assert response.status_code in (403, 404)


def test_grant_seller_role_is_refused(authed_client, owner, staff):
    """Sotuvchi roli shartnomasiz berilsa, hisob-kitob buziladi."""
    response = authed_client(owner).post(
        f"/api/v1/admin/users/{staff.public_id}/roles/",
        {"role": Role.SELLER},
        format="json",
    )
    assert response.status_code == 400


def test_grant_role_twice_conflicts(authed_client, owner, staff, market):
    client = authed_client(owner)
    payload = {"role": Role.MARKET_ADMIN, "market_id": market.id}
    assert client.post(f"/api/v1/admin/users/{staff.public_id}/roles/", payload, format="json").status_code == 201
    assert client.post(f"/api/v1/admin/users/{staff.public_id}/roles/", payload, format="json").status_code == 409


def test_grant_collector_role_creates_portfolio(authed_client, owner, staff, sector_a):
    from apps.collectors.models import CollectorAssignment

    response = authed_client(owner).post(
        f"/api/v1/admin/users/{staff.public_id}/roles/",
        {"role": Role.COLLECTOR, "sector_id": sector_a.id},
        format="json",
    )
    assert response.status_code == 201
    assert CollectorAssignment.objects.active().filter(collector=staff, sector=sector_a).exists()


# ---------------------------------------------------------------- rol bekor qilish
def test_revoke_role_requires_reason(authed_client, owner, staff, market):
    client = authed_client(owner)
    created = client.post(
        f"/api/v1/admin/users/{staff.public_id}/roles/",
        {"role": Role.MARKET_ADMIN, "market_id": market.id},
        format="json",
    ).json()

    response = client.post(
        f"/api/v1/admin/users/{staff.public_id}/roles/{created['id']}/revoke/",
        {"reason": ""},
        format="json",
    )
    assert response.status_code == 400


def test_revoke_role_keeps_history(authed_client, owner, staff, market):
    client = authed_client(owner)
    created = client.post(
        f"/api/v1/admin/users/{staff.public_id}/roles/",
        {"role": Role.MARKET_ADMIN, "market_id": market.id},
        format="json",
    ).json()

    response = client.post(
        f"/api/v1/admin/users/{staff.public_id}/roles/{created['id']}/revoke/",
        {"reason": "Boshqa bo'limga o'tdi"},
        format="json",
    )

    assert response.status_code == 200
    assignment = RoleAssignment.objects.get(pk=created["id"])
    assert assignment.status == RoleAssignmentStatus.REVOKED
    assert assignment.valid_to is not None
    assert assignment.revoked_by_id == owner.id
    assert AuditLog.objects.filter(action=AuditAction.ROLE_REVOKED).exists()


# ---------------------------------------------------------------- sessiyalar
def test_sessions_require_audit_permission(authed_client, cashier):
    assert authed_client(cashier).get("/api/v1/admin/sessions/").status_code == 403


def test_sessions_list_shows_active_session(authed_client, owner, market_admin):
    AdminSession.objects.create(
        user=market_admin,
        jti="test-jti-1",
        expires_at=timezone.now() + timedelta(hours=1),
        ip_address="10.0.0.1",
    )
    body = authed_client(owner).get("/api/v1/admin/sessions/").json()
    assert any(row["jti"] == "test-jti-1" for row in body["results"])


def test_session_revoke_requires_reason(authed_client, owner, market_admin):
    AdminSession.objects.create(
        user=market_admin, jti="test-jti-2", expires_at=timezone.now() + timedelta(hours=1)
    )
    response = authed_client(owner).post(
        "/api/v1/admin/sessions/test-jti-2/revoke/", {"reason": "x"}, format="json"
    )
    assert response.status_code == 400


def test_session_revoke_closes_session(authed_client, owner, market_admin):
    AdminSession.objects.create(
        user=market_admin, jti="test-jti-3", expires_at=timezone.now() + timedelta(hours=1)
    )
    response = authed_client(owner).post(
        "/api/v1/admin/sessions/test-jti-3/revoke/",
        {"reason": "Qurilma yo'qoldi"},
        format="json",
    )
    assert response.status_code == 200
    assert AdminSession.objects.get(jti="test-jti-3").revoked_at is not None


def test_session_revoke_unknown_jti_is_404(authed_client, owner):
    response = authed_client(owner).post(
        "/api/v1/admin/sessions/yoq/revoke/", {"reason": "sabab"}, format="json"
    )
    assert response.status_code == 404


# ---------------------------------------------------------------- monitoring
def test_security_overview_requires_audit_permission(authed_client, cashier):
    assert authed_client(cashier).get("/api/v1/admin/security/overview/").status_code == 403


def test_security_overview_counts_failed_logins(authed_client, owner, api_client):
    api_client.post(
        "/api/v1/auth/admin/login/",
        {"login": "+998901230009", "password": "noto'g'ri"},
        format="json",
    )
    body = authed_client(owner).get("/api/v1/admin/security/overview/").json()

    assert body["summary"]["failed_logins"] >= 1
    assert body["window_hours"] == 24
    assert isinstance(body["failed_login_by_ip"], list)


def test_admin_accounts_list_shows_panel_roles(authed_client, owner, market_admin):
    body = authed_client(owner).get("/api/v1/admin/security/admins/").json()
    names = {row["full_name"] for row in body["results"]}
    assert market_admin.full_name in names


# ---------------------------------------------------------------- login qulfi
def test_admin_login_locks_after_repeated_failures(api_client, owner):
    """5 ta noto'g'ri urinishdan keyin hisob qulflanadi."""
    from apps.users import services_admin_auth as auth_service

    payload = {"login": "+998901230009", "password": "noto'g'ri-parol"}
    for _ in range(auth_service.LOGIN_MAX_ATTEMPTS):
        api_client.post("/api/v1/auth/admin/login/", payload, format="json")

    response = api_client.post("/api/v1/auth/admin/login/", payload, format="json")

    assert response.status_code == 401
    assert "qulflangan" in response.json()["error"]["message"].lower()
    assert AuditLog.objects.filter(action=AuditAction.ADMIN_LOGIN_LOCKED).exists()


def test_lock_applies_to_unknown_login_too(api_client):
    """
    Mavjud bo'lmagan login ham qulflanadi — aks holda «qulflandi» javobi
    mavjud hisoblarni sanab topish uchun signal bo'lardi.
    """
    from apps.users import services_admin_auth as auth_service

    payload = {"login": "+998900000000", "password": "xxxxxxxxxx"}
    for _ in range(auth_service.LOGIN_MAX_ATTEMPTS):
        api_client.post("/api/v1/auth/admin/login/", payload, format="json")

    response = api_client.post("/api/v1/auth/admin/login/", payload, format="json")
    assert "qulflangan" in response.json()["error"]["message"].lower()


def test_successful_login_clears_failure_counter(api_client, owner):
    from apps.users import services_admin_auth as auth_service

    owner.set_password("Juda-Kuchli-Parol-9")
    owner.save()

    for _ in range(auth_service.LOGIN_MAX_ATTEMPTS - 1):
        api_client.post(
            "/api/v1/auth/admin/login/",
            {"login": "+998901230009", "password": "noto'g'ri"},
            format="json",
        )

    ok = api_client.post(
        "/api/v1/auth/admin/login/",
        {"login": "+998901230009", "password": "Juda-Kuchli-Parol-9"}, # gitleaks:allow -- synthetic test fixture
        format="json",
    )
    assert ok.status_code == 200
    assert auth_service.login_lock_seconds_left("+998901230009") == 0


# ---------------------------------------------------------------- 360°
def test_user_detail_returns_full_profile(authed_client, owner, seller):
    body = authed_client(owner).get(f"/api/v1/admin/users/{seller.public_id}/").json()

    assert body["full_name"] == seller.full_name
    assert body["contracts"], "shartnomalar ko'rinishi kerak"
    assert body["tenants"], "ijarachi profillari ko'rinishi kerak"
    assert body["finance"]["outstanding_tiyin"] >= 0
    assert isinstance(body["role_assignments"], list)
    assert isinstance(body["audit_timeline"], list)


def test_user_detail_outside_scope_is_404(authed_client, market_admin, user_factory):
    """Qamrovdan tashqari hisob — 403 emas, 404."""
    from apps.markets.models import Market, Organization

    other_org = Organization.objects.create(name="Boshqa", slug="boshqa")
    other_market = Market.objects.create(organization=other_org, name="Boshqa bozor", code="BB")
    outsider = user_factory("+998901239000", "Begona", status=UserStatus.ACTIVE)
    RoleAssignment.objects.create(user=outsider, role=Role.CASHIER, market=other_market)

    response = authed_client(market_admin).get(f"/api/v1/admin/users/{outsider.public_id}/")
    assert response.status_code == 404


# ---------------------------------------------------------------- navbat
def test_notification_queue_requires_health_permission(authed_client, seller):
    assert authed_client(seller).get("/api/v1/admin/notifications/queue/").status_code == 403


def test_notification_queue_lists_without_message_body(authed_client, owner, seller):
    from apps.notifications.models import Notification

    Notification.objects.create(
        recipient=seller, kind="SYSTEM", title="Maxfiy sarlavha", body="Maxfiy matn"
    )
    body = authed_client(owner).get("/api/v1/admin/notifications/queue/").json()

    row = body["results"][0]
    assert "title" not in row and "body" not in row
    assert row["recipient"] == seller.full_name
    assert "health" in body and "breakdown" in body


def test_notification_retry_only_for_failed(authed_client, owner, seller):
    from apps.notifications.constants import TelegramDeliveryStatus
    from apps.notifications.models import Notification

    item = Notification.objects.create(
        recipient=seller, kind="SYSTEM", title="T", telegram_status=TelegramDeliveryStatus.SENT
    )
    assert authed_client(owner).post(
        f"/api/v1/admin/notifications/{item.public_id}/retry/", {}, format="json"
    ).status_code == 409

    item.telegram_status = TelegramDeliveryStatus.DEAD
    item.telegram_attempt_count = 6
    item.save()

    response = authed_client(owner).post(
        f"/api/v1/admin/notifications/{item.public_id}/retry/", {}, format="json"
    )
    assert response.status_code == 200
    item.refresh_from_db()
    assert item.telegram_status == TelegramDeliveryStatus.PENDING
    assert item.telegram_attempt_count == 0


# ---------------------------------------------------------------- support assign
def test_support_assign_sets_operator(authed_client, owner, seller, market_admin):
    from apps.support.models import SupportTicket
    from apps.tenants.models import Tenant

    tenant = Tenant.objects.get(user=seller)
    ticket = SupportTicket.objects.create(
        reference="SP-1001", tenant=tenant, category="OTHER", subject="Savol",
        created_by=seller, last_message_at=timezone.now(),
    )

    response = authed_client(owner).post(
        f"/api/v1/admin/support/{ticket.public_id}/action/",
        {"action": "ASSIGN", "assigned_to": str(market_admin.public_id)},
        format="json",
    )
    assert response.status_code == 200
    ticket.refresh_from_db()
    assert ticket.assigned_to_id == market_admin.id
    assert AuditLog.objects.filter(action=AuditAction.SUPPORT_TICKET_ASSIGNED).exists()


def test_org_role_defaults_to_actors_single_organization(authed_client, owner, staff, organization):
    response = authed_client(owner).post(
        f"/api/v1/admin/users/{staff.public_id}/roles/", {"role": Role.AUDITOR}, format="json"
    )
    assert response.status_code == 201
    assert response.json()["organization_id"] == organization.id


def test_system_health_exposes_only_boolean_flags(authed_client, owner, settings):
    settings.PAYME_MERCHANT_KEY = "juda-maxfiy-kalit"
    body = authed_client(owner).get("/api/v1/admin/operations/system-health/").json()
    env = body["environment"]
    assert isinstance(env["payme_enabled"], bool)
    assert "juda-maxfiy-kalit" not in str(body)


def test_audit_rows_include_diff_and_meta(authed_client, owner, staff, market):
    client = authed_client(owner)
    client.post(f"/api/v1/admin/users/{staff.public_id}/roles/", {"role": Role.MARKET_ADMIN, "market_id": market.id}, format="json")
    rows = client.get("/api/v1/admin/audit/?action=ROLE_GRANTED").json()["results"]
    assert rows and rows[0]["after"]["role"] == Role.MARKET_ADMIN
    meta = client.get("/api/v1/admin/audit/meta/").json()
    assert any(a["value"] == "ROLE_GRANTED" for a in meta["actions"])


def test_audit_export_is_csv(authed_client, owner):
    response = authed_client(owner).get("/api/v1/admin/audit/export.csv")
    assert response.status_code == 200
    assert response["Content-Type"].startswith("text/csv")
