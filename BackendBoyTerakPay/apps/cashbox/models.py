"""
Kassa: pattachidan kassirga topshirish va kassa jurnali.

Bu yerda O'ZGARUVCHAN QOLDIQ MAYDONI YO'Q — na pattachida, na kassada.
Ikkalasi ham jurnaldan hisoblanadi (F-5). Sabab: qoldiq maydoni bir marta
noto'g'ri yozilsa, xato abadiy qolib ketadi va uni faqat qo'lda topish
mumkin bo'ladi.
"""

from __future__ import annotations

from django.db import models
from django.utils import timezone

from apps.cashbox.constants import CashboxEntryType, HandoverStatus
from apps.markets.models import Market
from apps.users.models import User
from core.fields import MoneyField
from core.models import BaseModel


class CashHandoverQuerySet(models.QuerySet):
    def confirmed(self):
        return self.filter(status=HandoverStatus.CONFIRMED)

    def pending(self):
        return self.filter(status=HandoverStatus.PENDING)

    def with_related(self):
        return self.select_related("collector", "cashier", "market")


class CashHandover(BaseModel):
    """Pattachining kassaga topshirgan naqdi."""

    # Odam o'qiy oladigan raqam: HO-10293 (34-bo'lim).
    reference = models.CharField(max_length=16, unique=True, db_index=True)

    collector = models.ForeignKey(
        User, on_delete=models.PROTECT, related_name="cash_handovers"
    )
    market = models.ForeignKey(
        Market, on_delete=models.PROTECT, related_name="cash_handovers"
    )

    amount_tiyin = MoneyField(help_text="Pattachi topshirayotgan summa")
    status = models.CharField(
        max_length=12, choices=HandoverStatus.choices,
        default=HandoverStatus.PENDING, db_index=True,
    )
    business_date = models.DateField(db_index=True)

    # --- yaratilgan paytdagi kontekst (34-bo'lim: «18 ta naqd tranzaksiya»)
    # Bu FAQAT ko'rsatish uchun nusxa. Moliyaviy qoldiq undan emas,
    # summalardan hisoblanadi.
    payment_count_snapshot = models.IntegerField(default=0)
    balance_snapshot_tiyin = MoneyField(
        default=0, help_text="Yaratilgan paytdagi qo'ldagi naqd"
    )

    # --- kassir tasdig'i
    cashier = models.ForeignKey(
        User, on_delete=models.PROTECT, null=True, blank=True,
        related_name="cash_handovers_confirmed",
    )
    confirmed_at = models.DateTimeField(null=True, blank=True)
    counted_amount_tiyin = MoneyField(
        null=True, blank=True, help_text="Kassir sanagan summa (nizoda farq qiladi)"
    )

    # --- nizo
    dispute_note = models.CharField(max_length=300, blank=True)
    disputed_at = models.DateTimeField(null=True, blank=True)
    resolved_by = models.ForeignKey(
        User, on_delete=models.PROTECT, null=True, blank=True,
        related_name="cash_handovers_resolved",
    )
    resolution_note = models.CharField(max_length=300, blank=True)

    cancelled_at = models.DateTimeField(null=True, blank=True)
    cancel_reason = models.CharField(max_length=300, blank=True)

    note = models.CharField(max_length=300, blank=True)
    #: Kassirning qabul paytidagi izohi (pattachi izohi — `note`).
    cashier_note = models.CharField(max_length=300, blank=True)
    idempotency_key = models.CharField(max_length=64, blank=True, db_index=True)

    objects = CashHandoverQuerySet.as_manager()

    class Meta:
        db_table = "cashbox_handover"
        verbose_name = "Kassaga topshirish"
        verbose_name_plural = "Kassaga topshirishlar"
        ordering = ("-created_at",)
        constraints = [
            models.CheckConstraint(
                condition=models.Q(amount_tiyin__gt=0),
                name="ck_handover_amount_positive",
            ),
            models.CheckConstraint(
                condition=(
                    ~models.Q(status="CONFIRMED")
                    | (models.Q(cashier__isnull=False)
                       & models.Q(confirmed_at__isnull=False))
                ),
                name="ck_handover_confirmed_requires_cashier",
            ),
            models.CheckConstraint(
                condition=(~models.Q(status="DISPUTED") | ~models.Q(dispute_note="")),
                name="ck_handover_disputed_requires_note",
            ),
            models.UniqueConstraint(
                fields=["collector", "idempotency_key"],
                condition=~models.Q(idempotency_key=""),
                name="uq_handover_idempotency",
            ),
        ]
        indexes = [
            models.Index(fields=["collector", "status", "-created_at"]),
            models.Index(fields=["market", "status", "-created_at"]),
            models.Index(fields=["business_date"]),
        ]

    def __str__(self) -> str:
        return f"{self.reference} · {self.amount_tiyin}"

    @property
    def is_pending(self) -> bool:
        return self.status == HandoverStatus.PENDING

    @property
    def mismatch_tiyin(self) -> int | None:
        """Kassir sanagan va pattachi e'lon qilgan summa farqi."""
        if self.counted_amount_tiyin is None:
            return None
        return self.counted_amount_tiyin - self.amount_tiyin

    def delete(self, *args, **kwargs):
        raise RuntimeError(
            "Kassaga topshirish o'chirilmaydi — bekor qilish yoki nizo orqali "
            "hal qilinadi (F-3)."
        )


