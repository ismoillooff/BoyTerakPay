import { useState } from "react";
import { Link } from "react-router-dom";

import { DetailDrawer } from "@/components/DetailDrawer";
import { MoneyCell } from "@/components/MoneyCell";
import {
  Badge,
  Card,
  EmptyState,
  FilterBar,
  PageHeader,
  Pagination,
  SearchInput,
  Segmented,
  Table,
  Td,
  Th,
  Tr,
  Truncate,
} from "@/components/ui";
import { BASE, HandoverStatusBadge, ListState } from "@/features/kassir/shared";
import { DISPUTE_REASONS, type DisputeRow, type HandoverRow, type KassirCollector, type Page } from "@/features/kassir/types";
import { qs } from "@/lib/api";
import { useUrlParam } from "@/lib/filters";
import { formatAgo, formatDateTime } from "@/lib/format";
import { formatMoney } from "@/lib/money";
import { useApi } from "@/lib/useApi";

// ================================================================ pattachilar
export function KassirCollectorsPage() {
  const [q, setQ] = useUrlParam("q");
  const [open, setOpen] = useState<KassirCollector | null>(null);
  const list = useApi<{ count: number; results: KassirCollector[] }>(`${BASE}/collectors/${qs({ q })}`);
  const rows = list.data?.results ?? [];

  return (
    <>
      <PageHeader title="Pattachilar" description="Bozoringizdagi pattachilar: bugun topshirgani, yo'ldagi va nizoli summalar. Qatorni bosing — topshirish tarixi." />
      <Card padded={false}>
        <FilterBar activeCount={q ? 1 : 0} onReset={() => setQ("")} resultCount={list.data?.count ?? null}>
          <SearchInput className="min-w-[14rem] flex-1" placeholder="Pattachi ismi" aria-label="Pattachini qidirish" value={q} onChange={(e) => setQ(e.target.value)} />
        </FilterBar>
        <ListState error={list.error} loading={list.initialLoading} empty={!rows.length} filtersActive={Boolean(q)}
          onRetry={list.reload} onReset={() => setQ("")} emptyTitle="Pattachi yo'q" emptyDescription="Bozoringiz sektorlariga pattachi biriktirilmagan.">
          <Table sticky>
            <caption className="sr-only">Pattachilar</caption>
            <thead>
              <tr><Th>Pattachi</Th><Th align="right">Bugun topshirdi</Th><Th align="right">Kutilmoqda</Th><Th align="right">Nizoli</Th><Th align="right">Qo'lida</Th><Th align="right">Oxirgi topshirish</Th></tr>
            </thead>
            <tbody>
              {rows.map((c) => (
                <Tr key={c.public_id} onClick={() => setOpen(c)} selected={open?.public_id === c.public_id}>
                  <Td>
                    <span className="block font-medium">{c.full_name}</span>
                    <span className="num block text-caption text-[var(--color-ink-muted)]">{c.phone_masked}</span>
                  </Td>
                  <Td align="right"><MoneyCell tiyin={c.today_handed_over_tiyin} tone="positive" zeroDash /></Td>
                  <Td align="right">
                    <MoneyCell tiyin={c.pending_tiyin} tone={c.pending_tiyin ? "cash" : "muted"} zeroDash />
                    {c.pending_count ? <span className="num ml-1 text-caption text-[var(--color-ink-muted)]">×{c.pending_count}</span> : null}
                  </Td>
                  <Td align="right"><MoneyCell tiyin={c.disputed_tiyin} tone={c.disputed_tiyin ? "negative" : "muted"} zeroDash /></Td>
                  <Td align="right"><MoneyCell tiyin={c.cash_in_hand_tiyin} tone={c.cash_in_hand_tiyin ? "cash" : "muted"} zeroDash /></Td>
                  <Td align="right" className="text-caption text-[var(--color-ink-muted)]">{formatAgo(c.last_handover_at)}</Td>
                </Tr>
              ))}
            </tbody>
          </Table>
        </ListState>
      </Card>
      {open ? <CollectorHistory collector={open} onClose={() => setOpen(null)} /> : null}
    </>
  );
}

