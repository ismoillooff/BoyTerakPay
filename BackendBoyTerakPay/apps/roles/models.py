"""
Rol biriktirmalari.

Rol foydalanuvchida «bayroq» emas — u VAQTGA va QAMROVGA bog'langan yozuv.
Shu sabab «rol qachon o'zgargan?» (95-bo'lim) savoliga jurnal orqali javob
beriladi va bekor qilingan rol yozuvi o'chirilmaydi, faqat REVOKED bo'ladi.
"""

from django.db import models
from django.utils import timezone

from apps.markets.models import Market, Organization
from apps.roles.constants import Role, ScopeLevel
from apps.sectors.models import Sector
from apps.users.models import User
from core.models import BaseModel


class RoleAssignmentStatus(models.TextChoices):
    ACTIVE = "ACTIVE", "Faol"
    REVOKED = "REVOKED", "Bekor qilingan"


class RoleAssignmentQuerySet(models.QuerySet):
    def active(self, at=None):
        """Berilgan paytda haqiqiy bo'lgan biriktirmalar."""
        at = at or timezone.now()
        return self.filter(
            status=RoleAssignmentStatus.ACTIVE,
            valid_from__lte=at,
        ).filter(models.Q(valid_to__isnull=True) | models.Q(valid_to__gt=at))


class RoleAssignment(BaseModel):
    user = models.ForeignKey(User, on_delete=models.PROTECT, related_name="role_assignments")
    role = models.CharField(max_length=32, choices=Role.choices, db_index=True)

    # Qamrov — rol darajasiga qarab bittasi to'ldiriladi (ScopeLevel).
    organization = models.ForeignKey(
        Organization, on_delete=models.PROTECT, null=True, blank=True,
        related_name="role_assignments",
    )
    market = models.ForeignKey(
        Market, on_delete=models.PROTECT, null=True, blank=True,
        related_name="role_assignments",
    )
    sector = models.ForeignKey(
        Sector, on_delete=models.PROTECT, null=True, blank=True,
        related_name="role_assignments",
    )

    status = models.CharField(
        max_length=16, choices=RoleAssignmentStatus.choices,
        default=RoleAssignmentStatus.ACTIVE, db_index=True,
    )
    valid_from = models.DateTimeField(default=timezone.now)
    valid_to = models.DateTimeField(null=True, blank=True)

    granted_by = models.ForeignKey(
        User, on_delete=models.PROTECT, null=True, blank=True,
        related_name="role_assignments_granted",
    )
    revoked_by = models.ForeignKey(
        User, on_delete=models.PROTECT, null=True, blank=True,
        related_name="role_assignments_revoked",
    )
    revoked_at = models.DateTimeField(null=True, blank=True)
    note = models.CharField(max_length=200, blank=True)

    objects = RoleAssignmentQuerySet.as_manager()

    class Meta:
        db_table = "roles_role_assignment"
        verbose_name = "Rol biriktirmasi"
        verbose_name_plural = "Rol biriktirmalari"
        ordering = ("-created_at",)
        constraints = [
            # Bitta foydalanuvchida ayni qamrovda bir xil faol rol takrorlanmasin.
            models.UniqueConstraint(
                fields=["user", "role", "organization", "market", "sector"],
                condition=models.Q(status="ACTIVE"),
                name="uq_active_role_assignment_scope",
            ),
        ]
        indexes = [
            models.Index(fields=["user", "status"]),
            models.Index(fields=["role", "status"]),
            models.Index(fields=["sector", "role", "status"]),
            models.Index(fields=["market", "role", "status"]),
        ]

    def __str__(self) -> str:
        return f"{self.user_id}:{self.role}"

    @property
    def scope_level(self) -> str:
        from apps.roles.constants import SCOPE_BY_ROLE

        return SCOPE_BY_ROLE.get(self.role, ScopeLevel.SELF)

    def clean(self):
        """Qamrov maydoni rol darajasiga mos kelishini tekshiradi."""
        from django.core.exceptions import ValidationError

        level = self.scope_level
        required = {
            ScopeLevel.ORGANIZATION: self.organization_id,
            ScopeLevel.MARKET: self.market_id,
            ScopeLevel.SECTOR: self.sector_id,
        }.get(level)
        if level != ScopeLevel.SELF and not required:
            raise ValidationError(
                {"__all__": f"{self.role} roli uchun {level} qamrovi majburiy."}
            )
