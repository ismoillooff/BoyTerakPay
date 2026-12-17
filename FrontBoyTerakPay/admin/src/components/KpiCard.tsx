/**
 * KPI kartasi: qiymat, oldingi davr bilan taqqoslash (strelka + matn),
 * sparkline, izoh (formula), bosilganda tegishli sahifaga o'tish.
 *
 * `unavailable` — ma'lumot bu qamrovda ataylab YO'Q (masalan, sektor
 * boshqaruvchisi uchun kassa). Nol ko'rsatilmaydi — «mavjud emas».
 */

import type { ReactNode } from "react";
import { Link } from "react-router-dom";

import { Sparkline } from "@/components/charts";
import { Icon } from "@/components/Icon";
import { Delta, InfoTip, Skeleton } from "@/components/ui";
import type { Kpi } from "@/lib/analytics";
import { formatPercent, formatUzs } from "@/lib/money";

export function KpiCard({
  label,
  value,
  kind = "money",
  kpi,
  changePp,
  invert = false,
  info,
  href,
  loading = false,
  unavailable = false,
  sparkColor = "var(--color-brand)",
  sub,
  valueTone = "default",
}: {
  label: string;
  value: number | null | undefined;
  kind?: "money" | "count" | "percent";
  kpi?: Kpi | null;
  /** Foiz ko'rsatkichi uchun o'zgarish foiz punktida. */
  changePp?: number | null;
  invert?: boolean;
  info?: string;
  href?: string;
  loading?: boolean;
  unavailable?: boolean;
  sparkColor?: string;
  sub?: ReactNode;
  /** Qiymat rangi uning ma'nosini beradi: qarz, qo'ldagi naqd, online. */
  valueTone?: "default" | "debt" | "cash" | "online" | "positive";
}) {
  const valueColor = {
    default: "text-[var(--color-ink)]",
    debt: "text-[var(--color-debt)]",
    cash: "text-[var(--color-cash)]",
    online: "text-[var(--color-online-payment)]",
    positive: "text-[var(--color-money-positive)]",
  }[valueTone];
  const display =
    value === null || value === undefined
      ? "—"
      : kind === "money"
        ? formatUzs(value)
        : kind === "percent"
          ? formatPercent(value)
          : new Intl.NumberFormat("ru-RU").format(value).replace(/ /g, " ");

  const body = (
    <div className="flex h-full flex-col">
      <div className="flex items-center gap-1.5">
        <p className="truncate text-label font-medium text-[var(--color-ink-soft)]">{label}</p>
        {info ? <InfoTip text={info} /> : null}
        {href ? <Icon name="arrow-right" size={13} className="ml-auto text-[var(--color-ink-muted)] opacity-0 transition-opacity group-hover:opacity-100" /> : null}
      </div>
      {loading ? (
        <>
          <Skeleton className="mt-2.5 h-6 w-28" />
          <Skeleton className="mt-3 h-3 w-20" />
        </>
      ) : unavailable ? (
        <p className="mt-2 flex items-center gap-1.5 text-body text-[var(--color-ink-muted)]"><Icon name="lock" size={13} />Bu qamrovda mavjud emas</p>
      ) : (
        <>
          <p
            title={kind === "money" && value != null ? `${display} so'm` : undefined}
            className={`num mt-1.5 truncate text-metric font-semibold tracking-[-0.015em] ${value ? valueColor : ""}`}>
            {display}
            {kind === "money" && value !== null && value !== undefined ? (
              <span className="ml-1 text-[12px] font-normal text-[var(--color-ink-muted)]">so'm</span>
            ) : null}
          </p>
          <div className="mt-1 flex min-h-[18px] flex-wrap items-center gap-x-2">
            {kpi && kpi.previous !== null ? (
              <Delta value={kpi.change_pct} invert={invert} label="oldingi davrga" />
            ) : changePp !== undefined ? (
              <Delta value={changePp} unit="pp" invert={invert} label="oldingi davrga" />
            ) : null}
            {sub ? <span className="text-xs text-[var(--color-ink-muted)]">{sub}</span> : null}
          </div>
          {kpi?.trend && kpi.trend.length > 1 ? (
            <div className="mt-auto pt-2">
              <Sparkline values={kpi.trend} color={sparkColor} height={28} />
            </div>
          ) : null}
        </>
      )}
    </div>
  );

  const frame =
    "group block h-full min-w-0 rounded-[var(--radius-card)] border border-[var(--color-line)] bg-[var(--color-surface)] p-3.5 transition-colors";
  if (href && !loading && !unavailable) {
    return (
      <Link to={href} className={`${frame} hover:border-[var(--color-line-strong)]`}>
        {body}
      </Link>
    );
  }
  return <div className={frame}>{body}</div>;
}
