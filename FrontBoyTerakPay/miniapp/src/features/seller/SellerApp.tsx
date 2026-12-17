/**
 * Sotuvchi kabineti — marshrutlar va qobiq.
 *
 * Marshrutdagi tekshiruv XAVFSIZLIK CHEGARASI EMAS: har bir API so'rovida
 * backend egalikni qaytadan tekshiradi (begona shartnoma → 404).
 */

import { Navigate, Route, Routes } from "react-router-dom";

import { SellerBottomNav } from "@/features/seller/components/SellerShell";
import { SellerCalendarPage } from "@/features/seller/pages/CalendarPage";
import { SellerCashDeclarationsPage } from "@/features/seller/pages/CashDeclarationsPage";
import { SellerDebtPage } from "@/features/seller/pages/DebtPage";
import { SellerHistoryPage } from "@/features/seller/pages/HistoryPage";
import { SellerHomePage } from "@/features/seller/pages/HomePage";
import { SellerNotificationsPage } from "@/features/seller/pages/NotificationsPage";
import { SellerPaymentDetailPage } from "@/features/seller/pages/PaymentDetailPage";
import { SellerPaymentsPage } from "@/features/seller/pages/PaymentsPage";
import { SellerProfilePage } from "@/features/seller/pages/ProfilePage";
import { SellerShopPage } from "@/features/seller/pages/ShopPage";
import { SellerSupportPage } from "@/features/seller/pages/SupportPage";
import { SellerTicketPage } from "@/features/seller/pages/TicketDetailPage";
import { SellerProvider, useSeller } from "@/features/seller/SellerContext";
import { EmptyState, FullScreenLoader, RetryState } from "@/shared/ui/states";

function SellerShell() {
  const { me, loading, error, reload } = useSeller();

  if (loading && !me) return <FullScreenLoader label="Yuklanmoqda…" />;

  if (error) {
    if (error.status === 403) {
      return (
        <EmptyState title="Kabinet ochilmadi" description={error.message} icon="lock" />
      );
    }
    return (
      <RetryState
        description={error.message}
        requestId={error.requestId}
        code={error.code}
        status={error.status}
        onRetry={reload}
      />
    );
  }

  return (
    <>
      <Routes>
        <Route index element={<SellerHomePage />} />

        <Route path="payments" element={<SellerPaymentsPage />} />
        <Route path="payments/debt" element={<SellerDebtPage />} />
        <Route path="payments/calendar" element={<SellerCalendarPage />} />
        <Route path="payments/history" element={<SellerHistoryPage />} />
        <Route
          path="payments/history/:publicId"
          element={<SellerPaymentDetailPage />}
        />
        <Route
          path="payments/cash-declarations"
          element={<SellerCashDeclarationsPage />}
        />

        <Route path="shop" element={<SellerShopPage />} />

        <Route path="support" element={<SellerSupportPage />} />
        <Route path="support/:publicId" element={<SellerTicketPage />} />

        <Route path="notifications" element={<SellerNotificationsPage />} />
        <Route path="profile" element={<SellerProfilePage />} />

        <Route path="*" element={<Navigate to="/seller" replace />} />
      </Routes>
      <SellerBottomNav />
    </>
  );
}

export function SellerApp() {
  return (
    <SellerProvider>
      <SellerShell />
    </SellerProvider>
  );
}
