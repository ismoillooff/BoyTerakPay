"""
Pattachi biriktirmasi.

Pattachining ko'rish doirasi AYNAN shu jadval orqali aniqlanadi. URL yoki
so'rov parametridan sektor tanlashga yo'l qo'yilmaydi (27-bo'lim).
"""

from django.db import models
from django.utils import timezone

from apps.collectors.constants import (
    IssueCategory,
    IssueStatus,
    VisitResult,
)
from apps.markets.models import Market
from apps.sectors.models import Sector
from apps.shops.models import MarketPlace
from apps.tenants.models import Tenant
from apps.users.models import User
from core.models import BaseModel


class CollectorAssignmentStatus(models.TextChoices):
    ACTIVE = "ACTIVE", "Faol"
    REVOKED = "REVOKED", "Bekor qilingan"


class CollectorAssignmentQuerySet(models.QuerySet):
    def active(self, at=None):
        at = at or timezone.now()
        return self.filter(
            status=CollectorAssignmentStatus.ACTIVE, valid_from__lte=at
        ).filter(models.Q(valid_to__isnull=True) | models.Q(valid_to__gt=at))


class CollectorAssignment(BaseModel):
    collector = models.ForeignKey(
        User, on_delete=models.PROTECT, related_name="collector_assignments"
    )
    sector = models.ForeignKey(
        Sector, on_delete=models.PROTECT, related_name="collector_assignments"
    )
    status = models.CharField(
        max_length=16, choices=CollectorAssignmentStatus.choices,
        default=CollectorAssignmentStatus.ACTIVE, db_index=True,
    )
    valid_from = models.DateTimeField(default=timezone.now)
    valid_to = models.DateTimeField(null=True, blank=True)
    assigned_by = models.ForeignKey(
        User, on_delete=models.PROTECT, null=True, blank=True,
        related_name="collector_assignments_made",
    )

    objects = CollectorAssignmentQuerySet.as_manager()

    class Meta:
        db_table = "collectors_assignment"
        verbose_name = "Pattachi biriktirmasi"
        verbose_name_plural = "Pattachi biriktirmalari"
        ordering = ("-created_at",)
        constraints = [
            models.UniqueConstraint(
                fields=["collector", "sector"],
                condition=models.Q(status="ACTIVE"),
                name="uq_active_collector_sector",
            )
        ]
        indexes = [
            models.Index(fields=["collector", "status"]),
            models.Index(fields=["sector", "status"]),
        ]

    def __str__(self) -> str:
        return f"{self.collector_id}@{self.sector_id}"


class PlaceCollectorAssignment(BaseModel):
    """
    Savdo joyining aniq pattachisi — sektor biriktirmasidan USTUN.

    Qoida (`scoping.collector_for_place` va `CollectorScope.places_q`):
      * joyga faol biriktirma bo'lsa — faqat shu pattachi joyni ko'radi,
        naqd qabul qiladi va sotuvchining naqd e'loni unga yo'naltiriladi
        (joy boshqa sektorda bo'lsa ham);
      * bo'lmasa — joy sektor pattachilariga qoladi (eski xatti-harakat).

    Bir joyda bir vaqtda bitta faol biriktirma (DB constraint). Ko'chirish =
    eskisini `REVOKED` + `valid_to` bilan yopish va yangisini yaratish;
    yozuvlar o'chirilmaydi — tarix audit uchun saqlanadi.
    """

    market_place = models.ForeignKey(
        MarketPlace, on_delete=models.PROTECT, related_name="collector_place_assignments"
    )
    collector = models.ForeignKey(
        User, on_delete=models.PROTECT, related_name="place_assignments"
    )
    status = models.CharField(
        max_length=16, choices=CollectorAssignmentStatus.choices,
        default=CollectorAssignmentStatus.ACTIVE, db_index=True,
    )
    valid_from = models.DateTimeField(default=timezone.now)
    valid_to = models.DateTimeField(null=True, blank=True)
    assigned_by = models.ForeignKey(
        User, on_delete=models.PROTECT, null=True, blank=True,
        related_name="place_assignments_made",
    )
    revoked_by = models.ForeignKey(
        User, on_delete=models.PROTECT, null=True, blank=True,
        related_name="place_assignments_revoked",
    )
    reason = models.CharField(max_length=300, blank=True)

    objects = CollectorAssignmentQuerySet.as_manager()

    class Meta:
        db_table = "collectors_place_assignment"
        verbose_name = "Savdo joyi pattachisi"
        verbose_name_plural = "Savdo joyi pattachilari"
        ordering = ("-created_at",)
        constraints = [
            models.UniqueConstraint(
                fields=["market_place"],
                condition=models.Q(status="ACTIVE"),
                name="uq_active_place_collector",
            )
        ]
        indexes = [
            models.Index(fields=["collector", "status"]),
            models.Index(fields=["market_place", "status"]),
        ]

    def __str__(self) -> str:
        return f"{self.collector_id}@place{self.market_place_id}"


