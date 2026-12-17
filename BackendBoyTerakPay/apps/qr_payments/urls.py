"""QR ochish marshrutlari — /api/v1/qr/ (autentifikatsiyasiz, token bilan)."""

from django.urls import path

from apps.qr_payments.public_api import QrIntentView, QrResolveView

urlpatterns = [
    path("<str:token>/", QrResolveView.as_view(), name="qr-resolve"),
    path("<str:token>/intent/", QrIntentView.as_view(), name="qr-intent"),
]
