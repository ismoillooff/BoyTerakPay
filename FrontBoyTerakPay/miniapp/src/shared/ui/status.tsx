/**
 * Holat belgisi — YAGONA vizual tizim (57-bo'lim).
 *
 * Qoida: faqat RANG emas. Har bir holat belgi (ikon) va MATN bilan
 * birga ko'rsatiladi — rang ko'rish buzilishida yoki quyoshda ekran
 * so'nganda yagona farqlovchi bo'lib qololmaydi.
 */

export type StatusTone = "paid" | "unpaid" | "partial" | "pending" | "neutral" | "alert";

interface StatusMeta {
  label: string;
  icon: string;
  tone: StatusTone;
}

const STATUSES: Record<string, StatusMeta> = {
  // --- moliyaviy (DailyCharge)
  PAID: { label: "To'langan", icon: "check", tone: "paid" },
  UNPAID: { label: "To'lanmagan", icon: "!", tone: "unpaid" },
  PARTIAL: { label: "Qisman", icon: "◐", tone: "partial" },
  EXEMPT: { label: "Ozod", icon: "—", tone: "neutral" },
  CANCELLED: { label: "Bekor qilingan", icon: "×", tone: "neutral" },
  NO_CHARGE: { label: "Hisoblanmagan", icon: "—", tone: "neutral" },
  VACANT: { label: "Bo'sh", icon: "○", tone: "neutral" },

  // --- to'lov
  CONFIRMED: { label: "Tasdiqlangan", icon: "check", tone: "paid" },
  PENDING: { label: "Kutilmoqda", icon: "◷", tone: "pending" },
  FAILED: { label: "O'tmadi", icon: "×", tone: "unpaid" },
  REVERSED: { label: "Qaytarilgan", icon: "↩", tone: "alert" },

  // --- naqd zanjiri
  WAITING_COLLECTOR_CONFIRMATION: { label: "Tasdiq kutilmoqda", icon: "◷", tone: "pending" },
  COLLECTOR_CONFIRMED: { label: "Tasdiqlandi", icon: "check", tone: "paid" },
  REJECTED: { label: "Rad etildi", icon: "×", tone: "unpaid" },
  DISPUTED: { label: "Nizoli", icon: "alert-triangle", tone: "alert" },

  // --- QR sessiya
  EXPIRED: { label: "Muddati tugadi", icon: "◴", tone: "neutral" },

  // --- muammo
  OPEN: { label: "Ochiq", icon: "●", tone: "pending" },
  SUBMITTED: { label: "Yuborildi", icon: "●", tone: "pending" },
  IN_REVIEW: { label: "Ko'rilmoqda", icon: "◐", tone: "pending" },
  ANSWERED: { label: "Javob berildi", icon: "●", tone: "paid" },
  RESOLVED: { label: "Hal qilindi", icon: "check", tone: "paid" },
  CLOSED: { label: "Yopildi", icon: "—", tone: "neutral" },

  // --- tashrif natijasi (OPERATSION — moliyaviy holatdan ALOHIDA)
  SELLER_ABSENT: { label: "Sotuvchi yo'q", icon: "○", tone: "neutral" },
  SHOP_CLOSED: { label: "Yopiq", icon: "○", tone: "neutral" },
  REFUSED_TO_PAY: { label: "Bosh tortdi", icon: "alert-triangle", tone: "alert" },
  ISSUE_REPORTED: { label: "Muammo", icon: "alert-triangle", tone: "alert" },
  SKIPPED: { label: "O'tkazildi", icon: "→", tone: "neutral" },
};

const TONE_CLASSES: Record<StatusTone, string> = {
  paid: "bg-[var(--color-paid-soft)] text-[var(--color-paid)]",
  unpaid: "bg-[var(--color-unpaid-soft)] text-[var(--color-unpaid)]",
  partial: "bg-[var(--color-partial-soft)] text-[var(--color-partial)]",
  pending: "bg-[var(--color-pending-soft)] text-[var(--color-pending)]",
  alert: "bg-[var(--color-partial-soft)] text-[var(--color-alert)]",
  neutral: "bg-[var(--color-surface-2)] text-[var(--color-text-2)]",
};

export function statusMeta(status: string): StatusMeta {
  return STATUSES[status] ?? { label: status, icon: "•", tone: "neutral" };
}

export function StatusChip({
  status,
  label,
  tone,
  className = "",
}: {
  status: string;
  label?: string;
  /** Rangni majburlash (masalan, sotuvchi uchun «Bekor qilindi» — qizil). */
  tone?: StatusTone;
  className?: string;
}) {
  const meta = statusMeta(status);
  return (
    <span
      className={`inline-flex shrink-0 items-center gap-1.5 rounded-full px-2.5 py-[3px] text-[11px] font-semibold ${TONE_CLASSES[tone ?? meta.tone]} ${className}`}
    >
      {/* Nuqta — rang yagona farqlovchi bo'lib qolmasligi uchun SHAKL.
          Matn har doim yonida turadi. */}
      <span
        aria-hidden
        className="h-[6px] w-[6px] shrink-0 rounded-full bg-current"
      />
      {label ?? meta.label}
    </span>
  );
}

/** Ro'yxatdagi kartaning chap chetidagi rangli chiziq. */
export function statusAccent(status: string): string {
  const tone = statusMeta(status).tone;
  const variable =
    tone === "paid"
      ? "--color-paid"
      : tone === "unpaid"
        ? "--color-unpaid"
        : tone === "partial"
          ? "--color-partial"
          : tone === "pending"
            ? "--color-pending"
            : tone === "alert"
              ? "--color-alert"
              : "--color-border";
  return `var(${variable})`;
}
