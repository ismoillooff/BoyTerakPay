"""
Audit jurnali — append-only.

QAROR: actor va obyekt FOREIGN KEY orqali bog'lanmaydi. Sabab ikkita:
  1) jurnal hech qanday holatda biror yozuvni o'chirishga to'sqinlik qilmasin;
  2) jurnal o'zgarmas bo'lsin — bog'langan obyekt keyin o'zgarsa ham,
     hodisa yozilgan paytdagi haqiqat saqlanib qolsin.
Shu sabab actor nomi va roli yozuv paytida MATN sifatida nusxalanadi.
"""

from django.db import models

from apps.audit.constants import AuditAction, AuditOutcome


class AuditLogQuerySet(models.QuerySet):
    """
    Ommaviy yangilash/o'chirish ham TAQIQLANADI.

    `Model.save()/delete()` himoyasi `QuerySet.update()` va
    `QuerySet.delete()` ni to'xtatmaydi — ular modelni chetlab SQL
    yuboradi. Jurnal append-only bo'lishi uchun bu yo'llar ham yopiladi.
    """

    def update(self, **kwargs):
        raise RuntimeError("Audit yozuvi o'zgartirilmaydi (append-only).")

    def delete(self):
        raise RuntimeError("Audit yozuvi o'chirilmaydi.")

    def bulk_update(self, objs, fields, batch_size=None):
        raise RuntimeError("Audit yozuvi o'zgartirilmaydi (append-only).")


class AuditLog(models.Model):
    objects = AuditLogQuerySet.as_manager()

    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    action = models.CharField(max_length=48, choices=AuditAction.choices, db_index=True)
    outcome = models.CharField(
        max_length=16, choices=AuditOutcome.choices, default=AuditOutcome.SUCCESS
    )

    # --- aktor (FK EMAS, ataylab)
    actor_user_id = models.BigIntegerField(null=True, blank=True, db_index=True)
    actor_label = models.CharField(max_length=200, blank=True)
    actor_role = models.CharField(max_length=32, blank=True)
    telegram_user_id = models.BigIntegerField(null=True, blank=True, db_index=True)

    # --- obyekt (FK EMAS, ataylab)
    entity_type = models.CharField(max_length=64, blank=True, db_index=True)
    entity_id = models.CharField(max_length=64, blank=True, db_index=True)

    before = models.JSONField(null=True, blank=True)
    after = models.JSONField(null=True, blank=True)
    metadata = models.JSONField(default=dict, blank=True)

    request_id = models.CharField(max_length=64, blank=True, db_index=True)
    ip_address = models.GenericIPAddressField(null=True, blank=True)
    user_agent = models.CharField(max_length=300, blank=True)

    class Meta:
        db_table = "audit_log"
        verbose_name = "Audit yozuvi"
        verbose_name_plural = "Audit jurnali"
        ordering = ("-created_at",)
        indexes = [
            models.Index(fields=["action", "-created_at"]),
            models.Index(fields=["entity_type", "entity_id", "-created_at"]),
            models.Index(fields=["actor_user_id", "-created_at"]),
        ]

    def __str__(self) -> str:
        return f"{self.created_at:%Y-%m-%d %H:%M} {self.action}"

    def save(self, *args, **kwargs):
        if self.pk is not None:
            raise RuntimeError("Audit yozuvi o'zgartirilmaydi (append-only).")
        return super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise RuntimeError("Audit yozuvi o'chirilmaydi.")
