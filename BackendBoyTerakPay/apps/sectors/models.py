"""Bozor ichidagi sektor (masalan «A sektor»)."""

from django.db import models

from apps.markets.models import Market
from core.models import BaseModel


class Sector(BaseModel):
    market = models.ForeignKey(Market, on_delete=models.PROTECT, related_name="sectors")
    name = models.CharField(max_length=120)
    code = models.CharField(max_length=16)
    is_active = models.BooleanField(default=True)

    class Meta:
        db_table = "sector_sector"
        verbose_name = "Sektor"
        verbose_name_plural = "Sektorlar"
        ordering = ("market", "code")
        constraints = [
            models.UniqueConstraint(
                fields=["market", "code"], name="uq_sector_market_code"
            )
        ]
        indexes = [models.Index(fields=["market", "is_active"])]

    def __str__(self) -> str:
        return f"{self.market.code}/{self.code}"
