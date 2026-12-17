from django.contrib import admin
from django.utils.html import format_html

from apps.audit.models import AuditLog


@admin.register(AuditLog)
class AuditLogAdmin(admin.ModelAdmin):
    """
    Audit jurnali — QAT'IY faqat o'qish uchun.

    Model darajasida ham himoyalangan (save/delete RuntimeError beradi),
    lekin admin panelda tugmalar ham ko'rinmasligi kerak.
    """

    list_display = ("created_at", "action", "outcome_badge", "actor_label",
                    "telegram_user_id", "entity_type", "entity_id")
    list_filter = ("action", "outcome", "entity_type")
    search_fields = ("actor_label", "telegram_user_id", "entity_id", "request_id")
    date_hierarchy = "created_at"
    ordering = ("-created_at",)

    readonly_fields = tuple(f.name for f in AuditLog._meta.fields)

    @admin.display(description="Natija")
    def outcome_badge(self, obj: AuditLog) -> str:
        color = "#059669" if obj.outcome == "SUCCESS" else "#dc2626"
        return format_html('<b style="color:{}">{}</b>', color, obj.outcome)

    def has_add_permission(self, request) -> bool:
        return False

    def has_change_permission(self, request, obj=None) -> bool:
        return False

    def has_delete_permission(self, request, obj=None) -> bool:
        return False
