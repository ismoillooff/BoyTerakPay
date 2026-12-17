"""
Billing admin paneli.

Muhim: `DailyCharge` bu yerda TAHRIRLANMAYDI. Summani o'zgartirish moliyaviy
yozuvni qayta yozish demak (6-talab bilan taqiqlangan). Tuzatish yo'li —
bekor qilish va yangi to'g'rilangan hisoblanma yaratish.
"""

from django.contrib import admin, messages
from django.utils.html import format_html

from apps.billing import services
from apps.billing.constants import DailyChargeStatus
from apps.billing.models import (
    BillingCalendarException,
    BillingPolicy,
    BillingRun,
    ContractBillingPause,
    DailyCharge,
    RentalRate,
)
from core.money import format_uzs

STATUS_COLORS = {
    DailyChargeStatus.PAID: "#059669",
    DailyChargeStatus.PARTIAL: "#d97706",
    DailyChargeStatus.UNPAID: "#dc2626",
    DailyChargeStatus.EXEMPT: "#6366f1",
    DailyChargeStatus.CANCELLED: "#6b7280",
}


@admin.register(DailyCharge)
class DailyChargeAdmin(admin.ModelAdmin):
    list_display = (
        "billing_date", "market_place_code_snapshot", "tenant_name_snapshot",
        "payable_display", "status_badge", "source",
    )
    list_filter = (
        "status", "source", "billing_date",
        "market_place__sector__market", "market_place__sector",
    )
    search_fields = (
        "market_place_code_snapshot", "tenant_name_snapshot",
        "tenant__user__full_name", "public_id",
    )
    date_hierarchy = "billing_date"
    ordering = ("-billing_date", "market_place_code_snapshot")
    list_select_related = ("market_place", "market_place__sector", "tenant")
    actions = ("action_cancel",)

    # Barcha maydonlar faqat o'qish uchun — moliyaviy yozuv o'zgartirilmaydi.
    readonly_fields = tuple(
        f.name for f in DailyCharge._meta.fields
    ) + ("payable_display",)

    fieldsets = (
        ("Hisoblanma", {
            "fields": ("public_id", "billing_date", "status", "source",
                       "market_place_code_snapshot", "tenant_name_snapshot"),
        }),
        ("Summalar (tiyin)", {
            "fields": ("rate_snapshot_tiyin", "original_amount_tiyin",
                       "discount_amount_tiyin", "payable_amount_tiyin",
                       "payable_display"),
            "description": (
                "Summalar O'ZGARTIRILMAYDI. Xato bo'lsa hisoblanmani bekor "
                "qiling va yangi to'g'rilangan hisoblanma yarating."
            ),
        }),
        ("Bog'lanishlar", {
            "fields": ("contract", "tenant", "market_place", "billing_run", "replaces"),
        }),
        ("Qo'lda yaratish", {"fields": ("created_by", "manual_reason"),
                             "classes": ("collapse",)}),
        ("Bekor qilish / ozod qilish", {
            "fields": ("cancelled_by", "cancelled_at", "cancel_reason",
                       "exempted_by", "exempt_reason"),
            "classes": ("collapse",),
        }),
    )

    def get_queryset(self, request):
        return super().get_queryset(request).select_related(
            "market_place__sector__market", "tenant__user", "contract"
        )

    @admin.display(description="To'lanadigan", ordering="payable_amount_tiyin")
    def payable_display(self, obj: DailyCharge) -> str:
        return format_uzs(obj.payable_amount_tiyin)

    @admin.display(description="Holat", ordering="status")
    def status_badge(self, obj: DailyCharge) -> str:
        return format_html(
            '<b style="color:{}">{}</b>',
            STATUS_COLORS.get(obj.status, "#6b7280"),
            obj.get_status_display(),
        )

    def has_add_permission(self, request) -> bool:
        # Yaratish faqat scheduler yoki API orqali (sabab majburiy bo'lgan joyda).
        return False

    def has_change_permission(self, request, obj=None) -> bool:
        return False

    def has_delete_permission(self, request, obj=None) -> bool:
        return False

    @admin.action(description="Bekor qilish (sabab: admin paneli)")
    def action_cancel(self, request, queryset):
        done, skipped = 0, 0
        for charge in queryset:
            try:
                services.cancel_charge(
                    charge=charge, actor=request.user,
                    reason="Admin paneli orqali bekor qilindi",
                )
                done += 1
            except Exception:  # noqa: BLE001
                skipped += 1
        self.message_user(
            request,
            f"{done} ta bekor qilindi, {skipped} ta o'tkazib yuborildi "
            "(to'langan yoki allaqachon bekor qilingan).",
            messages.SUCCESS if done else messages.WARNING,
        )


@admin.register(BillingRun)
class BillingRunAdmin(admin.ModelAdmin):
    """Scheduler ishlaganini tekshirish uchun — faqat o'qish."""

    list_display = (
        "billing_date", "status", "charges_created", "charges_skipped",
        "errors_count", "duration_display", "dry_run", "started_at",
    )
    list_filter = ("status", "dry_run", "billing_date")
    date_hierarchy = "billing_date"
    ordering = ("-started_at",)
    readonly_fields = tuple(f.name for f in BillingRun._meta.fields)

    @admin.display(description="Davomiyligi")
    def duration_display(self, obj: BillingRun) -> str:
        seconds = obj.duration_seconds
        return f"{seconds:.1f}s" if seconds is not None else "—"

    def has_add_permission(self, request) -> bool:
        return False

    def has_change_permission(self, request, obj=None) -> bool:
        return False

    def has_delete_permission(self, request, obj=None) -> bool:
        return False


@admin.register(RentalRate)
class RentalRateAdmin(admin.ModelAdmin):
    list_display = ("contract", "amount_display", "valid_from", "valid_to", "created_by")
    list_filter = ("valid_from",)
    search_fields = ("contract__market_place__code", "contract__tenant__user__full_name")
    autocomplete_fields = ("contract", "created_by")

    @admin.display(description="Stavka")
    def amount_display(self, obj: RentalRate) -> str:
        return format_uzs(obj.amount_tiyin)


@admin.register(BillingPolicy)
class BillingPolicyAdmin(admin.ModelAdmin):
    list_display = ("market", "non_billable_weekdays", "is_active")
    list_filter = ("is_active",)


@admin.register(BillingCalendarException)
class BillingCalendarExceptionAdmin(admin.ModelAdmin):
    list_display = ("date", "market", "kind", "alternate_rate_display", "reason")
    list_filter = ("kind", "market")
    date_hierarchy = "date"

    @admin.display(description="Muqobil stavka")
    def alternate_rate_display(self, obj) -> str:
        return format_uzs(obj.alternate_rate_tiyin) if obj.alternate_rate_tiyin else "—"


@admin.register(ContractBillingPause)
class ContractBillingPauseAdmin(admin.ModelAdmin):
    list_display = ("contract", "start_date", "end_date", "reason", "created_by")
    search_fields = ("contract__market_place__code", "reason")
    autocomplete_fields = ("contract", "created_by")
