from django.contrib import admin

from apps.contracts.models import ContractStatus
from apps.shops.models import MarketPlace


@admin.register(MarketPlace)
class MarketPlaceAdmin(admin.ModelAdmin):
    list_display = ("code", "sector", "status", "current_tenant", "daily_rate_display")
    list_filter = ("status", "sector__market", "sector")
    search_fields = ("code", "description")
    ordering = ("sector", "code")

    @admin.display(description="Joriy ijarachi")
    def current_tenant(self, obj: MarketPlace) -> str:
        contract = obj.contracts.filter(status=ContractStatus.ACTIVE).first()
        return contract.tenant.name if contract else "—"

    @admin.display(description="Kunlik ijara")
    def daily_rate_display(self, obj: MarketPlace) -> str:
        from core.money import format_uzs

        contract = obj.contracts.filter(status=ContractStatus.ACTIVE).first()
        return format_uzs(contract.daily_rate) if contract else "—"
