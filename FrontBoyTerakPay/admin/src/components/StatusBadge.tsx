/**
 * Holat belgisi.
 *
 * `ui.tsx: Badge` ustidagi yupqa qatlam: bo'sh qiymatni «—» qiladi va
 * bir nechta holatni ketma-ket ko'rsatish uchun `StatusBadges` beradi.
 * Holat rangi lug'ati YAGONA joyda — `ui.tsx: STATUS`.
 */

import { Badge } from "@/components/ui";

export function StatusBadge({
  value,
  label,
  tone,
}: {
  value: string | null | undefined;
  label?: string;
  tone?: "success" | "warning" | "danger" | "info" | "neutral" | "brand";
}) {
  if (!value) return <span className="text-[var(--color-ink-muted)]">—</span>;
  return <Badge value={value} label={label} tone={tone} />;
}

export function StatusBadges({ values }: { values: Array<string | null | undefined> }) {
  const clean = values.filter((value): value is string => Boolean(value));
  if (!clean.length) return <span className="text-[var(--color-ink-muted)]">—</span>;
  return (
    <span className="inline-flex flex-wrap gap-1">
      {clean.map((value) => (
        <Badge key={value} value={value} />
      ))}
    </span>
  );
}
