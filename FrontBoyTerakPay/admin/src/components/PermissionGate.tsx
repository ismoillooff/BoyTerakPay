/**
 * Ruxsatga bog'liq ko'rinish.
 *
 * DIQQAT: bu XAVFSIZLIK CHEGARASI EMAS — faqat UX. Ishlamaydigan tugma
 * ko'rsatilmasin, xolos. Haqiqiy cheklov backendda: har so'rovda rol
 * bazadan qayta hisoblanadi (`core/authentication.py`).
 */

import type { ReactNode } from "react";

import { useAuth } from "@/features/auth/AuthProvider";

export function PermissionGate({
  permission,
  anyOf,
  role,
  fallback = null,
  children,
}: {
  /** Bitta ruxsat. */
  permission?: string;
  /** Ro'yxatdagi kamida bittasi yetarli. */
  anyOf?: string[];
  /** Ro'yxatdagi kamida bitta rol. */
  role?: string[];
  fallback?: ReactNode;
  children: ReactNode;
}) {
  const { can, hasRole } = useAuth();
  const okPermission = permission ? can(permission) : true;
  const okAny = anyOf?.length ? anyOf.some((value) => can(value)) : true;
  const okRole = role?.length ? hasRole(...role) : true;
  if (!okPermission || !okAny || !okRole) return <>{fallback}</>;
  return <>{children}</>;
}

/** Imperativ variant — hook sifatida (shart ichida ishlatish uchun). */
export function usePermissions() {
  const { can, hasRole, session } = useAuth();
  return { can, hasRole, permissions: session?.permissions ?? [], roles: session?.roles ?? [] };
}
