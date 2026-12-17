"""
Provayder marshrutlari — /api/v1/payments/

Bu manzillar provayder kabinetlariga kiritiladi. Ular JWT talab
qilmaydi, lekin provayder autentifikatsiyasi majburiy
(apps/payments/api_providers.py).
"""

from django.urls import path

from apps.payments.api_providers import (
    ClickCompleteView,
    ClickPrepareView,
    PaymeMerchantView,
)
from apps.payments.seller_api import PublicPaymentStatusView

urlpatterns = [
    # Payme Merchant API — yagona endpoint, metod RPC tanasida.
    path("payme/", PaymeMerchantView.as_view(), name="payments-payme"),

    # Click SHOP API — ikki bosqich, ikki alohida endpoint.
    path("click/prepare/", ClickPrepareView.as_view(), name="payments-click-prepare"),
    path("click/complete/", ClickCompleteView.as_view(), name="payments-click-complete"),

    # Natija sahifasi uchun holat. Return URL STATUS MANBAI EMAS —
    # sahifa haqiqiy holatni shu yerdan oladi (F-9).
    path(
        "public/<uuid:public_id>/status/",
        PublicPaymentStatusView.as_view(),
        name="payments-public-status",
    ),
]
