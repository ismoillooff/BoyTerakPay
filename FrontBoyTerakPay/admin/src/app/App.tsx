import { lazy, Suspense } from "react";
import type { ComponentType, LazyExoticComponent } from "react";
import { Navigate, Route, Routes, useLocation } from "react-router-dom";

import { Layout } from "@/app/Layout";
import { ProtectedRoute, Splash } from "@/app/ProtectedRoute";
import { ErrorBoundary } from "@/components/ErrorBoundary";
import { TableSkeleton } from "@/components/ui";
import { useAuth } from "@/features/auth/AuthProvider";
import { LoginPage } from "@/features/auth/LoginPage";
import { DashboardPage } from "@/features/dashboard/DashboardPage";

// Bo'limlar alohida chunk'larda — dashboard tez ochilsin.
function page<T extends Record<string, ComponentType<never>>>(
  loader: () => Promise<T>,
  name: keyof T,
): LazyExoticComponent<ComponentType<Record<string, unknown>>> {
  return lazy(() => loader().then((m) => ({ default: m[name] as unknown as ComponentType<Record<string, unknown>> })));
}

// ---------------------------------------------------------------- modullar
const analytics = () => import("@/features/analytics/AnalyticsPage");
const people = () => import("@/features/people/PeoplePages");
const userDetail = () => import("@/features/people/UserDetailPage");
const createSeller = () => import("@/features/people/CreateSellerPage");
const createCollector = () => import("@/features/people/CreateCollectorPage");
const collectors = () => import("@/features/collectors/CollectorPages");
const collector360 = () => import("@/features/collectors/Collector360");
const cashiers = () => import("@/features/cashiers/CashierPages");
const structure = () => import("@/features/structure/StructurePages");
const markets = () => import("@/features/structure/MarketPages");
const billing = () => import("@/features/billing/BillingPages");
const payments = () => import("@/features/payments/PaymentPages");
const dailyPayments = () => import("@/features/payments/DailyPaymentsPage");
const operations = () => import("@/features/operations/OperationsPages");
const finance = () => import("@/features/finance/FinancePages");
const service = () => import("@/features/service/ServicePages");
const security = () => import("@/features/security/SecurityPages");
const audit = () => import("@/features/audit/AuditPage");
const settings = () => import("@/features/settings/SettingsPage");
const center = () => import("@/features/center/CenterPages");
const cashChain = () => import("@/features/center/CashChainPage");
const system = () => import("@/features/system/SystemPages");

// Umumiy
const AnalyticsPage = page(analytics, "AnalyticsPage");
const WorkQueuePage = page(center, "WorkQueuePage");
const RiskPage = page(center, "RiskPage");
const ActivityPage = page(center, "ActivityPage");
// Odamlar
const AllUsersPage = page(people, "AllUsersPage");
const SellersPage = page(people, "SellersPage");
const UserDetailPage = page(userDetail, "UserDetailPage");
const Seller360Page = page(userDetail, "Seller360Page");
const CreateSellerPage = page(createSeller, "CreateSellerPage");
const CreateCollectorPage = page(createCollector, "CreateCollectorPage");
const CollectorsPage = page(collectors, "CollectorsPage");
const Collector360Page = page(collector360, "Collector360Page");
const CashiersPage = page(cashiers, "CashiersPage");
const CreateCashierPage = page(cashiers, "CreateCashierPage");
const Cashier360Page = page(cashiers, "Cashier360Page");
const RolesPage = page(security, "RolesPage");
// Bozor tuzilmasi
const MarketsPage = page(markets, "MarketsPage");
const SectorsPage = page(markets, "SectorsPage");
const PlacesPage = page(structure, "PlacesPage");
const ContractsPage = page(structure, "ContractsPage");
const ContractDetailPage = page(structure, "ContractDetailPage");
const RatesPage = page(structure, "RatesPage");
// Hisob va to'lov
const BillingRunsPage = page(billing, "BillingRunsPage");
const ChargesPage = page(billing, "ChargesPage");
const PaymentDetailPage = page(payments, "PaymentDetailPage");
const DailyPaymentsPage = page(dailyPayments, "DailyPaymentsPage");
const ProviderEventsPage = page(payments, "ProviderEventsPage");
const OperationsListPage = page(operations, "OperationsListPage");
const OperationDetailPage = page(operations, "OperationDetailPage");
// Naqd va moliya
const DisputesPage = page(operations, "DisputesPage");
const ReconciliationPage = page(finance, "ReconciliationPage");
const FinanceControlPage = page(finance, "FinanceControlPage");
const DebtorsPage = page(finance, "DebtorsPage");
const ReportsPage = page(operations, "ReportsPage");
// Xizmat, xavfsizlik, tizim
const NotificationsPage = page(service, "NotificationsPage");
const SecurityPage = page(security, "SecurityPage");
const SessionsPage = page(security, "SessionsPage");
const AuditPage = page(audit, "AuditPage");
const SettingsPage = page(settings, "SettingsPage");
const MaintenancePage = page(system, "MaintenancePage");
const ProvidersPage = page(system, "ProvidersPage");
const CalendarExceptionsPage = page(system, "CalendarExceptionsPage");
const CashChainPage = page(cashChain, "CashChainPage");

