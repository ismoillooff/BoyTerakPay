from django.contrib import admin

from apps.contracts.models import RentalContract
from core.money import format_uzs


@admin.register(RentalContract)
class RentalContractAdmin(admin.ModelAdmin):
    list_display = (
        "market_place", "tenant", "rate_display", "start_date", "end_date", "status",
    )
    list_filter = ("status", "market_place__sector__market", "market_place__sector")
    search_fields = (
        "market_place__code", "tenant__display_name", "tenant__user__full_name",
    )
    date_hierarchy = "start_date"
    autocomplete_fields = ("tenant", "market_place")

    @admin.display(description="Kunlik ijara")
    def rate_display(self, obj: RentalContract) -> str:
        return format_uzs(obj.daily_rate)
