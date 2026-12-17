/**
 * Mini App autentifikatsiyasi — ikki kirish yo'li, bitta sessiya shakli.
 *
 *   Telegram ichida: initData -> backend tekshiradi -> qisqa muddatli token.
 *   Brauzerda (app.boyterak.uz/app/): telefon + parol -> o'sha token.
 *
 * Frontend rolni O'ZI aniqlamaydi va tokenga ishonib panel ochmaydi —
 * `panels` faqat NAVIGATSIYA uchun; har bir API chaqiruvida backend
 * ruxsatni qaytadan tekshiradi.
 */

import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useRef,
  useState,
  type ReactNode,
} from "react";

import { ApiError, api, setAccessToken, setUnauthorizedHandler } from "@/shared/api/client";
import type { AuthResponse } from "@/shared/api/types";
import { getInitData, getWebApp, isTelegramEnvironment } from "@/shared/telegram/webapp";

export type AuthMode = "telegram" | "browser";

type AuthState =
  | { status: "loading" }
  | { status: "authenticated"; session: AuthResponse }
  /** Brauzer: kirish oynasi. `notice` — nega qaytarildi (muddat tugadi va h.k.). */
  | { status: "login"; notice?: string }
  | { status: "error"; code: string; message: string; requestId?: string };

interface AuthActions {
  mode: AuthMode;
  /** Brauzerda telefon + parol bilan kirish. Xato bo'lsa ApiError otadi. */
  login(phone: string, password: string): Promise<void>;
  /** Telegram'da ilovani yopadi, brauzerda sessiyani tugatadi. */
  exit(): void;
}

const AuthContext = createContext<AuthState>({ status: "loading" });
const AuthActionsContext = createContext<AuthActions>({
  mode: "telegram",
  login: async () => undefined,
  exit: () => undefined,
});

export function useAuth(): AuthState {
  return useContext(AuthContext);
}

export function useAuthActions(): AuthActions {
  return useContext(AuthActionsContext);
}

export function useSession(): AuthResponse {
  const state = useAuth();
  if (state.status !== "authenticated") {
    throw new Error("useSession faqat autentifikatsiyadan keyin chaqiriladi.");
  }
  return state.session;
}

/* ------------------------------------------------ brauzer sessiyasi (tab) */

/**
 * Brauzer sessiyasi sessionStorage'da — localStorage'da EMAS.
 *
 * Xotirada qoldirilsa sahifani yangilash (pull-to-refresh) har safar parol
 * so'rardi. sessionStorage joriy tab yopilishi bilan o'chadi, token esa
 * qisqa muddatli (backend `expires_in`) va parol o'zgarsa backend uni
 * darhol rad etadi.
 */
const SESSION_KEY = "boyterak:miniapp:session";
const EXPIRY_MARGIN_MS = 30_000;

interface StoredSession {
  session: AuthResponse;
  expiresAt: number;
}

function readStoredSession(): StoredSession | null {
  try {
    const raw = window.sessionStorage.getItem(SESSION_KEY);
    if (!raw) return null;
    const stored = JSON.parse(raw) as StoredSession;
    if (!stored?.session?.access_token || stored.expiresAt - EXPIRY_MARGIN_MS <= Date.now()) {
      window.sessionStorage.removeItem(SESSION_KEY);
      return null;
    }
    return stored;
  } catch {
    return null;
  }
}

function storeSession(session: AuthResponse): StoredSession {
  const stored = { session, expiresAt: Date.now() + session.expires_in * 1000 };
  try {
    window.sessionStorage.setItem(SESSION_KEY, JSON.stringify(stored));
  } catch {
    // Saqlab bo'lmasa (yopiq rejim) — sessiya faqat xotirada yashaydi.
  }
  return stored;
}

function clearStoredSession(): void {
  try {
    window.sessionStorage.removeItem(SESSION_KEY);
  } catch {
    // e'tiborsiz
  }
}

const EXPIRED_NOTICE = "Sessiya muddati tugadi. Qaytadan kiring.";

