/**
 * Pattachi paneli — marshrutlar va qobiq.
 *
 * Marshrutdagi tekshiruv XAVFSIZLIK CHEGARASI EMAS. Har bir API so'rovida
 * backend rolni va biriktirmalarni qaytadan hisoblaydi (51-bo'lim); bu
 * yerdagi navigatsiya faqat foydalanuvchini to'g'ri ekranga olib boradi.
 */

import { useEffect } from "react";
import { Navigate, Route, Routes } from "react-router-dom";

import { CollectorProvider, useCollector } from "@/features/collector/CollectorContext";
import { CollectorBottomNav } from "@/features/collector/components/CollectorHeader";
import { CashConfirmationDetailPage } from "@/features/collector/pages/CashConfirmationDetailPage";
import { CashConfirmationsPage } from "@/features/collector/pages/CashConfirmationsPage";
import { CashboxPage } from "@/features/collector/pages/CashboxPage";
import { CollectionDetailPage } from "@/features/collector/pages/CollectionDetailPage";
import { CollectionHistoryPage } from "@/features/collector/pages/CollectionHistoryPage";
import { CollectionPage } from "@/features/collector/pages/CollectionPage";
import { DayClosePage } from "@/features/collector/pages/DayClosePage";
import { DebtorsPage } from "@/features/collector/pages/DebtorsPage";
import { HandoverDetailPage } from "@/features/collector/pages/HandoverDetailPage";
import { HomePage } from "@/features/collector/pages/HomePage";
import { IssuesPage } from "@/features/collector/pages/IssuesPage";
import { NotificationsPage } from "@/features/collector/pages/NotificationsPage";
import { PerformancePage } from "@/features/collector/pages/PerformancePage";
import { ProfilePage } from "@/features/collector/pages/ProfilePage";
import { RoutePage } from "@/features/collector/pages/RoutePage";
import { ShopDetailPage } from "@/features/collector/pages/ShopDetailPage";
import { ShopsPage } from "@/features/collector/pages/ShopsPage";
import { EmptyState, FullScreenLoader, RetryState } from "@/shared/ui/states";

function CollectorShell() {
  const { me, loading, error, reload } = useCollector();

  if (loading && !me) return <FullScreenLoader label="Yuklanmoqda…" />;

  if (error) {
    // 403 — rol yoki biriktirma bekor qilingan. Bu tarmoq xatosi emas,
    // shuning uchun «qayta urinish» o'rniga aniq sabab ko'rsatiladi.
    if (error.status === 403) {
      return (
        <EmptyState
          title="Panel ochilmadi"
          description={error.message}
          icon="lock"
        />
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

  if (me && me.sectors.length === 0) {
    return (
      <EmptyState
        title="Faol biriktirma yo'q"
        description="Sizga hali hech qanday sektor biriktirilmagan. Ma'muriyatga murojaat qiling."
        icon="inbox"
      />
    );
  }

  return (
    <>
      <Routes>
        <Route index element={<HomePage />} />

        <Route path="shops" element={<ShopsPage />} />
        <Route path="shops/:publicId" element={<ShopDetailPage />} />
        <Route path="debtors" element={<DebtorsPage />} />
        <Route path="route" element={<RoutePage />} />

        <Route path="collection" element={<CollectionPage />} />
        <Route path="collection/history" element={<CollectionHistoryPage />} />
        <Route path="collection/:publicId" element={<CollectionDetailPage />} />
        <Route path="cash-confirmations" element={<CashConfirmationsPage />} />
        <Route path="cash-confirmations/:publicId" element={<CashConfirmationDetailPage />} />

        <Route path="cashbox" element={<CashboxPage />} />
        <Route path="cashbox/:publicId" element={<HandoverDetailPage />} />

        <Route path="issues" element={<IssuesPage />} />
        <Route path="notifications" element={<NotificationsPage />} />
        <Route path="day-close" element={<DayClosePage />} />

        <Route path="profile" element={<ProfilePage />} />
        <Route path="profile/performance" element={<PerformancePage />} />

        <Route path="*" element={<Navigate to="/collector" replace />} />
      </Routes>
      <CollectorBottomNav />
    </>
  );
}

export function CollectorApp() {
  // Pattachi token qatlami (collector.css → `html.collector-app`): sotuvchi
  // paneli bilan bir xil zumrad aksent va karta soyalari. `html` darajasida,
  // chunki varaqlar (Sheet) va toast `body`ga portal qilinadi.
  useEffect(() => {
    const root = document.documentElement;
    root.classList.add("collector-app");
    return () => root.classList.remove("collector-app");
  }, []);

  return (
    <CollectorProvider>
      <CollectorShell />
    </CollectorProvider>
  );
}