function CollectorHistory({ collector, onClose }: { collector: KassirCollector; onClose: () => void }) {
  const [page, setPage] = useState(1);
  const history = useApi<Page<HandoverRow>>(`${BASE}/handovers/${qs({ status: "ALL", collector: collector.public_id, page })}`);
  const rows = history.data?.results ?? [];
  return (
    <DetailDrawer open onClose={onClose} title={collector.full_name} subtitle={`${collector.phone_masked} · ${collector.handover_count} ta topshirish`}
      loading={history.initialLoading} error={history.error} onRetry={history.reload}>
      {!rows.length ? (
        <EmptyState compact title="Topshirish tarixi yo'q" />
      ) : (
        <>
          <ul className="divide-y divide-[var(--color-line-soft)]">
            {rows.map((h) => (
              <li key={h.public_id}>
                <Link to={`/kassir/handovers/${h.public_id}`} className="flex items-center justify-between gap-3 py-2.5 hover:bg-[var(--color-surface-muted)]">
                  <span className="min-w-0">
                    <span className="block font-mono text-caption">{h.reference}</span>
                    <span className="num block text-caption text-[var(--color-ink-muted)]">{formatDateTime(h.created_at)}</span>
                  </span>
                  <span className="flex shrink-0 items-center gap-2">
                    <MoneyCell tiyin={h.amount_tiyin} className="font-semibold" />
                    <HandoverStatusBadge status={h.status} />
                  </span>
                </Link>
              </li>
            ))}
          </ul>
          <Pagination count={history.data?.count ?? 0} page={page} pageSize={25} onChange={setPage} />
        </>
      )}
    </DetailDrawer>
  );
}

// ================================================================ nizolar
const REASON_LABEL = Object.fromEntries(DISPUTE_REASONS.map((r) => [r.value, r.label]));

export function KassirDisputesPage() {
  const [state, setState] = useUrlParam("state", "open");
  const [page, setPage] = useUrlParam("page", "1");
  const list = useApi<Page<DisputeRow>>(`${BASE}/disputes/${qs({ state, page })}`);
  const rows = list.data?.results ?? [];
  return (
    <>
      <PageHeader title="Nizolar" description="Siz ochgan nizolar va administrator qarorlari. Nizoni faqat administrator yopadi." />
      <Card padded={false}>
        <div className="border-b border-[var(--color-line)] px-4 py-3">
          <Segmented label="Nizo holati" value={state} onChange={(v) => { setState(v); setPage("1"); }}
            options={[{ value: "open", label: "Ochiq" }, { value: "resolved", label: "Hal qilingan" }, { value: "all", label: "Barchasi" }]} />
        </div>
        <ListState error={list.error} loading={list.initialLoading} empty={!rows.length} onRetry={list.reload}
          emptyTitle={state === "open" ? "Ochiq nizo yo'q" : "Nizo yo'q"}>
          <Table sticky>
            <caption className="sr-only">Nizolar</caption>
            <thead>
              <tr><Th>Raqam</Th><Th>Pattachi</Th><Th align="right">Summa</Th><Th align="right">Farq</Th><Th>Sabab</Th><Th>Holat</Th><Th>Ochilgan</Th><Th>Administrator qarori</Th></tr>
            </thead>
            <tbody>
              {rows.map((d) => (
                <Tr key={d.public_id}>
                  <Td><Link to={`/kassir/handovers/${d.public_id}`} className="font-mono text-caption text-[var(--color-brand)] hover:underline">{d.reference}</Link></Td>
                  <Td className="font-medium">{d.collector_name}</Td>
                  <Td align="right"><MoneyCell tiyin={d.amount_tiyin} /></Td>
                  <Td align="right">
                    <span className={`num whitespace-nowrap font-semibold ${d.difference_tiyin < 0 ? "text-[var(--color-money-negative)]" : "text-[var(--color-warning)]"}`}>
                      {d.difference_tiyin > 0 ? "+" : d.difference_tiyin < 0 ? "−" : ""}{formatMoney(Math.abs(d.difference_tiyin))}
                    </span>
                  </Td>
                  <Td className="text-caption">
                    {d.reason_code ? <Badge value={d.reason_code} tone="warning" label={REASON_LABEL[d.reason_code] ?? d.reason_code} /> : null}
                    <Truncate max="14rem" className="mt-0.5">{d.reason_text}</Truncate>
                  </Td>
                  <Td><HandoverStatusBadge status={d.status} /></Td>
                  <Td className="num text-caption">{formatDateTime(d.disputed_at)}</Td>
                  <Td className="text-caption">
                    {d.resolution_note ? <><Truncate max="14rem">{d.resolution_note}</Truncate><span className="text-[var(--color-ink-muted)]">{d.resolved_by_name}</span></> : <span className="text-[var(--color-ink-muted)]">Kutilmoqda</span>}
                  </Td>
                </Tr>
              ))}
            </tbody>
          </Table>
          <Pagination count={list.data?.count ?? 0} page={Number(page) || 1} pageSize={25} onChange={(p) => setPage(String(p))} />
        </ListState>
      </Card>
    </>
  );
}
