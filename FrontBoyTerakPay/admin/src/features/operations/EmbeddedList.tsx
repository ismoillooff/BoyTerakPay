/**
 * 360° sahifalar ichidagi ro'yxat: operatsion konfiguratsiya + qat'iy filtr.
 *
 * Masalan pattachi sahifasida `/admin/handovers/?collector=<id>`. Qat'iy
 * filtr foydalanuvchi tomonidan o'zgartirilmaydi; holat va sana filtrlari
 * lokal. Eksport shu filtrlar bilan serverda yaratiladi.
 */

import { useState } from "react";
import { useNavigate } from "react-router-dom";

import { ApiErrorState } from "@/components/ApiErrorState";
import { DateRangeFilter } from "@/components/DateRangeFilter";
import { ExportButton } from "@/components/ExportButton";
import { Card, EmptyState, FilterBar, NoResults, Pagination, Select, Table, TableSkeleton, Td, Th, Tr, statusLabel } from "@/components/ui";
import { CONFIGS, type OpsKind } from "@/features/operations/config";
import type { Paginated } from "@/lib/types";
import { useApi } from "@/lib/useApi";

const PAGE_SIZE = 20;

export function EmbeddedList({
  kind,
  fixed,
  emptyTitle = "Yozuv yo'q",
  initialStatus = "",
}: {
  kind: OpsKind;
  /** Backend query parametrlari (masalan `{collector: 12}`). */
  fixed: Record<string, string | number>;
  emptyTitle?: string;
  initialStatus?: string;
}) {
  const config = CONFIGS[kind];
  const navigate = useNavigate();
  const [status, setStatus] = useState(initialStatus);
  const [range, setRange] = useState({ from: "", to: "" });
  const [page, setPage] = useState(1);

  const query = new URLSearchParams();
  for (const [key, value] of Object.entries(fixed)) query.set(key, String(value));
  if (status) query.set("status", status);
  if (range.from) query.set("date_from", range.from);
  if (range.to) query.set("date_to", range.to);
  const listPath = `${config.endpoint}?${query.toString()}`;
  query.set("page", String(page));
  query.set("page_size", String(PAGE_SIZE));

  const { data, initialLoading, error, reload } = useApi<Paginated<Record<string, unknown>>>(`${config.endpoint}?${query.toString()}`, {
    refreshMs: config.refreshMs,
  });
  const rows = (data?.results ?? []) as never[];
  const filtered = Boolean(status || range.from || range.to);

  function reset() {
    setStatus("");
    setRange({ from: "", to: "" });
    setPage(1);
  }

  return (
    <Card padded={false}>
      <FilterBar
        activeCount={filtered ? 1 : 0}
        onReset={reset}
        resultCount={data?.count ?? null}
        actions={config.exportName ? <ExportButton path={listPath} filename={config.exportName} /> : undefined}
      >
        {config.statuses.length ? (
          <Select className="w-48" aria-label="Holat" value={status} onChange={(e) => { setStatus(e.target.value); setPage(1); }}>
            <option value="">Barcha holatlar</option>
            {config.statuses.map((s) => <option key={s} value={s}>{statusLabel(s)}</option>)}
          </Select>
        ) : null}
        <DateRangeFilter from={range.from} to={range.to} onChange={(next) => { setRange(next); setPage(1); }} />
      </FilterBar>
      {error ? (
        <ApiErrorState error={error} title="Ro'yxat yuklanmadi" onRetry={reload} />
      ) : initialLoading ? (
        <TableSkeleton rows={5} />
      ) : !rows.length ? (
        filtered ? <NoResults onReset={reset} /> : <EmptyState compact title={emptyTitle} />
      ) : (
        <>
          <Table>
            <thead>
              <tr>{config.columns.map((c) => <Th key={c.label} align={c.align}>{c.label}</Th>)}</tr>
            </thead>
            <tbody>
              {rows.map((row: { public_id: string }) => (
                <Tr key={row.public_id} onClick={() => navigate(`${config.detailBase}/${row.public_id}`)}>
                  {config.columns.map((c) => <Td key={c.label} align={c.align}>{c.render(row as never)}</Td>)}
                </Tr>
              ))}
            </tbody>
          </Table>
          <Pagination count={data?.count ?? 0} page={page} pageSize={PAGE_SIZE} onChange={setPage} />
        </>
      )}
    </Card>
  );
}
