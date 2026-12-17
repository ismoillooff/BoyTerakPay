"""Foydalanuvchilar bo'limi."""

from django.contrib import admin, messages
from django.utils.html import format_html

from apps.users import services
from apps.users.constants import TelegramLinkStatus, UserStatus
from apps.users.models import TelegramLinkEvent, User
from core.phone import mask_phone


class TelegramLinkEventInline(admin.TabularInline):
    model = TelegramLinkEvent
    fk_name = "user"
    extra = 0
    can_delete = False
    readonly_fields = ("created_at", "event_type", "telegram_user_id", "performed_by", "reason")
    fields = readonly_fields
    ordering = ("-created_at",)

    def has_add_permission(self, request, obj=None) -> bool:
        return False


@admin.register(User)
class UserAdmin(admin.ModelAdmin):
    list_display = (
        "full_name", "phone_display", "status", "telegram_badge",
        "roles_display", "created_at",
    )
    list_filter = ("status", "telegram_link_status", "is_staff")
    # 61-bo'lim: ism, telefon, Telegram ID bo'yicha qidiruv
    search_fields = ("full_name", "phone_normalized", "telegram_user_id", "telegram_username")
    ordering = ("full_name",)
    inlines = (TelegramLinkEventInline,)
    actions = ("action_unlink_telegram", "action_suspend", "action_reactivate")

    readonly_fields = (
        "public_id", "created_at", "updated_at", "last_login",
        "telegram_user_id", "telegram_username", "telegram_first_name",
        "telegram_last_name", "telegram_linked_at", "telegram_link_status",
    )
    fieldsets = (
        ("Shaxs", {"fields": ("full_name", "phone_normalized", "email", "notes")}),
        ("Holat", {"fields": ("status", "public_id", "created_at", "updated_at")}),
        ("Telegram", {
            "fields": (
                "telegram_link_status", "telegram_user_id", "telegram_username",
                "telegram_first_name", "telegram_last_name", "telegram_linked_at",
            ),
            "description": (
                "Telegram maydonlari qo'lda tahrirlanmaydi — ular faqat bot "
                "orqali tasdiqlangan kontaktdan to'ldiriladi. Uzish uchun "
                "quyidagi «Telegram bog'lanishini uzish» amalidan foydalaning."
            ),
        }),
        ("Kirish huquqi", {"fields": ("is_staff", "is_superuser", "last_login"),
                           "classes": ("collapse",)}),
    )

    @admin.display(description="Telefon")
    def phone_display(self, obj: User) -> str:
        return mask_phone(obj.phone_normalized)

    @admin.display(description="Telegram")
    def telegram_badge(self, obj: User) -> str:
        colors = {
            TelegramLinkStatus.LINKED: "#059669",
            TelegramLinkStatus.REVOKED: "#d97706",
            TelegramLinkStatus.UNLINKED: "#6b7280",
        }
        label = obj.get_telegram_link_status_display()
        if obj.telegram_user_id:
            label = f"{label} · {obj.telegram_user_id}"
        return format_html(
            '<span style="color:{}">{}</span>', colors.get(obj.telegram_link_status, "#6b7280"), label
        )

    @admin.display(description="Rollari")
    def roles_display(self, obj: User) -> str:
        roles = obj.role_assignments.active().values_list("role", flat=True)
        return ", ".join(sorted(set(roles))) or "—"

    # ---------------------------------------------------------- amallar
    @admin.action(description="Telegram bog'lanishini uzish")
    def action_unlink_telegram(self, request, queryset):
        """36-bo'lim: sezgir amal — ruxsat, tasdiq va audit bilan."""
        done = 0
        for user in queryset:
            if not user.is_telegram_linked:
                continue
            services.unlink_telegram(
                user=user, performed_by=request.user, reason="Admin panel orqali"
            )
            done += 1
        self.message_user(
            request,
            f"{done} ta foydalanuvchining Telegram bog'lanishi uzildi. "
            "Ular keyingi /start da telefonni qayta tasdiqlaydi.",
            messages.SUCCESS if done else messages.WARNING,
        )

    @admin.action(description="Bloklash (SUSPENDED)")
    def action_suspend(self, request, queryset):
        count = queryset.exclude(status=UserStatus.TERMINATED).update(
            status=UserStatus.SUSPENDED
        )
        self.message_user(request, f"{count} ta hisob bloklandi.", messages.SUCCESS)

    @admin.action(description="Faollashtirish (ACTIVE)")
    def action_reactivate(self, request, queryset):
        count = queryset.filter(status=UserStatus.SUSPENDED).update(
            status=UserStatus.ACTIVE
        )
        self.message_user(request, f"{count} ta hisob faollashtirildi.", messages.SUCCESS)


@admin.register(TelegramLinkEvent)
class TelegramLinkEventAdmin(admin.ModelAdmin):
    """Faqat o'qish uchun — bog'lanish tarixi o'zgartirilmaydi."""

    list_display = ("created_at", "user", "event_type", "telegram_user_id", "performed_by")
    list_filter = ("event_type",)
    search_fields = ("user__full_name", "telegram_user_id")
    ordering = ("-created_at",)

    def has_add_permission(self, request) -> bool:
        return False

    def has_change_permission(self, request, obj=None) -> bool:
        return False

    def has_delete_permission(self, request, obj=None) -> bool:
        return False
