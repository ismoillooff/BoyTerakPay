"""
Ijarachi (Tenant) — BIZNES obyekti.

User bilan bir xil emas: User «kim kirmoqda», Tenant esa «kim ijara to'laydi».
Bir shaxs turli bozorlarda alohida ijarachi bo'lishi mumkin, shuning uchun
Tenant bozorga bog'langan.
"""

from django.db import models

from apps.markets.models import Market
from apps.users.models import User
from core.models import BaseModel


class TenantStatus(models.TextChoices):
    ACTIVE = "ACTIVE", "Faol"
    INACTIVE = "INACTIVE", "Faol emas"
    BLACKLISTED = "BLACKLISTED", "Qora ro'yxatda"


class Tenant(BaseModel):
    user = models.ForeignKey(User, on_delete=models.PROTECT, related_name="tenants")
    market = models.ForeignKey(Market, on_delete=models.PROTECT, related_name="tenants")
    display_name = models.CharField(
        max_length=200, blank=True, help_text="Bo'sh bo'lsa User.full_name ishlatiladi"
    )
    status = models.CharField(
        max_length=16, choices=TenantStatus.choices,
        default=TenantStatus.ACTIVE, db_index=True,
    )
    notes = models.TextField(blank=True)

    class Meta:
        db_table = "tenants_tenant"
        verbose_name = "Ijarachi"
        verbose_name_plural = "Ijarachilar"
        ordering = ("display_name",)
        constraints = [
            models.UniqueConstraint(fields=["user", "market"], name="uq_tenant_user_market")
        ]
        indexes = [models.Index(fields=["market", "status"])]

    def __str__(self) -> str:
        return self.name

    @property
    def name(self) -> str:
        return self.display_name or self.user.full_name
