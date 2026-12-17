"""
Ijara shartnomasi — ijarachi va savdo joyi orasidagi VAQTGA bog'langan aloqa.

Bu model butun moliyaviy zanjirning ildizi: kunlik hisoblanma (DailyCharge)
aynan shartnomaga bog'lanadi. Savdo joyi egasi almashganda yangi shartnoma
ochiladi va eski qarz yangi ijarachiga o'tmaydi (7-bo'lim).
"""

from django.db import models
from django.core.exceptions import ValidationError

from apps.shops.models import MarketPlace
from apps.tenants.models import Tenant
from core.fields import MoneyField
from core.models import BaseModel


class ContractStatus(models.TextChoices):
    ACTIVE = "ACTIVE", "Amalda"
    ENDED = "ENDED", "Tugagan"
    CANCELLED = "CANCELLED", "Bekor qilingan"


class RentalContract(BaseModel):
    tenant = models.ForeignKey(Tenant, on_delete=models.PROTECT, related_name="contracts")
    market_place = models.ForeignKey(
        MarketPlace, on_delete=models.PROTECT, related_name="contracts"
    )

    daily_rate = MoneyField(help_text="Kunlik ijara (tiyin)")
    start_date = models.DateField(db_index=True)
    end_date = models.DateField(
        null=True, blank=True, db_index=True,
        help_text="Bo'sh — muddatsiz. To'ldirilgan kun OXIRGI hisoblanadigan kun.",
    )

    status = models.CharField(
        max_length=16, choices=ContractStatus.choices,
        default=ContractStatus.ACTIVE, db_index=True,
    )
    note = models.CharField(max_length=300, blank=True)
    # Savdo turi shartnomaga bog'langan: bitta sotuvchi turli joylarda turlicha
    # savdo qilishi, joyning ijarachisi esa vaqt o'tib almashishi mumkin.
    # db_default — eski kod versiyasi ham yangi ustun bilan yoza olsin.
    trade_type = models.CharField(max_length=120, blank=True, default="", db_default="")

    class Meta:
        db_table = "contracts_rental_contract"
        verbose_name = "Ijara shartnomasi"
        verbose_name_plural = "Ijara shartnomalari"
        ordering = ("-start_date",)
        constraints = [
            models.CheckConstraint(
                condition=models.Q(daily_rate__gt=0), name="ck_contract_rate_positive"
            ),
            models.CheckConstraint(
                condition=(
                    models.Q(end_date__isnull=True)
                    | models.Q(end_date__gte=models.F("start_date"))
                ),
                name="ck_contract_dates_ordered",
            ),
            # Bitta savdo joyida ayni paytda faqat BITTA amaldagi shartnoma.
            # SQLite EXCLUDE constraint'ni qo'llamaydi, shuning uchun qisman
            # yagona indeks: to'liq oraliq kesishuvi servis qatlamida tekshiriladi.
            models.UniqueConstraint(
                fields=["market_place"],
                condition=models.Q(status="ACTIVE"),
                name="uq_active_contract_per_place",
            ),
        ]
        indexes = [
            models.Index(fields=["tenant", "status"]),
            models.Index(fields=["market_place", "status"]),
            models.Index(fields=["status", "start_date"]),
        ]

    def __str__(self) -> str:
        return f"{self.market_place.code} / {self.tenant.name}"

    def clean(self):
        """Bir joyning inklyuziv ijara davrlari kesishmasligini tekshiradi."""
        super().clean()
        if not self.market_place_id or not self.start_date:
            return
        if self.end_date and self.end_date < self.start_date:
            raise ValidationError({"end_date": "Tugash sanasi boshlanishdan oldin bo'lmaydi."})
        others = RentalContract.objects.filter(market_place_id=self.market_place_id).exclude(
            pk=self.pk
        ).exclude(status=ContractStatus.CANCELLED)
        # [start, end] inklyuziv: boshqa.start <= self.end VA
        # boshqa.end >= self.start. NULL — cheksizlik.
        if self.end_date is not None:
            others = others.filter(start_date__lte=self.end_date)
        others = others.filter(models.Q(end_date__isnull=True) | models.Q(end_date__gte=self.start_date))
        if others.exists():
            raise ValidationError({"start_date": "Bu savdo joyida ushbu davr bilan kesishuvchi shartnoma mavjud."})

    def covers(self, day) -> bool:
        """Berilgan kun shartnoma amal qilish oralig'iga kiradimi."""
        if day < self.start_date:
            return False
        return self.end_date is None or day <= self.end_date
