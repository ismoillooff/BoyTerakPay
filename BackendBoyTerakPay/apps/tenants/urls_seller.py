"""Sotuvchi kabineti marshrutlari — /api/v1/seller/"""

from django.urls import path

from apps.tenants import seller_api as views

urlpatterns = [
    path("me/", views.SellerMeView.as_view(), name="seller-me"),
    path("dashboard/", views.SellerDashboardView.as_view(), name="seller-dashboard"),

    path("shops/", views.SellerShopsView.as_view(), name="seller-shops"),
    path("shops/<uuid:public_id>/", views.SellerShopDetailView.as_view(),
         name="seller-shop-detail"),

    path("debt/", views.SellerDebtView.as_view(), name="seller-debt"),
    path("charges/", views.SellerChargesView.as_view(), name="seller-charges"),
    path("calendar/", views.SellerCalendarView.as_view(), name="seller-calendar"),

    path("notifications/", views.SellerNotificationsView.as_view(),
         name="seller-notifications"),
    path("notifications/read-all/", views.SellerNotificationReadAllView.as_view(),
         name="seller-notifications-read-all"),
    path("notifications/<uuid:public_id>/read/",
         views.SellerNotificationReadView.as_view(), name="seller-notification-read"),

    path("cash-declarations/", views.SellerCashDeclarationsView.as_view(),
         name="seller-cash-declarations"),
    path("cash-declarations/cancel-pending/",
         views.SellerCashDeclarationCancelPendingView.as_view(),
         name="seller-cash-declarations-cancel-pending"),
    path("cash-declarations/<uuid:public_id>/cancel/",
         views.SellerCashDeclarationCancelView.as_view(),
         name="seller-cash-declaration-cancel"),

    path("support/", views.SellerTicketsView.as_view(), name="seller-support"),
    path("support/meta/", views.SellerSupportMetaView.as_view(),
         name="seller-support-meta"),
    path("support/<uuid:public_id>/", views.SellerTicketDetailView.as_view(),
         name="seller-ticket"),
    path("support/<uuid:public_id>/messages/",
         views.SellerTicketMessageView.as_view(), name="seller-ticket-message"),
]
