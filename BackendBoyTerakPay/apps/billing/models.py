"""
Kunlik hisoblash modellari.

Asosiy tamoyil: `DailyCharge` — TARIXIY moliyaviy yozuv. U yaratilgach summasi
o'zgarmaydi va o'chirilmaydi. Xato bo'lsa bekor qilinadi (CANCELLED) va yangi
to'g'rilangan yozuv yaratiladi.

Barcha summalar TIYINda butun son (`core.fields.MoneyField`) — maydon nomida
birlik ataylab ko'rsatilgan, chunki birlikni chalkashtirish moliyaviy tizimdagi
eng qimmat xatolardan biri.
"""

from __future__ import annotations

import uuid

from django.db import models
from django.utils import timezone

from apps.billing.constants import (
    BillingRunStatus,
    CalendarExceptionKind,
    ChargeSource,
    DailyChargeStatus,
)
from apps.contracts.models import RentalContract
from apps.markets.models import Market
from apps.shops.models import MarketPlace
from apps.tenants.models import Tenant
from apps.users.models import User
from core.fields import MoneyField
from core.models import BaseModel, TimeStampedModel


# ---------------------------------------------------------------- stavka
class RentalRate(TimeStampedModel):
    """
    Shartnoma bo'yicha stavka davri.

    Nima uchun alohida model: `RentalContract.daily_rate` — shartnomaning
    BAZAVIY stavkasi. Stavka vaqt o'tib o'zgarsa, eski hisoblanmalar
    o'zgarmasligi kerak, shuning uchun o'zgarish shartnomani tahrirlash
    orqali emas, YANGI stavka davri qo'shish orqali amalga oshiriladi.

    Davrlar kesishmasligi shart — buni `services.create_rate_period()` va
    `rates.get_effective_rate()` ikkalasi ham majburlaydi (ADR: SQLite'da
    EXCLUDE constraint yo'q, shuning uchun himoya servis + tekshiruvda).
    """

    contract = models.ForeignKey(
        RentalContract, on_delete=models.PROTECT, related_name="rate_periods"
    )
    amount_tiyin = MoneyField(help_text="Kunlik stavka (tiyin)")
    valid_from = models.DateField(db_index=True)
    valid_to = models.DateField(
        null=True, blank=True, db_index=True,
        help_text="Bo'sh — muddatsiz. To'ldirilgan kun OXIRGI amal qiladigan kun.",
    )
    reason = models.CharField(max_length=200, blank=True)
    created_by = models.ForeignKey(
        User, on_delete=models.PROTECT, null=True, blank=True,
        related_name="rental_rates_created",
    )

    class Meta:
        db_table = "billing_rental_rate"
        verbose_name = "Ijara stavkasi davri"
        verbose_name_plural = "Ijara stavkasi davrlari"
        ordering = ("contract", "-valid_from")
        constraints = [
            models.CheckConstraint(
                condition=models.Q(amount_tiyin__gt=0), name="ck_rental_rate_positive"
            ),
            models.CheckConstraint(
                condition=(
                    models.Q(valid_to__isnull=True)
                    | models.Q(valid_to__gte=models.F("valid_from"))
                ),
                name="ck_rental_rate_dates_ordered",
            ),
            # Bitta shartnomada ochiq (muddatsiz) davr faqat bitta bo'ladi.
            models.UniqueConstraint(
                fields=["contract"],
                condition=models.Q(valid_to__isnull=True),
                name="uq_rental_rate_single_open_period",
            ),
            models.UniqueConstraint(
                fields=["contract", "valid_from"], name="uq_rental_rate_contract_from"
            ),
        ]
        indexes = [models.Index(fields=["contract", "valid_from", "valid_to"])]

    def __str__(self) -> str:
        return f"{self.contract_id}: {self.valid_from}…{self.valid_to or '∞'}"

    def covers(self, day) -> bool:
        if day < self.valid_from:
            return False
        return self.valid_to is None or day <= self.valid_to


