/**
 * Backend API mijozi.
 *
 * Qoidalar:
 *  - Token localStorage'da SAQLANMAYDI. Telegram ichida u har ochilganda
 *    initData orqali qaytadan olinadi; brauzerda (parol bilan kirish) faqat
 *    joriy tab uchun sessionStorage'da turadi — `features/auth/AuthProvider`.
 *  - Backend xatosi doim {error:{code,message,details,request_id}} shaklida.
 */

// Sukut qiymat SAME-ORIGIN. localhost fallback ataylab YO'Q: env qiymati
// yo'qolsa production bundle jimgina dev mashinaga qarab qolardi va buni
// faqat foydalanuvchi xatosi orqali bilardik.
const BASE_URL = (import.meta.env.VITE_API_BASE_URL ?? "/api/v1").replace(
  /\/$/,
  "",
);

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
}

let accessToken: string | null = null;
let onUnauthorized: (() => void) | null = null;

export function setAccessToken(token: string | null): void {
  accessToken = token;
}

/**
 * Token bilan yuborilgan so'rov 401 olsa chaqiriladi (muddati tugagan yoki
 * parol o'zgartirilgan). Brauzer rejimida AuthProvider kirish oynasiga
 * qaytaradi; Telegram rejimida o'rnatilmaydi.
 */
export function setUnauthorizedHandler(handler: (() => void) | null): void {
  onUnauthorized = handler;
}

export function hasAccessToken(): boolean {
  return accessToken !== null;
}

async function request<T>(
  path: string,
  options: { method?: string; body?: unknown; signal?: AbortSignal } = {},
): Promise<T> {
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
    // Tarmoq uzilishi — offline holatini ko'rsatish uchun alohida kod.
    throw new ApiError("network_error", "Internet aloqasi yo'q.", 0, undefined, cause);
  }

  if (response.status === 204) return undefined as T;

  let payload: unknown = null;
  try {
    payload = await response.json();
  } catch {
    payload = null;
  }

  if (!response.ok) {
    if (response.status === 401 && accessToken && onUnauthorized) {
      onUnauthorized();
    }
    const error = (payload as { error?: Record<string, unknown> })?.error;

    // Standart konvert kelgan bo'lsa — backend gapirgan xabarni ko'rsatamiz.
    if (error && (error.code || error.message)) {
      throw new ApiError(
        String(error.code ?? "error"),
        String(error.message ?? "Xatolik yuz berdi."),
        response.status,
        error.request_id as string | undefined,
        error.details,
      );
    }

    // Konvert YO'Q: javob nginx yoki Django'ning HTML xato sahifasi.
    // Bunday javobni «Xatolik yuz berdi» deb ko'rsatish eng yomon variant —
    // ekran rasmiga qarab muammoni aniqlab bo'lmaydi. Shu sabab HTTP
    // holatidan aniq sabab chiqariladi (jonli hodisadan o'rganilgan:
    // backend qayta ishga tushirilmagani uchun yangi marshrutlar HTML 404
    // qaytargan va panel «Xatolik yuz berdi» deb turgan).
    throw new ApiError(
      transportCode(response.status),
      transportMessage(response.status),
      response.status,
      response.headers.get("X-Request-ID") ?? undefined,
    );
  }

  return payload as T;
}

/** Konvertsiz javob uchun xato kodi — HTTP holatidan. */
function transportCode(status: number): string {
  if (status === 404) return "endpoint_not_found";
  if (status === 401 || status === 403) return "authentication_required";
  if (status === 429) return "rate_limited";
  if (status >= 500) return "server_error";
  return "unexpected_response";
}

/**
 * Foydalanuvchiga ko'rsatiladigan sabab.
 *
 * Har bir matn IKKI narsani beradi: nima bo'ldi va kim tuzatadi. «Xatolik
 * yuz berdi» ikkalasini ham bermaydi.
 */
function transportMessage(status: number): string {
  if (status === 404) {
    return "So'ralgan bo'lim serverda topilmadi. Ilova yangilangan, server esa hali eski versiyada bo'lishi mumkin — ma'muriyatga xabar bering.";
  }
  if (status === 401 || status === 403) {
    return "Sessiya tasdiqlanmadi. Ilovani yopib, botdagi tugma orqali qaytadan oching.";
  }
  if (status === 429) {
    return "So'rovlar juda tez yuborilmoqda. Bir necha soniyadan keyin urinib ko'ring.";
  }
  if (status === 502 || status === 503 || status === 504) {
    return "Server vaqtincha javob bermayapti. Bir oz kutib, qayta urinib ko'ring.";
  }
  if (status >= 500) {
    return "Serverda ichki xatolik yuz berdi. Ma'muriyatga xabar bering.";
  }
  return `Server kutilmagan javob qaytardi (${status}).`;
}

export const api = {
  get: <T>(path: string, signal?: AbortSignal) => request<T>(path, { signal }),
  post: <T>(path: string, body?: unknown, signal?: AbortSignal) =>
    request<T>(path, { method: "POST", body, signal }),
};
