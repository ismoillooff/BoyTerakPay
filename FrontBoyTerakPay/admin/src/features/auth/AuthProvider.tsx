/**
 * Admin sessiyasi.
 *
 * Ruxsatlar backenddan olinadi va faqat NAVIGATSIYA uchun ishlatiladi —
 * haqiqiy tekshiruv har bir so'rovda serverda bajariladi.
 */

import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useState,
  type ReactNode,
} from "react";

import { ApiError, api, onUnauthorized, tokens } from "@/lib/api";
import type { Session } from "@/lib/types";

interface AuthValue {
  status: "loading" | "anonymous" | "authenticated";
  session: Session | null;
  login: (login: string, password: string) => Promise<void>;
  logout: () => Promise<void>;
  can: (permission: string) => boolean;
  hasRole: (...roles: string[]) => boolean;
}

const AuthContext = createContext<AuthValue | null>(null);

export function useAuth(): AuthValue {
  const value = useContext(AuthContext);
  if (!value) throw new Error("useAuth AuthProvider ichida chaqirilishi kerak");
  return value;
}

export function AuthProvider({ children }: { children: ReactNode }) {
  const [status, setStatus] = useState<AuthValue["status"]>("loading");
  const [session, setSession] = useState<Session | null>(null);

  const clear = useCallback(() => {
    tokens.clear();
    setSession(null);
    setStatus("anonymous");
  }, []);

  useEffect(() => {
    onUnauthorized(clear);

    async function restore() {
      const refresh = tokens.getRefresh();
      if (!refresh) {
        setStatus("anonymous");
        return;
      }
      try {
        const restored = await api.post<Session>("/auth/admin/refresh/", {
          refresh_token: refresh,
        });
        tokens.setAccess(restored.access_token);
        setSession(restored);
        setStatus("authenticated");
      } catch {
        clear();
      }
    }
    void restore();
    return () => onUnauthorized(null);
  }, [clear]);

  const login = useCallback(async (loginId: string, password: string) => {
    const result = await api.post<Session>("/auth/admin/login/", {
      login: loginId,
      password,
    });
    tokens.setAccess(result.access_token);
    if (result.refresh_token) tokens.setRefresh(result.refresh_token);
    setSession(result);
    setStatus("authenticated");
  }, []);

  const logout = useCallback(async () => {
    const refresh = tokens.getRefresh();
    if (refresh) {
      // Serverda sessiyani yopamiz. Tarmoq xatosi chiqishga to'sqinlik
      // qilmasin — mahalliy holat baribir tozalanadi.
      try {
        await api.post("/auth/admin/logout/", { refresh_token: refresh });
      } catch (error) {
        if (!(error instanceof ApiError)) throw error;
      }
    }
    clear();
  }, [clear]);

  const can = useCallback(
    (permission: string) => session?.permissions.includes(permission) ?? false,
    [session],
  );

  const hasRole = useCallback(
    (...roles: string[]) => roles.some((role) => session?.roles.includes(role)),
    [session],
  );

  const value = useMemo<AuthValue>(
    () => ({ status, session, login, logout, can, hasRole }),
    [status, session, login, logout, can, hasRole],
  );

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}
