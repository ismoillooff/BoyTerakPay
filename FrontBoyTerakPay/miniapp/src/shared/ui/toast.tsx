/**
 * Toast — qisqa tasdiq xabari («So'rov pattachiga yuborildi.»).
 *
 * Kutubxonasiz: modul darajasidagi obunachilar + ildizda bitta `<Toaster/>`.
 * Pastki menyu va sheet'dan YUQORIDA (`--z-toast`), menyu ustida (`--toast-offset`,
 * suzuvchi dock bo'lsa uning balandligidan hisoblanadi) joylashadi —
 * ekran pastidagi tugmalarni yopmaydi. Ekran o'quvchi uchun `role="status"`.
 */

import { useEffect, useState } from "react";

type Tone = "success" | "error" | "info";
interface ToastItem {
  id: number;
  message: string;
  tone: Tone;
}

const listeners = new Set<(item: ToastItem) => void>();
let seq = 0;

export function showToast(message: string, tone: Tone = "success"): void {
  const item = { id: ++seq, message, tone };
  listeners.forEach((listener) => listener(item));
}

const TONE: Record<Tone, string> = {
  success: "bg-[var(--color-paid)] text-white",
  error: "bg-[var(--color-unpaid)] text-white",
  info: "bg-[var(--color-text)] text-white",
};

export function Toaster() {
  const [items, setItems] = useState<ToastItem[]>([]);
  useEffect(() => {
    const onToast = (item: ToastItem) => {
      setItems((current) => [...current.slice(-2), item]);
      window.setTimeout(() => setItems((current) => current.filter((t) => t.id !== item.id)), 3200);
    };
    listeners.add(onToast);
    return () => {
      listeners.delete(onToast);
    };
  }, []);
  return (
    <div
      role="status"
      aria-live="polite"
      className="pointer-events-none fixed inset-x-0 z-[var(--z-toast)] flex flex-col items-center gap-2 px-4"
      style={{ bottom: "var(--toast-offset)" }}
    >
      {items.map((item) => (
        <p
          key={item.id}
          className={`page-in max-w-[480px] rounded-full px-4 py-2.5 text-center text-[14px] font-semibold shadow-[var(--shadow-sheet)] ${TONE[item.tone]}`}
        >
          {item.message}
        </p>
      ))}
    </div>
  );
}
