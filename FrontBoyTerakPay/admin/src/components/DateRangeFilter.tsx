/**
 * Sahifa ichidagi sana oralig'i.
 *
 * Global davr tanlagichi (`shell/PeriodControl`) analitik sahifalar uchun —
 * u `range=7d` kabi SEMANTIK davr yuboradi. Operatsion ro'yxatlarda esa
 * aniq sana kerak (`date_from`/`date_to`), shuning uchun bu alohida.
 */

import { Button, Input } from "@/components/ui";

export function DateRangeFilter({
  from,
  to,
  onChange,
  labelFrom = "Boshlanish",
  labelTo = "Tugash",
  className = "",
}: {
  from: string;
  to: string;
  onChange: (next: { from: string; to: string }) => void;
  labelFrom?: string;
  labelTo?: string;
  className?: string;
}) {
  const invalid = Boolean(from && to && from > to);
  return (
    // Tor ekranda (≤414px) ikki sana maydoni + «Tozalash» bir qatorga
    // sig'maydi va butun sahifani gorizontal siljitardi — qator o'raladi,
    // maydonlar esa konteynerdan keng bo'lmaydi.
    <div className={`flex min-w-0 max-w-full flex-wrap items-center gap-1.5 ${className}`}>
      <Input
        type="date"
        aria-label={labelFrom}
        value={from}
        max={to || undefined}
        onChange={(e) => onChange({ from: e.target.value, to })}
        className={`w-[9.5rem] min-w-0 max-w-full ${invalid ? "border-[var(--color-danger)]" : ""}`}
      />
      <span className="text-[var(--color-ink-muted)]">–</span>
      <Input
        type="date"
        aria-label={labelTo}
        value={to}
        min={from || undefined}
        onChange={(e) => onChange({ from, to: e.target.value })}
        className={`w-[9.5rem] min-w-0 max-w-full ${invalid ? "border-[var(--color-danger)]" : ""}`}
      />
      {from || to ? (
        <Button size="xs" variant="ghost" onClick={() => onChange({ from: "", to: "" })} aria-label="Sanani tozalash">
          Tozalash
        </Button>
      ) : null}
    </div>
  );
}