export function AuthProvider({ children }: { children: ReactNode }) {
  // Muhit sahifa davomida o'zgarmaydi — bir marta aniqlanadi.
  const [mode] = useState<AuthMode>(() =>
    isTelegramEnvironment() ? "telegram" : "browser",
  );
  const [state, setState] = useState<AuthState>(() => {
    if (mode === "telegram") return { status: "loading" };
    const stored = readStoredSession();
    if (stored) {
      setAccessToken(stored.session.access_token);
      return { status: "authenticated", session: stored.session };
    }
    return { status: "login" };
  });
  const [expiresAt, setExpiresAt] = useState<number | null>(
    () => (mode === "browser" ? readStoredSession()?.expiresAt ?? null : null),
  );

  /**
   * Sessiya allaqachon olinganmi.
   *
   * `initData` BIR MARTALIK: backend uni takroriy ishlatishdan himoya
   * qiladi (replay). Agar biror sabab bilan ikkinchi so'rov yuborilsa
   * (React StrictMode, tarmoq qayta urinishi, ikki marta mount),
   * u 401 bilan qaytadi — lekin bizda YAROQLI token allaqachon bor.
   * Bunday holatda butun ekranni xatoga almashtirish foydalanuvchini
   * asossiz ravishda ilovadan chiqarib yuborardi.
   */
  const authenticated = useRef(false);

  // --- Telegram: initData bilan avtomatik kirish (avvalgi oqim).
  useEffect(() => {
    if (mode !== "telegram") return;
    const controller = new AbortController();

    async function authenticate() {
      try {
        const session = await api.post<AuthResponse>(
          "/auth/telegram/miniapp/",
          { init_data: getInitData() },
          controller.signal,
        );
        setAccessToken(session.access_token);
        authenticated.current = true;
        setState({ status: "authenticated", session });
      } catch (error) {
        if (controller.signal.aborted) return;
        // Yaroqli sessiya bor — takroriy urinish xatosi e'tiborsiz.
        if (authenticated.current) return;
        const apiError =
          error instanceof ApiError
            ? error
            : new ApiError("unknown", "Kutilmagan xatolik.", 0);
        setState({
          status: "error",
          code: apiError.code,
          message: apiError.message,
          requestId: apiError.requestId,
        });
      }
    }

    void authenticate();
    return () => controller.abort();
  }, [mode]);

  const endBrowserSession = useCallback((notice?: string) => {
    setAccessToken(null);
    clearStoredSession();
    setExpiresAt(null);
    setState({ status: "login", notice });
  }, []);

  // --- Brauzer: token rad etilsa yoki muddati tugasa — kirish oynasiga.
  useEffect(() => {
    if (mode !== "browser") return;
    setUnauthorizedHandler(() => endBrowserSession(EXPIRED_NOTICE));
    return () => setUnauthorizedHandler(null);
  }, [mode, endBrowserSession]);

  useEffect(() => {
    if (mode !== "browser" || expiresAt === null) return;
    const timer = window.setTimeout(
      () => endBrowserSession(EXPIRED_NOTICE),
      Math.max(0, expiresAt - EXPIRY_MARGIN_MS - Date.now()),
    );
    return () => window.clearTimeout(timer);
  }, [mode, expiresAt, endBrowserSession]);

  const login = useCallback(async (phone: string, password: string) => {
    const session = await api.post<AuthResponse>("/auth/miniapp/login/", {
      phone,
      password,
    });
    setAccessToken(session.access_token);
    setExpiresAt(storeSession(session).expiresAt);
    setState({ status: "authenticated", session });
  }, []);

  const exit = useCallback(() => {
    if (mode === "telegram") {
      getWebApp()?.close();
      return;
    }
    endBrowserSession();
  }, [mode, endBrowserSession]);

  const actions = useMemo<AuthActions>(() => ({ mode, login, exit }), [mode, login, exit]);
  const value = useMemo(() => state, [state]);
  return (
    <AuthActionsContext.Provider value={actions}>
      <AuthContext.Provider value={value}>{children}</AuthContext.Provider>
    </AuthActionsContext.Provider>
  );
}
