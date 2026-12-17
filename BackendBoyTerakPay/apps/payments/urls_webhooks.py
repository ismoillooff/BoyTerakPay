"""Provayder callbacklari — /api/v1/webhooks/ (JWT yo'q, imzo bilan)."""

from django.urls import path

from apps.payments.webhooks import PaymentWebhookView

urlpatterns = [
    path("payments/<str:provider>/", PaymentWebhookView.as_view(),
         name="payment-webhook"),
]
