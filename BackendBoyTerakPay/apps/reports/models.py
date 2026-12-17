"""
Hisobotlar — operatsion markaz modellari.

Risk hodisalarining O'ZI saqlanmaydi: ular har safar bazadagi dalildan
qayta hisoblanadi (soxta yoki eskirgan signal bo'lmasin). Faqat adminning
QARORI saqlanadi — «ko'rib chiqdim / hal qilindi» — va u hodisaning
barmoq izi (fingerprint) bilan bog'lanadi: holat o'zgarsa (masalan, qoldiq
yana oshsa), hodisa avtomatik qayta ochiladi.
"""

from __future__ import annotations

from django.db import models

from apps.users.models import User
from core.models import BaseModel


class RiskReviewStatus(models.TextChoices):
    ACKNOWLEDGED = "ACKNOWLEDGED", "Ko'rib chiqilmoqda"
    RESOLVED = "RESOLVED", "Hal qilindi"


class RiskReview(BaseModel):
    key = models.CharField(max_length=160, unique=True, db_index=True)
    fingerprint = models.CharField(max_length=64)
    status = models.CharField(max_length=16, choices=RiskReviewStatus.choices)
    note = models.CharField(max_length=500)
    reviewed_by = models.ForeignKey(User, on_delete=models.PROTECT, related_name="risk_reviews")
    reviewed_at = models.DateTimeField()

    class Meta:
        db_table = "reports_risk_review"
        verbose_name = "Risk qarori"
        verbose_name_plural = "Risk qarorlari"

    def __str__(self) -> str:
        return f"{self.key} · {self.status}"


class MaintenanceNote(BaseModel):
    """Texnik xizmat jurnali (deploy, zaxira tiklash, hodisa izohi). Append-only."""

    body = models.TextField(max_length=2000)
    category = models.CharField(max_length=24, default="GENERAL")
    created_by = models.ForeignKey(User, on_delete=models.PROTECT, related_name="maintenance_notes")

    class Meta:
        db_table = "reports_maintenance_note"
        ordering = ("-created_at",)
        verbose_name = "Texnik xizmat izohi"
        verbose_name_plural = "Texnik xizmat izohlari"

    def save(self, *args, **kwargs):
        if self.pk is not None:
            raise RuntimeError("Texnik izoh o'zgartirilmaydi (append-only).")
        return super().save(*args, **kwargs)
