/**
 * Naqd zanjiri — sotuvchi e'lonidan bankka topshirishgacha pulning har bir
 * bosqichi: oqim taxtasi, global jurnal, pattachilar qo'lidagi naqd va
 * kutilayotgan topshiriqlar.
 *
 * Backend: `admin/cash-chain/board|ledger/` (`cashbox.view`). Jurnal oralig'i
 * 93 kundan oshmaydi. Hech narsa shu yerda yozilmaydi — amallar mos
 * ro'yxatlarda (topshiriq, nizo, kassa).
 */

import { useState } from "react";
import { Link, useNavigate } from "react-router-dom";

import { ApiErrorState } from "@/components/ApiErrorState";
import { DateRangeFilter } from "@/components/DateRangeFilter";
import { ExportButton } from "@/components/ExportButton";
import { CashierSelect, CollectorSelect } from "@/components/LookupSelect";
import { MoneyCell } from "@/components/MoneyCell";
import { StatusBadge } from "@/components/StatusBadge";
import {
  Card,
  EmptyState,
  FilterBar,
  InlineAlert,
  NoPermission,
  NoResults,
  PageHeader,
  Pagination,
  SearchInput,
  Section,
  Select,
  Skeleton,
  Table,
  TableSkeleton,
  Tabs,
  Td,
  Th,
  Tr,
} from "@/components/ui";
import { useAuth } from "@/features/auth/AuthProvider";
import { DirectionBadge, LEDGER_LABEL } from "@/features/cashchain/labels";
import { EmbeddedList } from "@/features/operations/EmbeddedList";
import { qs } from "@/lib/api";
import type { CollectorRow, PageResponse } from "@/lib/analytics";
import { useUrlParam } from "@/lib/filters";
import { formatAgo, formatDate, formatDateTime, todayIso } from "@/lib/format";
import { formatMoney } from "@/lib/money";
import type { CashChainBoard, ChainLedgerRow } from "@/lib/types";
import { useApi } from "@/lib/useApi";

export function CashChainPage() {
  const { can } = useAuth();
  const [tab, setTab] = useUrlParam("tab", "board");
  if (!can("cashbox.view")) {
    return (
      <>
        <PageHeader title="Naqd zanjiri" />
        <Card><NoPermission description="Naqd zanjiri cashbox.view ruxsatini talab qiladi." /></Card>
      </>
    );
  }
  return (
    <>
      <PageHeader
        title="Naqd zanjiri"
        description="Sotuvchi → pattachi → kassir → kassa → bank. Har bir so'm qayerda ekanini shu yerda ko'rasiz."
      />
      <div className="mb-4">
        <Tabs
          label="Naqd zanjiri bo'limlari"
          value={tab}
          onChange={setTab}
          tabs={[
            { value: "board", label: "Oqim" },
            { value: "ledger", label: "Umumiy jurnal" },
            { value: "balances", label: "Pattachilar qo'lida" },
            { value: "handovers", label: "Topshiriqlar" },
          ]}
        />
      </div>
      {tab === "board" ? <Board /> : null}
      {tab === "ledger" ? <GlobalLedger /> : null}
      {tab === "balances" ? <Balances /> : null}
      {tab === "handovers" ? <EmbeddedList kind="handovers" fixed={{}} initialStatus="PENDING" emptyTitle="Kutilayotgan topshiriq yo'q" /> : null}
    </>
  );
}

