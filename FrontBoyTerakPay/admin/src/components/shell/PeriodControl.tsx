/** Global davr + taqqoslash tanlagichi (URL'da saqlanadi). */

import { useState } from "react";

import { Icon } from "@/components/Icon";
import { Popover } from "@/components/Popover";
import { Button, Input, Select } from "@/components/ui";
import {
  COMPARE_OPTIONS,
  RANGE_OPTIONS,
  rangeLabel,
  useGlobalFilters,
  type CompareMode,
  type RangePreset,
} from "@/lib/filters";

export function PeriodControl({ defaultRange = "today" }: { defaultRange?: RangePreset }) {
  const { filters, update } = useGlobalFilters(defaultRange);
  const [from, setFrom] = useState(filters.date_from);
  const [to, setTo] = useState(filters.date_to);
  const compareLabel = COMPARE_OPTIONS.find((o) => o.value === filters.compare)?.label;

  return (
    <Popover
      label="Davrni tanlash"
      width="w-[19rem]"
      trigger={({ open, toggle, id }) => (
        <button
          type="button"
          onClick={toggle}
          aria-expanded={open}
          aria-controls={id}
          className="inline-flex h-8 items-center gap-2 rounded-[var(--radius-control)] border border-[var(--color-line)] bg-[var(--color-surface)] px-2.5 text-[13px] font-medium hover:border-[var(--color-line-strong)]"
        >
          <Icon name="calendar" size={15} className="text-[var(--color-ink-muted)]" />
          <span className="num">{rangeLabel(filters)}</span>
          {filters.compare !== "none" ? (
            <span className="hidden text-xs font-normal text-[var(--color-ink-muted)] xl:inline">vs {compareLabel?.toLowerCase()}</span>
          ) : null}
          <Icon name="chevron-down" size={14} className="text-[var(--color-ink-muted)]" />
        </button>
      )}
    >
      {(close) => (
        <div className="p-3">
          <p className="mb-2 text-[11px] font-semibold uppercase tracking-[0.04em] text-[var(--color-ink-muted)]">Davr</p>
          <div className="grid grid-cols-2 gap-1">
            {RANGE_OPTIONS.filter((o) => o.value !== "custom").map((option) => (
              <button
                key={option.value}
                type="button"
                onClick={() => {
                  update({ range: option.value });
                  close();
                }}
                className={`rounded-md px-2 py-1.5 text-left text-[13px] ${
                  filters.range === option.value
                    ? "bg-[var(--color-brand-soft)] font-medium text-[var(--color-brand-ink)]"
                    : "hover:bg-[var(--color-surface-muted)]"
                }`}
                aria-pressed={filters.range === option.value}
              >
                {option.label}
              </button>
            ))}
          </div>
          <div className="mt-3 border-t border-[var(--color-line)] pt-3">
            <p className="mb-2 text-[11px] font-semibold uppercase tracking-[0.04em] text-[var(--color-ink-muted)]">Boshqa oraliq</p>
            <div className="grid grid-cols-2 gap-2">
              <Input type="date" aria-label="Boshlanish sanasi" value={from} onChange={(e) => setFrom(e.target.value)} className="h-8 text-[12.5px]" />
              <Input type="date" aria-label="Tugash sanasi" value={to} onChange={(e) => setTo(e.target.value)} className="h-8 text-[12.5px]" />
            </div>
            <Button
              size="sm"
              variant="secondary"
              className="mt-2 w-full"
              disabled={!from || !to || from > to}
              onClick={() => {
                update({ range: "custom", date_from: from, date_to: to });
                close();
              }}
            >
              Oraliqni qo'llash
            </Button>
          </div>
          <div className="mt-3 border-t border-[var(--color-line)] pt-3">
            <label className="block">
              <span className="mb-1.5 block text-[11px] font-semibold uppercase tracking-[0.04em] text-[var(--color-ink-muted)]">Taqqoslash</span>
              <Select
                value={filters.compare}
                onChange={(e) => update({ compare: e.target.value as CompareMode })}
                className="h-8 text-[13px]"
              >
                {COMPARE_OPTIONS.map((option) => (
                  <option key={option.value} value={option.value}>{option.label}</option>
                ))}
              </Select>
            </label>
          </div>
        </div>
      )}
    </Popover>
  );
}
