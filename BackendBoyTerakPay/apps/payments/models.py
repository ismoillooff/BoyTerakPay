"""
To'lov yadrosi.

Uchta yozuv turi va ular orasidagi qat'iy chegara:

  `Payment`            — PUL harakati (kim, qancha, qanday usulda).
  `PaymentAllocation`  — bu pul QAYSI kunni yopgani.
  `CreditEntry`        — hech qaysi kunga tushmagan ortiqcha (avans) jurnali.

Nima uchun ajratilgan: «qancha to'ladi?» va «qaysi qarzni yopdi?» — bu ikki
BOSHQA savol. Bitta to'lov o'nta kunni yopishi mumkin, ortig'i esa avansga
tushadi. Bitta jadvalda saqlansa, ikkalasi ham noto'g'ri javob berardi
(02-erd.md, «Moliyaviy yadro»).

Barcha summalar TIYINda butun son (`core.fields.MoneyField`).
"""

from __future__ import annotations

from django.db import models
from django.utils import timezone

from apps.billing.models import DailyCharge
from apps.markets.models import Market
from apps.payments.constants import (
    CreditEntryKind,
    PaymentMethod,
    PaymentProvider,
    PaymentSource,
    PaymentStatus,
    ProviderTransactionStatus,
    WebhookProcessingStatus,
)
from apps.shops.models import MarketPlace
from apps.tenants.models import Tenant
from apps.users.models import User
from core.fields import MoneyField
from core.models import BaseModel, TimeStampedModel


class PaymentQuerySet(models.QuerySet):
    def confirmed(self):
        return self.filter(status=PaymentStatus.CONFIRMED)

    def cash(self):
        return self.filter(method=PaymentMethod.CASH)

    def online(self):
        return self.filter(method=PaymentMethod.ONLINE)

    def with_related(self):
        return self.select_related(
            "tenant", "tenant__user", "market_place", "market_place__sector",
            "collected_by",
        )