class CashboxEntry(BaseModel):
    """
    Kassa jurnali — append-only.

    Kassadagi pul qoldig'i shu jurnalning yig'indisi. Alohida `balance`
    maydoni ataylab yaratilmagan.
    """

    market = models.ForeignKey(
        Market, on_delete=models.PROTECT, related_name="cashbox_entries"
    )
    entry_type = models.CharField(
        max_length=12, choices=CashboxEntryType.choices, db_index=True
    )
    amount_tiyin = MoneyField(help_text="Belgili: kirim musbat, chiqim manfiy")

    handover = models.ForeignKey(
        CashHandover, on_delete=models.PROTECT, null=True, blank=True,
        related_name="cashbox_entries",
    )
    created_by = models.ForeignKey(
        User, on_delete=models.PROTECT, null=True, blank=True,
        related_name="cashbox_entries_created",
    )
    business_date = models.DateField(db_index=True)
    note = models.CharField(max_length=300, blank=True)
    idempotency_key = models.CharField(max_length=64, blank=True, db_index=True)

    class Meta:
        db_table = "cashbox_entry"
        verbose_name = "Kassa yozuvi"
        verbose_name_plural = "Kassa jurnali"
        ordering = ("-created_at",)
        constraints = [
            models.CheckConstraint(
                condition=~models.Q(amount_tiyin=0), name="ck_cashbox_entry_non_zero"
            ),
            # Bitta topshiriq kassaga faqat BIR MARTA tushadi.
            models.UniqueConstraint(
                fields=["handover"],
                condition=models.Q(entry_type="HANDOVER"),
                name="uq_cashbox_entry_per_handover",
            ),
            models.UniqueConstraint(
                fields=["market", "idempotency_key"],
                condition=~models.Q(idempotency_key=""),
                name="uq_cashbox_adjustment_idempotency",
            ),
        ]
        indexes = [
            models.Index(fields=["market", "-created_at"]),
            models.Index(fields=["market", "business_date"]),
        ]

    def __str__(self) -> str:
        return f"{self.entry_type}: {self.amount_tiyin}"

    def delete(self, *args, **kwargs):
        raise RuntimeError("Kassa yozuvi o'chirilmaydi (F-3).")


class CashierDayClose(BaseModel):
    """
    Kassirning kunlik hisobotini yopishi — o'sha lahzadagi holat SURATI.

    Bu moliyaviy yozuv emas: kassa qoldig'i baribir jurnaldan hisoblanadi
    (F-4). Yozuv "kassir kun oxirida nimani ko'rib, imzolagan" degan savolga
    javob beradi va keyin o'zgartirilmaydi (bir kassir · bir bozor · bir kun).
    Ochiq (kutilayotgan/nizoli) topshiriqlar bo'lsa kassir ularni ko'rib
    chiqqanini aniq tasdiqlashi shart — `acknowledged_open`.
    """

    cashier = models.ForeignKey(User, on_delete=models.PROTECT, related_name="cashier_day_closes")
    market = models.ForeignKey(Market, on_delete=models.PROTECT, related_name="cashier_day_closes")
    business_date = models.DateField(db_index=True)
    received_tiyin = MoneyField(help_text="Kun davomida kassaga qabul qilingan (HANDOVER kirim)")
    received_count = models.IntegerField(default=0)
    deposited_tiyin = MoneyField(help_text="Kun davomida bankka topshirilgan (musbat son)")
    ending_balance_tiyin = MoneyField(help_text="Yopish lahzasidagi kassa qoldig'i")
    pending_count = models.IntegerField(default=0)
    pending_tiyin = MoneyField(default=0)
    disputed_count = models.IntegerField(default=0)
    disputed_tiyin = MoneyField(default=0)
    acknowledged_open = models.BooleanField(default=False)
    note = models.CharField(max_length=300, blank=True)
    closed_at = models.DateTimeField(default=timezone.now)

    class Meta:
        db_table = "cashbox_cashier_day_close"
        verbose_name = "Kassir kun yopishi"
        verbose_name_plural = "Kassir kun yopishlari"
        ordering = ("-business_date", "-closed_at")
        constraints = [
            models.UniqueConstraint(
                fields=["cashier", "market", "business_date"],
                name="uq_cashier_day_close",
            )
        ]

    def __str__(self) -> str:
        return f"{self.cashier_id}@{self.market_id}:{self.business_date}"

    def delete(self, *args, **kwargs):
        raise RuntimeError("Kun yopish yozuvi o'chirilmaydi.")
