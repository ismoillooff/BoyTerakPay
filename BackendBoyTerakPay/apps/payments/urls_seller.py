"""Sotuvchi online to'lovi — /api/v1/seller/payments/"""

from django.urls import path

from apps.payments.seller_api import (
    PaymentProvidersView,
    SellerPaymentCreateView,
    SellerPaymentDetailView,
    SellerPaymentListView,
)

urlpatterns = [
    path("", SellerPaymentListView.as_view(), name="seller-payments"),
    path("create/", SellerPaymentCreateView.as_view(), name="seller-payment-create"),
    path("providers/", PaymentProvidersView.as_view(), name="seller-payment-providers"),
    path(
        "<uuid:public_id>/",
        SellerPaymentDetailView.as_view(),
        name="seller-payment-detail",
    ),
]
