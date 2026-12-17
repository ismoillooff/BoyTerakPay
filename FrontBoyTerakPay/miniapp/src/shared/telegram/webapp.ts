/**
 * Telegram WebApp SDK ustidan yupqa qatlam.
 *
 * MUHIM: bu yerdan olinadigan `initData` — YAGONA ishonchli identifikatsiya
 * manbai va u faqat SERVERDA tekshiriladi. Frontend hech qachon
 * `initDataUnsafe.user.id` ga qarab qaror qabul qilmaydi; u faqat
 * ko'rsatish uchun ishlatilishi mumkin.
 */

type ThemeParams = Record<string, string | undefined>;

interface BackButton {
  isVisible: boolean;
  show(): void;
  hide(): void;
  onClick(handler: () => void): void;
  offClick(handler: () => void): void;
}

interface TelegramWebApp {
  initData: string;
  initDataUnsafe?: { user?: { id: number; first_name?: string } };
  version: string;
  colorScheme: "light" | "dark";
  themeParams: ThemeParams;
  viewportStableHeight?: number;
  ready(): void;
  expand(): void;
  close(): void;
  isVersionAtLeast(version: string): boolean;
  disableVerticalSwipes?(): void;
  setHeaderColor?(color: string): void;
  openLink?(url: string, options?: { try_instant_view?: boolean }): void;
  BackButton?: BackButton;
  HapticFeedback?: {
    impactOccurred(style: "light" | "medium" | "heavy"): void;
    notificationOccurred(type: "error" | "success" | "warning"): void;
  };
}

declare global {
  interface Window {
    Telegram?: { WebApp?: TelegramWebApp };
  }
}

/**
 * DEV-ONLY: brauzerda vizual QA uchun soxta Telegram initData.
 *
 * `?qa_init_data=<base64(initData)>` bilan ochilganda `getInitData()` shu
 * qiymatni qaytaradi. initData BACKEND tomonidan odatdagidek tekshiriladi —
 * imzosi noto'g'ri bo'lsa auth baribir rad etiladi, ya'ni bu chetlab o'tish
 * EMAS, faqat brauzerda Telegram muhitini taqlid qilish.
 *
 * `import.meta.env.DEV` shartida — production bundle'ga TUSHMAYDI.
 * Haqiqiy SDK obyektiga TEGMAYDI (uning `initData` maydoni faqat o'qish
 * uchun bo'lishi mumkin).
 */
const QA_STORAGE_KEY = "boyterak:qa:init-data";

const qaInitData: string = (() => {
  if (!import.meta.env.DEV) return "";
  try {
    const encoded = new URLSearchParams(window.location.search).get(
      "qa_init_data",
    );
    if (encoded) {
      const decoded = decodeURIComponent(escape(atob(encoded)));
      // Sessiyada saqlaymiz: SPA navigatsiyasi va «orqaga» dan keyin
      // URL parametri yo'qoladi, QA esa uzluksiz davom etishi kerak.
      window.sessionStorage.setItem(QA_STORAGE_KEY, decoded);
      return decoded;
    }
    return window.sessionStorage.getItem(QA_STORAGE_KEY) ?? "";
  } catch {
    return "";
  }
})();

export function getWebApp(): TelegramWebApp | null {
  return window.Telegram?.WebApp ?? null;
}

export function isTelegramEnvironment(): boolean {
  if (qaInitData) return true;
  const app = getWebApp();
  return Boolean(app && app.initData && app.initData.length > 0);
}

/** Server tekshiruvi uchun xom initData satri. */
export function getInitData(): string {
  return qaInitData || getWebApp()?.initData || "";
}

export function initializeTelegram(): void {
  const app = getWebApp();
  if (!app) return;

  app.ready();
  app.expand();

  // Pastga tortib yopilishni o'chiramiz: to'lov ekranida tasodifiy
  // yopilish foydalanuvchini yarim yo'lda qoldiradi.
  if (app.isVersionAtLeast("7.7")) {
    app.disableVerticalSwipes?.();
  }

  document.documentElement.dataset.theme = app.colorScheme;
}

export function haptic(
  kind: "light" | "medium" | "heavy" | "success" | "error" | "warning",
): void {
  const haptics = getWebApp()?.HapticFeedback;
  if (!haptics) return;
  if (kind === "success" || kind === "error" || kind === "warning") {
    haptics.notificationOccurred(kind);
  } else {
    haptics.impactOccurred(kind);
  }
}


/**
 * Telegram BackButton'ni React ekraniga bog'laydi.
 *
 * Telegram'ning O'Z tugmasi ishlatiladi — ekranga yasama «orqaga» qo'yish
 * platformaning navigatsiya odatlarini buzardi va foydalanuvchi ikkita
 * turli orqaga tugmasini ko'rardi.
 *
 * Qaytaradi: tozalash funksiyasi.
 */
export function bindBackButton(handler: () => void): () => void {
  const button = getWebApp()?.BackButton;
  if (!button) return () => undefined;

  button.onClick(handler);
  button.show();
  return () => {
    button.offClick(handler);
    button.hide();
  };
}

/**
 * Telegram'dagi pastki xavfsiz zona balandligi.
 *
 * CSS `env(safe-area-inset-bottom)` iOS'da ishlaydi, lekin Telegram
 * Android'da qo'shimcha panel qo'yishi mumkin. Shu sabab pastki
 * navigatsiya balandligi CSS o'zgaruvchisi orqali beriladi va bitta
 * joydan boshqariladi.
 */
export function applyViewportVariables(): void {
  const app = getWebApp();
  if (!app) return;
  const height = app.viewportStableHeight;
  if (height) {
    document.documentElement.style.setProperty("--tg-viewport-height", `${height}px`);
  }
}


/**
 * Provayder checkout sahifasini ochadi (§39).
 *
 * Telegram ichida `window.open` va oddiy `<a target="_blank">` ishonchsiz:
 * WebView ularni bloklashi yoki Mini App ichida ochib, to'lov sahifasini
 * buzishi mumkin. Shu sabab Telegram mavjud bo'lsa uning O'Z
 * `openLink` mexanizmi ishlatiladi — u tashqi brauzerni ochadi va
 * to'lovdan keyin foydalanuvchi Mini App'ga qaytadi.
 *
 * Telegram tashqarisida (masalan QR orqali brauzerda ochilgan sahifa)
 * oddiy `location.assign` ishlatiladi.
 */
export function openCheckout(url: string): void {
  const app = getWebApp();
  if (app?.openLink) {
    app.openLink(url);
    return;
  }
  window.location.assign(url);
}
