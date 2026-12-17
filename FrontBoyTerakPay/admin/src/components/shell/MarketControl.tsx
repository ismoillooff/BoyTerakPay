/** Global bozor tanlagichi — ro'yxat backend qamrovidan (lookups). */

import { Icon } from "@/components/Icon";
import { useGlobalFilters } from "@/lib/filters";
import { useLookups } from "@/lib/lookups";

export function MarketControl() {
  const { lookups } = useLookups();
  const { filters, update } = useGlobalFilters();
  const markets = lookups?.markets ?? [];
  if (markets.length === 0) return null;
  if (markets.length === 1) {
    return (
      <span className="inline-flex h-8 max-w-[12rem] items-center gap-1.5 truncate rounded-[var(--radius-control)] px-2 text-[13px] font-medium text-[var(--color-ink-soft)]">
        <Icon name="market" size={15} className="text-[var(--color-ink-muted)]" />
        {markets[0].name}
      </span>
    );
  }
  return (
    <label className="relative block">
      <span className="sr-only">Bozor</span>
      <Icon name="market" size={15} className="pointer-events-none absolute left-2.5 top-1/2 -translate-y-1/2 text-[var(--color-ink-muted)]" />
      <select
        value={filters.market}
        onChange={(e) => update({ market: e.target.value })}
        className="h-8 max-w-[12rem] appearance-none rounded-[var(--radius-control)] border border-[var(--color-line)] bg-[var(--color-surface)] pl-8 pr-7 text-[13px] font-medium hover:border-[var(--color-line-strong)]"
      >
        <option value="">Barcha bozorlar</option>
        {markets.map((market) => (
          <option key={market.id} value={market.id}>{market.name}</option>
        ))}
      </select>
      <Icon name="chevron-down" size={14} className="pointer-events-none absolute right-2 top-1/2 -translate-y-1/2 text-[var(--color-ink-muted)]" />
    </label>
  );
}
