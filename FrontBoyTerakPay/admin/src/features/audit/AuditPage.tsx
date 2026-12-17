/**
 * Audit jurnali — faqat o'qish.
 *
 * Yozuvlar DB va model darajasida o'zgarmas (append-only). Bu sahifa ham
 * hech narsa yozmaydi: filtr, qator ichida before/after farqi va CSV eksport.
 * Telefon raqamlari yozuv paytida niqoblangan (+99890*****67).
 */

import { Fragment, useState } from "react";
import { Link } from "react-router-dom";

import { ApiErrorState } from "@/components/ApiErrorState";
import { AuditDiff, JsonBlock } from "@/components/AuditDiff";
import { DateRangeFilter } from "@/components/DateRangeFilter";
import { StatusBadge } from "@/components/StatusBadge";
import {
  Button,
  Card,
  EmptyState,
  FilterBar,
  Input,
  NoResults,
  PageHeader,
  Pagination,
  SearchInput,
  Segmented,
  Select,
  Table,
  TableSkeleton,
  Td,
  Th,
  Tr,
} from "@/components/ui";
import { AUDIT_CHANNEL_OPTIONS, ChannelBadge } from "@/features/audit/channels";
import { api, qs } from "@/lib/api";
import { useUrlParam } from "@/lib/filters";
import { formatDateTime } from "@/lib/format";
import type { AuditRow, Paginated } from "@/lib/types";
import { useApi } from "@/lib/useApi";

const PAGE_SIZE = 25;

interface AuditMeta {
  actions: Array<{ value: string; label: string }>;
  entity_types: string[];
}

export function AuditPage() {
  const [action, setAction] = useUrlParam("action");
  const [outcome, setOutcome] = useUrlParam("outcome");
  const [entityType, setEntityType] = useUrlParam("entity_type");
  const [entityId, setEntityId] = useUrlParam("entity_id");
  const [search, setSearch] = useUrlParam("search");
  const [channel, setChannel] = useUrlParam("channel");
  const [from, setFrom] = useUrlParam("date_from");
  const [to, setTo] = useUrlParam("date_to");
  const [page, setPage] = useUrlParam("page", "1");

  const filters = { action, outcome, entity_type: entityType, entity_id: entityType ? entityId : "", search, channel, date_from: from, date_to: to };
  const meta = useApi<AuditMeta>("/admin/audit/meta/");
  const { data, initialLoading, error, reload } = useApi<Paginated<AuditRow>>(`/admin/audit/${qs({ ...filters, page })}`);
  const labels = new Map((meta.data?.actions ?? []).map((a) => [a.value, a.label]));
  const activeCount = Object.values(filters).filter(Boolean).length;

  function reset() {
    for (const setter of [setAction, setOutcome, setEntityType, setEntityId, setSearch, setFrom, setTo]) setter("");
  }

  return (
    <>
      <PageHeader
        title="Audit jurnali"
        description="O'zgarmas hodisalar tarixi. Yozuvlar tahrirlanmaydi va o'chirilmaydi — bu DB va model darajasida majburlanadi."
        actions={
          <Button variant="secondary" icon="download" onClick={() => void api.download(`/admin/audit/export.csv${qs(filters)}`, "audit.csv")}>
            CSV (≤5000)
          </Button>
        }
      />
      <Card padded={false}>
        <FilterBar activeCount={activeCount} onReset={reset} resultCount={data?.count ?? null}>
          <SearchInput className="min-w-[12rem] flex-1" placeholder="Kim bajargan" aria-label="Qidirish" value={search} onChange={(e) => setSearch(e.target.value)} />
          <Select className="w-64" aria-label="Hodisa turi" value={action} onChange={(e) => setAction(e.target.value)}>
            <option value="">Barcha hodisalar</option>
            {(meta.data?.actions ?? []).map((a) => <option key={a.value} value={a.value}>{a.label}</option>)}
          </Select>
          <Select className="w-44" aria-label="Kanal" value={channel} onChange={(e) => setChannel(e.target.value)}>
            <option value="">Barcha kanallar</option>
            {AUDIT_CHANNEL_OPTIONS.map((c) => <option key={c.value} value={c.value}>{c.label}</option>)}
          </Select>
          <Select className="w-40" aria-label="Obyekt turi" value={entityType} onChange={(e) => setEntityType(e.target.value)}>
            <option value="">Barcha obyektlar</option>
            {(meta.data?.entity_types ?? []).map((t) => <option key={t} value={t}>{t}</option>)}
          </Select>
          {entityType ? (
            <Input className="w-32" inputMode="numeric" placeholder="Obyekt ID" aria-label="Obyekt ID" value={entityId} onChange={(e) => setEntityId(e.target.value.replace(/[^0-9]/g, ""))} />
          ) : null}
          <Segmented
            label="Natija"
            value={outcome || "all"}
            onChange={(value) => setOutcome(value === "all" ? "" : value)}
            options={[{ value: "all", label: "Barchasi" }, { value: "SUCCESS", label: "OK" }, { value: "FAILURE", label: "Xato" }]}
          />
          <DateRangeFilter from={from} to={to} onChange={(next) => { setFrom(next.from); setTo(next.to); }} />
        </FilterBar>

        {error ? (
          <ApiErrorState error={error} title="Audit yuklanmadi" onRetry={reload} />
        ) : initialLoading ? (
          <TableSkeleton />
        ) : !data?.results.length ? (
          activeCount ? <NoResults onReset={reset} /> : <EmptyState title="Hodisa yo'q" />
        ) : (
          <>
            <AuditTable rows={data.results} labels={labels} />
            <Pagination count={data.count} page={Number(page) || 1} pageSize={PAGE_SIZE} onChange={(next) => setPage(String(next))} />
          </>
        )}
      </Card>
    </>
  );
}

