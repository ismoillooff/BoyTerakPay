from django.urls import path

from apps.billing import views

urlpatterns = [
    path("charges/", views.ChargeListView.as_view(), name="billing-charges"),
    path("charges/today/", views.TodayChargeListView.as_view(), name="billing-charges-today"),
    path("charges/unpaid/", views.UnpaidChargeListView.as_view(), name="billing-charges-unpaid"),
    path("charges/manual/", views.ManualChargeCreateView.as_view(), name="billing-charge-manual"),
    path("charges/<uuid:public_id>/cancel/", views.ChargeCancelView.as_view(),
         name="billing-charge-cancel"),
    path("charges/<uuid:public_id>/exempt/", views.ChargeExemptView.as_view(),
         name="billing-charge-exempt"),
    path("tenants/<int:tenant_id>/charges/", views.TenantChargeHistoryView.as_view(),
         name="billing-tenant-charges"),
    path("market-places/<int:market_place_id>/charges/",
         views.MarketPlaceChargeHistoryView.as_view(), name="billing-place-charges"),
    path("debt/<int:tenant_id>/", views.DebtSummaryView.as_view(), name="billing-debt"),
    path("debtors/", views.DebtorListView.as_view(), name="billing-debtors"),
    path("health/", views.BillingHealthView.as_view(), name="billing-health"),
    path("runs/", views.BillingRunListView.as_view(), name="billing-runs"),
]
