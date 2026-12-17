/**
 * Ochiq (autentifikatsiyasiz) sahifalar.
 *
 * Bu ekranlar Telegram Mini App'dan TASHQARIDA ham ochiladi:
 *   /pay/<token>       — QR skanerlangach sotuvchi ko'radigan sahifa;
 *   /payment/result    — provayderdan qaytish sahifasi.
 *
 * Shu sabab ular `AuthProvider` dan TASHQARIDA render qilinadi: Telegram
 * `initData` bo'lmagan brauzerda auth oqimi xato berardi va foydalanuvchi
 * to'lovdan keyin oq ekran ko'rardi.
 */

import { PaymentResultPage } from "@/public/PaymentResultPage";
import { QrPayPage } from "@/public/QrPayPage";
import { ErrorState } from "@/shared/ui/states";

export function PublicApp() {
  const path = window.location.pathname;

  const qr = path.match(/^\/pay\/([^/]+)\/?$/);
  if (qr) {
    return <QrPayPage token={decodeURIComponent(qr[1])} />;
  }

  if (path.startsWith("/payment/result")) {
    return <PaymentResultPage />;
  }

  return (
    <ErrorState
      title="Sahifa topilmadi"
      description="Havola noto'g'ri yoki eskirgan."
    />
  );
}

/** Joriy manzil ochiq sahifaga tegishlimi. */
export function isPublicRoute(pathname: string): boolean {
  return /^\/pay\//.test(pathname) || pathname.startsWith("/payment/");
}