// ---------------------------------------------------------------- umumiy jadval
/** Audit jadvali: qatorni bosish before/after diff va metama'lumotni ochadi. */
export function AuditTable({ rows, labels }: { rows: AuditRow[]; labels: Map<string, string> }) {
  const [open, setOpen] = useState<number | null>(null);
  return (
    <Table sticky>
      <thead>
        <tr><Th>Vaqt</Th><Th>Hodisa</Th><Th>Natija</Th><Th>Kim</Th><Th>Obyekt</Th><Th>IP</Th><Th align="right" /></tr>
      </thead>
      <tbody>
        {rows.map((row) => {
          const expandable = Boolean(row.before || row.after || Object.keys(row.metadata ?? {}).length);
          const isOpen = open === row.id;
          return (
            <Fragment key={row.id}>
              <Tr onClick={expandable ? () => setOpen(isOpen ? null : row.id) : undefined}>
                <Td className="num whitespace-nowrap text-xs">{formatDateTime(row.created_at)}</Td>
                <Td>
                  <span className="block font-medium">{labels.get(row.action) ?? row.action}</span>
                  <code className="text-[10.5px] text-[var(--color-ink-muted)]">{row.action}</code>
                </Td>
                <Td><StatusBadge value={row.outcome} /></Td>
                <Td className="text-xs">
                  {row.actor_label || <span className="text-[var(--color-ink-muted)]">tizim</span>}
                  {row.actor_role ? <span className="block text-[var(--color-ink-muted)]">{row.actor_role}</span> : null}
                  <ChannelBadge channel={row.channel} />
                </Td>
                <Td className="text-xs">
                  {row.entity_link ? (
                    <Link to={row.entity_link} onClick={(e) => e.stopPropagation()} className="text-[var(--color-brand)] hover:underline">{row.entity_type} →</Link>
                  ) : row.entity_type ? (
                    <span>{row.entity_type} <span className="text-[var(--color-ink-muted)]">#{row.entity_id}</span></span>
                  ) : "—"}
                </Td>
                <Td className="num font-mono text-[11px]">{row.ip_address ?? "—"}</Td>
                <Td align="right" className="text-xs text-[var(--color-ink-muted)]">{expandable ? (isOpen ? "▾" : "▸") : ""}</Td>
              </Tr>
              {isOpen ? (
                <tr>
                  <td colSpan={7} className="border-t border-[var(--color-line-soft)] bg-[var(--color-surface-muted)] px-4 py-3">
                    <div className="grid gap-4 lg:grid-cols-2">
                      <div>
                        <p className="mb-1 text-[11px] font-semibold uppercase tracking-[0.04em] text-[var(--color-ink-muted)]">O'zgarish</p>
                        <AuditDiff before={row.before} after={row.after} />
                      </div>
                      <div>
                        <p className="mb-1 text-[11px] font-semibold uppercase tracking-[0.04em] text-[var(--color-ink-muted)]">Metama'lumot</p>
                        <JsonBlock value={row.metadata} />
                        {row.request_id ? <p className="mt-2 font-mono text-[11px] text-[var(--color-ink-muted)]">request_id: {row.request_id}</p> : null}
                      </div>
                    </div>
                  </td>
                </tr>
              ) : null}
            </Fragment>
          );
        })}
      </tbody>
    </Table>
  );
}

/** Audit hodisalari nomlari (bir marta yuklanadi). */
export function useAuditLabels(): Map<string, string> {
  const meta = useApi<AuditMeta>("/admin/audit/meta/");
  return new Map((meta.data?.actions ?? []).map((a) => [a.value, a.label]));
}
