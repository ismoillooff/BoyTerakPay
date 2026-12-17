from django.contrib import admin

from apps.sectors.models import Sector


@admin.register(Sector)
class SectorAdmin(admin.ModelAdmin):
    list_display = ("code", "name", "market", "place_count", "is_active")
    list_filter = ("is_active", "market")
    search_fields = ("name", "code")

    @admin.display(description="Savdo joylari")
    def place_count(self, obj: Sector) -> int:
        return obj.market_places.count()