# ---------------------------------------------------------------- kalendar
class BillingPolicy(TimeStampedModel):
    """
    Bozor bo'yicha hisoblash siyosati.

    Hozirgi sukut: HAR KUNI hisoblanadi. Model dam olish kunlarini istisno
    qilishga tayyor, lekin u yoqilmaguncha xatti-harakat o'zgarmaydi —
    mavjud ma'lumotga ta'sir qilmaslik uchun ataylab shunday.
    """

    market = models.OneToOneField(
        Market, on_delete=models.PROTECT, related_name="billing_policy"
    )
    non_billable_weekdays = models.JSONField(
        default=list,
        blank=True,
        help_text=(
            "Hisoblanmaydigan hafta kunlari, ISO raqamlarda (1=Dushanba … 7=Yakshanba). "
            "Bo'sh ro'yxat — har kuni hisoblanadi."
        ),
    )
    is_active = models.BooleanField(default=True)

    class Meta:
        db_table = "billing_policy"
        verbose_name = "Hisoblash siyosati"
        verbose_name_plural = "Hisoblash siyosatlari"

    def __str__(self) -> str:
        return f"{self.market} siyosati"

    def is_billable_weekday(self, day) -> bool:
        if not self.is_active:
            return True
        return day.isoweekday() not in set(self.non_billable_weekdays or [])


