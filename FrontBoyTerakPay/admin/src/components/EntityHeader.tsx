/**
 * 360° sahifalar uchun umumiy sarlavha: kim/nima, holati, asosiy faktlar
 * va tez amallar. Barcha detal sahifalari bir xil ko'rinishda bo'lishi uchun.
 */

import type { ReactNode } from "react";
import { Link } from "react-router-dom";

import { Icon, type IconName } from "@/components/Icon";
import { StatusBadge } from "@/components/StatusBadge";
import { Card } from "@/components/ui";

function initials(name: string): string {
  return name
    .split(/\s+/)
    .filter(Boolean)
    .slice(0, 2)
    .map((part) => part[0]?.toUpperCase() ?? "")
    .join("");
}

export interface EntityFact {
  label: string;
  value: ReactNode;
}

export function EntityHeader({
  title,
  subtitle,
  status,
  badges,
  facts = [],
  actions,
  icon,
  backTo,
  backLabel = "Ro'yxatga qaytish",
}: {
  title: string;
  subtitle?: ReactNode;
  status?: string | null;
  badges?: ReactNode;
  facts?: EntityFact[];
  actions?: ReactNode;
  icon?: IconName;
  backTo?: string;
  backLabel?: string;
}) {
  return (
    <Card className="mb-5">
      {backTo ? (
        <Link
          to={backTo}
          className="mb-3 inline-flex items-center gap-1 text-xs font-medium text-[var(--color-ink-muted)] hover:text-[var(--color-brand)]"
        >
          <Icon name="chevron-left" size={13} />
          {backLabel}
        </Link>
      ) : null}

      <div className="flex flex-wrap items-start justify-between gap-4">
        <div className="flex min-w-0 items-start gap-3">
          <span
            className="flex h-11 w-11 shrink-0 items-center justify-center rounded-[var(--radius-card)] bg-[var(--color-brand-soft)] text-title font-semibold text-[var(--color-brand-ink)]"
            aria-hidden="true"
          >
            {icon ? <Icon name={icon} size={20} /> : initials(title) || "?"}
          </span>
          <div className="min-w-0">
            <div className="flex flex-wrap items-center gap-2">
              <h1 className="min-w-0 truncate text-display font-semibold tracking-[-0.01em]" title={title}>{title}</h1>
              {status ? <StatusBadge value={status} /> : null}
              {badges}
            </div>
            {subtitle ? <p className="mt-0.5 text-[13px] text-[var(--color-ink-soft)]">{subtitle}</p> : null}
          </div>
        </div>
        {actions ? <div className="flex flex-wrap items-center gap-2">{actions}</div> : null}
      </div>

      {facts.length ? (
        <dl className="mt-4 grid gap-x-6 gap-y-3 border-t border-[var(--color-line)] pt-4 sm:grid-cols-3 xl:grid-cols-5">
          {facts.map((fact) => (
            <div key={fact.label} className="min-w-0">
              <dt className="text-label text-[var(--color-ink-muted)]">{fact.label}</dt>
              <dd className="num mt-0.5 truncate text-title font-medium">{fact.value ?? "—"}</dd>
            </div>
          ))}
        </dl>
      ) : null}
    </Card>
  );
}
