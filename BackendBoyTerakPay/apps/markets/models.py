"""
Tashkilot va bozor.

Ierarxiya: Organization -> Market -> Sector -> MarketPlace.
Hech qayerda market_id qattiq yozilmaydi — bitta bozor bilan ishlaganda ham
tizim ko'p bozorli bo'lib qoladi (master spetsifikatsiya, 6-bo'lim).
"""

from django.db import models

from core.models import BaseModel


class Organization(BaseModel):
    """Platformadan foydalanuvchi yuridik shaxs. Bir nechta bozorga ega bo'lishi mumkin."""

    name = models.CharField(max_length=200)
    slug = models.SlugField(max_length=64, unique=True)
    is_active = models.BooleanField(default=True)

    class Meta:
        db_table = "org_organization"
        verbose_name = "Tashkilot"
        verbose_name_plural = "Tashkilotlar"
        ordering = ("name",)

    def __str__(self) -> str:
        return self.name


class Market(BaseModel):
    """Jismoniy bozor."""

    organization = models.ForeignKey(
        Organization, on_delete=models.PROTECT, related_name="markets"
    )
    name = models.CharField(max_length=200)
    code = models.SlugField(max_length=32)
    address = models.CharField(max_length=300, blank=True)
    timezone = models.CharField(max_length=64, default="Asia/Tashkent")
    is_active = models.BooleanField(default=True)

    class Meta:
        db_table = "market_market"
        verbose_name = "Bozor"
        verbose_name_plural = "Bozorlar"
        ordering = ("name",)
        constraints = [
            models.UniqueConstraint(
                fields=["organization", "code"], name="uq_market_org_code"
            )
        ]
        indexes = [models.Index(fields=["organization", "is_active"])]

    def __str__(self) -> str:
        return self.name
