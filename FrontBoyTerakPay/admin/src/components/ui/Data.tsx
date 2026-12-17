/**
 * Ma'lumot ko'rsatish: breadcrumbs, filtr paneli, kalit-qiymat to'ri,
 * metrik kartasi, qisqartiriladigan matn.
 */

import type { ReactNode } from "react";
import { Link } from "react-router-dom";

import { Icon, type IconName } from "@/components/Icon";

// ---------------------------------------------------------------- breadcrumbs
export interface Crumb {
  label: string;
  to?: string;
}

export function Breadcrumbs({ items, className = "" }: { items: Crumb[]; className?: string }) {
  if (!items.length) return null;
  return (
    <nav aria-label="Joylashuv" className={`min-w-0 ${className}`}>
      <ol className="flex min-w-0 items-center gap-1 text-body">
        {items.map((item, index) => {
          const last = index === items.length - 1;
          return (
            <li key={`${item.label}-${index}`} className={`flex min-w-0 items-center gap-1 ${last ? "" : "shrink-0"}`}>
              {index ? <Icon name="chevron-right" size={13} className="shrink-0 text-[var(--color-ink-muted)]" /> : null}
              {last ? (
                <span aria-current="page" className="truncate font-medium text-[var(--color-ink)]">
                  {item.label}
                </span>
              ) : item.to ? (
                <Link to={item.to} className="truncate text-[var(--color-ink-muted)] hover:text-[var(--color-ink)]">
                  {item.label}
                </Link>
              ) : (
                <span className="truncate text-[var(--color-ink-muted)]">{item.label}</span>
              )}
            </li>
          );
        })}
      </ol>
    </nav>
  );
}

// ---------------------------------------------------------------- filtr paneli
/**
 * Ro'yxat sahifalari uchun yagona filtr qatori: qidiruv chapda, filtrlar
 * o'rtada, natija soni va amallar o'ngda. Faol filtrlar soni ko'rsatiladi va
 * bitta tugma bilan tozalanadi.
 */
export function FilterBar({
  children,
  actions,
  activeCount = 0,
  onReset,
  resultCount,
}: {
  children: ReactNode;
  actions?: ReactNode;
  activeCount?: number;
  onReset?: () => void;
  resultCount?: number | null;
}) {
  return (
    <div role="search" className="flex flex-wrap items-center gap-2 border-b border-[var(--color-line)] px-4 py-3">
      <div className="flex min-w-0 flex-1 flex-wrap items-center gap-2">{children}</div>
      <div className="flex flex-wrap items-center gap-2">
        {activeCount > 0 && onReset ? (
          <button
            type="button"
            onClick={onReset}
            className="inline-flex h-8 items-center gap-1 rounded-[var(--radius-control)] px-2 text-label font-medium text-[var(--color-ink-soft)] hover:bg-[var(--color-surface-sunken)] hover:text-[var(--color-ink)]"
          >
            <Icon name="x" size={13} />
            Tozalash
            <span className="num rounded bg-[var(--color-brand-soft)] px-1 text-micro font-semibold text-[var(--color-brand-ink)]">{activeCount}</span>
          </button>
        ) : null}
        {resultCount !== undefined && resultCount !== null ? (
          <span className="num text-caption text-[var(--color-ink-muted)]" aria-live="polite">
            {new Intl.NumberFormat("ru-RU").format(resultCount).replace(/\s/g, " ")} ta natija
          </span>
        ) : null}
        {actions}
      </div>
    </div>
  );
}

// ---------------------------------------------------------------- kalit-qiymat
export interface KeyValue {
  label: string;
  value: ReactNode;
  hint?: ReactNode;
  mono?: boolean;
  /** Pul/raqam — o'ngga tekislanadi (ro'yxat ko'rinishida). */
  numeric?: boolean;
}

/**
 * Detal panellari uchun: `layout="list"` — drawer/yon panel (label chapda,
 * qiymat o'ngda); `layout="grid"` — sahifa ichida ustunlar bo'yicha.
 */
export function KeyValueGrid({
  items,
  layout = "list",
  columns = 2,
}: {
  items: KeyValue[];
  layout?: "list" | "grid";
  columns?: 2 | 3 | 4;
}) {
  if (layout === "list") {
    return (
      <dl className="divide-y divide-[var(--color-line-soft)]">
        {items.map((item) => (
          <div key={item.label} className="flex items-baseline justify-between gap-4 py-2">
            <dt className="shrink-0 text-label text-[var(--color-ink-muted)]">{item.label}</dt>
            <dd
              className={`min-w-0 break-words text-right text-body font-medium ${item.mono ? "font-mono text-caption" : ""} ${item.numeric ? "num" : ""}`}
            >
              {item.value ?? "—"}
              {item.hint ? <span className="block text-caption font-normal text-[var(--color-ink-muted)]">{item.hint}</span> : null}
            </dd>
          </div>
        ))}
      </dl>
    );
  }
  const grid = { 2: "sm:grid-cols-2", 3: "sm:grid-cols-2 xl:grid-cols-3", 4: "sm:grid-cols-2 xl:grid-cols-4" }[columns];
  return (
    <dl className={`grid gap-x-6 gap-y-3.5 ${grid}`}>
      {items.map((item) => (
        <div key={item.label} className="min-w-0">
          <dt className="text-label text-[var(--color-ink-muted)]">{item.label}</dt>
          <dd className={`mt-0.5 break-words text-title font-medium ${item.mono ? "font-mono text-caption" : ""} ${item.numeric ? "num" : ""}`}>
            {item.value ?? "—"}
          </dd>
          {item.hint ? <dd className="mt-0.5 text-caption text-[var(--color-ink-muted)]">{item.hint}</dd> : null}
        </div>
      ))}
    </dl>
  );
}

