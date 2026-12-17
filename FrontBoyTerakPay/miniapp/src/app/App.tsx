/**
 * Marshrutlash va panel darvozasi.
 *
 * DIQQAT: bu yerdagi tekshiruv XAVFSIZLIK CHEGARASI EMAS — u faqat
 * foydalanuvchini to'g'ri ekranga olib boradi. Haqiqiy ruxsat har bir API
 * so'rovida backendda qayta hisoblanadi (24, 29, 96-bo'limlar).
 */

import { Navigate, Route, Routes, useLocation } from "react-router-dom";

import { useAuth, useSession } from "@/features/auth/AuthProvider";
import { LoginPage } from "@/features/auth/LoginPage";
import { CashierApp } from "@/features/cashier/CashierApp";
import { CollectorApp } from "@/features/collector/CollectorApp";
import { SellerApp } from "@/features/seller/SellerApp";
import type { Panel } from "@/shared/api/types";
import { ErrorBoundary } from "@/shared/ui/ErrorBoundary";
import { ErrorState, FullScreenLoader } from "@/shared/ui/states";
import { Toaster } from "@/shared/ui/toast";

const ERROR_TITLES: Record<string, string> = {
  authentication_failed: "Hisob tasdiqlanmadi",
  init_data_invalid: "Sessiya tasdiqlanmadi",
  permission_denied: "Ruxsat yo'q",
  network_error: "Aloqa yo'q",
  rate_limited: "Juda ko'p urinish",
};

function PanelGuard({ panel, children }: { panel: Panel; children: JSX.Element }) {
  const session = useSession();
  const { pathname } = useLocation();
  if (!session.panels.includes(panel)) {
    return <Navigate to="/" replace />;
  }
  // To'siq ichkarida: render xatosi oq ekran emas, o'qiladigan holat bo'lsin.
  return <ErrorBoundary resetKey={pathname}>{children}</ErrorBoundary>;
}

function PanelIndex() {
  const session = useSession();
  const [first] = session.panels;
  if (!first) {
    return (
      <ErrorState
        title="Faol rol yo'q"
        description="Sizga hali hech qanday vazifa biriktirilmagan. Ma'muriyatga murojaat qiling."
      />
    );
  }
  return <Navigate to={`/${first}`} replace />;
}

export function App() {
  const auth = useAuth();

  if (auth.status === "loading") {
    return <FullScreenLoader label="Tekshirilmoqda…" />;
  }

  // Brauzerda (Telegram'siz) ochilgan: telefon + parol bilan kirish.
  if (auth.status === "login") {
    return <LoginPage notice={auth.notice} />;
  }

  if (auth.status === "error") {
    return (
      <ErrorState
        title={ERROR_TITLES[auth.code] ?? "Xatolik yuz berdi"}
        description={auth.message}
        requestId={auth.requestId}
      />
    );
  }

  return (
    <>
    <Toaster />
    <Routes>
      <Route path="/" element={<PanelIndex />} />
      <Route
        path="/seller/*"
        element={
          <PanelGuard panel="seller">
            <SellerApp />
          </PanelGuard>
        }
      />
      <Route
        path="/collector/*"
        element={
          <PanelGuard panel="collector">
            <CollectorApp />
          </PanelGuard>
        }
      />
      <Route
        path="/cashier/*"
        element={
          <PanelGuard panel="cashier">
            <CashierApp />
          </PanelGuard>
        }
      />
      <Route path="*" element={<Navigate to="/" replace />} />
    </Routes>
    </>
  );
}
