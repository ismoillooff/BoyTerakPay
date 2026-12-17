"""
Admin panel — xavfsizlik monitoringi va sessiyalar.

Ma'lumot to'liq mavjud edi (`AuditLog`, `AdminSession`, `PaymentWebhookEvent`,
`TelegramLinkEvent`), lekin uni bitta ekranda ko'rsatadigan joy yo'q edi:
muvaffaqiyatsiz login urinishi auditga yozilardi va hech kim ko'rmasdi.

Bu modul FAQAT O'QIYDI, bitta istisno bilan — sessiyani majburan yopish.
"""

from __future__ import annotations

from datetime import timedelta

from django.db.models import Count
from django.utils import timezone
from rest_framework.response import Response

from apps.audit.constants import AuditAction, AuditOutcome
from apps.audit.models import AuditLog
from apps.payments.constants import WebhookProcessingStatus
from apps.payments.models import PaymentWebhookEvent
from apps.roles.constants import Permission, Role
from apps.roles.permissions import RequirePermission
from apps.users.models import AdminSession
from core.admin_views import AdminAPIView
from core.exceptions import ConflictError, NotFoundError, ValidationError

ORG_LEVEL = {Role.OWNER, Role.SUPER_ADMIN, Role.AUDITOR}

#: Xavfsizlik nuqtai nazaridan kuzatiladigan hodisalar.
LOGIN_FAILURE_ACTIONS = (
    AuditAction.ADMIN_LOGIN_FAILED,
    AuditAction.ADMIN_LOGIN_LOCKED,
)
SENSITIVE_ACTIONS = (
    AuditAction.PAYMENT_REVERSED,
    AuditAction.CASHBOX_ADJUSTED,
    AuditAction.ROLE_GRANTED,
    AuditAction.ROLE_REVOKED,
    AuditAction.USER_SUSPENDED,
    AuditAction.TELEGRAM_UNLINKED,
    AuditAction.DAILY_CHARGE_CANCELLED,
    AuditAction.PAYMENT_CORRECTION_APPLIED,
)
IDENTITY_ACTIONS = (
    AuditAction.ACCESS_DENIED_SUSPENDED,
    AuditAction.ACCOUNT_REBIND_ATTEMPT,
    AuditAction.CONTACT_REJECTED_FOREIGN,
    AuditAction.MINI_APP_AUTH_FAILED,
)


def _window(request) -> tuple[int, object]:
    try:
        hours = int(request.query_params.get("hours") or 24)
    except ValueError as exc:
        raise ValidationError("hours butun son bo'lishi kerak.") from exc
    hours = max(1, min(hours, 24 * 30))
    return hours, timezone.now() - timedelta(hours=hours)


def _event_row(row: AuditLog) -> dict:
    return {
        "id": row.id,
        "created_at": row.created_at.isoformat(),
        "action": row.action,
        "outcome": row.outcome,
        "actor_label": row.actor_label or None,
        "actor_role": row.actor_role or None,
        "entity_type": row.entity_type or None,
        "entity_id": row.entity_id or None,
        # IP ataylab maskalanmaydi — bu aynan xavfsizlik ma'lumoti.
        "ip_address": row.ip_address,
        "user_agent": row.user_agent[:120] or None,
        "request_id": row.request_id or None,
        "metadata": row.metadata or {},
    }


def _visible_admin_users(access):
    """Sessiyalari ko'rinadigan hisoblar (foydalanuvchi qamrovi bilan bir xil)."""
    from apps.users.views_admin import _visible_users

    return _visible_users(access)


class SecurityOverviewView(AdminAPIView):
    """
    GET /api/v1/admin/security/overview/?hours=24

    Hujum va ichki suiiste'mol belgilarining yig'ma ko'rinishi.
    """

    permission_classes = [RequirePermission]
    required_permission = Permission.AUDIT_VIEW

    def get(self, request):
        hours, since = _window(request)
        logs = AuditLog.objects.filter(created_at__gte=since)
        org_level = bool(request.access.roles & ORG_LEVEL)
        if not org_level:
            # Bozor darajasidagi admin boshqa bozorlar hodisalarini, tashkilot
            # bo'yicha login urinishlari/IP'larini va provayder webhook
            # manzillarini ko'rmaydi — faqat o'z qamrovidagi audit izlari.
            from apps.reports.views import _scoped_audit

            logs = _scoped_audit(logs, request.access)

        failed = logs.filter(action__in=LOGIN_FAILURE_ACTIONS).order_by("-created_at")
        lockouts = logs.filter(action=AuditAction.ADMIN_LOGIN_LOCKED).count()

        by_ip = (
            failed.exclude(ip_address__isnull=True)
            .values("ip_address")
            .annotate(count=Count("id"))
            .order_by("-count")[:10]
        )

        now = timezone.now()
        sessions = AdminSession.objects.filter(revoked_at__isnull=True, expires_at__gt=now)
        if not (request.access.roles & ORG_LEVEL):
            sessions = sessions.filter(user__in=_visible_admin_users(request.access))

        webhooks = PaymentWebhookEvent.objects.filter(
            received_at__gte=since,
            processing_status__in=[
                WebhookProcessingStatus.REJECTED,
                WebhookProcessingStatus.FAILED,
            ],
        )
        if not org_level:
            webhooks = webhooks.none()

        return Response({
            "window_hours": hours,
            "checked_at": now.isoformat(),
            "summary": {
                "failed_logins": failed.count(),
                "lockouts": lockouts,
                "active_sessions": sessions.count(),
                "blocked_access_attempts": logs.filter(
                    action=AuditAction.ACCESS_DENIED_SUSPENDED
                ).count(),
                "rebind_attempts": logs.filter(
                    action=AuditAction.ACCOUNT_REBIND_ATTEMPT
                ).count(),
                "rejected_webhooks": webhooks.count(),
                "sensitive_actions": logs.filter(action__in=SENSITIVE_ACTIONS).count(),
            },
            "failed_logins": [_event_row(row) for row in failed[:50]],
            "failed_login_by_ip": [
                {"ip_address": row["ip_address"], "count": row["count"]} for row in by_ip
            ],
            "identity_events": [
                _event_row(row)
                for row in logs.filter(action__in=IDENTITY_ACTIONS).order_by("-created_at")[:50]
            ],
            "sensitive_actions": [
                _event_row(row)
                for row in logs.filter(action__in=SENSITIVE_ACTIONS).order_by("-created_at")[:50]
            ],
            "rejected_webhooks": [
                {
                    "received_at": row.received_at.isoformat(),
                    "provider": row.provider,
                    "operation": row.operation or None,
                    "processing_status": row.processing_status,
                    "response_code": row.response_code,
                    "remote_ip": row.remote_ip,
                    "note": row.note or None,
                }
                for row in webhooks.order_by("-received_at")[:50]
            ],
        })


