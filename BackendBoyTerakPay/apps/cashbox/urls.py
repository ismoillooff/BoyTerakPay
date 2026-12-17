"""Kassir paneli marshrutlari — /api/v1/cashier/"""

from django.urls import path

from apps.cashbox import cashier_api as views
from apps.cashbox import cashier_web_api as web

urlpatterns = [
    path("me/", views.CashierMeView.as_view(), name="cashier-me"),
    path("dashboard/", views.CashierDashboardView.as_view(), name="cashier-dashboard"),
    path("handovers/", views.CashierHandoversView.as_view(), name="cashier-handovers"),
    path("handovers/<uuid:public_id>/", views.CashierHandoverDetailView.as_view(),
         name="cashier-handover-detail"),
    path("handovers/<uuid:public_id>/confirm/",
         views.CashierHandoverConfirmView.as_view(), name="cashier-handover-confirm"),
    path("handovers/<uuid:public_id>/dispute/",
         views.CashierHandoverDisputeView.as_view(), name="cashier-handover-dispute"),
    path("cashbox/", views.CashierCashboxView.as_view(), name="cashier-cashbox"),
    path("cashbox/<uuid:public_id>/", views.CashierCashboxEntryDetailView.as_view(),
         name="cashier-cashbox-entry"),
    path("history/", views.CashierHistoryView.as_view(), name="cashier-history"),
    # --- veb-panel (/kassir)
    path("handovers/<uuid:public_id>/accept/", web.CashierHandoverAcceptView.as_view(),
         name="cashier-handover-accept"),
    path("cashbox/entries/", web.CashierCashboxEntriesView.as_view(), name="cashier-cashbox-entries"),
    path("bank-deposits/", web.CashierBankDepositsView.as_view(), name="cashier-bank-deposits"),
    path("collectors/", web.CashierCollectorsView.as_view(), name="cashier-collectors"),
    path("disputes/", web.CashierDisputesView.as_view(), name="cashier-disputes"),
    path("day-close/", web.CashierDayCloseView.as_view(), name="cashier-day-close"),
    path("profile/", web.CashierProfileView.as_view(), name="cashier-profile"),
    path("notifications/", views.CashierNotificationsView.as_view(),
         name="cashier-notifications"),
    path("notifications/read-all/", views.CashierNotificationReadAllView.as_view(),
         name="cashier-notifications-read-all"),
    path("notifications/<uuid:public_id>/read/", views.CashierNotificationReadView.as_view(),
         name="cashier-notification-read"),
]
