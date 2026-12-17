import { Link } from "react-router-dom";
import type { Handover } from "../types";
import { formatDateTime } from "@/shared/lib/format";
import { Money } from "@/shared/ui/money";
import { StatusChip } from "@/shared/ui/status";
export function HandoverCard({ row }: { row: Handover }) {
  return <Link to={`/cashier/handovers/${row.public_id}`} className="block rounded-[var(--radius-card)] bg-[var(--color-card)] p-4 shadow-[var(--shadow-card)] ring-1 ring-inset ring-[var(--color-border)] active:scale-[.99]">
    <div className="flex items-start justify-between gap-3"><div className="min-w-0"><p className="truncate text-[15px] font-bold">{row.collector_name}</p><p className="truncate text-[12px] text-[var(--color-muted)]">{row.sector_name} · {formatDateTime(row.created_at)}</p></div><StatusChip status={row.status} /></div>
    <div className="mt-2 flex flex-wrap items-end justify-between gap-x-3 gap-y-1"><Money tiyin={row.amount_tiyin} size="xl" currency /><span className="shrink-0 text-[12px] font-semibold text-[var(--color-muted)]">{row.reference}</span></div>
  </Link>;
}
