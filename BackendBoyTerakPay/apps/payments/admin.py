"""
To'lovlar — Django admin ko'rinishi.

Barcha moliyaviy yozuvlar FAQAT O'QISH uchun. Tuzatish qo'lda tahrirlash
orqali emas, servis qatlamidagi reversal/adjustment orqali bajariladi (F-3).
"""

from django.contrib import admin

from apps.payments.models import (
    CreditEntry,
    Payment,
    PaymentAllocation,
    PaymentWebhookEvent,
    ProviderTransaction,
)


class ReadOnlyAdmin(admin.ModelAdmin):
    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


class AllocationInline(admin.TabularInline):
    model = PaymentAllocation
    extra = 0
    can_delete = False
    readonly_fields = ("daily_charge", "amount_tiyin", "billing_date_snapshot")

    def has_add_permission(self, request, obj=None):
        return False


@admin.register(Payment)
class PaymentAdmin(ReadOnlyAdmin):
    list_display = (
        "public_id", "business_date", "tenant", "amount_tiyin", "method",
        "provider", "status", "collected_by",
    )
    list_filter = ("status", "method", "provider", "source", "business_date")
    search_fields = ("public_id", "tenant__display_name", "tenant__user__full_name")
    date_hierarchy = "business_date"
    inlines = [AllocationInline]
    list_select_related = ("tenant", "tenant__user", "collected_by")


@admin.register(CreditEntry)
class CreditEntryAdmin(ReadOnlyAdmin):
    list_display = ("tenant", "kind", "amount_tiyin", "created_at")
    list_filter = ("kind",)
    search_fields = ("tenant__display_name",)


@admin.register(ProviderTransaction)
class ProviderTransactionAdmin(ReadOnlyAdmin):
    list_display = (
        "provider", "provider_event_id", "status", "provider_state",
        "amount_tiyin", "received_at",
    )
    list_filter = ("provider", "status", "provider_state")
    search_fields = ("provider_event_id", "provider_reference")
    date_hierarchy = "received_at"


@admin.register(PaymentWebhookEvent)
class PaymentWebhookEventAdmin(ReadOnlyAdmin):
    """
    Provayder callbacklarining kuzatuv jurnali.

    Xom tana saqlanmaydi — faqat SHA-256 xeshi. Sir, `Authorization`
    sarlavhasi va `sign_string` bu yerga umuman tushmaydi.
    """

    list_display = (
        "received_at", "provider", "operation", "processing_status",
        "response_code", "event_identifier",
    )
    list_filter = ("provider", "processing_status", "operation")
    search_fields = ("event_identifier", "request_hash")
    date_hierarchy = "received_at"
