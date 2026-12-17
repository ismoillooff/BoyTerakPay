import { useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";

import { ApiErrorState } from "@/components/ApiErrorState";
import { DateRangeFilter } from "@/components/DateRangeFilter";
import { MoneyCell } from "@/components/MoneyCell";
import {
  Button,
  Card,
  FilterBar,
  InlineAlert,
  Input,
  KeyValueGrid,
  PageHeader,
  Pagination,
  SearchInput,
  Section,
  Segmented,
  Select,
  Skeleton,
  Table,
  Td,
  Th,
  Timeline,
  Tr,
  Truncate,
} from "@/components/ui";
import { AcceptModal, BASE, DisputeModal, HandoverStatusBadge, ListState } from "@/features/kassir/shared";
import type { HandoverDetail, HandoverRow, KassirCollector, Page } from "@/features/kassir/types";
import { qs } from "@/lib/api";
import { useUrlParam } from "@/lib/filters";
import { formatDateTime } from "@/lib/format";
import { formatMoney, uzsToTiyin } from "@/lib/money";
import { useApi } from "@/lib/useApi";

const PAGE_SIZE = 25;

function RowActions({ row, onAccept, onDispute }: { row: HandoverRow; onAccept: () => void; onDispute: () => void }) {
  if (row.status !== "PENDING") return <span className="text-caption text-[var(--color-ink-muted)]">—</span>;
  return (
    <span className="flex justify-end gap-1.5" onClick={(e) => e.stopPropagation()}>
      <Button size="sm" icon="check" onClick={onAccept} aria-label={`${row.reference} ni qabul qilish`}>Qabul qilish</Button>
      <Button size="sm" variant="secondary" onClick={onDispute} aria-label={`${row.reference} bo'yicha nizo ochish`}>Nizo</Button>
    </span>
  );
}

export function KassirHandoversPage() {
  const navigate = useNavigate();
  const [status, setStatus] = useUrlParam("status", "PENDING");
  const [search, setSearch] = useUrlParam("search");
  const [from, setFrom] = useUrlParam("date_from");
  const [to, setTo] = useUrlParam("date_to");
  const [collector, setCollector] = useUrlParam("collector");
  const [minUzs, setMinUzs] = useUrlParam("min");
  const [maxUzs, setMaxUzs] = useUrlParam("max");
  const [page, setPage] = useUrlParam("page", "1");
  const [accepting, setAccepting] = useState<HandoverRow | null>(null);
  const [disputing, setDisputing] = useState<HandoverRow | null>(null);

  const amountMin = minUzs ? uzsToTiyin(minUzs) : null;
  const amountMax = maxUzs ? uzsToTiyin(maxUzs) : null;
  const list = useApi<Page<HandoverRow>>(`${BASE}/handovers/${qs({
    status, search, date_from: from, date_to: to, collector,
    amount_min: amountMin ?? "", amount_max: amountMax ?? "", page,
  })}`);
  const collectors = useApi<{ results: KassirCollector[] }>(`${BASE}/collectors/`);
  const rows = list.data?.results ?? [];
  const active = [search, from, to, collector, minUzs, maxUzs].filter(Boolean).length + (status !== "PENDING" ? 1 : 0);

  function reset() {
    for (const set of [setSearch, setFrom, setTo, setCollector, setMinUzs, setMaxUzs]) set("");
    setStatus("PENDING");
  }
  function done() {
    setAccepting(null);
    setDisputing(null);
    list.reload();
  }

  return (
    <>
      <PageHeader title="Topshirishlar" description="Pattachilardan kelgan naqd pul topshirishlari. Pulni sanab, qabul qiling yoki nizo oching." />
      <Card padded={false}>
        <div className="border-b border-[var(--color-line)] px-4 py-3">
          <Segmented
            label="Holat"
            value={status}
            onChange={(v) => { setStatus(v); setPage("1"); }}
            options={[
              { value: "PENDING", label: "Kutilmoqda" },
              { value: "CONFIRMED", label: "Qabul qilingan" },
              { value: "DISPUTED", label: "Nizoli" },
              { value: "CANCELLED", label: "Bekor qilingan" },
              { value: "ALL", label: "Barchasi" },
            ]}
          />
        </div>
        <FilterBar activeCount={active} onReset={reset} resultCount={list.data?.count ?? null}>
          <SearchInput className="min-w-[12rem] flex-1" placeholder="Raqam yoki pattachi" aria-label="Qidirish" value={search} onChange={(e) => { setSearch(e.target.value); setPage("1"); }} />
          <Select className="w-52" aria-label="Pattachi" value={collector} onChange={(e) => { setCollector(e.target.value); setPage("1"); }}>
            <option value="">Barcha pattachilar</option>
            {(collectors.data?.results ?? []).map((c) => <option key={c.public_id} value={c.public_id}>{c.full_name}</option>)}
          </Select>
          <Input className="w-32" inputMode="decimal" placeholder="Min so'm" aria-label="Minimal summa (so'm)" value={minUzs} onChange={(e) => { setMinUzs(e.target.value); setPage("1"); }} />
          <Input className="w-32" inputMode="decimal" placeholder="Max so'm" aria-label="Maksimal summa (so'm)" value={maxUzs} onChange={(e) => { setMaxUzs(e.target.value); setPage("1"); }} />
          <DateRangeFilter from={from} to={to} onChange={(next) => { setFrom(next.from); setTo(next.to); setPage("1"); }} />
        </FilterBar>
        {(minUzs && amountMin === null) || (maxUzs && amountMax === null) ? (
          <InlineAlert tone="warning" className="m-4">Summa faqat raqam bo'lishi kerak.</InlineAlert>
        ) : null}
        <ListState
          error={list.error}
          loading={list.initialLoading}
          empty={!rows.length}
          filtersActive={active > 0}
          onRetry={list.reload}
          onReset={reset}
          emptyTitle={status === "PENDING" ? "Kutilayotgan topshiriq yo'q" : "Topshiriq yo'q"}
          emptyDescription={status === "PENDING" ? "Pattachi topshirish yuborganda shu yerda paydo bo'ladi." : undefined}
        >
          <Table sticky>
            <caption className="sr-only">Topshirishlar ro'yxati</caption>
            <thead>
              <tr><Th>Raqam</Th><Th>Pattachi</Th><Th align="right">Summa</Th><Th>Yuborilgan</Th><Th>Holat</Th><Th>Izoh</Th><Th align="right">Amal</Th></tr>
            </thead>
            <tbody>
              {rows.map((row) => (
                <Tr key={row.public_id} onClick={() => navigate(`/kassir/handovers/${row.public_id}`)}>
                  <Td className="font-mono text-caption">{row.reference}</Td>
                  <Td>
                    <span className="block font-medium">{row.collector_name}</span>
                    <span className="num block text-caption text-[var(--color-ink-muted)]">{row.collector_phone_masked} · {row.sector_name}</span>
                  </Td>
                  <Td align="right"><MoneyCell tiyin={row.amount_tiyin} className="font-semibold" /></Td>
                  <Td className="num text-caption">{formatDateTime(row.created_at)}</Td>
                  <Td><HandoverStatusBadge status={row.status} /></Td>
                  <Td className="text-caption"><Truncate max="14rem">{row.dispute_note || row.note}</Truncate></Td>
                  <Td align="right"><RowActions row={row} onAccept={() => setAccepting(row)} onDispute={() => setDisputing(row)} /></Td>
                </Tr>
              ))}
            </tbody>
          </Table>
          <Pagination count={list.data?.count ?? 0} page={Number(page) || 1} pageSize={PAGE_SIZE} onChange={(p) => setPage(String(p))} />
        </ListState>
      </Card>
      <AcceptModal handover={accepting} onClose={() => setAccepting(null)} onDone={done} />
      <DisputeModal handover={disputing} onClose={() => setDisputing(null)} onDone={done} />
    </>
  );
}

// ---------------------------------------------------------------- tafsilot
export function KassirHandoverDetailPage() {
  const { id = "" } = useParams();
  const detail = useApi<HandoverDetail>(`${BASE}/handovers/${id}/`);
  const [accepting, setAccepting] = useState(false);
  const [disputing, setDisputing] = useState(false);
  const h = detail.data;

  if (detail.error) {
    return (
      <Card>
        <ApiErrorState error={detail.error} title="Topshiriq topilmadi" onRetry={detail.reload} />
        <div className="pb-4 text-center"><Link to="/kassir/handovers" className="text-body font-medium text-[var(--color-brand)] hover:underline">Topshirishlar ro'yxatiga</Link></div>
      </Card>
    );
  }
  if (!h) return <div className="space-y-3"><Skeleton className="h-24" /><Skeleton className="h-48" /></div>;

  function done() {
    setAccepting(false);
    setDisputing(false);
    detail.reload();
  }

  return (
    <>
      <Link to="/kassir/handovers" className="mb-3 inline-flex min-h-6 items-center gap-1 text-caption font-medium text-[var(--color-ink-muted)] hover:text-[var(--color-ink)]">← Topshirishlar</Link>
      <PageHeader
        title={`Topshiriq ${h.reference}`}
        meta={<HandoverStatusBadge status={h.status} />}
        actions={h.status === "PENDING" ? (
          <>
            <Button size="md" icon="check" onClick={() => setAccepting(true)}>Qabul qilish</Button>
            <Button size="md" variant="secondary" icon="alert" onClick={() => setDisputing(true)}>Nizo ochish</Button>
          </>
        ) : undefined}
      />
      {h.status === "CONFIRMED" ? (
        <InlineAlert tone="success" className="mb-4" title="Qabul qilingan — o'zgartirilmaydi">
          {formatDateTime(h.confirmed_at)} da {h.cashier_name ?? "kassir"} qabul qildi. Tuzatish faqat administrator orqali.
        </InlineAlert>
      ) : h.status === "DISPUTED" ? (
        <InlineAlert tone="danger" className="mb-4" title="Nizo ochilgan — administrator qarorini kutmoqda">
          {h.dispute_note}
        </InlineAlert>
      ) : null}

      <div className="grid gap-4 lg:grid-cols-3">
        <Section title="Ma'lumot" className="lg:col-span-2">
          <KeyValueGrid
            layout="grid"
            items={[
              { label: "Pattachi", value: h.collector_name, hint: `${h.collector_phone_masked} · ${h.sector_name}` },
              { label: "Summa", value: <span className="text-heading font-semibold">{formatMoney(h.amount_tiyin)}</span>, numeric: true },
              { label: "Yuborilgan", value: formatDateTime(h.created_at), numeric: true },
              { label: "To'lovlar soni", value: h.payment_count, numeric: true },
              { label: "Sanalgan summa", value: h.counted_amount_tiyin === null ? "—" : formatMoney(h.counted_amount_tiyin), numeric: true },
              { label: "Farq", value: h.mismatch_tiyin ? formatMoney(h.mismatch_tiyin) : "—", numeric: true },
              { label: "Pattachi izohi", value: h.collector_note ?? "—" },
              { label: "Kassir izohi", value: h.cashier_note ?? "—" },
              ...(h.resolution_note ? [{ label: "Administrator qarori", value: `${h.resolution_note}${h.resolved_by_name ? ` — ${h.resolved_by_name}` : ""}` }] : []),
              ...(h.cancel_reason ? [{ label: "Bekor qilish sababi", value: h.cancel_reason }] : []),
            ]}
          />
        </Section>
        <Section title="Kassa yozuvi">
          {h.cashbox_entry ? (
            <KeyValueGrid
              items={[
                { label: "Kirim", value: formatMoney(h.cashbox_entry.amount_tiyin), numeric: true },
                { label: "Sana", value: h.cashbox_entry.business_date.split("-").reverse().join("."), numeric: true },
                { label: "Kim", value: h.cashbox_entry.actor_name },
              ]}
            />
          ) : (
            <p className="text-body text-[var(--color-ink-muted)]">Kassa yozuvi faqat qabul qilingandan keyin paydo bo'ladi.</p>
          )}
        </Section>
      </div>

      <Section title="Tarix (audit)" className="mt-4">
        <Timeline
          empty="Hodisa yo'q"
          items={h.audit_timeline.map((e) => ({
            at: e.at,
            title: e.label,
            actor: e.actor,
            tone: e.outcome === "FAILURE" ? "danger" : e.action === "HANDOVER_CONFIRMED" ? "success" : "neutral",
            description: e.metadata.note ? String(e.metadata.note) : e.metadata.cashier_note ? String(e.metadata.cashier_note) : undefined,
          }))}
        />
      </Section>

      <AcceptModal handover={accepting ? h : null} onClose={() => setAccepting(false)} onDone={done} />
      <DisputeModal handover={disputing ? h : null} onClose={() => setDisputing(false)} onDone={done} />
    </>
  );
}
