/**
 * QR tasviri.
 *
 * QR ichida FAQAT bir martalik token bo'ladi — summa, ID yoki ijarachi
 * emas. Shu sabab tasvir mazmuni serverdan kelgan URL bilan bir xil va
 * frontend unga hech narsa qo'shmaydi (15-bo'lim).
 *
 * Kutubxona DINAMIK yuklanadi: u faqat QR ekranida kerak, bosh sahifani
 * ochgan pattachi uchun esa ortiqcha kilobayt bo'lardi (62-bo'lim —
 * bozorda internet sust).
 */

import { useEffect, useState } from "react";

export function QrCanvas({ value, size = 232 }: { value: string; size?: number }) {
  const [dataUrl, setDataUrl] = useState<string | null>(null);
  const [failed, setFailed] = useState(false);

  useEffect(() => {
    let active = true;

    async function render() {
      try {
        const { default: QRCode } = await import("qrcode");
        const url = await QRCode.toDataURL(value, {
          // Yuqori xatoga chidamlilik: QR bozorda, quyoshda, tirnalgan
          // telefon ekranidan skanerlanadi.
          errorCorrectionLevel: "M",
          margin: 1,
          width: size * 2, // Retina ekran uchun ikki baravar
          color: { dark: "#000000", light: "#ffffff" },
        });
        if (!active) return;
        setDataUrl(url);
        setFailed(false);
      } catch {
        if (active) setFailed(true);
      }
    }

    void render();
    return () => {
      active = false;
    };
  }, [value, size]);

  if (failed) {
    return (
      <div
        className="flex items-center justify-center rounded-2xl bg-[var(--color-surface)] p-6 text-center text-[13px] text-[var(--color-muted)]"
        style={{ width: size, height: size }}
      >
        QR chizilmadi. Naqd to'lovdan foydalaning.
      </div>
    );
  }

  return (
    <div
      className="flex items-center justify-center rounded-2xl bg-white p-3"
      // Past ekranda (320×568) QR «bekor qilish» tugmasini varaqdan siqib
      // chiqarmasin: balandlikka qarab kichrayadi, lekin skanerlanadigan
      // o'lchamdan (≈180px) pastga tushmaydi.
      style={{ width: `clamp(180px, 34dvh, ${size}px)`, height: `clamp(180px, 34dvh, ${size}px)` }}
    >
      {dataUrl ? (
        <img src={dataUrl} alt="To'lov QR kodi" className="h-full w-full" />
      ) : (
        <div className="skeleton h-full w-full rounded-xl" />
      )}
    </div>
  );
}
