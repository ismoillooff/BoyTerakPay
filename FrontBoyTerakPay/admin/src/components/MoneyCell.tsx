/**
 * Pul katagi.
 *
 * Backend TIYINda butun son beradi; bu komponent faqat FORMATLAYDI.
 * Hech qanday arifmetika yo'q — float xatolari moliyaviy tizimda qimmat.
 */

import { formatMoney, formatUzs, formatUzsShort } from "@/lib/money";

export function MoneyCell({
  tiyin,
  short = false,
  currency = false,
  tone,
  zeroDash = false,
  className = "",
}: {
  tiyin: number | null | undefined;
  /** Katta summalar uchun «12,4 mln». */
  short?: boolean;
  /** Oxiriga «so'm» qo'shadi. */
  currency?: boolean;
  tone?: "default" | "positive" | "negative" | "muted" | "auto" | "debt" | "cash" | "online";
  /** 0 ni «—» ko'rinishida chiqarish. */
  zeroDash?: boolean;
  className?: string;
}) {
  if (tiyin === null || tiyin === undefined) {
    return <span className={`num text-[var(--color-ink-muted)] ${className}`}>—</span>;
  }
  if (zeroDash && tiyin === 0) {
    return <span className={`num text-[var(--color-ink-muted)] ${className}`}>—</span>;
  }

  const resolved = tone === "auto" ? (tiyin > 0 ? "positive" : tiyin < 0 ? "negative" : "muted") : tone ?? "default";
  const color = {
    default: "",
    positive: "text-[var(--color-money-positive)]",
    negative: "text-[var(--color-money-negative)]",
    muted: "text-[var(--color-ink-muted)]",
    debt: "text-[var(--color-debt)] font-medium",
    cash: "text-[var(--color-cash)]",
    online: "text-[var(--color-online-payment)]",
  }[resolved];

  const text = currency ? formatMoney(tiyin) : short ? formatUzsShort(tiyin) : formatUzs(tiyin);
  return (
    <span className={`num whitespace-nowrap ${color} ${className}`} title={formatMoney(tiyin)}>
      {text}
    </span>
  );
}
