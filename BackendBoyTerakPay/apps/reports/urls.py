"""Admin panel marshrutlari — /api/v1/admin/"""

from django.urls import path

from apps.reports import analytics_views as av
from apps.reports import cash_chain_views as cc
from apps.reports import center_views as ctr
from apps.reports import structure_views as sv
from apps.reports.daily_payments_views import DailyPaymentReportView, DailyPaymentsView
from apps.reports.views import AuditExportView, AuditLogView, AuditMetaView, DashboardView, StructureView
from apps.reports.views_catalog import ContractListView, MarketPlaceListView
from apps.reports.admin_operations import (
    BackupHealthView, CashboxDepositView, NotificationHealthView, SystemHealthView, CashDetailView, CashListView, CashResolveView, CashboxAdjustmentView,
    CashboxDetailView, CashboxListView, DisputesView, HandoverDetailView,
    HandoverListView, HandoverResolveView, IssueDetailView, IssueListView,
    IssueResolveView, OperationsSummaryView, QRDetailView,
    QRListView, ReportsExportView, ReportsView, SupportActionView,
    SupportDetailView, SupportListView,
)
from apps.users.views_admin import (
    AdminUserDetailView,
    AdminUserListView,
    CollectorCreateView,
    SellerCreateView,
    UserReactivateView,
    UserSetPasswordView,
    UserSuspendView,
    UserTelegramUnlinkView,
)
from apps.users.views_admin_roles import (
    RoleCatalogView,
    UserRoleListView,
    UserRoleRevokeView,
)
from apps.reports import place_assignment_views as pav
from apps.notifications.admin_api import NotificationQueueView, NotificationRetryView
from apps.reports.security_views import (
    AdminAccountListView,
    AdminSessionListView,
    AdminSessionRevokeView,
    SecurityOverviewView,
)

analytics_patterns = [
    path("analytics/overview/", av.OverviewView.as_view(), name="admin-analytics-overview"),
    path("analytics/timeseries/", av.TimeseriesView.as_view(), name="admin-analytics-timeseries"),
    path("analytics/sectors/", av.SectorPerformanceView.as_view(), name="admin-analytics-sectors"),
    path("analytics/markets/", av.MarketPerformanceView.as_view(), name="admin-analytics-markets"),
    path("analytics/attention/", av.AttentionView.as_view(), name="admin-analytics-attention"),
    path("analytics/finance-control/", av.FinanceControlView.as_view(), name="admin-analytics-finance"),
    path("analytics/reconciliation/", av.ReconciliationView.as_view(), name="admin-analytics-reconciliation"),
    path("analytics/debt/", av.DebtAnalyticsView.as_view(), name="admin-analytics-debt"),
    path("analytics/payments/", av.PaymentAnalyticsView.as_view(), name="admin-analytics-payments"),
    path("analytics/sellers/", av.SellerAnalyticsView.as_view(), name="admin-analytics-sellers"),
    path("analytics/collectors/", av.CollectorListView.as_view(), name="admin-analytics-collectors"),
    path("analytics/collectors/<uuid:public_id>/", av.CollectorDetailView.as_view(),
         name="admin-analytics-collector"),
    path("analytics/collectors/<uuid:public_id>/shops/", av.CollectorShopsView.as_view(),
         name="admin-analytics-collector-shops"),
    path("analytics/cashiers/", av.CashierListView.as_view(), name="admin-analytics-cashiers"),
    path("analytics/cashiers/<uuid:public_id>/", av.CashierDetailView.as_view(),
         name="admin-analytics-cashier"),
    path("analytics/export/<slug:kind>.csv", av.ExportView.as_view(), name="admin-analytics-export"),
    path("debtors/", av.DebtorListView.as_view(), name="admin-debtors"),
    path("daily-payments/", DailyPaymentsView.as_view(), name="admin-daily-payments"),
    path("daily-payments/report/", DailyPaymentReportView.as_view(), name="admin-daily-payment-report"),
    path("lookups/", av.LookupsView.as_view(), name="admin-lookups"),
    path("search/", av.GlobalSearchView.as_view(), name="admin-search"),
    path("notifications/", av.AdminNotificationListView.as_view(), name="admin-notifications"),
    path("notifications/read/", av.AdminNotificationReadView.as_view(), name="admin-notifications-read"),
    path("notifications/queue/", NotificationQueueView.as_view(), name="admin-notification-queue"),
    path("notifications/<uuid:public_id>/retry/", NotificationRetryView.as_view(),
         name="admin-notification-retry"),
]

# Xavfsizlik va rol boshqaruvi — alohida blok: bu yerdagi har bir marshrut
# yuqori vakolat talab qiladi va ular bir joyda turgani ko'rinib turishi kerak.
security_patterns = [
    path("roles/", RoleCatalogView.as_view(), name="admin-roles"),
    path("users/<uuid:public_id>/roles/", UserRoleListView.as_view(), name="admin-user-roles"),
    path("users/<uuid:public_id>/roles/<int:assignment_id>/revoke/",
         UserRoleRevokeView.as_view(), name="admin-user-role-revoke"),
    path("security/overview/", SecurityOverviewView.as_view(), name="admin-security-overview"),
    path("security/admins/", AdminAccountListView.as_view(), name="admin-security-admins"),
    path("sessions/", AdminSessionListView.as_view(), name="admin-sessions"),
    path("sessions/<str:jti>/revoke/", AdminSessionRevokeView.as_view(),
         name="admin-session-revoke"),
]

