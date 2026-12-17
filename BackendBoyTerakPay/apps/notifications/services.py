"""
Bildirishnoma xizmati.

Yagona kirish nuqtasi: `notify()`. Biznes kodi bildirishnomani shu yerdan
yaratadi va yuborish haqida O'YLAMAYDI — yetkazish alohida jarayonda.

MUHIM: bildirishnoma yuborilmagani biznes tranzaksiyasini bekor qilmaydi
(62-bo'lim). Shu sabab `notify()` hech qachon istisno ko'tarmaydi.
"""

from __future__ import annotations

import logging
from datetime import timedelta

from django.conf import settings
from django.db import IntegrityError, transaction
from django.db.models import Count, Min, Q
from django.utils import timezone

from apps.notifications.constants import NotificationKind
from apps.notifications.models import Notification

logger = logging.getLogger("boyterakpay.notifications")


def notify(
    *,
    recipient,
    kind: str,
    title: str,
    body: str = "",
    link: dict | None = None,
    dedupe_key: str = "",
) -> Notification | None:
    """
    Bildirishnoma yaratadi.

    `dedupe_key` berilgan bo'lsa takroriy yozuv yaratilmaydi — scheduler
    qayta ishlaganda yoki webhook takrorlanganda ikkinchi xabar chiqmaydi.
    Kafolat DB yagona indeksida.

    Xatolik yuz bersa None qaytaradi va LOGGA yozadi — chaqiruvchi
    tranzaksiya buzilmaydi.
    """
    try:
        with transaction.atomic():
            return Notification.objects.create(
                recipient=recipient,
                kind=kind,
                title=title[:160],
                body=body[:500],
                link=link or {},
                dedupe_key=dedupe_key[:120],
            )
    except IntegrityError:
        # dedupe_key bo'yicha allaqachon mavjud — bu xato emas.
        logger.debug("notification_deduped key=%s recipient=%s", dedupe_key, recipient.id)
        return None
    except Exception:  # noqa: BLE001
        logger.exception("notification_failed recipient=%s kind=%s", recipient.id, kind)
        return None


def unread_count(user_id: int) -> int:
    return Notification.objects.for_user(user_id).unread().count()


def mark_read(*, user_id: int, public_id) -> bool:
    notification = (
        Notification.objects.for_user(user_id).filter(public_id=public_id).first()
    )
    if notification is None:
        return False
    return notification.mark_read()


def mark_all_read(*, user_id: int) -> int:
    """Barcha o'qilmaganlarni belgilaydi va nechtasi belgilanganini qaytaradi."""
    return (
        Notification.objects.for_user(user_id)
        .unread()
        .update(read_at=timezone.now(), updated_at=timezone.now())
    )


def delivery_health(*, now=None) -> dict:
    """Operator-safe outbox metrics; message bodies and destinations are absent."""
    from apps.notifications.constants import TelegramDeliveryStatus as Status

    now = now or timezone.now()
    today = timezone.localdate(now)
    queued = [Status.PENDING, Status.RETRYING, Status.FAILED]
    summary = Notification.objects.aggregate(
        pending=Count("id", filter=Q(telegram_status__in=queued)),
        processing=Count("id", filter=Q(telegram_status=Status.PROCESSING)),
        dead=Count("id", filter=Q(telegram_status=Status.DEAD)),
        sent_today=Count("id", filter=Q(telegram_status=Status.SENT, telegram_sent_at__date=today)),
        failed_today=Count(
            "id",
            filter=Q(telegram_last_attempt_at__date=today)
            & Q(telegram_status__in=[Status.FAILED, Status.RETRYING, Status.DEAD]),
        ),
        oldest_pending=Min("created_at", filter=Q(telegram_status__in=queued)),
    )
    oldest = summary.pop("oldest_pending")
    oldest_age = max(0, int((now - oldest).total_seconds())) if oldest else 0
    alert_age = int(settings.NOTIFICATION_PENDING_ALERT_MINUTES) * 60
    configured = bool(
        settings.NOTIFICATIONS_TELEGRAM_ENABLED
        and str(settings.TELEGRAM_BOT_TOKEN).strip()
    )
    stuck_cutoff = now - timedelta(minutes=int(settings.NOTIFICATION_STUCK_MINUTES))
    stuck = Notification.objects.filter(
        telegram_status=Status.PROCESSING,
        telegram_processing_started_at__lt=stuck_cutoff,
    ).count()
    return {
        "configured": configured,
        "healthy": bool(configured and summary["dead"] == 0 and stuck == 0 and oldest_age <= alert_age),
        **summary,
        "stuck_processing": stuck,
        "oldest_pending_age_seconds": oldest_age,
    }


__all__ = [
    "notify", "unread_count", "mark_read", "mark_all_read",
    "delivery_health", "NotificationKind",
]
