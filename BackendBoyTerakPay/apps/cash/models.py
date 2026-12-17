"""
Naqd oqimi.

`CashDeclaration` — naqd pulning QO'LMA-QO'L o'tishi haqidagi da'vo va uning
tasdiqlanish tarixi. To'lovning o'zi emas: to'lov faqat tasdiqlangandan keyin
`Payment` sifatida yaratiladi va shu yozuvga bog'lanadi (F-10).

Nima uchun alohida model: «sotuvchi berdim dedi, pattachi olmadim dedi»
holati moliyaviy yozuv EMAS, lekin u yo'qolmasligi va admin ko'ra olishi
kerak. Uni `Payment` ichida saqlash «tasdiqlanmagan to'lov» degan xavfli
tushunchani tug'dirardi.
"""

from __future__ import annotations

from django.db import models

from apps.cash.constants import (
    CashDeclarationSource,
    CashDeclarationStatus,
    CashRejectionReason,
)
from apps.markets.models import Market
from apps.payments.models import Payment
from apps.shops.models import MarketPlace
from apps.tenants.models import Tenant
from apps.users.models import User
from core.fields import MoneyField
from core.models import BaseModel


class CashDeclarationQuerySet(models.QuerySet):
    def waiting(self):
        return self.filter(
            status=CashDeclarationStatus.WAITING_COLLECTOR_CONFIRMATION
        )

    def for_collector(self, collector_id: int):
        return self.filter(collector_id=collector_id)

    def with_related(self):
        return self.select_related(
            "tenant", "tenant__user", "market_place", "market_place__sector",
            "collector", "declared_by", "payment",
        )


class CashDeclaration(BaseModel):
    tenant = models.ForeignKey(
        Tenant, on_delete=models.PROTECT, related_name="cash_declarations"
    )
    market = models.ForeignKey(
        Market, on_delete=models.PROTECT, related_name="cash_declarations"
    )
    market_place = models.ForeignKey(
        MarketPlace, on_delete=models.PROTECT, null=True, blank=True,
        related_name="cash_declarations",
    )
    collector = models.ForeignKey(
        User, on_delete=models.PROTECT, related_name="cash_declarations_received",
        help_text="Pulni qabul qilishi kerak bo'lgan pattachi",
    )

    amount_tiyin = MoneyField()
    status = models.CharField(
        max_length=32, choices=CashDeclarationStatus.choices,
        default=CashDeclarationStatus.WAITING_COLLECTOR_CONFIRMATION, db_index=True,
    )
    source = models.CharField(
        max_length=12, choices=CashDeclarationSource.choices, db_index=True
    )

    declared_by = models.ForeignKey(
        User, on_delete=models.PROTECT, related_name="cash_declarations_made"
    )
    declared_at = models.DateTimeField(db_index=True)
    business_date = models.DateField(db_index=True)

    # --- yechim
    resolved_by = models.ForeignKey(
        User, on_delete=models.PROTECT, null=True, blank=True,
        related_name="cash_declarations_resolved",
    )
    resolved_at = models.DateTimeField(null=True, blank=True)
    rejection_reason = models.CharField(
        max_length=20, choices=CashRejectionReason.choices, blank=True
    )
    rejection_note = models.CharField(max_length=300, blank=True)

    # Tasdiqlangandan keyin yaratilgan to'lov.
    payment = models.OneToOneField(
        Payment, on_delete=models.PROTECT, null=True, blank=True,
        related_name="cash_declaration",
    )

    # Takroriy yuborishdan himoya (48-bo'lim).
    idempotency_key = models.CharField(max_length=64, blank=True, db_index=True)

    objects = CashDeclarationQuerySet.as_manager()

    class Meta:
        db_table = "cash_declaration"
        verbose_name = "Naqd e'loni"
        verbose_name_plural = "Naqd e'lonlari"
        ordering = ("-declared_at",)
        constraints = [
            models.CheckConstraint(
                condition=models.Q(amount_tiyin__gt=0),
                name="ck_cash_declaration_amount_positive",
            ),
            # Tasdiqlangan e'londa to'lov MAJBURIY — «tasdiqlandi, lekin pul
            # hech qayerda yo'q» holati bo'lmasligi kerak.
            models.CheckConstraint(
                condition=(
                    ~models.Q(status="COLLECTOR_CONFIRMED")
                    | models.Q(payment__isnull=False)
                ),
                name="ck_cash_declaration_confirmed_requires_payment",
            ),
            models.CheckConstraint(
                condition=(
                    ~models.Q(status="REJECTED") | ~models.Q(rejection_reason="")
                ),
                name="ck_cash_declaration_rejected_requires_reason",
            ),
            models.UniqueConstraint(
                fields=["declared_by", "idempotency_key"],
                condition=~models.Q(idempotency_key=""),
                name="uq_cash_declaration_idempotency",
            ),
        ]
        indexes = [
            models.Index(fields=["collector", "status", "-declared_at"]),
            models.Index(fields=["tenant", "-declared_at"]),
            models.Index(fields=["market", "business_date"]),
            models.Index(fields=["status", "-declared_at"]),
        ]

    def __str__(self) -> str:
        return f"{self.tenant_id} → {self.collector_id}: {self.amount_tiyin}"

    @property
    def is_waiting(self) -> bool:
        return self.status == CashDeclarationStatus.WAITING_COLLECTOR_CONFIRMATION
