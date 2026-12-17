/**
 * Pattachi ichki sahifalari uchun kichik UI to'plami.
 *
 * Sotuvchi panelidagi naqsh: bo'lim sarlavhasi 17px qalin (CAPS emas),
 * kartalar oq, 16–18px radius, ingichka chiziq + yengil soya. Uslublar —
 * collector.css (`col-section-*`, `col-card`, `col-list`, `col-kv`).
 */

import type { ReactNode } from "react";

import { Icon, type IconName } from "@/shared/ui/icons";

export function SectionHeader({
  title,
  hint,
  action,
  id,
}: {
  title: ReactNode;
  /** Sarlavha ostidagi kichik izoh (masalan soni). */
  hint?: ReactNode;
  action?: ReactNode;
  id?: string;
}) {
  return (
    <div className="col-section-header">
      <div className="min-w-0">
        <h2 id={id} className="col-section-title">
          {title}
        </h2>
        {hint ? <p className="col-section-hint">{hint}</p> : null}
      </div>
      {action ? <div className="col-section-side">{action}</div> : null}
    </div>
  );
}

/** Kalit — qiymat qatori (`<dl class="col-kv">` ichida). */
export function DetailRow({ label, value }: { label: string; value: ReactNode }) {
  return (
    <div className="col-kv-row">
      <dt>{label}</dt>
      <dd>{value}</dd>
    </div>
  );
}

/** Holat izohi: ikon + matn, ohang bo'yicha rang (info/pending/danger/success). */
export function Callout({
  tone = "info",
  icon,
  title,
  children,
}: {
  tone?: "info" | "pending" | "danger" | "success";
  icon?: IconName;
  title?: ReactNode;
  children?: ReactNode;
}) {
  const fallback: Record<string, IconName> = {
    info: "info",
    pending: "clock",
    danger: "alert-triangle",
    success: "check-circle",
  };
  return (
    <div className={`col-callout ${tone}`} role={tone === "danger" ? "alert" : undefined}>
      <span className="col-callout-icon" aria-hidden="true">
        <Icon name={icon ?? fallback[tone]} size={16} />
      </span>
      <div className="min-w-0">
        {title ? <p className="col-callout-title">{title}</p> : null}
        {children ? <div className="col-callout-body">{children}</div> : null}
      </div>
    </div>
  );
}
