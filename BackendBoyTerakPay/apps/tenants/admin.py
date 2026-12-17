from django.contrib import admin

from apps.tenants.models import Tenant


@admin.register(Tenant)
class TenantAdmin(admin.ModelAdmin):
    list_display = ("name", "market", "status", "active_places", "created_at")
    list_filter = ("status", "market")
    search_fields = ("display_name", "user__full_name", "user__phone_normalized")
    autocomplete_fields = ("user",)

    @admin.display(description="Savdo joylari")
    def active_places(self, obj: Tenant) -> str:
        from apps.contracts.models import ContractStatus

        codes = obj.contracts.filter(status=ContractStatus.ACTIVE).values_list(
            "market_place__code", flat=True
        )
        return ", ".join(codes) or "—"