// ---------------------------------------------------------------- metrik kartasi
export type MetricTone = "default" | "positive" | "negative" | "warning" | "debt" | "cash" | "online" | "muted";

const METRIC_TONE: Record<MetricTone, string> = {
  default: "text-[var(--color-ink)]",
  positive: "text-[var(--color-money-positive)]",
  negative: "text-[var(--color-money-negative)]",
  warning: "text-[var(--color-warning)]",
  debt: "text-[var(--color-debt)]",
  cash: "text-[var(--color-cash)]",
  online: "text-[var(--color-online-payment)]",
  muted: "text-[var(--color-ink-muted)]",
};

const METRIC_ICON_BG: Record<MetricTone, string> = {
  default: "bg-[var(--color-surface-sunken)] text-[var(--color-ink-soft)]",
  positive: "bg-[var(--color-success-soft)] text-[var(--color-money-positive)]",
  negative: "bg-[var(--color-danger-soft)] text-[var(--color-money-negative)]",
  warning: "bg-[var(--color-warning-soft)] text-[var(--color-warning)]",
  debt: "bg-[var(--color-debt-soft)] text-[var(--color-debt)]",
  cash: "bg-[var(--color-cash-soft)] text-[var(--color-cash)]",
  online: "bg-[var(--color-online-payment-soft)] text-[var(--color-online-payment)]",
  muted: "bg-[var(--color-surface-sunken)] text-[var(--color-ink-muted)]",
};

/**
 * Bitta ko'rsatkich + ikonka + izoh. Taqqoslash/sparkline kerak bo'lsa —
 * `KpiCard`. Bu — operatsion "hozirgi holat" raqamlari uchun.
 */
export function MetricCard({
  label,
  value,
  unit,
  hint,
  icon,
  tone = "default",
  href,
  loading = false,
}: {
  label: string;
  value: ReactNode;
  unit?: string;
  hint?: ReactNode;
  icon?: IconName;
  tone?: MetricTone;
  href?: string;
  loading?: boolean;
}) {
  const body = (
    <div className="flex items-start gap-3">
      {icon ? (
        <span className={`flex h-8 w-8 shrink-0 items-center justify-center rounded-[var(--radius-control)] ${METRIC_ICON_BG[tone]}`} aria-hidden="true">
          <Icon name={icon} size={16} />
        </span>
      ) : null}
      <div className="min-w-0 flex-1">
        <p className="truncate text-label font-medium text-[var(--color-ink-soft)]">{label}</p>
        {loading ? (
          <div className="skeleton mt-1.5 h-5 w-24" aria-hidden="true" />
        ) : (
          <p className={`num mt-0.5 truncate text-[17px] font-semibold leading-6 tracking-[-0.01em] ${METRIC_TONE[tone]}`}>
            {value}
            {unit ? <span className="ml-1 text-caption font-normal text-[var(--color-ink-muted)]">{unit}</span> : null}
          </p>
        )}
        {hint && !loading ? <p className="mt-0.5 truncate text-caption text-[var(--color-ink-muted)]">{hint}</p> : null}
      </div>
      {href ? <Icon name="chevron-right" size={15} className="mt-1 shrink-0 text-[var(--color-ink-muted)] opacity-0 transition-opacity group-hover:opacity-100" /> : null}
    </div>
  );
  const frame = "group block rounded-[var(--radius-card)] border border-[var(--color-line)] bg-[var(--color-surface)] p-3.5";
  if (href && !loading) {
    return (
      <Link to={href} className={`${frame} transition-colors hover:border-[var(--color-line-strong)]`}>
        {body}
      </Link>
    );
  }
  return <div className={frame}>{body}</div>;
}

// ---------------------------------------------------------------- qisqartirilgan matn
/** Jadvaldagi uzun matn: bitta qatorga qisqaradi, to'liq matn `title` da. */
export function Truncate({ children, max = "18rem", className = "" }: { children: string | null | undefined; max?: string; className?: string }) {
  if (!children) return <span className="text-[var(--color-ink-muted)]">—</span>;
  return (
    <span className={`block truncate ${className}`} style={{ maxWidth: max }} title={children}>
      {children}
    </span>
  );
}