structure_patterns = [
    path("structure/overview/", sv.StructureOverviewView.as_view(), name="admin-structure-overview"),
    path("structure/markets/", sv.MarketCreateView.as_view(), name="admin-market-create"),
    path("structure/markets/<uuid:public_id>/", sv.MarketUpdateView.as_view(), name="admin-market-update"),
    path("structure/sectors/", sv.SectorCreateView.as_view(), name="admin-sector-create"),
    path("structure/sectors/<uuid:public_id>/", sv.SectorUpdateView.as_view(), name="admin-sector-update"),
    path("structure/places/", sv.PlaceCreateView.as_view(), name="admin-place-create"),
    path("structure/places/<uuid:public_id>/", sv.PlaceUpdateView.as_view(), name="admin-place-update"),
    path("contracts/<uuid:public_id>/", sv.ContractDetailView.as_view(), name="admin-contract-detail"),
    path("contracts/<uuid:public_id>/end/", sv.ContractEndView.as_view(), name="admin-contract-end"),
    path("contracts/<uuid:public_id>/note/", sv.ContractNoteView.as_view(), name="admin-contract-note"),
    path("contracts/<uuid:public_id>/rates/", sv.ContractRateChangeView.as_view(), name="admin-contract-rates"),
    path("contracts/<uuid:public_id>/pauses/", sv.ContractPauseView.as_view(), name="admin-contract-pauses"),
    path("contracts/<uuid:public_id>/pauses/<int:pause_id>/end/", sv.ContractPauseEndView.as_view(),
         name="admin-contract-pause-end"),
    path("rates/", sv.RateListView.as_view(), name="admin-rates"),
    path("collectors/<uuid:public_id>/assignments/", sv.CollectorAssignView.as_view(),
         name="admin-collector-assign"),
    path("collectors/<uuid:public_id>/assignments/revoke/", sv.CollectorUnassignView.as_view(),
         name="admin-collector-unassign"),
    path("cashiers/", sv.CashierCreateView.as_view(), name="admin-cashier-create"),
]

# Pattachi 360°, naqd zanjiri va topshiriq amallari.
cash_chain_patterns = [
    path("collectors/<uuid:public_id>/overview/", cc.CollectorOverviewView.as_view(), name="admin-collector-overview"),
    path("collectors/<uuid:public_id>/cash-ledger/", cc.CollectorLedgerView.as_view(), name="admin-collector-ledger"),
    path("collectors/<uuid:public_id>/cash-collected/", cc.CollectorCashCollectedView.as_view(), name="admin-collector-cash"),
    path("collectors/<uuid:public_id>/visits/", cc.CollectorVisitsView.as_view(), name="admin-collector-visits"),
    path("place-assignments/", pav.PlaceAssignmentListView.as_view(), name="admin-place-assignments"),
    path("collectors/<uuid:public_id>/places/", pav.CollectorPlacesView.as_view(), name="admin-collector-places"),
    path("collectors/<uuid:public_id>/places/revoke/", pav.CollectorPlaceRevokeView.as_view(),
         name="admin-collector-place-revoke"),
    path("collectors/<uuid:public_id>/assignments/list/", cc.CollectorAssignmentListView.as_view(), name="admin-collector-assignment-list"),
    path("handovers/<uuid:public_id>/accept/", cc.HandoverAcceptView.as_view(), name="admin-handover-accept"),
    path("handovers/<uuid:public_id>/dispute/", cc.HandoverDisputeView.as_view(), name="admin-handover-dispute"),
    path("handovers/<uuid:public_id>/cancel/", cc.HandoverCancelView.as_view(), name="admin-handover-cancel"),
    path("cash-chain/board/", cc.CashChainBoardView.as_view(), name="admin-cash-chain-board"),
    path("cash-chain/ledger/", cc.CashChainLedgerView.as_view(), name="admin-cash-chain-ledger"),
    path("users/<uuid:public_id>/audit/", cc.UserAuditView.as_view(), name="admin-user-audit"),
]

