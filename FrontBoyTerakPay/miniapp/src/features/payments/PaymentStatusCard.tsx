/**
 * To'lov holati kartasi — natija ekranlari uchun umumiy.
 *
 * MUHIM: bu komponent statusni O'ZI hisoblamaydi. U faqat backend
 * bergan `display_status` ni ko'rsatadi. «Return URL orqali qaytdim,
 * demak to'landi» degan xulosa hech qayerda chiqarilmaydi (F-9).
 */

import type { PaymentDisplayStatus } from "@/features/payments/api";
import { formatUzs } from "@/shared/lib/money";

const VIEW: Record<
  PaymentDisplayStatus,
  { icon: string; title: string; description: string; tone: string }
> = {
  PAID: {
    icon: "check",
    title: "To'lov muvaffaqiyatli",
    description: "Summa hisobingizga o'tkazildi va qarzingizdan ayirildi.",
    tone: "text-emerald-600",
  },
  PENDING: {
    icon: "⏳",
    title: "To'lov tasdig'i kutilmoqda",
    description:
      "To'lov tizimidan tasdiq kelishi bir necha daqiqa olishi mumkin. " +
      "Bu sahifani yopishingiz mumkin — tasdiq kelganda bildirishnoma olasiz.",
    tone: "text-amber-600",
  },
  FAILED: {
    icon: "close",
    title: "To'lov amalga oshmadi",
    description: "Summa hisobingizdan yechilmadi. Qaytadan urinib ko'ring.",
    tone: "text-red-600",
  },
  CANCELLED: {
    icon: "close",
    title: "To'lov bekor qilindi",
    description: "To'lov bekor qilingan. Savol bo'lsa ma'muriyatga murojaat qiling.",
    tone: "text-red-600",
  },
  EXPIRED: {
    icon: "⌛",
    title: "To'lov muddati tugadi",
    description: "Yangi to'lov boshlang.",
    tone: "text-[var(--color-muted)]",
  },
};

export function PaymentStatusCard({
  status,
  amountTiyin,
  paidAt,
}: {
  status: PaymentDisplayStatus;
  amountTiyin: number;
  paidAt?: string | null;
}) {
  const view = VIEW[status] ?? VIEW.PENDING;

  return (
    <div className="rounded-2xl border border-[var(--color-border)] bg-[var(--color-surface)] p-6 text-center">
      <div className={`text-5xl ${view.tone}`} aria-hidden>
        {view.icon}
      </div>
      <h1 className="mt-3 text-xl font-bold">{view.title}</h1>
      <p className="mt-2 text-3xl font-bold tabular-nums">
        {formatUzs(amountTiyin)}
      </p>
      <p className="mt-3 text-sm text-[var(--color-muted)]">{view.description}</p>
      {status === "PAID" && paidAt ? (
        <p className="mt-3 text-xs text-[var(--color-muted)]">
          {new Date(paidAt).toLocaleString("uz-UZ")}
        </p>
      ) : null}
    </div>
  );
}