class AdminSessionListView(AdminAPIView):
    """GET /api/v1/admin/sessions/ — faol admin sessiyalari."""

    permission_classes = [RequirePermission]
    required_permission = Permission.AUDIT_VIEW

    def get(self, request):
        now = timezone.now()
        queryset = AdminSession.objects.select_related("user").filter(expires_at__gt=now)
        if request.query_params.get("include_revoked") != "1":
            queryset = queryset.filter(revoked_at__isnull=True)
        if not (request.access.roles & ORG_LEVEL):
            queryset = queryset.filter(user__in=_visible_admin_users(request.access))

        rows = [
            {
                "jti": row.jti,
                "user_public_id": str(row.user.public_id),
                "user_name": row.user.full_name,
                "user_status": row.user.status,
                "is_self": row.user_id == request.user.id,
                "created_at": row.created_at.isoformat(),
                "expires_at": row.expires_at.isoformat(),
                "last_used_at": row.last_used_at.isoformat() if row.last_used_at else None,
                "revoked_at": row.revoked_at.isoformat() if row.revoked_at else None,
                "ip_address": row.ip_address,
                "user_agent": row.user_agent[:160] or None,
            }
            for row in queryset.order_by("-created_at")[:200]
        ]
        return Response({"count": len(rows), "results": rows})


class AdminSessionRevokeView(AdminAPIView):
    """
    POST /api/v1/admin/sessions/{jti}/revoke/

    Sessiyani darhol yopadi. Yozuv o'chirilmaydi — `revoked_at` belgilanadi.
    """

    permission_classes = [RequirePermission]
    required_permission = Permission.USER_SUSPEND

    def post(self, request, jti):
        session = AdminSession.objects.select_related("user").filter(jti=jti).first()
        if session is None:
            raise NotFoundError("Sessiya topilmadi.")
        if not (request.access.roles & ORG_LEVEL):
            if not _visible_admin_users(request.access).filter(pk=session.user_id).exists():
                raise NotFoundError("Sessiya topilmadi.")
        if session.revoked_at is not None:
            raise ConflictError("Sessiya allaqachon yopilgan.")
        from apps.users.guards import ensure_can_manage

        ensure_can_manage(request.access, request.user, session.user)

        reason = (request.data.get("reason") or "").strip()
        if len(reason) < 3:
            raise ValidationError("Sabab majburiy (kamida 3 belgi).")

        from apps.audit import services as audit

        session.revoked_at = timezone.now()
        session.save(update_fields=["revoked_at", "updated_at"])
        audit.record(
            AuditAction.ADMIN_SESSION_REVOKED,
            actor=request.user,
            outcome=AuditOutcome.SUCCESS,
            entity_type="AdminSession",
            entity_id=session.id,
            metadata={
                "target_user": session.user.full_name,
                "reason": reason[:200],
                "forced": True,
            },
        )
        return Response({"jti": session.jti, "revoked_at": session.revoked_at.isoformat()})


class AdminAccountListView(AdminAPIView):
    """
    GET /api/v1/admin/security/admins/

    Boshqaruv rolidagi hisoblar — «kim panelga kira oladi?» degan savolga
    bitta ekranda javob.
    """

    permission_classes = [RequirePermission]
    required_permission = Permission.USER_VIEW

    def get(self, request):
        from apps.roles.models import RoleAssignment
        from apps.users import services_admin_auth
        from apps.users import services_admin_roles as roles_service

        panel_roles = sorted(services_admin_auth.ADMIN_PANEL_ROLES)
        user_ids = set(
            RoleAssignment.objects.active()
            .filter(role__in=panel_roles)
            .values_list("user_id", flat=True)
        )
        queryset = _visible_admin_users(request.access).filter(id__in=user_ids)

        now = timezone.now()
        sessions = dict(
            AdminSession.objects.filter(
                user_id__in=[u.id for u in queryset], revoked_at__isnull=True, expires_at__gt=now
            )
            .values("user_id")
            .annotate(count=Count("id"))
            .values_list("user_id", "count")
        )

        rows = []
        for user in queryset.order_by("full_name"):
            assignments = list(roles_service.assignments_of(user, only_active=True))
            rows.append({
                "public_id": str(user.public_id),
                "full_name": user.full_name,
                "phone_normalized": user.phone_normalized,
                "status": user.status,
                "last_login": user.last_login.isoformat() if user.last_login else None,
                "active_sessions": sessions.get(user.id, 0),
                "roles": [roles_service.serialize_assignment(a) for a in assignments],
            })
        return Response({"count": len(rows), "results": rows, "panel_roles": panel_roles})