# ---------------------------------------------------------------- muammolar
class CollectorIssueQuerySet(models.QuerySet):
    def open(self):
        return self.filter(status__in=IssueStatus.open_statuses())

    def with_related(self):
        return self.select_related(
            "collector", "market_place", "market_place__sector", "tenant",
            "tenant__user", "resolved_by",
        )


class CollectorIssue(BaseModel):
    """
    Pattachi bildirgan muammo (26, 27, 65-bo'limlar).

    Bu murojaat (SupportTicket) EMAS: murojaatni sotuvchi yozadi va u
    yozishmaga aylanadi. Bu yerda esa pattachining MAYDONDAGI kuzatuvi
    qayd etiladi — «A-024 yopiq», «tarif noto'g'ri». Ikkalasi bir jadvalda
    bo'lsa, adminning ish oqimi aralashib ketardi.
    """

    collector = models.ForeignKey(
        User, on_delete=models.PROTECT, related_name="collector_issues"
    )
    market = models.ForeignKey(
        Market, on_delete=models.PROTECT, related_name="collector_issues"
    )
    sector = models.ForeignKey(
        Sector, on_delete=models.PROTECT, related_name="collector_issues"
    )
    market_place = models.ForeignKey(
        MarketPlace, on_delete=models.PROTECT, null=True, blank=True,
        related_name="collector_issues",
    )
    tenant = models.ForeignKey(
        Tenant, on_delete=models.PROTECT, null=True, blank=True,
        related_name="collector_issues",
        help_text="Savdo joyi bo'sh bo'lsa yoki ijarachi noma'lum bo'lsa — bo'sh",
    )

    category = models.CharField(
        max_length=20, choices=IssueCategory.choices, db_index=True
    )
    description = models.TextField(max_length=1000, blank=True)
    status = models.CharField(
        max_length=12, choices=IssueStatus.choices,
        default=IssueStatus.OPEN, db_index=True,
    )

    resolved_by = models.ForeignKey(
        User, on_delete=models.PROTECT, null=True, blank=True,
        related_name="collector_issues_resolved",
    )
    resolved_at = models.DateTimeField(null=True, blank=True)
    resolution_note = models.CharField(max_length=500, blank=True)

    idempotency_key = models.CharField(max_length=64, blank=True, db_index=True)

    objects = CollectorIssueQuerySet.as_manager()

    class Meta:
        db_table = "collectors_issue"
        verbose_name = "Pattachi muammosi"
        verbose_name_plural = "Pattachi muammolari"
        ordering = ("-created_at",)
        constraints = [
            models.CheckConstraint(
                condition=(
                    ~models.Q(status="RESOLVED") | models.Q(resolved_at__isnull=False)
                ),
                name="ck_collector_issue_resolved_requires_timestamp",
            ),
            models.UniqueConstraint(
                fields=["collector", "idempotency_key"],
                condition=~models.Q(idempotency_key=""),
                name="uq_collector_issue_idempotency",
            ),
        ]
        indexes = [
            models.Index(fields=["collector", "status", "-created_at"]),
            models.Index(fields=["sector", "status"]),
            models.Index(fields=["market", "status", "-created_at"]),
        ]

    def __str__(self) -> str:
        return f"{self.category} · {self.market_place_id or '-'}"

    @property
    def is_open(self) -> bool:
        return self.status in IssueStatus.open_statuses()


