"""Telegram outbox delivery.

The Notification row is the durable outbox: business code only inserts it.
This module is called by a separate worker after the financial transaction has
committed.  Destinations are always read from the linked backend User record.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import timedelta
from html import escape
import logging

import httpx
from django.conf import settings
from django.db import transaction
from django.db.models import Q
from django.utils import timezone

from apps.notifications.constants import TelegramDeliveryStatus as Status
from apps.notifications.models import Notification

logger = logging.getLogger("boyterakpay.notifications")


class DeliveryError(Exception):
    def __init__(self, code: str, *, retry_after: int | None = None, permanent: bool = False):
        super().__init__(code)
        self.code = code[:80]
        self.retry_after = retry_after
        self.permanent = permanent


@dataclass(frozen=True)
class SendResult:
    message_id: int | None


def _telegram_payload(notification: Notification) -> dict:
    text = f"<b>{escape(notification.title)}</b>"
    if notification.body:
        text += f"\n{escape(notification.body)}"
    payload: dict = {
        "chat_id": notification.recipient.telegram_user_id,
        "text": text,
        "parse_mode": "HTML",
        "disable_web_page_preview": True,
    }
    decision = cash_decision_keyboard(notification.link)
    if decision:
        payload["reply_markup"] = {"inline_keyboard": decision}
        return payload
    rows: list[list[dict]] = []
    deep_link = bot_deep_link(notification.link)
    if deep_link:
        rows.append([{"text": "🤖 Botda ko'rish", "callback_data": deep_link}])
    mini_app_url = str(getattr(settings, "TELEGRAM_MINI_APP_URL", "")).strip()
    if mini_app_url:
        rows.append([{"text": "BoyTerak Pay'ni ochish", "web_app": {"url": mini_app_url}}])
    if rows:
        payload["reply_markup"] = {"inline_keyboard": rows}
    return payload


#: Bot 2.0 detail ekranlari bor bildirishnoma ekranlari. Bot callback'ni
#: qabul qilganda rol va egalikni BACKEND orqali qayta tekshiradi —
#: callback ichidagi ID ruxsat degani emas.
BOT_DEEP_LINK_SCREENS = frozenset({
    "payment", "collection", "cash_confirmation", "cash_declaration",
    "handover", "cashier_handover", "cashier_handovers", "ticket", "issue",
    "charge", "debt",
})


def bot_deep_link(link) -> str:
    """`{"screen": ..., "public_id": ...}` -> ixcham `dl:<screen>:<hex>` (<=64 bayt)."""
    if not isinstance(link, dict):
        return ""
    screen = str(link.get("screen") or "")
    if screen not in BOT_DEEP_LINK_SCREENS:
        return ""
    raw_id = str(link.get("public_id") or "").replace("-", "")
    if raw_id and (len(raw_id) != 32 or not all(c in "0123456789abcdef" for c in raw_id.lower())):
        return ""
    data = f"dl:{screen}:{raw_id.lower()}"
    return data if len(data.encode()) <= 64 else ""


def cash_decision_keyboard(link) -> list[list[dict]] | None:
    """
    Sotuvchi «naqd berdim» xabari uchun:

        [ 📱 ILOVADA KO'RISH ]              -> Mini App: /collector/cash-confirmations/<uuid>
        [ ❌ BEKOR QILISH ] [ ✅ TASDIQLASH ] -> bot ekranlari (c.cfr / c.cfa)

    `callback_data` bot'ning yagona formatida (`v1:<ekran>:<hex>:0:`). Unda
    faqat e'lonning ommaviy UUID'i bor — bu RUXSAT EMAS: bot tugmani bosgan
    Telegram foydalanuvchisi nomidan backendga murojaat qiladi va backend
    e'lon aynan shu pattachiniki ekanini tekshiradi (begona -> 404/409).
    Tasdiqlash va rad etish yana bir «Ha» bosqichidan o'tadi (moliyaviy amal).
    """
    if not isinstance(link, dict) or link.get("actions") != "cash_decision":
        return None
    if link.get("screen") != "cash_confirmation":
        return None
    raw_id = str(link.get("public_id") or "").replace("-", "").lower()
    if len(raw_id) != 32 or not all(c in "0123456789abcdef" for c in raw_id):
        return None
    public_id = f"{raw_id[:8]}-{raw_id[8:12]}-{raw_id[12:16]}-{raw_id[16:20]}-{raw_id[20:]}"
    mini_app_url = str(getattr(settings, "TELEGRAM_MINI_APP_URL", "")).strip().rstrip("/")
    if mini_app_url:
        view = {"text": "📱 ILOVADA KO'RISH",
                "web_app": {"url": f"{mini_app_url}/collector/cash-confirmations/{public_id}"}}
    else:
        view = {"text": "📱 ILOVADA KO'RISH", "callback_data": f"dl:cash_confirmation:{raw_id}"}
    return [
        [view],
        [
            {"text": "❌ BEKOR QILISH", "callback_data": f"v1:c.cfr:{raw_id}:0:"},
            {"text": "✅ TASDIQLASH", "callback_data": f"v1:c.cfa:{raw_id}:0:"},
        ],
    ]


def send_telegram(notification: Notification) -> SendResult:
    """Send one message without ever logging the token, chat id, or body."""
    token = str(getattr(settings, "TELEGRAM_BOT_TOKEN", "")).strip()
    if not token:
        raise DeliveryError("telegram_not_configured")
    if not notification.recipient.is_telegram_linked:
        raise DeliveryError("recipient_not_linked", permanent=True)

    url = f"https://api.telegram.org/bot{token}/sendMessage"
    try:
        response = httpx.post(
            url,
            json=_telegram_payload(notification),
            timeout=float(settings.NOTIFICATION_SEND_TIMEOUT_SECONDS),
        )
    except (httpx.TimeoutException, httpx.NetworkError) as exc:
        raise DeliveryError("telegram_network_error") from exc

    try:
        data = response.json()
    except ValueError as exc:
        raise DeliveryError("telegram_invalid_response") from exc

    if response.status_code == 429:
        retry_after = data.get("parameters", {}).get("retry_after")
        raise DeliveryError(
            "telegram_rate_limited",
            retry_after=max(1, int(retry_after or 1)),
        )
    if response.status_code in {400, 403}:
        # Invalid/blocked chats cannot recover without an account-side change.
        raise DeliveryError(f"telegram_http_{response.status_code}", permanent=True)
    if response.status_code >= 500:
        raise DeliveryError(f"telegram_http_{response.status_code}")
    if response.status_code >= 400 or not data.get("ok"):
        raise DeliveryError("telegram_rejected")
    message_id = data.get("result", {}).get("message_id")
    return SendResult(message_id=int(message_id) if message_id is not None else None)


def recover_stuck(*, now=None) -> int:
    now = now or timezone.now()
    cutoff = now - timedelta(minutes=int(settings.NOTIFICATION_STUCK_MINUTES))
    return Notification.objects.filter(
        telegram_status=Status.PROCESSING,
        telegram_processing_started_at__lt=cutoff,
    ).update(
        telegram_status=Status.RETRYING,
        telegram_available_at=now,
        telegram_processing_started_at=None,
        telegram_error="worker_interrupted",
        updated_at=now,
    )


def claim_next(*, now=None) -> Notification | None:
    now = now or timezone.now()
    with transaction.atomic():
        item = (
            Notification.objects.select_for_update()
            .select_related("recipient")
            .filter(
                Q(telegram_status=Status.PENDING)
                | Q(telegram_status=Status.FAILED)
                | Q(telegram_status=Status.RETRYING),
                telegram_available_at__lte=now,
            )
            .order_by("telegram_available_at", "created_at")
            .first()
        )
        if item is None:
            return None
        item.telegram_status = Status.PROCESSING
        item.telegram_processing_started_at = now
        item.telegram_last_attempt_at = now
        item.telegram_attempt_count += 1
        item.telegram_error = ""
        item.save(update_fields=[
            "telegram_status", "telegram_processing_started_at",
            "telegram_last_attempt_at", "telegram_attempt_count",
            "telegram_error", "updated_at",
        ])
        return item


def _retry_delay(attempt: int, requested: int | None) -> int:
    base = int(settings.NOTIFICATION_RETRY_BASE_SECONDS)
    maximum = int(settings.NOTIFICATION_RETRY_MAX_SECONDS)
    exponential = min(maximum, base * (2 ** max(attempt - 1, 0)))
    return min(maximum, max(exponential, int(requested or 0)))


def deliver_one(item: Notification, *, sender=send_telegram, now=None) -> str:
    now = now or timezone.now()
    max_age = timedelta(hours=int(settings.NOTIFICATION_MAX_DELIVERY_AGE_HOURS))
    if max_age.total_seconds() > 0 and item.created_at < now - max_age:
        Notification.objects.filter(pk=item.pk, telegram_status=Status.PROCESSING).update(
            telegram_status=Status.SKIPPED,
            telegram_error="expired_before_delivery",
            telegram_processing_started_at=None,
            updated_at=now,
        )
        logger.info("notification_skipped_stale notification=%s", item.public_id)
        return Status.SKIPPED
    try:
        result = sender(item)
    except DeliveryError as exc:
        maximum = int(settings.NOTIFICATION_MAX_ATTEMPTS)
        if exc.code == "recipient_not_linked":
            status = Status.SKIPPED
        elif exc.permanent or item.telegram_attempt_count >= maximum:
            status = Status.DEAD
        else:
            status = Status.RETRYING
        values = {
            "telegram_status": status,
            "telegram_error": exc.code,
            "telegram_processing_started_at": None,
            "updated_at": now,
        }
        if status == Status.RETRYING:
            values["telegram_available_at"] = now + timedelta(
                seconds=_retry_delay(item.telegram_attempt_count, exc.retry_after)
            )
        Notification.objects.filter(pk=item.pk, telegram_status=Status.PROCESSING).update(**values)
        logger.warning(
            "notification_delivery_failed notification=%s code=%s attempt=%s terminal=%s",
            item.public_id, exc.code, item.telegram_attempt_count,
            status in {Status.DEAD, Status.SKIPPED},
        )
        return status
    except Exception:  # noqa: BLE001
        # Unknown failures are sanitized and retried; exception details may
        # contain transport data and therefore are deliberately not logged.
        exc = DeliveryError("unexpected_delivery_error")
        return deliver_one(item, sender=lambda _: (_ for _ in ()).throw(exc), now=now)

    Notification.objects.filter(pk=item.pk, telegram_status=Status.PROCESSING).update(
        telegram_status=Status.SENT,
        telegram_sent_at=now,
        telegram_message_id=result.message_id,
        telegram_processing_started_at=None,
        telegram_error="",
        updated_at=now,
    )
    logger.info("notification_delivered notification=%s attempt=%s", item.public_id, item.telegram_attempt_count)
    return Status.SENT


def process_batch(*, limit: int | None = None, sender=send_telegram) -> dict[str, int]:
    recover_stuck()
    limit = min(max(1, int(limit or settings.NOTIFICATION_BATCH_SIZE)), 500)
    totals: dict[str, int] = {}
    for _ in range(limit):
        item = claim_next()
        if item is None:
            break
        status = str(deliver_one(item, sender=sender))
        totals[status] = totals.get(status, 0) + 1
    return totals
