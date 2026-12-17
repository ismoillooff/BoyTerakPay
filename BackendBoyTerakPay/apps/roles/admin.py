from django.contrib import admin

from apps.roles.models import RoleAssignment


@admin.register(RoleAssignment)
class RoleAssignmentAdmin(admin.ModelAdmin):
    list_display = ("user", "role", "scope_display", "status", "valid_from", "valid_to")
    list_filter = ("role", "status", "market", "sector")
    search_fields = ("user__full_name", "user__phone_normalized")
    autocomplete_fields = ("user", "granted_by", "revoked_by")

    @admin.display(description="Qamrov")
    def scope_display(self, obj: RoleAssignment) -> str:
        return str(obj.sector or obj.market or obj.organization or "—")
