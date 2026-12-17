"""
QR to'lov sessiyasi.

Xavfsizlik qarori: QR ichida SUMMA ham, ID ham, ijarachi ham YO'Q — faqat
tasodifiy, taxmin qilib bo'lmaydigan token. Sababi: QR fotosurati oson
tarqaladi; agar u ma'lumot olib yursa, uni o'zgartirib boshqa summa yoki
boshqa savdo joyi uchun ishlatishga urinish mumkin bo'lardi.

Bazada tokenning O'ZI saqlanmaydi, faqat SHA-256 xeshi — jadval sizib
chiqsa ham mavjud QR'lardan foydalanib bo'lmaydi.
"""

from __future__ import annotations

import hashlib
import secrets

from django.db import models
from django.utils import timezone

from apps.markets.models import Market
from apps.payments.models import Payment
from apps.qr_payments.constants import PaymentSessionStatus
from apps.shops.models import MarketPlace
from apps.tenants.models import Tenant
from apps.users.models import User
from core.fields import MoneyField
from core.models import BaseModel

TOKEN_BYTES = 32


def generate_token() -> str:
    """Taxmin qilib bo'lmaydigan sessiya tokeni."""
    return secrets.token_urlsafe(TOKEN_BYTES)


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


class PaymentSessionQuerySet(models.QuerySet):
    def pending(self):
        return self.filter(status=PaymentSessionStatus.PENDING)

    def with_related(self):
        return self.select_related(
            "tenant", "tenant__user", "market_place", "market_place__sector",
            "collector", "payment",
        )


class PaymentSession(BaseModel):
    """Pattachi yaratgan bir martalik to'lov sessiyasi."""

    token_hash = models.CharField(max_length=64, unique=True, db_index=True)

    tenant = models.ForeignKey(
        Tenant, on_delete=models.PROTECT, related_name="payment_sessions"
    )
    market = models.ForeignKey(
        Market, on_delete=models.PROTECT, related_name="payment_sessions"
    )
    market_place = models.ForeignKey(
        MarketPlace, on_delete=models.PROTECT, related_name="payment_sessions"
    )
    collector = models.ForeignKey(
        User, on_delete=models.PROTECT, related_name="payment_sessions_created"
    )

    amount_tiyin = MoneyField(help_text="Serverda belgilanadi — mijoz o'zgartira olmaydi")
    status = models.CharField(
        max_length=12, choices=PaymentSessionStatus.choices,
        default=PaymentSessionStatus.PENDING, db_index=True,
    )

    expires_at = models.DateTimeField(db_index=True)
    business_date = models.DateField(db_index=True)

    payment = models.OneToOneField(
        Payment, on_delete=models.PROTECT, null=True, blank=True,
        related_name="payment_session",
    )
    paid_at = models.DateTimeField(null=True, blank=True)
    cancelled_at = models.DateTimeField(null=True, blank=True)

    # Sessiya birinchi marta ochilgan lahza — «sotuvchi skanerladimi?»
    first_opened_at = models.DateTimeField(null=True, blank=True)
    open_count = models.IntegerField(default=0)

    idempotency_key = models.CharField(max_length=64, blank=True, db_index=True)

    objects = PaymentSessionQuerySet.as_manager()

    class Meta:
        db_table = "qr_payment_session"
        verbose_name = "QR to'lov sessiyasi"
        verbose_name_plural = "QR to'lov sessiyalari"
        ordering = ("-created_at",)
        constraints = [
            models.CheckConstraint(
                condition=models.Q(amount_tiyin__gt=0),
                name="ck_payment_session_amount_positive",
            ),
            models.CheckConstraint(
                condition=(~models.Q(status="PAID") | models.Q(payment__isnull=False)),
                name="ck_payment_session_paid_requires_payment",
            ),
            models.UniqueConstraint(
                fields=["collector", "idempotency_key"],
                condition=~models.Q(idempotency_key=""),
                name="uq_payment_session_idempotency",
            ),
        ]
        indexes = [
            models.Index(fields=["collector", "status", "-created_at"]),
            models.Index(fields=["market_place", "-created_at"]),
            models.Index(fields=["status", "expires_at"]),
        ]

    def __str__(self) -> str:
        return f"{self.public_id} · {self.amount_tiyin} · {self.status}"

    @property
    def is_expired(self) -> bool:
        return self.expires_at <= timezone.now()

    @property
    def is_open(self) -> bool:
        return self.status == PaymentSessionStatus.PENDING and not self.is_expired

    @property
    def seconds_left(self) -> int:
        return max(int((self.expires_at - timezone.now()).total_seconds()), 0)
