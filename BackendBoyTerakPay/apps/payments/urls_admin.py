"""Admin to'lovlar paneli — /api/v1/admin/payments/"""

from django.urls import path

from apps.payments.admin_api import (
    AdminPaymentDetailView,
    AdminPaymentHealthView,
    AdminPaymentListView,
    AdminProviderEventListView,
)
from apps.reports.admin_operations import PaymentReverseView

urlpatterns = [
    path("", AdminPaymentListView.as_view(), name="admin-payments"),
    path("health/", AdminPaymentHealthView.as_view(), name="admin-payments-health"),
    path("provider-events/", AdminProviderEventListView.as_view(), name="admin-provider-events"),
    path(
        "<uuid:public_id>/",
        AdminPaymentDetailView.as_view(),
        name="admin-payment-detail",
    ),
    path("<uuid:public_id>/reverse/", PaymentReverseView.as_view(), name="admin-payment-reverse"),
]