class Payment(BaseModel):
    """Bitta pul harakati. Yaratilgach summasi hech qachon o'zgarmaydi."""

    tenant = models.ForeignKey(
        Tenant, on_delete=models.PROTECT, related_name="payments"
    )
    market = models.ForeignKey(
        Market, on_delete=models.PROTECT, related_name="payments",
        help_text="Qamrov filtri uchun — tenant orqali ham olsa bo'ladi, "
                  "lekin hisobotlarda JOIN'ni qisqartiradi",
    )
    market_place = models.ForeignKey(
        MarketPlace, on_delete=models.PROTECT, null=True, blank=True,
        related_name="payments",
        help_text="To'lov qaysi savdo joyida qabul qilingani (naqd uchun muhim)",
    )

    amount_tiyin = MoneyField(help_text="To'langan summa (tiyin)")
    method = models.CharField(max_length=8, choices=PaymentMethod.choices, db_index=True)
    # Online to'lov qaysi provayder orqali boshlangani. Naqd uchun bo'sh.
    # Yadro provayder NOMINI biladi, lekin provayderga xos imzo/RPC mantiqi
    # bu yerga kirmaydi — u adapterda (apps/payments/providers/).
    provider = models.CharField(
        max_length=12, choices=PaymentProvider.choices, blank=True, db_index=True,
        help_text="ONLINE to'lov provayderi (CASH uchun bo'sh)",
    )
    source = models.CharField(
        max_length=24, choices=PaymentSource.choices, db_index=True
    )
    status = models.CharField(
        max_length=12, choices=PaymentStatus.choices,
        default=PaymentStatus.PENDING, db_index=True,
    )

    # --- kim (F-2: har bir harakatning kelib chiqishi ma'lum)
    collected_by = models.ForeignKey(
        User, on_delete=models.PROTECT, null=True, blank=True,
        related_name="payments_collected",
        help_text="Naqdni qabul qilgan pattachi",
    )
    created_by = models.ForeignKey(
        User, on_delete=models.PROTECT, null=True, blank=True,
        related_name="payments_created",
        help_text="Yozuvni yaratgan foydalanuvchi (webhook oqimida bo'sh)",
    )

    # --- vaqt
    # `paid_at` — pul HAQIQATDA o'tgan lahza; `created_at` esa yozuv
    # yaratilgan lahza. Ular farq qilishi mumkin (kechikkan webhook).
    paid_at = models.DateTimeField(null=True, blank=True, db_index=True)
    business_date = models.DateField(
        db_index=True,
        help_text="Bozor mintaqasidagi kalendar kuni — hisobotlar shu bo'yicha",
    )

    # Online checkout urinishining amal qilish muddati (§42). Faqat ONLINE
    # uchun to'ldiriladi. Muddati o'tgan to'lov orqali provayderda YANGI
    # tranzaksiya ochilmaydi — lekin allaqachon ochilgan tranzaksiya
    # baribir qayta ishlanadi: haqiqatda kelgan pulni «yo'qotib qo'yish»
    # mumkin emas.
    checkout_expires_at = models.DateTimeField(null=True, blank=True, db_index=True)

    confirmed_at = models.DateTimeField(null=True, blank=True)
    reversed_at = models.DateTimeField(null=True, blank=True)
    reversed_by = models.ForeignKey(
        User, on_delete=models.PROTECT, null=True, blank=True,
        related_name="payments_reversed",
    )
    reversal_reason = models.CharField(max_length=300, blank=True)
    failure_reason = models.CharField(max_length=300, blank=True)

    # --- takrorlanishdan himoya (48-bo'lim: ikki marta bosish)
    # Mijoz bergan kalit + foydalanuvchi juftligi yagona. Tarmoq uzilib
    # so'rov qayta yuborilsa, ikkinchi to'lov YARATILMAYDI.
    idempotency_key = models.CharField(max_length=64, blank=True, db_index=True)

    note = models.CharField(max_length=300, blank=True)

    objects = PaymentQuerySet.as_manager()

    class Meta:
        db_table = "payments_payment"
        verbose_name = "To'lov"
        verbose_name_plural = "To'lovlar"
        ordering = ("-created_at",)
        constraints = [
            models.CheckConstraint(
                condition=models.Q(amount_tiyin__gt=0), name="ck_payment_amount_positive"
            ),
            models.CheckConstraint(
                condition=(
                    ~models.Q(status="CONFIRMED") | models.Q(confirmed_at__isnull=False)
                ),
                name="ck_payment_confirmed_requires_timestamp",
            ),
            models.CheckConstraint(
                condition=(
                    ~models.Q(status="REVERSED")
                    | (models.Q(reversed_at__isnull=False) & ~models.Q(reversal_reason=""))
                ),
                name="ck_payment_reversed_requires_reason",
            ),
            models.UniqueConstraint(
                fields=["created_by", "idempotency_key"],
                condition=~models.Q(idempotency_key=""),
                name="uq_payment_idempotency",
            ),
        ]
        indexes = [
            models.Index(fields=["tenant", "-created_at"]),
            models.Index(fields=["market", "business_date"]),
            models.Index(fields=["collected_by", "status"]),
            models.Index(fields=["status", "method", "business_date"]),
            models.Index(fields=["market_place", "business_date"]),
            models.Index(fields=["provider", "status", "-created_at"]),
        ]

    def __str__(self) -> str:
        return f"{self.public_id} · {self.amount_tiyin} · {self.status}"

    @property
    def is_confirmed(self) -> bool:
        return self.status == PaymentStatus.CONFIRMED

    @property
    def is_checkout_expired(self) -> bool:
        """Online checkout muddati o'tganmi. Muddat qo'yilmagan bo'lsa — yo'q."""
        if self.checkout_expires_at is None:
            return False
        return self.checkout_expires_at <= timezone.now()

    @property
    def allocated_tiyin(self) -> int:
        return (
            self.allocations.aggregate(total=models.Sum("amount_tiyin"))["total"] or 0
        )