// Kassir paneli (/kassir) — alohida layout va chunk.
const kassirLayout = () => import("@/features/kassir/KassirLayout");
const kassirDashboard = () => import("@/features/kassir/DashboardPage");
const kassirHandovers = () => import("@/features/kassir/HandoverPages");
const kassirCashbox = () => import("@/features/kassir/CashboxPages");
const kassirPeople = () => import("@/features/kassir/PeoplePages");
const kassirAccount = () => import("@/features/kassir/AccountPages");
const KassirLayout = page(kassirLayout, "KassirLayout");
const KassirDashboardPage = page(kassirDashboard, "KassirDashboardPage");
const KassirHandoversPage = page(kassirHandovers, "KassirHandoversPage");
const KassirHandoverDetailPage = page(kassirHandovers, "KassirHandoverDetailPage");
const KassirCashboxPage = page(kassirCashbox, "KassirCashboxPage");
const KassirBankDepositsPage = page(kassirCashbox, "KassirBankDepositsPage");
const KassirCollectorsPage = page(kassirPeople, "KassirCollectorsPage");
const KassirDisputesPage = page(kassirPeople, "KassirDisputesPage");
const KassirDayClosePage = page(kassirAccount, "KassirDayClosePage");
const KassirNotificationsPage = page(kassirAccount, "KassirNotificationsPage");
const KassirProfilePage = page(kassirAccount, "KassirProfilePage");

/**
 * Har bir bo'lim: lazy chunk uchun `Suspense` + render xatosi uchun to'siq.
 * To'siq shu yerda, chunki qobiq (yon menyu, sarlavha) tirik qolishi kerak —
 * bitta bo'limdagi xato butun panelni oq ekranga aylantirmasin.
 */
function Deferred({ children }: { children: JSX.Element }) {
  const { pathname } = useLocation();
  return (
    <ErrorBoundary resetKey={pathname}>
      <Suspense fallback={<div className="rounded-[var(--radius-card)] border border-[var(--color-line)] bg-[var(--color-surface)]"><TableSkeleton rows={6} /></div>}>
        {children}
      </Suspense>
    </ErrorBoundary>
  );
}

/** Himoyalangan sahifa — ruxsat UX uchun; haqiqiy cheklov backendda. */
function Guarded({ element, permission }: { element: JSX.Element; permission?: string }) {
  return (
    <ProtectedRoute permission={permission}>
      <Deferred>{element}</Deferred>
    </ProtectedRoute>
  );
}

/** Umumiy ro'yxat + tafsilot komponentida ishlaydigan operatsion bo'limlar. */
type OpsKind = "qr" | "cash" | "handovers" | "cashbox" | "support" | "issues";

const OPS_PERMISSIONS: Record<OpsKind, string> = {
  qr: "payment.view",
  cash: "payment.view",
  handovers: "cashbox.view",
  cashbox: "cashbox.view",
  support: "report.view",
  issues: "report.view",
};