class BillingCalendarException(TimeStampedModel):
    """Muayyan sanadagi istisno: bayram, yopilish yoki boshqa stavka."""

    market = models.ForeignKey(
        Market, on_delete=models.PROTECT, related_name="billing_calendar_exceptions"
    )
    date = models.DateField(db_index=True)
    kind = models.CharField(max_length=24, choices=CalendarExceptionKind.choices)
    alternate_rate_tiyin = MoneyField(
        null=True, blank=True, help_text="Faqat ALTERNATE_RATE uchun"
    )
    reason = models.CharField(max_length=200)
    created_by = models.ForeignKey(
        User, on_delete=models.PROTECT, null=True, blank=True,
        related_name="billing_exceptions_created",
    )

    class Meta:
        db_table = "billing_calendar_exception"
        verbose_name = "Kalendar istisnosi"
        verbose_name_plural = "Kalendar istisnolari"
        ordering = ("-date",)
        constraints = [
            models.UniqueConstraint(
                fields=["market", "date"], name="uq_billing_exception_market_date"
            ),
            # ALTERNATE_RATE bo'lsa stavka majburiy; aks holda bo'sh bo'lishi kerak.
            models.CheckConstraint(
                condition=(
                    models.Q(kind="ALTERNATE_RATE", alternate_rate_tiyin__gt=0)
                    | (~models.Q(kind="ALTERNATE_RATE")
                       & models.Q(alternate_rate_tiyin__isnull=True))
                ),
                name="ck_billing_exception_alt_rate",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.date}: {self.kind}"


class ContractBillingPause(TimeStampedModel):
    """
    Shartnoma bo'yicha hisoblashni vaqtincha to'xtatish.

    Shartnoma bekor qilinmaydi (u ACTIVE bo'lib qoladi), lekin bu oraliqdagi
    kunlar uchun hisoblanma yaratilmaydi. Masalan: ta'mir, kasallik, kelishuv.
    """

    contract = models.ForeignKey(
        RentalContract, on_delete=models.PROTECT, related_name="billing_pauses"
    )
    start_date = models.DateField(db_index=True)
    end_date = models.DateField(null=True, blank=True, db_index=True)
    reason = models.CharField(max_length=200)
    created_by = models.ForeignKey(
        User, on_delete=models.PROTECT, null=True, blank=True,
        related_name="billing_pauses_created",
    )

    class Meta:
        db_table = "billing_contract_pause"
        verbose_name = "Hisoblash to'xtatilishi"
        verbose_name_plural = "Hisoblash to'xtatilishlari"
        ordering = ("-start_date",)
        constraints = [
            models.CheckConstraint(
                condition=(
                    models.Q(end_date__isnull=True)
                    | models.Q(end_date__gte=models.F("start_date"))
                ),
                name="ck_billing_pause_dates_ordered",
            )
        ]
        indexes = [models.Index(fields=["contract", "start_date", "end_date"])]

    def covers(self, day) -> bool:
        if day < self.start_date:
            return False
        return self.end_date is None or day <= self.end_date


# ---------------------------------------------------------------- yugurish
class BillingRun(TimeStampedModel):
    """
    Hisoblash yugurishi jurnali — bitta (chaqiruv, sana) juftligi uchun bitta qator.

    Backfill bir necha kunni qamrasa, har kun uchun alohida qator yaratiladi va
    ular umumiy `batch_id` bilan bog'lanadi. Shunday qilib «2026-08-30 kuni
    hisoblash muvaffaqiyatli o'tganmi?» degan savolga bitta so'rov bilan javob
    beriladi — bu moliyaviy nazorat uchun asosiy savol.
    """

    run_id = models.UUIDField(default=uuid.uuid4, unique=True, editable=False)
    batch_id = models.UUIDField(db_index=True, help_text="Bitta chaqiruvning barcha kunlari")

    billing_date = models.DateField(db_index=True)
    status = models.CharField(
        max_length=24, choices=BillingRunStatus.choices,
        default=BillingRunStatus.RUNNING, db_index=True,
    )
    dry_run = models.BooleanField(default=False)

    contracts_scanned = models.IntegerField(default=0)
    charges_created = models.IntegerField(default=0)
    charges_skipped = models.IntegerField(default=0)
    errors_count = models.IntegerField(default=0)

    skip_breakdown = models.JSONField(default=dict, blank=True)
    errors = models.JSONField(default=list, blank=True)

    started_at = models.DateTimeField(default=timezone.now)
    finished_at = models.DateTimeField(null=True, blank=True)

    triggered_by = models.ForeignKey(
        User, on_delete=models.PROTECT, null=True, blank=True,
        related_name="billing_runs_triggered",
        help_text="Bo'sh — scheduler tomonidan ishga tushirilgan",
    )
    command_args = models.JSONField(default=dict, blank=True)

    class Meta:
        db_table = "billing_run"
        verbose_name = "Hisoblash yugurishi"
        verbose_name_plural = "Hisoblash yugurishlari"
        ordering = ("-started_at",)
        indexes = [
            models.Index(fields=["billing_date", "-started_at"]),
            models.Index(fields=["status", "-started_at"]),
            models.Index(fields=["batch_id"]),
        ]

    def __str__(self) -> str:
        return f"{self.billing_date} · {self.status}"

    @property
    def duration_seconds(self) -> float | None:
        if not self.finished_at:
            return None
        return (self.finished_at - self.started_at).total_seconds()

    @property
    def is_successful(self) -> bool:
        return self.status == BillingRunStatus.COMPLETED and not self.dry_run


# ---------------------------------------------------------------- hisoblanma
class DailyChargeQuerySet(models.QuerySet):
    def billable(self):
        """Qarz hisobiga kiradigan hisoblanmalar (CANCELLED va EXEMPT chiqarilgan)."""
        return self.filter(status__in=DailyChargeStatus.counts_toward_debt())

    def open(self):
        return self.filter(status__in=DailyChargeStatus.open_statuses())

    def for_tenant(self, tenant_id: int):
        return self.filter(tenant_id=tenant_id)

    def with_related(self):
        """N+1 dan himoya — ro'yxat endpointlarida majburiy."""
        return self.select_related(
            "contract", "tenant", "tenant__user", "market_place",
            "market_place__sector", "market_place__sector__market",
        )


class DailyCharge(BaseModel):
    """Bir shartnoma uchun bir kunlik ijara hisoblanmasi."""

    # --- bog'lanishlar (PROTECT: moliyaviy yozuv hech narsani o'chirishga yo'l qo'ymaydi)
    contract = models.ForeignKey(
        RentalContract, on_delete=models.PROTECT, related_name="daily_charges"
    )
    tenant = models.ForeignKey(
        Tenant, on_delete=models.PROTECT, related_name="daily_charges"
    )
    market_place = models.ForeignKey(
        MarketPlace, on_delete=models.PROTECT, related_name="daily_charges"
    )

    # --- tarixiy nusxalar: yozuv o'z-o'zidan tushunarli bo'lishi kerak
    market_place_code_snapshot = models.CharField(
        max_length=32,
        help_text="Yaratilgan paytdagi savdo joyi kodi — keyin o'zgarsa ham saqlanadi",
    )
    tenant_name_snapshot = models.CharField(max_length=200, blank=True)

    billing_date = models.DateField(db_index=True)

    # --- pul (hammasi TIYINda)
    rate_snapshot_tiyin = MoneyField(help_text="Yaratilgan paytdagi stavka")
    original_amount_tiyin = MoneyField(help_text="Chegirmagacha")
    discount_amount_tiyin = MoneyField(default=0)
    payable_amount_tiyin = MoneyField(help_text="original − discount")

    status = models.CharField(
        max_length=16, choices=DailyChargeStatus.choices,
        default=DailyChargeStatus.UNPAID, db_index=True,
    )
    source = models.CharField(
        max_length=16, choices=ChargeSource.choices,
        default=ChargeSource.AUTO_DAILY, db_index=True,
    )

    billing_run = models.ForeignKey(
        BillingRun, on_delete=models.SET_NULL, null=True, blank=True,
        related_name="charges",
    )

    # --- qo'lda yaratish
    created_by = models.ForeignKey(
        User, on_delete=models.PROTECT, null=True, blank=True,
        related_name="daily_charges_created",
    )
    manual_reason = models.CharField(max_length=300, blank=True)

    # --- bekor qilish (destruktiv o'chirish O'RNIGA)
    cancelled_by = models.ForeignKey(
        User, on_delete=models.PROTECT, null=True, blank=True,
        related_name="daily_charges_cancelled",
    )
    cancelled_at = models.DateTimeField(null=True, blank=True)
    cancel_reason = models.CharField(max_length=300, blank=True)

    # --- ozod qilish
    exempted_by = models.ForeignKey(
        User, on_delete=models.PROTECT, null=True, blank=True,
        related_name="daily_charges_exempted",
    )
    exempt_reason = models.CharField(max_length=300, blank=True)

    # --- to'g'rilash zanjiri (bekor qilingan yozuv o'rniga yaratilgan yangisi)
    replaces = models.ForeignKey(
        "self", on_delete=models.PROTECT, null=True, blank=True,
        related_name="replaced_by",
    )

    objects = DailyChargeQuerySet.as_manager()

    class Meta:
        db_table = "billing_daily_charge"
        verbose_name = "Kunlik hisoblanma"
        verbose_name_plural = "Kunlik hisoblanmalar"
        ordering = ("-billing_date", "market_place_code_snapshot")
        constraints = [
            # F-6 invarianti: bitta shartnoma + kun uchun bitta AMALDAGI hisoblanma.
            # CANCELLED chiqarilgan, aks holda to'g'rilangan yozuv yaratib
            # bo'lmasdi (6-talab: rewrite emas, cancel + yangi yozuv).
            models.UniqueConstraint(
                fields=["contract", "billing_date"],
                condition=~models.Q(status="CANCELLED"),
                name="uq_daily_charge_contract_date_active",
            ),
            models.CheckConstraint(
                condition=models.Q(rate_snapshot_tiyin__gt=0),
                name="ck_daily_charge_rate_positive",
            ),
            models.CheckConstraint(
                condition=models.Q(original_amount_tiyin__gte=0)
                & models.Q(discount_amount_tiyin__gte=0)
                & models.Q(payable_amount_tiyin__gte=0),
                name="ck_daily_charge_amounts_non_negative",
            ),
            # payable = original − discount. Arifmetika DB darajasida ham majburiy.
            models.CheckConstraint(
                condition=models.Q(
                    payable_amount_tiyin=models.F("original_amount_tiyin")
                    - models.F("discount_amount_tiyin")
                ),
                name="ck_daily_charge_payable_arithmetic",
            ),
            models.CheckConstraint(
                condition=models.Q(discount_amount_tiyin__lte=models.F("original_amount_tiyin")),
                name="ck_daily_charge_discount_within_original",
            ),
            # Bekor qilingan yozuvda sabab va vaqt majburiy.
            models.CheckConstraint(
                condition=(
                    ~models.Q(status="CANCELLED")
                    | (models.Q(cancelled_at__isnull=False) & ~models.Q(cancel_reason=""))
                ),
                name="ck_daily_charge_cancel_requires_reason",
            ),
            # Qo'lda yaratilgan yozuvda sabab majburiy.
            models.CheckConstraint(
                condition=(~models.Q(source="ADMIN_MANUAL") | ~models.Q(manual_reason="")),
                name="ck_daily_charge_manual_requires_reason",
            ),
        ]
        indexes = [
            models.Index(fields=["billing_date"]),
            models.Index(fields=["contract", "billing_date"]),
            models.Index(fields=["tenant", "status"]),
            models.Index(fields=["market_place", "billing_date"]),
            models.Index(fields=["status", "billing_date"]),
            models.Index(fields=["tenant", "billing_date"]),
        ]

    def __str__(self) -> str:
        return f"{self.market_place_code_snapshot} · {self.billing_date}"

    @property
    def counts_toward_debt(self) -> bool:
        return self.status in DailyChargeStatus.counts_toward_debt()
