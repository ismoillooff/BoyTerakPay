"""
Murojaatlar (support tickets).

Sotuvchi FAQAT o'z murojaatlarini ko'radi — bu selektor darajasida
majburlanadi, so'rovdagi ID ga hech qachon ishonilmaydi (42-bo'lim).
"""

from __future__ import annotations

from django.db import models

from apps.shops.models import MarketPlace
from apps.support.constants import (
    MessageAuthorRole,
    TicketCategory,
    TicketStatus,
    TicketPriority,
)
from apps.tenants.models import Tenant
from apps.users.models import User
from core.models import BaseModel


class SupportTicketQuerySet(models.QuerySet):
    def for_tenant_ids(self, tenant_ids):
        return self.filter(tenant_id__in=list(tenant_ids))

    def open(self):
        return self.filter(status__in=TicketStatus.open_statuses())


class SupportTicket(BaseModel):
    # Odam o'qiy oladigan raqam: #REQ-1024
    reference = models.CharField(max_length=16, unique=True, db_index=True)

    tenant = models.ForeignKey(
        Tenant, on_delete=models.PROTECT, related_name="support_tickets"
    )
    market_place = models.ForeignKey(
        MarketPlace, on_delete=models.PROTECT, null=True, blank=True,
        related_name="support_tickets",
        help_text="Ixtiyoriy — murojaat aniq savdo joyiga tegishli bo'lsa",
    )

    category = models.CharField(
        max_length=16, choices=TicketCategory.choices, db_index=True
    )
    subject = models.CharField(max_length=160)
    status = models.CharField(
        max_length=12, choices=TicketStatus.choices,
        default=TicketStatus.SUBMITTED, db_index=True,
    )

    created_by = models.ForeignKey(
        User, on_delete=models.PROTECT, related_name="support_tickets_created"
    )
    assigned_to = models.ForeignKey(
        User, on_delete=models.PROTECT, null=True, blank=True,
        related_name="support_tickets_assigned",
    )

    priority = models.CharField(
        max_length=8, choices=TicketPriority.choices,
        default=TicketPriority.NORMAL, db_index=True,
    )

    last_message_at = models.DateTimeField(db_index=True)
    closed_at = models.DateTimeField(null=True, blank=True)
    closed_by = models.ForeignKey(
        User, on_delete=models.PROTECT, null=True, blank=True,
        related_name="support_tickets_closed",
    )

    objects = SupportTicketQuerySet.as_manager()

    class Meta:
        db_table = "support_ticket"
        verbose_name = "Murojaat"
        verbose_name_plural = "Murojaatlar"
        ordering = ("-last_message_at",)
        indexes = [
            models.Index(fields=["tenant", "-last_message_at"]),
            models.Index(fields=["status", "-last_message_at"]),
        ]
        constraints = [
            models.CheckConstraint(
                condition=(
                    ~models.Q(status="CLOSED") | models.Q(closed_at__isnull=False)
                ),
                name="ck_ticket_closed_requires_timestamp",
            )
        ]

    def __str__(self) -> str:
        return f"{self.reference} · {self.subject}"

    @property
    def is_open(self) -> bool:
        return self.status in TicketStatus.open_statuses()


class SupportMessage(BaseModel):
    """
    Murojaat ichidagi xabar.

    Xabarlar TAHRIRLANMAYDI va O'CHIRILMAYDI — yozishma tarixi to'liq
    saqlanadi, chunki u nizolarda dalil bo'lishi mumkin.
    """

    ticket = models.ForeignKey(
        SupportTicket, on_delete=models.PROTECT, related_name="messages"
    )
    author = models.ForeignKey(
        User, on_delete=models.PROTECT, null=True, blank=True,
        related_name="support_messages",
        help_text="Tizim xabarlarida bo'sh",
    )
    author_role = models.CharField(max_length=8, choices=MessageAuthorRole.choices)
    # Muallif nomi yozuv paytida nusxalanadi — keyin o'zgarsa ham
    # yozishma o'z kontekstini saqlaydi.
    author_label = models.CharField(max_length=200, blank=True)

    body = models.TextField(max_length=4000)

    class Meta:
        db_table = "support_message"
        verbose_name = "Murojaat xabari"
        verbose_name_plural = "Murojaat xabarlari"
        ordering = ("created_at",)
        indexes = [models.Index(fields=["ticket", "created_at"])]

    def __str__(self) -> str:
        return f"{self.ticket_id}: {self.body[:40]}"

    def delete(self, *args, **kwargs):
        raise RuntimeError("Murojaat xabari o'chirilmaydi.")
