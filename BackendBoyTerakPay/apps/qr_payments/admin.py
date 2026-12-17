"""QR sessiyalari — admin ko'rinishi.

`token_hash` ataylab KO'RSATILMAYDI: u QR ni tiklashga yordam bermaydi,
lekin ro'yxatda turgani bilan hech qanday foyda ham keltirmaydi.
"""

from django.contrib import admin

from apps.payments.admin import ReadOnlyAdmin
from apps.qr_payments.models import PaymentSession


@admin.register(PaymentSession)
class PaymentSessionAdmin(ReadOnlyAdmin):
    list_display = (
        "public_id", "business_date", "market_place", "tenant", "collector",
        "amount_tiyin", "status", "expires_at",
    )
    list_filter = ("status", "business_date")
    search_fields = ("public_id", "market_place__code", "collector__full_name")
    date_hierarchy = "business_date"
    list_select_related = ("tenant", "market_place", "collector")
