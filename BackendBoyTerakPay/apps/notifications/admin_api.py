"""
Admin panel — bildirishnoma navbati.

`delivery_health()` yig'ma raqamlarni beradi («3 ta o'lgan xabar bor»), lekin
QAYSI xabar ekanini ko'rsatmaydi. Worker o'chib qolsa yoki foydalanuvchi
botni bloklasa, admin buni faqat shu yerdan ko'radi.

MAXFIYLIK: `title`/`body` — foydalanuvchining shaxsiy xabari. Ular bu yerda
QAYTARILMAYDI; faqat turi, holati, urinishlar soni va xato matni ko'rinadi.
Xato matni provayder javobi bo'lib, unda chat ID bo'lishi mumkin — shuning
uchun u qirqiladi va faqat `billing.health_view` ruxsati bilan beriladi.
"""

from __future__ import annotations

from django.db.models import Count, Q
from django.utils import timezone
from rest_framework.response import Response

from apps.audit import services as audit
from apps.audit.constants import AuditAction
from apps.notifications.constants import TelegramDeliveryStatus as Status
from apps.notifications.models import Notification
from apps.notifications.services import delivery_health
from apps.roles.constants import Permission
from apps.roles.permissions import RequirePermission
from core.admin_views import AdminAPIView
from core.exceptions import ConflictError, NotFoundError, PermissionDeniedError, ValidationError
from core.pagination import DefaultPagination

#: Qayta yuborishga qo'yish mumkin bo'lgan holatlar.
RETRYABLE = (Status.DEAD, Status.FAILED)


def _scoped(queryset, access):
    """Tashkilot darajasidan past admin faqat o'z qamrovidagi qabul qiluvchilarni ko'radi."""
    from apps.users.views_admin import ORG_LEVEL, _visible_users

    if access.roles & ORG_LEVEL:
        return queryset
    return queryset.filter(recipient__in=_visible_users(access))


def _row(item: Notification) -> dict:
    return {
        "public_id": str(item.public_id),
        "created_at": item.created_at.isoformat(),
        "kind": item.kind,
        "recipient": item.recipient.full_name,
        "recipient_public_id": str(item.recipient.public_id),
        "telegram_status": item.telegram_status,
        "attempt_count": item.telegram_attempt_count,
        "available_at": item.telegram_available_at.isoformat() if item.telegram_available_at else None,
        "last_attempt_at": item.telegram_last_attempt_at.isoformat() if item.telegram_last_attempt_at else None,
        "sent_at": item.telegram_sent_at.isoformat() if item.telegram_sent_at else None,
        "error": item.telegram_error[:200] or None,
        "read_at": item.read_at.isoformat() if item.read_at else None,
        "dedupe_key": item.dedupe_key or None,
        "retryable": item.telegram_status in RETRYABLE,
    }


class NotificationQueueView(AdminAPIView):
    """GET /api/v1/admin/notifications/queue/"""

    permission_classes = [RequirePermission]
    required_permission = Permission.BILLING_HEALTH_VIEW

    def get(self, request):
        params = request.query_params
        queryset = _scoped(Notification.objects.select_related("recipient"), request.access)

        status = (params.get("status") or "").upper()
        if status == "QUEUE":
            # Sukut ko'rinish: e'tibor talab qiladiganlar.
            queryset = queryset.filter(
                telegram_status__in=[Status.PENDING, Status.RETRYING, Status.FAILED, Status.DEAD, Status.PROCESSING]
            )
        elif status:
            if status not in Status.values:
                raise ValidationError("Noma'lum holat.")
            queryset = queryset.filter(telegram_status=status)

        if params.get("kind"):
            queryset = queryset.filter(kind=params["kind"].upper())
        if params.get("recipient"):
            # Qabul qiluvchi qamrovda ko'rinishi shart (sotuvchi 360° dan chaqiriladi).
            from apps.users.views_admin import _visible_users

            recipient = _visible_users(request.access).filter(public_id=params["recipient"]).first()
            if recipient is None:
                raise NotFoundError("Foydalanuvchi topilmadi.")
            queryset = queryset.filter(recipient=recipient)
        search = (params.get("q") or "").strip()
        if search:
            queryset = queryset.filter(
                Q(recipient__full_name__icontains=search) | Q(dedupe_key__icontains=search)
            )

        breakdown = dict(
            _scoped(Notification.objects.all(), request.access).values("telegram_status")
            .annotate(count=Count("id"))
            .values_list("telegram_status", "count")
        )

        paginator = DefaultPagination()
        page = paginator.paginate_queryset(queryset.order_by("-created_at"), request, view=self)
        response = paginator.get_paginated_response([_row(item) for item in page])
        response.data["health"] = delivery_health()
        response.data["breakdown"] = breakdown
        return response


class NotificationRetryView(AdminAPIView):
    """
    POST /api/v1/admin/notifications/{uuid}/retry/

    Xabarni navbatga QAYTA QO'YADI — o'zi yubormaydi. Yuborish baribir
    alohida worker jarayonida bo'ladi (biznes tranzaksiyasi Telegram API
    javobini kutmaydi, 62-bo'lim).
    """

    permission_classes = [RequirePermission]
    required_permission = Permission.BILLING_HEALTH_VIEW

    def post(self, request, public_id):
        # Qayta navbatga qo'yish — MUTATSIYA. Faqat ko'rish ruxsati (billing.health_view,
        # u AUDITOR'da ham bor) yetarli emas.
        if not request.access.has_permission(Permission.USER_UPDATE):
            raise PermissionDeniedError("Xabarni qayta yuborish uchun ruxsat yo'q.")
        item = (
            _scoped(Notification.objects.select_related("recipient"), request.access)
            .filter(public_id=public_id)
            .first()
        )
        if item is None:
            raise NotFoundError("Bildirishnoma topilmadi.")
        if item.telegram_status not in RETRYABLE:
            raise ConflictError("Faqat yuborilmagan yoki urinishlari tugagan xabarni qayta qo'yish mumkin.")

        before = {"telegram_status": item.telegram_status, "attempt_count": item.telegram_attempt_count}
        item.telegram_status = Status.PENDING
        item.telegram_attempt_count = 0
        item.telegram_available_at = timezone.now()
        item.telegram_processing_started_at = None
        item.telegram_error = ""
        item.save(update_fields=[
            "telegram_status", "telegram_attempt_count", "telegram_available_at",
            "telegram_processing_started_at", "telegram_error", "updated_at",
        ])

        audit.record(
            AuditAction.NOTIFICATION_RETRY_REQUESTED,
            actor=request.user,
            entity_type="Notification",
            entity_id=item.id,
            before=before,
            after={"telegram_status": item.telegram_status},
            metadata={"recipient": item.recipient.full_name},
        )
        return Response(_row(item))