// ================================================================ oqim
function Board() {
  const [range, setRange] = useState({ from: todayIso(), to: todayIso() });
  const { data, initialLoading, error, reload } = useApi<CashChainBoard>(
    `/admin/cash-chain/board/${qs({ date_from: range.from, date_to: range.to })}`,
    { refreshMs: 60_000 },
  );
  return (
    <>
      <Card className="mb-4">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <DateRangeFilter from={range.from} to={range.to} onChange={(next) => setRange({ from: next.from || todayIso(), to: next.to || todayIso() })} />
          <p className="text-xs text-[var(--color-ink-muted)]">
            «Hozir» — joriy holat (davrga bog'liq emas); «davr» — tanlangan oraliqdagi harakat. Kartani bosing — tegishli ro'yxat ochiladi.
          </p>
        </div>
      </Card>
      {error ? (
        <Card><ApiErrorState error={error} title="Oqim yuklanmadi" onRetry={reload} /></Card>
      ) : initialLoading || !data ? (
        <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-4">{Array.from({ length: 8 }, (_, i) => <Skeleton key={i} className="h-28" />)}</div>
      ) : !data.cash_chain_available ? (
        <Card><EmptyState title="Bozor qamrovi yo'q" description="Naqd zanjiri bozor darajasidagi qamrovda ko'rinadi." /></Card>
      ) : (
        <>
          {data.disputed_handovers.count ? (
            <InlineAlert className="mb-4" tone="danger" title={`${data.disputed_handovers.count} ta nizoli topshiriq — ${formatMoney(data.disputed_handovers.amount_tiyin)}`}>
              Bu pul hali pattachi javobgarligida. <Link className="underline" to="/disputes">Nizolarni hal qilish →</Link>
            </InlineAlert>
          ) : null}
          <ol className="grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
            {data.stages.map((stage, index) => (
              <li key={stage.key}>
                <Link
                  to={stage.link}
                  className="group flex h-full flex-col rounded-[var(--radius-card)] border border-[var(--color-line)] bg-[var(--color-surface)] p-4 transition-colors hover:border-[var(--color-brand)]"
                >
                  <span className="flex items-center justify-between text-xs text-[var(--color-ink-muted)]">
                    <span className="num">{index + 1}-bosqich</span>
                    <span className={`rounded px-1.5 py-0.5 text-[10.5px] font-semibold ${stage.kind === "now" ? "bg-[var(--color-brand-soft)] text-[var(--color-brand-ink)]" : "bg-[var(--color-surface-sunken)]"}`}>
                      {stage.kind === "now" ? "hozir" : "davr"}
                    </span>
                  </span>
                  <span className="mt-1 font-medium">{stage.label}</span>
                  <span className="num mt-2 text-[22px] font-semibold leading-7"><MoneyCell tiyin={stage.amount_tiyin} tone={stage.amount_tiyin < 0 ? "negative" : "default"} /></span>
                  <span className="mt-auto pt-1 text-xs text-[var(--color-ink-muted)]">
                    {stage.key === "holding" || stage.key === "cashbox" ? "" : `${stage.count} ta · `}{stage.hint}
                  </span>
                </Link>
              </li>
            ))}
          </ol>
          <p className="mt-3 text-xs text-[var(--color-ink-muted)]">
            Davr: {formatDate(data.date_from)} — {formatDate(data.date_to)}. Bankka topshirish kassadan chiqim bo'lgani uchun manfiy ko'rsatiladi.
          </p>
        </>
      )}
    </>
  );
}

// ================================================================ jurnal
const TYPES = Object.keys(LEDGER_LABEL);

function GlobalLedger() {
  const [range, setRange] = useUrlRange();
  const [type, setType] = useUrlParam("type");
  const [collector, setCollector] = useUrlParam("collector");
  const [cashier, setCashier] = useUrlParam("cashier");
  const [search, setSearch] = useUrlParam("q");
  const [page, setPage] = useState(1);
  const navigate = useNavigate();
  const filters = { date_from: range.from, date_to: range.to, type, collector, cashier, q: search };
  const { data, initialLoading, error, reload } = useApi<PageResponse<ChainLedgerRow>>(`/admin/cash-chain/ledger/${qs({ ...filters, page, page_size: 50 })}`);
  const activeCount = [type, collector, cashier, search].filter(Boolean).length;
  const reset = () => { setType(""); setCollector(""); setCashier(""); setSearch(""); setPage(1); };
  return (
    <Card padded={false}>
      <FilterBar
        activeCount={activeCount}
        onReset={reset}
        resultCount={data?.count ?? null}
        actions={<ExportButton path={`/admin/cash-chain/ledger/${qs(filters)}`} filename="naqd-zanjiri.csv" />}
      >
        <SearchInput className="min-w-[12rem] flex-1" placeholder="Sotuvchi, joy, raqam" aria-label="Qidirish" value={search} onChange={(e) => { setSearch(e.target.value); setPage(1); }} />
        <Select className="w-52" aria-label="Hodisa" value={type} onChange={(e) => { setType(e.target.value); setPage(1); }}>
          <option value="">Barcha hodisalar</option>
          {TYPES.map((t) => <option key={t} value={t}>{LEDGER_LABEL[t]}</option>)}
        </Select>
        <CollectorSelect className="w-44" value={collector} onChange={(v) => { setCollector(v); setPage(1); }} />
        <CashierSelect className="w-44" value={cashier} onChange={(v) => { setCashier(v); setPage(1); }} />
        <DateRangeFilter from={range.from} to={range.to} onChange={(next) => { setRange(next); setPage(1); }} />
      </FilterBar>
      {error ? (
        <ApiErrorState error={error} title="Jurnal yuklanmadi" onRetry={reload} />
      ) : initialLoading ? (
        <TableSkeleton />
      ) : !data?.results.length ? (
        activeCount ? <NoResults onReset={reset} /> : <EmptyState compact title="Bu davrda naqd hodisasi yo'q" description="Sukut bo'yicha oxirgi 7 kun ko'rsatiladi (maksimal 93 kun)." />
      ) : (
        <>
          <Table sticky>
            <thead>
              <tr><Th>Vaqt</Th><Th>Hodisa</Th><Th>Yo'nalish</Th><Th>Sotuvchi / joy</Th><Th>Pattachi</Th><Th>Kassir</Th><Th align="right">Summa</Th><Th>Holat</Th></tr>
            </thead>
            <tbody>
              {data.results.map((row, index) => (
                <Tr key={`${row.link}-${row.type}-${index}`} onClick={() => navigate(row.link)}>
                  <Td className="num whitespace-nowrap text-xs">{formatDateTime(row.at)}</Td>
                  <Td>
                    <span className="font-medium">{LEDGER_LABEL[row.type] ?? row.type}</span>
                    {row.reference ? <span className="num block text-xs text-[var(--color-ink-muted)]">{row.reference}</span> : null}
                  </Td>
                  <Td><DirectionBadge value={row.direction} /></Td>
                  <Td className="text-xs">{row.seller ?? "—"}{row.shop ? ` · ${row.shop}` : ""}</Td>
                  <Td className="text-xs">{row.collector ?? "—"}</Td>
                  <Td className="text-xs">{row.cashier ?? "—"}</Td>
                  <Td align="right"><MoneyCell tiyin={row.amount_tiyin} /></Td>
                  <Td><StatusBadge value={row.status} /></Td>
                </Tr>
              ))}
            </tbody>
          </Table>
          <Pagination count={data.count} page={page} pageSize={50} onChange={setPage} />
        </>
      )}
    </Card>
  );
}

function useUrlRange(): [{ from: string; to: string }, (next: { from: string; to: string }) => void] {
  const [from, setFrom] = useUrlParam("date_from");
  const [to, setTo] = useUrlParam("date_to");
  return [{ from, to }, (next) => { setFrom(next.from); setTo(next.to); }];
}

// ================================================================ qo'ldagi naqd
function Balances() {
  const navigate = useNavigate();
  const { data, initialLoading, error, reload } = useApi<PageResponse<CollectorRow>>(
    "/admin/analytics/collectors/?range=today&sort=-cash_in_hand_tiyin&page_size=100",
    { refreshMs: 60_000 },
  );
  const rows = (data?.results ?? []).filter((r) => (r.cash_in_hand_tiyin ?? 0) !== 0 || r.pending_handover_count);
  const total = rows.reduce((sum, r) => sum + (r.cash_in_hand_tiyin ?? 0), 0);
  return (
    <Section
      title="Pattachilar qo'lidagi naqd"
      description={data ? `Jami ${formatMoney(total)} — kassir tasdiqlamaguncha pattachi javobgarligida` : undefined}
      bodyClassName="p-0"
    >
      {error ? (
        <ApiErrorState error={error} onRetry={reload} />
      ) : initialLoading ? (
        <TableSkeleton rows={5} />
      ) : !rows.length ? (
        <EmptyState compact title="Hech kimning qo'lida naqd yo'q" description="Barcha naqd kassaga topshirilgan." />
      ) : (
        <Table>
          <thead><tr><Th>Pattachi</Th><Th>Sektorlar</Th><Th align="right">Qo'lida</Th><Th align="right">Kassir kutmoqda</Th><Th align="right">Oxirgi faollik</Th></tr></thead>
          <tbody>
            {rows.map((row) => (
              <Tr key={row.public_id} onClick={() => navigate(`/collectors/${row.public_id}?tab=ledger`)}>
                <Td className="font-medium">{row.full_name}</Td>
                <Td className="text-xs">{row.sectors.map((s) => s.code).join(", ") || "—"}</Td>
                <Td align="right"><MoneyCell tiyin={row.cash_in_hand_tiyin} tone={(row.cash_in_hand_tiyin ?? 0) < 0 ? "negative" : "cash"} className="font-semibold" /></Td>
                <Td align="right">
                  <MoneyCell tiyin={row.pending_handover_tiyin} zeroDash />
                  {row.pending_handover_count ? <span className="num ml-1 text-[11px] text-[var(--color-ink-muted)]">×{row.pending_handover_count}</span> : null}
                </Td>
                <Td align="right" className="text-xs text-[var(--color-ink-muted)]">{formatAgo(row.last_activity_at)}</Td>
              </Tr>
            ))}
          </tbody>
        </Table>
      )}
    </Section>
  );
}