class PaymentAllocation(BaseModel):
    """
    To'lovning bitta kunlik hisoblanmaga taqsimlangan qismi.

    Σ(allocation) ≤ payment.amount — qolgani avans jurnaliga (F-1).
    Bitta (to'lov, hisoblanma) juftligi uchun bitta qator: takroriy
    taqsimlash DB darajasida bloklanadi.
    """

    payment = models.ForeignKey(
        Payment, on_delete=models.PROTECT, related_name="allocations"
    )
    daily_charge = models.ForeignKey(
        DailyCharge, on_delete=models.PROTECT, related_name="allocations"
    )
    amount_tiyin = MoneyField()

    # Tarixiy nusxa — hisobotda JOIN qilmasdan «qaysi kun yopildi» ko'rinadi.
    billing_date_snapshot = models.DateField(db_index=True)

    class Meta:
        db_table = "payments_allocation"
        verbose_name = "To'lov taqsimoti"
        verbose_name_plural = "To'lov taqsimotlari"
        ordering = ("billing_date_snapshot", "id")
        constraints = [
            models.CheckConstraint(
                condition=models.Q(amount_tiyin__gt=0),
                name="ck_allocation_amount_positive",
            ),
            models.UniqueConstraint(
                fields=["payment", "daily_charge"], name="uq_allocation_payment_charge"
            ),
        ]
        indexes = [
            models.Index(fields=["daily_charge"]),
            models.Index(fields=["payment"]),
        ]

    def __str__(self) -> str:
        return f"{self.payment_id}→{self.daily_charge_id}: {self.amount_tiyin}"


class CreditEntry(BaseModel):
    """
    Avans (oldindan to'lov) jurnali.

    Qoldiq maydoni YO'Q — u har doim Σ(amount_tiyin) sifatida hisoblanadi.
    Kirim musbat (OVERPAYMENT), sarflanishi manfiy (APPLIED).
    """

    tenant = models.ForeignKey(
        Tenant, on_delete=models.PROTECT, related_name="credit_entries"
    )
    kind = models.CharField(max_length=16, choices=CreditEntryKind.choices, db_index=True)
    amount_tiyin = MoneyField(help_text="Belgili: kirim musbat, sarf manfiy")

    payment = models.ForeignKey(
        Payment, on_delete=models.PROTECT, null=True, blank=True,
        related_name="credit_entries",
    )
    note = models.CharField(max_length=300, blank=True)
    created_by = models.ForeignKey(
        User, on_delete=models.PROTECT, null=True, blank=True,
        related_name="credit_entries_created",
    )

    class Meta:
        db_table = "payments_credit_entry"
        verbose_name = "Avans yozuvi"
        verbose_name_plural = "Avans jurnali"
        ordering = ("-created_at",)
        constraints = [
            models.CheckConstraint(
                condition=~models.Q(amount_tiyin=0), name="ck_credit_entry_non_zero"
            ),
        ]
        indexes = [models.Index(fields=["tenant", "-created_at"])]

    def __str__(self) -> str:
        return f"{self.tenant_id}: {self.amount_tiyin} ({self.kind})"


class ProviderTransaction(BaseModel):
    """
    Provayder (Click/Payme) hodisasi.

    `provider_event_id` provayder ichida YAGONA — F-8 invarianti. Bir hodisa
    o'n marta kelsa ham ikkinchi yozuv yaratilmaydi va moliyaviy effekt bir
    marta bo'ladi.
    """

    payment = models.ForeignKey(
        Payment, on_delete=models.PROTECT, related_name="provider_transactions"
    )
    provider = models.CharField(
        max_length=12, choices=PaymentProvider.choices, db_index=True
    )
    provider_event_id = models.CharField(max_length=128, db_index=True)
    status = models.CharField(
        max_length=12, choices=ProviderTransactionStatus.choices,
        default=ProviderTransactionStatus.CREATED, db_index=True,
    )
    amount_tiyin = MoneyField()
    raw_payload = models.JSONField(default=dict, blank=True)
    received_at = models.DateTimeField(default=timezone.now)

    # --- provayder protokoli holati
    # Payme uchun `state` (1 | 2 | -1 | -2), Click uchun `action` (0 | 1).
    # Ichki `status` dan ATAYLAB ajratilgan: provayder raqamlari bevosita
    # biznes holatiga aylantirilmaydi, ular mapping'dan o'tadi
    # (DocsBoyTerakPay/payment-state-machine.md).
    provider_state = models.IntegerField(null=True, blank=True, db_index=True)
    # Payme `reason` kodi (4 = taymaut bo'yicha bekor qilish).
    cancel_reason = models.IntegerField(null=True, blank=True)
    # Payme `params.time` — provayder tomonidagi YARATILISH vaqti (ms).
    # GetStatement aynan shu maydon bo'yicha qidiradi, shuning uchun indeks.
    provider_created_ms = models.BigIntegerField(null=True, blank=True, db_index=True)
    performed_at = models.DateTimeField(null=True, blank=True)
    cancelled_at = models.DateTimeField(null=True, blank=True)
    # Click `click_paydoc_id` yoki Payme chek raqami — solishtirish uchun.
    provider_reference = models.CharField(max_length=64, blank=True, db_index=True)
    # Soliq cheki ma'lumoti (Payme `SetFiscalData`): fiskal belgi, chek
    # havolasi, OFD holati. MOLIYAVIY MANBA EMAS — to'lov haqiqati
    # `Payment` va `provider_state` da. Bu nizoli holatda dalil.
    fiscal_data = models.JSONField(default=dict, blank=True)

    class Meta:
        db_table = "payments_provider_transaction"
        verbose_name = "Provayder tranzaksiyasi"
        verbose_name_plural = "Provayder tranzaksiyalari"
        ordering = ("-received_at",)
        constraints = [
            models.UniqueConstraint(
                fields=["provider", "provider_event_id"],
                name="uq_provider_event",
            ),
        ]
        indexes = [
            models.Index(fields=["payment", "-received_at"]),
            # GetStatement: provider + oraliq bo'yicha, yaratilish tartibida.
            models.Index(fields=["provider", "provider_created_ms"]),
            models.Index(fields=["provider", "provider_state"]),
        ]

    def __str__(self) -> str:
        return f"{self.provider}:{self.provider_event_id}"


