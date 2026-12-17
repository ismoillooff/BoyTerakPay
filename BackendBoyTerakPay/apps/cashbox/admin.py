"""Kassa — admin ko'rinishi."""

from django.contrib import admin

from apps.cashbox.models import CashboxEntry, CashHandover
from apps.payments.admin import ReadOnlyAdmin


@admin.register(CashHandover)
class CashHandoverAdmin(ReadOnlyAdmin):
    list_display = (
        "reference", "business_date", "collector", "amount_tiyin", "status", "cashier",
    )
    list_filter = ("status", "business_date", "market")
    search_fields = ("reference", "collector__full_name")
    date_hierarchy = "business_date"
    list_select_related = ("collector", "cashier", "market")


@admin.register(CashboxEntry)
class CashboxEntryAdmin(ReadOnlyAdmin):
    list_display = ("created_at", "market", "entry_type", "amount_tiyin", "handover")
    list_filter = ("entry_type", "market", "business_date")
    list_select_related = ("market", "handover")
