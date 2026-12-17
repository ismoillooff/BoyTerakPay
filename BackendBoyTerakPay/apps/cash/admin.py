"""Naqd e'lonlari — admin ko'rinishi (nizolarni hal qilish uchun)."""

from django.contrib import admin

from apps.cash.models import CashDeclaration
from apps.payments.admin import ReadOnlyAdmin


@admin.register(CashDeclaration)
class CashDeclarationAdmin(ReadOnlyAdmin):
    list_display = (
        "public_id", "business_date", "market_place", "tenant", "collector",
        "amount_tiyin", "status",
    )
    list_filter = ("status", "source", "business_date")
    search_fields = ("public_id", "tenant__display_name", "collector__full_name")
    date_hierarchy = "business_date"
    list_select_related = ("tenant", "collector", "market_place")
