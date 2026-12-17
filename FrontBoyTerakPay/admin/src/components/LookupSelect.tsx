/**
 * Lug'atga asoslangan tanlagichlar (bozor, sektor, pattachi, kassir, provayder).
 *
 * Nima uchun kerak: avval filtrlarda «Bozor ID» matn maydoni turardi va
 * admin ID ni yoddan bilishi kerak edi. Ro'yxat `GET /admin/lookups/` dan
 * keladi va BACKEND QAMROVI bilan cheklangan — foydalanuvchi ko'ra
 * olmaydigan bozor bu yerda umuman yo'q.
 */

import { Select } from "@/components/ui";
import { useLookups } from "@/lib/lookups";

interface BaseProps {
  value: string;
  onChange: (value: string) => void;
  className?: string;
  disabled?: boolean;
}

export function MarketSelect({ value, onChange, className = "", disabled, allLabel = "Barcha bozorlar" }: BaseProps & { allLabel?: string }) {
  const { lookups } = useLookups();
  const markets = lookups?.markets ?? [];
  return (
    <Select aria-label="Bozor" value={value} onChange={(e) => onChange(e.target.value)} className={className} disabled={disabled || !markets.length}>
      <option value="">{allLabel}</option>
      {markets.map((market) => (
        <option key={market.id} value={market.id}>
          {market.name}
        </option>
      ))}
    </Select>
  );
}

export function SectorSelect({
  value,
  onChange,
  marketId,
  className = "",
  disabled,
  allLabel = "Barcha sektorlar",
}: BaseProps & { marketId?: string; allLabel?: string }) {
  const { sectorsOf } = useLookups();
  const sectors = sectorsOf(marketId || undefined);
  return (
    <Select aria-label="Sektor" value={value} onChange={(e) => onChange(e.target.value)} className={className} disabled={disabled || !sectors.length}>
      <option value="">{allLabel}</option>
      {sectors.map((sector) => (
        <option key={sector.id} value={sector.id}>
          {sector.code} — {sector.name}
        </option>
      ))}
    </Select>
  );
}

export function CollectorSelect({ value, onChange, className = "", disabled, allLabel = "Barcha pattachilar" }: BaseProps & { allLabel?: string }) {
  const { lookups } = useLookups();
  const collectors = lookups?.collectors ?? [];
  return (
    <Select aria-label="Pattachi" value={value} onChange={(e) => onChange(e.target.value)} className={className} disabled={disabled || !collectors.length}>
      <option value="">{allLabel}</option>
      {collectors.map((item) => (
        <option key={item.id} value={item.id}>
          {item.full_name}
        </option>
      ))}
    </Select>
  );
}

export function CashierSelect({ value, onChange, className = "", disabled, allLabel = "Barcha kassirlar" }: BaseProps & { allLabel?: string }) {
  const { lookups } = useLookups();
  const cashiers = lookups?.cashiers ?? [];
  return (
    <Select aria-label="Kassir" value={value} onChange={(e) => onChange(e.target.value)} className={className} disabled={disabled || !cashiers.length}>
      <option value="">{allLabel}</option>
      {cashiers.map((item) => (
        <option key={item.id} value={item.id}>
          {item.full_name}
        </option>
      ))}
    </Select>
  );
}

export function ProviderSelect({ value, onChange, className = "", disabled }: BaseProps) {
  const { lookups } = useLookups();
  const providers = lookups?.providers ?? [];
  return (
    <Select aria-label="Provayder" value={value} onChange={(e) => onChange(e.target.value)} className={className} disabled={disabled}>
      <option value="">Barcha provayderlar</option>
      {providers.map((provider) => (
        <option key={provider} value={provider}>
          {provider}
        </option>
      ))}
    </Select>
  );
}

/** Ro'yxatdan qiymat bo'yicha nom (jadvalda ID o'rniga nom ko'rsatish uchun). */
export function useLookupNames() {
  const { lookups } = useLookups();
  return {
    market: (id: string | number | null | undefined) =>
      lookups?.markets.find((m) => String(m.id) === String(id))?.name ?? null,
    sector: (id: string | number | null | undefined) =>
      lookups?.sectors.find((s) => String(s.id) === String(id))?.code ?? null,
    collector: (id: string | number | null | undefined) =>
      lookups?.collectors.find((c) => String(c.id) === String(id))?.full_name ?? null,
    cashier: (id: string | number | null | undefined) =>
      lookups?.cashiers.find((c) => String(c.id) === String(id))?.full_name ?? null,
  };
}
