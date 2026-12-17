"""
Bildirishnomalar.

QAROR: bitta model ikkala kanalga ham xizmat qiladi (Mini App va Telegram).
Hodisa bir marta yoziladi; Telegram yetkazilishi shu yozuvning maydonlari
bilan kuzatiladi. Ikki alohida tizim qurilsa, biznes mantiq ikki joyda
takrorlanardi va ular vaqt o'tib bir-biridan uzoqlashardi.

Yetkazilmagan Telegram xabari biznes tranzaksiyasini BEKOR QILMAYDI —
bildirishnoma jadvalga yoziladi, yuborish alohida jarayonda bo'ladi
(62-bo'lim).
"""

from __future__ import annotations

from django.db import models
from django.utils import timezone

from apps.notifications.constants import (
    NotificationKind,
    TelegramDeliveryStatus,
)
from apps.users.models import User
from core.models import BaseModel


class NotificationQuerySet(models.QuerySet):
    def for_user(self, user_id: int):
        return self.filter(recipient_id=user_id)

    def unread(self):
        return self.filter(read_at__isnull=True)


class Notification(BaseModel):
    recipient = models.ForeignKey(
        User, on_delete=models.PROTECT, related_name="notifications"
    )
    kind = models.CharField(
        max_length=16, choices=NotificationKind.choices, db_index=True
    )

    title = models.CharField(max_length=160)
    body = models.CharField(max_length=500, blank=True)

    # --- chuqur havola: qaysi ekran ochilishi kerak
    # Masalan: {"screen": "payment", "public_id": "..."} yoki
    #          {"screen": "ticket", "public_id": "..."}
    # Model ID'lari EMAS, public_id ishlatiladi — ichki raqamlar oshkor
    # qilinmaydi.
    link = models.JSONField(default=dict, blank=True)

    read_at = models.DateTimeField(null=True, blank=True, db_index=True)

    # --- Telegram yetkazilishi
    telegram_status = models.CharField(
        max_length=12,
        choices=TelegramDeliveryStatus.choices,
        default=TelegramDeliveryStatus.PENDING,
        db_index=True,
    )
    telegram_sent_at = models.DateTimeField(null=True, blank=True)
    telegram_error = models.CharField(max_length=300, blank=True)
    telegram_attempt_count = models.PositiveSmallIntegerField(default=0)
    telegram_available_at = models.DateTimeField(default=timezone.now, db_index=True)
    telegram_processing_started_at = models.DateTimeField(null=True, blank=True)
    telegram_last_attempt_at = models.DateTimeField(null=True, blank=True)
    telegram_message_id = models.BigIntegerField(null=True, blank=True)

    # --- takrorlanishdan himoya
    # Bir hodisa uchun bir bildirishnoma. Scheduler qayta ishlasa yoki
    # webhook takrorlansa ikkinchi xabar yuborilmaydi.
    dedupe_key = models.CharField(max_length=120, blank=True, db_index=True)

    objects = NotificationQuerySet.as_manager()

    class Meta:
        db_table = "notifications_notification"
        verbose_name = "Bildirishnoma"
        verbose_name_plural = "Bildirishnomalar"
        ordering = ("-created_at",)
        constraints = [
            models.UniqueConstraint(
                fields=["recipient", "dedupe_key"],
                condition=~models.Q(dedupe_key=""),
                name="uq_notification_recipient_dedupe",
            )
        ]
        indexes = [
            models.Index(fields=["recipient", "-created_at"]),
            models.Index(fields=["recipient", "read_at"]),
            models.Index(fields=["telegram_status", "-created_at"]),
            models.Index(fields=["telegram_status", "telegram_available_at"]),
        ]

    def __str__(self) -> str:
        return f"{self.recipient_id}: {self.title}"

    @property
    def is_read(self) -> bool:
        return self.read_at is not None

    def mark_read(self) -> bool:
        """O'qilgan deb belgilaydi. Allaqachon o'qilgan bo'lsa False."""
        if self.read_at is not None:
            return False
        self.read_at = timezone.now()
        self.save(update_fields=["read_at", "updated_at"])
        return True