# ---------------------------------------------------------------- tashrif
class CollectionVisit(BaseModel):
    """
    Yig'im marshrutidagi tashrif — OPERATSION hodisa (66-bo'lim).

    Bu moliyaviy daftar EMAS va hech qanday qarzga ta'sir qilmaydi. Maqsad:
    «pattachi bugun nechta joyni aylandi, qayerlar yopiq edi?» degan
    savolga javob berish va marshrutda «keyingi joy» ni ko'rsatish.
    """

    collector = models.ForeignKey(
        User, on_delete=models.PROTECT, related_name="collection_visits"
    )
    market_place = models.ForeignKey(
        MarketPlace, on_delete=models.PROTECT, related_name="collection_visits"
    )
    sector = models.ForeignKey(
        Sector, on_delete=models.PROTECT, related_name="collection_visits"
    )
    billing_date = models.DateField(db_index=True)
    result = models.CharField(max_length=20, choices=VisitResult.choices, db_index=True)
    note = models.CharField(max_length=300, blank=True)
    visited_at = models.DateTimeField(default=timezone.now, db_index=True)

    class Meta:
        db_table = "collectors_visit"
        verbose_name = "Yig'im tashrifi"
        verbose_name_plural = "Yig'im tashriflari"
        ordering = ("-visited_at",)
        constraints = [
            # Bir kun, bir joy, bir pattachi — bitta joriy yozuv. Qayta
            # tashrif natijani YANGILAYDI, yangi qator yaratmaydi.
            models.UniqueConstraint(
                fields=["collector", "market_place", "billing_date"],
                name="uq_visit_collector_place_date",
            )
        ]
        indexes = [
            models.Index(fields=["collector", "billing_date"]),
            models.Index(fields=["sector", "billing_date"]),
        ]

    def __str__(self) -> str:
        return f"{self.market_place_id} · {self.billing_date} · {self.result}"


class CollectorDayClose(BaseModel):
    """
    Kun yakuni — OPERATSION tasdiq (67-bo'lim).

    Bu yozuv hech qanday moliyaviy holatni o'zgartirmaydi: qarz ham, to'lov
    ham, kassa ham unga bog'liq emas. U faqat «pattachi kunni ko'rib chiqdi
    va yakunladi» degan faktni va o'sha lahzadagi raqamlar nusxasini
    saqlaydi. Shu sabab uni «kunni yopish» deb tushunib, moliyaviy hisobotni
    unga bog'lash NOTO'G'RI bo'lardi.
    """

    collector = models.ForeignKey(
        User, on_delete=models.PROTECT, related_name="day_closes"
    )
    business_date = models.DateField(db_index=True)
    closed_at = models.DateTimeField(default=timezone.now)

    # Yakunlash paytidagi raqamlar nusxasi — keyin ma'lumot o'zgarsa ham
    # «o'sha kuni nima ko'rsatilgan edi» savoliga javob qoladi.
    snapshot = models.JSONField(default=dict, blank=True)
    note = models.CharField(max_length=300, blank=True)

    class Meta:
        db_table = "collectors_day_close"
        verbose_name = "Kun yakuni"
        verbose_name_plural = "Kun yakunlari"
        ordering = ("-business_date",)
        constraints = [
            models.UniqueConstraint(
                fields=["collector", "business_date"],
                name="uq_day_close_collector_date",
            )
        ]
        indexes = [models.Index(fields=["collector", "-business_date"])]

    def __str__(self) -> str:
        return f"{self.collector_id} · {self.business_date}"
