"""Pattachi paneli marshrutlari — /api/v1/collector/"""

from django.urls import path

from apps.collectors import collector_api as views

urlpatterns = [
    path("me/", views.CollectorMeView.as_view(), name="collector-me"),
    path("assignments/", views.CollectorAssignmentsView.as_view(),
         name="collector-assignments"),
    path("dashboard/", views.CollectorDashboardView.as_view(),
         name="collector-dashboard"),

    # --- savdo joylari
    path("shops/", views.CollectorShopsView.as_view(), name="collector-shops"),
    path("shops/<uuid:public_id>/", views.CollectorShopDetailView.as_view(),
         name="collector-shop-detail"),
    path("shops/<uuid:public_id>/visit/", views.CollectorVisitView.as_view(),
         name="collector-shop-visit"),
    path("debtors/", views.CollectorDebtorsView.as_view(), name="collector-debtors"),
    path("route/", views.CollectorRouteView.as_view(), name="collector-route"),

    # --- QR
    path("payment-sessions/", views.CollectorQrSessionsView.as_view(),
         name="collector-payment-sessions"),
    path("payment-sessions/<uuid:public_id>/",
         views.CollectorQrSessionDetailView.as_view(),
         name="collector-payment-session"),
    path("payment-sessions/<uuid:public_id>/cancel/",
         views.CollectorQrSessionCancelView.as_view(),
         name="collector-payment-session-cancel"),

    # --- naqd
    path("cash-payments/", views.CollectorCashCollectView.as_view(),
         name="collector-cash-collect"),
    path("cash-confirmations/", views.CollectorCashConfirmationsView.as_view(),
         name="collector-cash-confirmations"),
    path("cash-confirmations/<uuid:public_id>/",
         views.CollectorCashDeclarationDetailView.as_view(),
         name="collector-cash-declaration"),
    path("cash-confirmations/<uuid:public_id>/confirm/",
         views.CollectorCashConfirmView.as_view(), name="collector-cash-confirm"),
    path("cash-confirmations/<uuid:public_id>/reject/",
         views.CollectorCashRejectView.as_view(), name="collector-cash-reject"),

    # --- yig'im tarixi
    path("collections/", views.CollectorCollectionsView.as_view(),
         name="collector-collections"),
    path("collections/<uuid:public_id>/",
         views.CollectorCollectionDetailView.as_view(), name="collector-collection"),

    # --- kassa
    path("cash-balance/", views.CollectorCashBalanceView.as_view(),
         name="collector-cash-balance"),
    path("handovers/", views.CollectorHandoversView.as_view(),
         name="collector-handovers"),
    path("handovers/<uuid:public_id>/", views.CollectorHandoverDetailView.as_view(),
         name="collector-handover"),

    # --- muammolar
    path("issues/", views.CollectorIssuesView.as_view(), name="collector-issues"),
    path("issues/meta/", views.CollectorIssueMetaView.as_view(),
         name="collector-issues-meta"),
    path("issues/<uuid:public_id>/", views.CollectorIssueDetailView.as_view(),
         name="collector-issue"),

    # --- bildirishnoma
    path("notifications/", views.CollectorNotificationsView.as_view(),
         name="collector-notifications"),
    path("notifications/read-all/", views.CollectorNotificationReadAllView.as_view(),
         name="collector-notifications-read-all"),
    path("notifications/<uuid:public_id>/read/",
         views.CollectorNotificationReadView.as_view(),
         name="collector-notification-read"),

    # --- KPI
    path("performance/", views.CollectorPerformanceView.as_view(),
         name="collector-performance"),
    path("day-close/", views.CollectorDayCloseView.as_view(),
         name="collector-day-close"),
]