# Operatsion markaz, iz, provayder, texnik xizmat, kalendar va ommaviy tarif.
center_patterns = [
    path("sellers/<uuid:public_id>/debt-trace/", ctr.SellerDebtTraceView.as_view(), name="admin-seller-debt-trace"),
    path("contracts/<uuid:public_id>/debt-trace/", ctr.ContractDebtTraceView.as_view(), name="admin-contract-debt-trace"),
    path("work-queue/", ctr.WorkQueueView.as_view(), name="admin-work-queue"),
    path("risk/overview/", ctr.RiskOverviewView.as_view(), name="admin-risk-overview"),
    path("risk/events/<str:key>/review/", ctr.RiskReviewView.as_view(), name="admin-risk-review"),
    path("activity/", ctr.ActivityView.as_view(), name="admin-activity"),
    path("providers/overview/", ctr.ProviderOverviewView.as_view(), name="admin-provider-overview"),
    path("payments/provider-events/transactions/<int:pk>/", ctr.ProviderTransactionDetailView.as_view(),
         name="admin-provider-transaction"),
    path("maintenance/", ctr.MaintenanceView.as_view(), name="admin-maintenance"),
    path("maintenance/backup/", ctr.ManualBackupView.as_view(), name="admin-maintenance-backup"),
    path("maintenance/notes/", ctr.MaintenanceNoteView.as_view(), name="admin-maintenance-notes"),
    path("billing/calendar-exceptions/", ctr.CalendarExceptionListView.as_view(), name="admin-calendar-exceptions"),
    path("billing/calendar-exceptions/<int:pk>/remove/", ctr.CalendarExceptionRemoveView.as_view(),
         name="admin-calendar-exception-remove"),
    path("rates/bulk-change/", ctr.BulkRateChangeView.as_view(), name="admin-rates-bulk-change"),
]

urlpatterns = analytics_patterns + structure_patterns + security_patterns + cash_chain_patterns + center_patterns + [
    path("dashboard/", DashboardView.as_view(), name="admin-dashboard"),
    path("structure/", StructureView.as_view(), name="admin-structure"),
    path("audit/", AuditLogView.as_view(), name="admin-audit"),
    path("audit/meta/", AuditMetaView.as_view(), name="admin-audit-meta"),
    path("audit/export.csv", AuditExportView.as_view(), name="admin-audit-export"),
    path("operations/summary/", OperationsSummaryView.as_view(), name="admin-operations-summary"),
    path("operations/backup-health/", BackupHealthView.as_view(), name="admin-backup-health"),
    path("operations/notification-health/", NotificationHealthView.as_view(), name="admin-notification-health"),
    path("operations/system-health/", SystemHealthView.as_view(), name="admin-system-health"),
    path("qr/", QRListView.as_view(), name="admin-qr"),
    path("qr/<uuid:public_id>/", QRDetailView.as_view(), name="admin-qr-detail"),
    path("cash/", CashListView.as_view(), name="admin-cash"),
    path("cash/<uuid:public_id>/", CashDetailView.as_view(), name="admin-cash-detail"),
    path("cash/<uuid:public_id>/resolve/", CashResolveView.as_view(), name="admin-cash-resolve"),
    path("handovers/", HandoverListView.as_view(), name="admin-handovers"),
    path("handovers/<uuid:public_id>/", HandoverDetailView.as_view(), name="admin-handover-detail"),
    path("handovers/<uuid:public_id>/resolve/", HandoverResolveView.as_view(), name="admin-handover-resolve"),
    path("cashbox/", CashboxListView.as_view(), name="admin-cashbox"),
    path("cashbox/adjustments/", CashboxAdjustmentView.as_view(), name="admin-cashbox-adjustment"),
    path("cashbox/deposits/", CashboxDepositView.as_view(), name="admin-cashbox-deposit"),
    path("cashbox/<uuid:public_id>/", CashboxDetailView.as_view(), name="admin-cashbox-detail"),
    path("support/", SupportListView.as_view(), name="admin-support"),
    path("support/<uuid:public_id>/", SupportDetailView.as_view(), name="admin-support-detail"),
    path("support/<uuid:public_id>/action/", SupportActionView.as_view(), name="admin-support-action"),
    path("issues/", IssueListView.as_view(), name="admin-issues"),
    path("issues/<uuid:public_id>/", IssueDetailView.as_view(), name="admin-issue-detail"),
    path("issues/<uuid:public_id>/resolve/", IssueResolveView.as_view(), name="admin-issue-resolve"),
    path("disputes/", DisputesView.as_view(), name="admin-disputes"),
    path("reports/", ReportsView.as_view(), name="admin-reports"),
    path("reports/export.csv", ReportsExportView.as_view(), name="admin-reports-export"),
    path("market-places/", MarketPlaceListView.as_view(), name="admin-market-places"),
    path("contracts/", ContractListView.as_view(), name="admin-contracts"),

    path("users/", AdminUserListView.as_view(), name="admin-users"),
    path("users/<uuid:public_id>/", AdminUserDetailView.as_view(), name="admin-user-detail"),
    path("users/<uuid:public_id>/suspend/", UserSuspendView.as_view(), name="admin-user-suspend"),
    path("users/<uuid:public_id>/reactivate/", UserReactivateView.as_view(),
         name="admin-user-reactivate"),
    path("users/<uuid:public_id>/telegram-unlink/", UserTelegramUnlinkView.as_view(),
         name="admin-user-telegram-unlink"),
    path("users/<uuid:public_id>/set-password/", UserSetPasswordView.as_view(),
         name="admin-user-set-password"),

    path("sellers/", SellerCreateView.as_view(), name="admin-seller-create"),
    path("collectors/", CollectorCreateView.as_view(), name="admin-collector-create"),
]
