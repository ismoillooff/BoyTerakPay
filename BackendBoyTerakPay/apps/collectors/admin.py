from django.contrib import admin

from apps.collectors.models import (
    CollectionVisit,
    CollectorAssignment,
    CollectorIssue,
)


@admin.register(CollectorAssignment)
class CollectorAssignmentAdmin(admin.ModelAdmin):
    list_display = ("collector", "sector", "status", "valid_from", "valid_to")
    list_filter = ("status", "sector__market", "sector")
    search_fields = ("collector__full_name", "collector__phone_normalized")
    autocomplete_fields = ("collector", "assigned_by")


# ---------------------------------------------------------------- operatsion
@admin.register(CollectorIssue)
class CollectorIssueAdmin(admin.ModelAdmin):
    """
    Pattachi bildirgan muammolar.

    Bu MOLIYAVIY yozuv emas, shuning uchun admin holatni va yechim izohini
    tahrirlay oladi. Muallif, sana va savdo joyi esa o'zgarmaydi.
    """

    list_display = (
        "created_at", "category", "market_place", "collector", "status", "resolved_at",
    )
    list_filter = ("status", "category", "sector")
    search_fields = ("market_place__code", "collector__full_name", "description")
    readonly_fields = (
        "public_id", "collector", "market", "sector", "market_place", "tenant",
        "category", "description", "created_at",
    )
    list_select_related = ("collector", "market_place", "sector")


@admin.register(CollectionVisit)
class CollectionVisitAdmin(admin.ModelAdmin):
    """Yig'im tashriflari — faqat o'qish uchun operatsion jurnal."""

    list_display = ("billing_date", "market_place", "collector", "result", "visited_at")
    list_filter = ("result", "billing_date", "sector")
    search_fields = ("market_place__code", "collector__full_name")
    list_select_related = ("collector", "market_place")

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False