class PaymentWebhookEvent(TimeStampedModel):
    """
    Provayder callback'ining KUZATUV yozuvi (§35).

    Bu jadval moliyaviy manba EMAS — moliyaviy haqiqat `ProviderTransaction`
    va `Payment` da. Bu yerda faqat «kim, qachon, nima yubordi va biz nima
    javob berdik» degan savolga javob saqlanadi: imzo xatosini, takroriy
    yetkazishni va hujum urinishini tekshirish uchun.

    ATAYLAB SAQLANMAYDI:
      * `Authorization` sarlavhasi va boshqa sirlar;
      * `sign_string` qiymati;
      * xom tana (faqat SHA-256 xeshi) — PII va karta ma'lumoti bu yerga
        tushmasligi KAFOLATLANADI, chunki umuman yozilmaydi.
    """

    provider = models.CharField(
        max_length=12, choices=PaymentProvider.choices, db_index=True
    )
    # Payme uchun RPC metodi, Click uchun "prepare"/"complete".
    operation = models.CharField(max_length=32, blank=True, db_index=True)
    # Provayder hodisasi identifikatori (Payme `id`, Click `click_trans_id`).
    event_identifier = models.CharField(max_length=128, blank=True, db_index=True)

    payment = models.ForeignKey(
        Payment, on_delete=models.PROTECT, null=True, blank=True,
        related_name="webhook_events",
        help_text="To'lov aniqlanmagan bo'lsa bo'sh (masalan noto'g'ri imzo)",
    )

    received_at = models.DateTimeField(default=timezone.now, db_index=True)
    processing_status = models.CharField(
        max_length=12, choices=WebhookProcessingStatus.choices, db_index=True
    )
    # Provayder protokolidagi javob kodi: Payme RPC error kodi yoki
    # Click `error` maydoni. Muvaffaqiyatda 0.
    response_code = models.IntegerField(default=0, db_index=True)
    # Xom tananing SHA-256 xeshi — takroriy yetkazishni aniqlash uchun
    # yetarli, lekin mazmunini oshkor qilmaydi.
    request_hash = models.CharField(max_length=64, blank=True, db_index=True)
    remote_ip = models.GenericIPAddressField(null=True, blank=True)
    # Qisqa, sirdan tozalangan izoh (masalan "signature_invalid").
    note = models.CharField(max_length=200, blank=True)

    class Meta:
        db_table = "payments_webhook_event"
        verbose_name = "Provayder callback hodisasi"
        verbose_name_plural = "Provayder callback hodisalari"
        ordering = ("-received_at",)
        indexes = [
            models.Index(fields=["provider", "-received_at"]),
            models.Index(fields=["processing_status", "-received_at"]),
            models.Index(fields=["provider", "response_code", "-received_at"]),
        ]

    def __str__(self) -> str:
        return f"{self.provider}:{self.operation}:{self.processing_status}"
