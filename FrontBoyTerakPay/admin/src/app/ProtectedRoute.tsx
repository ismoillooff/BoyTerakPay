/**
 * Himoyalangan marshrut.
 *
 * Kirmagan foydalanuvchi `/login` ga yuboriladi va qaytib kelish uchun
 * joriy manzil eslab qolinadi.
 *
 * DIQQAT: bu XAVFSIZLIK CHEGARASI EMAS — u foydalanuvchini to'g'ri joyga
 * olib boradi. Haqiqiy cheklov backendda: har bir so'rovda rol va ruxsat
 * bazadan qayta hisoblanadi.
 */

import type { ReactNode } from "react";
import { Navigate, useLocation } from "react-router-dom";

import { useAuth } from "@/features/auth/AuthProvider";
import { ErrorState } from "@/components/ui";

export function ProtectedRoute({
  children,
  permission,
}: {
  children: ReactNode;
  permission?: string;
}) {
  const { status, can } = useAuth();
  const location = useLocation();

  if (status === "loading") return <Splash />;

  if (status === "anonymous") {
    return <Navigate to="/login" state={{ from: location.pathname }} replace />;
  }

  if (permission && !can(permission)) {
    return (
      <ErrorState
        title="Ruxsat yo'q"
        description="Bu bo'limni ko'rish uchun sizda yetarli huquq yo'q. Kerak bo'lsa administratorga murojaat qiling."
      />
    );
  }

  return <>{children}</>;
}

export function Splash() {
  return (
    <div className="flex min-h-screen items-center justify-center">
      <div className="h-8 w-8 animate-spin rounded-full border-2 border-[var(--color-line)] border-t-[var(--color-brand)]" />
    </div>
  );
}