export function App() {
  const { status } = useAuth();

  if (status === "loading") return <Splash />;

  return (
    <Routes>
      <Route path="/login" element={<LoginPage />} />

      {/* Kassir paneli — o'z layouti; rol tekshiruvi KassirLayout ichida */}
      <Route
        path="/kassir"
        element={
          <ProtectedRoute>
            <Suspense fallback={<Splash />}>
              <KassirLayout />
            </Suspense>
          </ProtectedRoute>
        }
      >
        <Route index element={<Deferred><KassirDashboardPage /></Deferred>} />
        <Route path="handovers" element={<Deferred><KassirHandoversPage /></Deferred>} />
        <Route path="handovers/:id" element={<Deferred><KassirHandoverDetailPage /></Deferred>} />
        <Route path="cashbox" element={<Deferred><KassirCashboxPage /></Deferred>} />
        <Route path="bank-deposits" element={<Deferred><KassirBankDepositsPage /></Deferred>} />
        <Route path="collectors" element={<Deferred><KassirCollectorsPage /></Deferred>} />
        <Route path="disputes" element={<Deferred><KassirDisputesPage /></Deferred>} />
        <Route path="day-close" element={<Deferred><KassirDayClosePage /></Deferred>} />
        <Route path="notifications" element={<Deferred><KassirNotificationsPage /></Deferred>} />
        <Route path="profile" element={<Deferred><KassirProfilePage /></Deferred>} />
        <Route path="*" element={<Navigate to="/kassir" replace />} />
      </Route>

      <Route
        element={
          <ProtectedRoute>
            <Layout />
          </ProtectedRoute>
        }
      >
        {/* Umumiy */}
        <Route path="/" element={<Guarded element={<DashboardPage />} permission="report.view" />} />
        <Route path="/analytics" element={<Guarded element={<AnalyticsPage />} permission="report.view" />} />
        <Route path="/work-queue" element={<Guarded element={<WorkQueuePage />} permission="report.view" />} />
        <Route path="/risk" element={<Guarded element={<RiskPage />} permission="report.view" />} />
        <Route path="/activity" element={<Guarded element={<ActivityPage />} permission="report.view" />} />

        {/* Odamlar */}
        <Route path="/users" element={<Guarded element={<AllUsersPage />} permission="user.view" />} />
        <Route path="/users/:id" element={<Guarded element={<UserDetailPage />} permission="user.view" />} />
        <Route path="/sellers" element={<Guarded element={<SellersPage />} permission="user.view" />} />
        <Route path="/sellers/new" element={<Guarded element={<CreateSellerPage />} permission="user.create" />} />
        <Route path="/sellers/:id" element={<Guarded element={<Seller360Page />} permission="user.view" />} />
        <Route path="/collectors" element={<Guarded element={<CollectorsPage />} permission="report.view" />} />
        <Route path="/collectors/new" element={<Guarded element={<CreateCollectorPage />} permission="user.create" />} />
        <Route path="/collectors/:id" element={<Guarded element={<Collector360Page />} permission="report.view" />} />
        <Route path="/cashiers" element={<Guarded element={<CashiersPage />} permission="cashbox.view" />} />
        <Route path="/cashiers/new" element={<Guarded element={<CreateCashierPage />} permission="user.create" />} />
        <Route path="/cashiers/:id" element={<Guarded element={<Cashier360Page />} permission="cashbox.view" />} />
        <Route path="/roles" element={<Guarded element={<RolesPage />} permission="user.view" />} />

        {/* Bozor tuzilmasi */}
        <Route path="/markets" element={<Guarded element={<MarketsPage />} permission="structure.view" />} />
        <Route path="/sectors" element={<Guarded element={<SectorsPage />} permission="structure.view" />} />
        <Route path="/places" element={<Guarded element={<PlacesPage />} permission="structure.view" />} />
        <Route path="/contracts" element={<Guarded element={<ContractsPage />} permission="structure.view" />} />
        <Route path="/contracts/:id" element={<Guarded element={<ContractDetailPage />} permission="structure.view" />} />
        <Route path="/rates" element={<Guarded element={<RatesPage />} permission="billing.view" />} />
        <Route path="/calendar" element={<Guarded element={<CalendarExceptionsPage />} permission="billing.view" />} />

        {/* Hisob va to'lov */}
        <Route path="/billing" element={<Guarded element={<BillingRunsPage />} permission="billing.health_view" />} />
        <Route path="/charges" element={<Guarded element={<ChargesPage />} permission="billing.view" />} />
        <Route path="/daily-payments" element={<Guarded element={<DailyPaymentsPage />} permission="billing.view" />} />
        <Route path="/payments" element={<Guarded element={<OperationsListPage kind="payments" />} permission="payment.view" />} />
        <Route path="/payments/:id" element={<Guarded element={<PaymentDetailPage />} permission="payment.view" />} />
        <Route path="/providers" element={<Guarded element={<ProvidersPage />} permission="payment.view" />} />
        <Route path="/provider-transactions" element={<Guarded element={<ProviderEventsPage />} permission="payment.view" />} />
        {(Object.keys(OPS_PERMISSIONS) as OpsKind[]).map((kind) => [
          <Route key={kind} path={`/${kind}`} element={<Guarded permission={OPS_PERMISSIONS[kind]} element={<OperationsListPage kind={kind} />} />} />,
          <Route key={`${kind}-detail`} path={`/${kind}/:id`} element={<Guarded permission={OPS_PERMISSIONS[kind]} element={<OperationDetailPage kind={kind} />} />} />,
        ])}

        {/* Naqd nazorati va moliya */}
        <Route path="/cash-chain" element={<Guarded element={<CashChainPage />} permission="cashbox.view" />} />
        <Route path="/reconciliation" element={<Guarded element={<ReconciliationPage />} permission="payment.view" />} />
        <Route path="/disputes" element={<Guarded element={<DisputesPage />} permission="report.view" />} />
        <Route path="/finance" element={<Guarded element={<FinanceControlPage />} permission="payment.view" />} />
        <Route path="/debtors" element={<Guarded element={<DebtorsPage />} permission="billing.view" />} />
        <Route path="/reports" element={<Guarded element={<ReportsPage />} permission="report.view" />} />

        {/* Xizmat */}
        <Route path="/notifications" element={<Guarded element={<NotificationsPage />} />} />

        {/* Xavfsizlik */}
        <Route path="/security" element={<Guarded element={<SecurityPage />} permission="audit.view" />} />
        <Route path="/sessions" element={<Guarded element={<SessionsPage />} permission="audit.view" />} />
        <Route path="/audit" element={<Guarded element={<AuditPage />} permission="audit.view" />} />

        {/* Tizim */}
        <Route path="/settings" element={<Guarded element={<SettingsPage />} permission="billing.health_view" />} />
        <Route path="/maintenance" element={<Guarded element={<MaintenancePage />} permission="billing.health_view" />} />

        <Route path="*" element={<Navigate to="/" replace />} />
      </Route>
    </Routes>
  );
}
