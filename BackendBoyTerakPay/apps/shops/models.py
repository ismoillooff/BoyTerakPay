"""
Savdo joyi (MarketPlace) — FIZIK joy.

Muhim ajratish: savdo joyi ijarachidan (Tenant) mustaqil yashaydi. «A-024»
bugun Aliga, ertaga Hasanga tegishli bo'lishi mumkin; ular orasidagi bog'lanish
faqat RentalContract orqali va VAQTGA bog'langan holda ifodalanadi. Shu sabab
qarz/to'lov tarixi hech qachon yangi ijarachiga «meros» bo'lib o'tmaydi
(master spetsifikatsiya, 7-bo'lim).
"""

from django.db import models

from apps.sectors.models import Sector
from core.models import BaseModel


class MarketPlaceStatus(models.TextChoices):
    AVAILABLE = "AVAILABLE", "Bo'sh"
    OCCUPIED = "OCCUPIED", "Band"
    CLOSED = "CLOSED", "Yopilgan"


class MarketPlace(BaseModel):
    sector = models.ForeignKey(
        Sector, on_delete=models.PROTECT, related_name="market_places"
    )
    code = models.CharField(max_length=32, help_text="Masalan: A-024")
    description = models.CharField(max_length=200, blank=True)
    status = models.CharField(
        max_length=16,
        choices=MarketPlaceStatus.choices,
        default=MarketPlaceStatus.AVAILABLE,
        db_index=True,
    )

    # Pattachining yurish tartibi (24-bo'lim). Bozor ichida jismoniy
    # marshrut kod tartibiga MOS KELMASLIGI mumkin: A-001 va A-002
    # qo'shni bo'lmasligi, oradan o'tish yo'li bo'lishi mumkin. Shuning
    # uchun tartib alohida maydonda va uni admin o'zgartira oladi.
    # 0 — tartib berilmagan; bunday joylar kod bo'yicha oxirida chiqadi.
    collection_order = models.IntegerField(
        default=0, db_index=True,
        help_text="Yig'im marshrutidagi tartib raqami (0 — belgilanmagan)",
    )

    class Meta:
        db_table = "shop_market_place"
        verbose_name = "Savdo joyi"
        verbose_name_plural = "Savdo joylari"
        ordering = ("sector", "code")
        constraints = [
            # Kod sektor ichida emas, BOZOR ichida yagona bo'lishi kerak —
            # pattachi «A-024» deb qidirganda natija bitta bo'lsin.
            models.UniqueConstraint(
                fields=["sector", "code"], name="uq_market_place_sector_code"
            )
        ]
        indexes = [
            models.Index(fields=["code"]),
            models.Index(fields=["sector", "status"]),
            models.Index(fields=["sector", "collection_order"]),
        ]

    def __str__(self) -> str:
        return self.code

    @property
    def market_id(self) -> int:
        return self.sector.market_id
