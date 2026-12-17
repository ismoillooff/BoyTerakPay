/**
 * Yagona API mijozi.
 *
 * Barcha so'rovlar shu yerdan o'tadi — bazaviy manzil, token, xato
 * ishlovi va qayta urinish bir joyda.
 *
 * Token strategiyasi:
 *   access  — FAQAT xotirada (qisqa muddat);
 *   refresh — localStorage'da, sahifa yangilanganda sessiya yo'qolmasin.
 *
 * Nima uchun refresh localStorage'da: httpOnly cookie xavfsizroq, lekin u
 * CSRF himoyasi va cookie'ga bog'lanishni talab qiladi. Bu yerdagi
 * muvozanat — qisqa access TTL + SERVER TOMONDA bekor qilish
 * (`AdminSession` modeli). Xodim ketganda sessiya darhol o'ladi.
 */

const BASE_URL = (import.meta.env.VITE_API_BASE_URL ?? "/api/v1").replace(/\/$/, "");
const REFRESH_KEY = "boyterakpay.admin.refresh";

export type ErrorKind =
  | "unauthorized"
  | "forbidden"
  | "not_found"
  | "validation"
  | "rate_limited"
  | "server"
  | "network";

export class ApiError extends Error {
  constructor(
    public readonly code: string,
    message: string,
    public readonly status: number,
    public readonly requestId?: string,
    public readonly details?: unknown,
  ) {
    super(message);
    this.name = "ApiError";
  }

  /** Xato turini bitta joyda aniqlaymiz — UI shunga qarab javob beradi. */
  get kind(): ErrorKind {
    if (this.status === 0) return "network";
    if (this.status === 401) return "unauthorized";
    if (this.status === 403) return "forbidden";
    if (this.status === 404) return "not_found";
    if (this.status === 400 || this.status === 409 || this.status === 422)
      return "validation";
    if (this.status === 429) return "rate_limited";
    return "server";
  }

  /** Foydalanuvchiga ko'rsatiladigan matn — texnik tafsilotsiz. */
  get friendlyMessage(): string {
    switch (this.kind) {
      case "network":
        return "Server bilan aloqa yo'q. Internetni tekshiring.";
      case "unauthorized":
        return "Sessiya tugadi. Qaytadan kiring.";
      case "forbidden":
        return "Bu bo'lim uchun ruxsatingiz yo'q.";
      case "not_found":
        return "So'ralgan ma'lumot topilmadi.";
      case "rate_limited":
        return "Juda ko'p urinish. Bir necha daqiqadan so'ng qayta urining.";
      case "server":
        return "Serverda kutilmagan xatolik. Administratorga murojaat qiling.";
      default:
        return this.message;
    }
  }
}

let accessToken: string | null = null;
let onSessionLost: (() => void) | null = null;

export const tokens = {
  setAccess(token: string | null) {
    accessToken = token;
  },
  setRefresh(token: string | null) {
    try {
      if (token) localStorage.setItem(REFRESH_KEY, token);
      else localStorage.removeItem(REFRESH_KEY);
    } catch {
      // Shaxsiy oyna yoki bloklangan saqlash — sessiya faqat shu sahifada.
    }
  },
  getRefresh(): string | null {
    try {
      return localStorage.getItem(REFRESH_KEY);
    } catch {
      return null;
    }
  },
  clear() {
    accessToken = null;
    this.setRefresh(null);
  },
};

export function onUnauthorized(handler: (() => void) | null): void {
  onSessionLost = handler;
}

interface RequestOptions {
  method?: string;
  body?: unknown;
  signal?: AbortSignal;
}

async function raw<T>(path: string, options: RequestOptions = {}): Promise<T> {
  const headers: Record<string, string> = { Accept: "application/json" };
  if (options.body !== undefined) headers["Content-Type"] = "application/json";
  if (accessToken) headers.Authorization = `Bearer ${accessToken}`;

  let response: Response;
  try {
    response = await fetch(`${BASE_URL}${path}`, {
      method: options.method ?? "GET",
      headers,
      body: options.body === undefined ? undefined : JSON.stringify(options.body),
      signal: options.signal,
    });
  } catch (cause) {
    throw new ApiError("network_error", "Aloqa yo'q.", 0, undefined, cause);
  }

  if (response.status === 204) return undefined as T;

  let payload: unknown = null;
  try {
    payload = await response.json();
  } catch {
    payload = null;
  }

  if (!response.ok) {
    const error = (payload as { error?: Record<string, unknown> })?.error ?? {};
    throw new ApiError(
      String(error.code ?? "error"),
      String(error.message ?? "Xatolik yuz berdi."),
      response.status,
      error.request_id as string | undefined,
      error.details,
    );
  }
  return payload as T;
}

// Parallel so'rovlar bitta yangilashni kutadi — token poygasi bo'lmasin.
let refreshInFlight: Promise<boolean> | null = null;

async function refreshAccess(): Promise<boolean> {
  const refresh = tokens.getRefresh();
  if (!refresh) return false;

  if (!refreshInFlight) {
    refreshInFlight = raw<{ access_token: string }>("/auth/admin/refresh/", {
      method: "POST",
      body: { refresh_token: refresh },
    })
      .then((data) => {
        tokens.setAccess(data.access_token);
        return true;
      })
      .catch(() => {
        tokens.clear();
        return false;
      })
      .finally(() => {
        refreshInFlight = null;
      });
  }
  return refreshInFlight;
}

async function request<T>(path: string, options: RequestOptions = {}): Promise<T> {
  try {
    return await raw<T>(path, options);
  } catch (error) {
    const needsRefresh =
      error instanceof ApiError &&
      error.status === 401 &&
      !path.startsWith("/auth/admin/");

    if (!needsRefresh) throw error;

    if (await refreshAccess()) return raw<T>(path, options);

    onSessionLost?.();
    throw error;
  }
}

export const api = {
  get: <T>(path: string, signal?: AbortSignal) => request<T>(path, { signal }),
  post: <T>(path: string, body?: unknown, signal?: AbortSignal) =>
    request<T>(path, { method: "POST", body, signal }),
  patch: <T>(path: string, body?: unknown, signal?: AbortSignal) =>
    request<T>(path, { method: "PATCH", body, signal }),
  download: async (path: string, filename: string) => {
    const response = await fetch(`${BASE_URL}${path}`, {
      headers: accessToken ? { Authorization: `Bearer ${accessToken}` } : {},
    });
    if (!response.ok) {
      throw new ApiError("download_failed", "Eksport yuklanmadi.", response.status);
    }
    const href = URL.createObjectURL(await response.blob());
    const anchor = document.createElement("a");
    anchor.href = href;
    anchor.download = filename;
    anchor.click();
    URL.revokeObjectURL(href);
  },
};

/** Query string — bo'sh qiymatlar tashlab yuboriladi. */
export function qs(
  params: Record<string, string | number | undefined | null>,
): string {
  const search = new URLSearchParams();
  for (const [key, value] of Object.entries(params)) {
    if (value !== undefined && value !== null && value !== "") {
      search.set(key, String(value));
    }
  }
  const text = search.toString();
  return text ? `?${text}` : "";
}
