/**
 * KPI qatori — bir xil o'lchamdagi ko'rsatkichlar to'plami.
 *
 * `KpiCard` taqqoslash va sparkline bilan ishlaydi (analitik sahifalar);
 * bu yerda esa oddiy, taqqoslashsiz raqamlar uchun yengil variant.
 */

import type { ReactNode } from "react";
import { Link } from "react-router-dom";

import { InfoTip, Skeleton } from "@/components/ui";

export interface StatItem {
  label: string;
  value: ReactNode;
  hint?: ReactNode;
  info?: string;
  tone?: "default" | "positive" | "negative" | "warning" | "muted" | "debt" | "cash" | "online";
  /** Berilsa karta bosiladigan bo'ladi (tegishli ro'yxatga o'tish). */
  href?: string;
}

const TONE: Record<NonNullable<StatItem["tone"]>, string> = {
  default: "text-[var(--color-ink)]",
  positive: "text-[var(--color-money-positive)]",
  negative: "text-[var(--color-money-negative)]",
  warning: "text-[var(--color-warning)]",
  muted: "text-[var(--color-ink-muted)]",
  debt: "text-[var(--color-debt)]",
  cash: "text-[var(--color-cash)]",
  online: "text-[var(--color-online-payment)]",
};

export function StatGrid({
  items,
  loading = false,
  columns = 4,
  className = "",
}: {
  items: StatItem[];
  loading?: boolean;
  columns?: 2 | 3 | 4 | 5 | 6;
  className?: string;
}) {
  const grid = {
    2: "sm:grid-cols-2",
    3: "sm:grid-cols-3",
    4: "grid-cols-2 md:grid-cols-4",
    5: "grid-cols-2 md:grid-cols-3 xl:grid-cols-5",
    6: "grid-cols-2 md:grid-cols-3 xl:grid-cols-6",
  }[columns];

  return (
    <div className={`grid gap-3 ${grid} ${className}`}>
      {items.map((item) => {
        const body = (
          <>
            <p className="flex items-center gap-1 text-label font-medium text-[var(--color-ink-soft)]">
              <span className="truncate">{item.label}</span>
              {item.info ? <InfoTip text={item.info} /> : null}
            </p>
            {loading ? (
              <Skeleton className="mt-2 h-6 w-24" />
            ) : (
              <p className={`num mt-1.5 truncate text-[19px] font-semibold leading-tight tracking-[-0.01em] ${TONE[item.tone ?? "default"]}`}>
                {item.value}
              </p>
            )}
            {item.hint && !loading ? (
              <p className="mt-1 truncate text-caption text-[var(--color-ink-muted)]">{item.hint}</p>
            ) : null}
          </>
        );
        const frame = "block min-w-0 rounded-[var(--radius-card)] border border-[var(--color-line)] bg-[var(--color-surface)] p-3.5";
        return item.href && !loading ? (
          <Link key={item.label} to={item.href} className={`${frame} transition-colors hover:border-[var(--color-line-strong)]`}>
            {body}
          </Link>
        ) : (
          <div key={item.label} className={frame}>
            {body}
          </div>
        );
      })}
    </div>
  );
}
