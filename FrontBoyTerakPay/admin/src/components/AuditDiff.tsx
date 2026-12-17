/**
 * Audit `before` / `after` farqi.
 *
 * Audit yozuvi O'ZGARMAS: bu komponent faqat KO'RSATADI, hech narsa
 * yozmaydi. Maydonlar uchta guruhga bo'linadi — qo'shilgan, o'chirilgan,
 * o'zgargan; o'zgarmaganlari ko'rsatilmaydi (shovqin bo'lmasin).
 */

import { formatMoney } from "@/lib/money";

type Json = Record<string, unknown> | null | undefined;

type Kind = "added" | "removed" | "changed";

interface Row {
  key: string;
  kind: Kind;
  before: unknown;
  after: unknown;
}

function render(value: unknown, key: string): string {
  if (value === null || value === undefined) return "—";
  if (typeof value === "number" && key.includes("tiyin")) return formatMoney(value);
  if (typeof value === "boolean") return value ? "ha" : "yo'q";
  if (typeof value === "object") return JSON.stringify(value);
  return String(value);
}

function same(a: unknown, b: unknown): boolean {
  if (a === b) return true;
  if (typeof a === "object" && typeof b === "object") return JSON.stringify(a) === JSON.stringify(b);
  return false;
}

export function diffRows(before: Json, after: Json): Row[] {
  const keys = [...new Set([...Object.keys(before ?? {}), ...Object.keys(after ?? {})])].sort();
  const rows: Row[] = [];
  for (const key of keys) {
    const hadBefore = Boolean(before && key in before);
    const hasAfter = Boolean(after && key in after);
    const a = before?.[key];
    const b = after?.[key];
    if (hadBefore && hasAfter) {
      if (!same(a, b)) rows.push({ key, kind: "changed", before: a, after: b });
    } else if (hasAfter) {
      rows.push({ key, kind: "added", before: undefined, after: b });
    } else {
      rows.push({ key, kind: "removed", before: a, after: undefined });
    }
  }
  return rows;
}

const KIND_STYLE: Record<Kind, { label: string; className: string }> = {
  added: { label: "qo'shildi", className: "bg-[var(--color-success-soft)] text-[var(--color-success)]" },
  removed: { label: "o'chirildi", className: "bg-[var(--color-danger-soft)] text-[var(--color-danger)]" },
  changed: { label: "o'zgardi", className: "bg-[var(--color-warning-soft)] text-[var(--color-warning)]" },
};

function label(key: string): string {
  return key.replaceAll("_", " ").replace(/^./, (c) => c.toUpperCase());
}

export function AuditDiff({ before, after, empty = "Bu hodisada maydon o'zgarishi qayd etilmagan." }: { before: Json; after: Json; empty?: string }) {
  const rows = diffRows(before, after);
  if (!rows.length) {
    return <p className="py-3 text-[13px] text-[var(--color-ink-muted)]">{empty}</p>;
  }
  return (
    <ul className="divide-y divide-[var(--color-line-soft)]">
      {rows.map((row) => (
        <li key={row.key} className="py-2.5">
          <div className="flex flex-wrap items-center gap-2">
            <span className="text-[12.5px] font-medium">{label(row.key)}</span>
            <span className={`rounded-[5px] px-1.5 py-0.5 text-[10.5px] font-medium ${KIND_STYLE[row.kind].className}`}>
              {KIND_STYLE[row.kind].label}
            </span>
          </div>
          <div className="mt-1 flex flex-wrap items-center gap-2 text-[12.5px]">
            {row.kind !== "added" ? (
              <span className="num rounded bg-[var(--color-danger-soft)] px-1.5 py-0.5 text-[var(--color-danger)] line-through decoration-1">
                {render(row.before, row.key)}
              </span>
            ) : null}
            {row.kind === "changed" ? <span className="text-[var(--color-ink-muted)]">→</span> : null}
            {row.kind !== "removed" ? (
              <span className="num rounded bg-[var(--color-success-soft)] px-1.5 py-0.5 text-[var(--color-success)]">
                {render(row.after, row.key)}
              </span>
            ) : null}
          </div>
        </li>
      ))}
    </ul>
  );
}

/** Xom JSON — diff bermaydigan hodisalar uchun (metadata). */
export function JsonBlock({ value }: { value: unknown }) {
  if (value === null || value === undefined) return null;
  const text = typeof value === "string" ? value : JSON.stringify(value, null, 2);
  if (!text || text === "{}" || text === "null") return null;
  return (
    <pre className="scrollbar-thin max-h-64 overflow-auto rounded-[var(--radius-control)] bg-[var(--color-surface-sunken)] p-3 font-mono text-[11.5px] leading-relaxed">
      {text}
    </pre>
  );
}
