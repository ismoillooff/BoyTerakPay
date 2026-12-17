/**
 * Pattachi 360° — bitta sahifada: kim, qancha yig'di, qancha topshirdi,
 * qo'lida qancha va NIMA UCHUN (ledger tiyinma-tiyin tushuntiradi).
 *
 * Naqd raqamlari `cashbox.view` talab qiladi — ruxsat bo'lmasa backend `null`
 * qaytaradi va UI «—» ko'rsatadi (nol emas). Barcha yozuv amallari mavjud
 * domen servislari orqali: sektor biriktirish/olish, topshiriq amallari.
 */

import { Fragment, useMemo, useState } from "react";
import { Link, useParams } from "react-router-dom";

import { ApiErrorState } from "@/components/ApiErrorState";
import { BarChart, ChartState, RankBars } from "@/components/charts";
import { DateRangeFilter } from "@/components/DateRangeFilter";
import { EntityHeader } from "@/components/EntityHeader";
import { ExportButton } from "@/components/ExportButton";
import { MoneyCell } from "@/components/MoneyCell";
import { StatGrid } from "@/components/StatGrid";
import { StatusBadge } from "@/components/StatusBadge";
import {
  Badge,
  Button,
  Card,
  EmptyState,
  FilterBar,
  InlineAlert,
  Input,
  NoPermission,
  NoResults,
  Pagination,
  SearchInput,
  Section,
  Select,
  Table,
  TableSkeleton,
  Tabs,
  Td,
  Th,
  Tr,
  statusLabel,
} from "@/components/ui";
import { UserAuditPanel } from "@/features/audit/UserAuditPanel";
import { useAuth } from "@/features/auth/AuthProvider";
import { DirectionBadge, LEDGER_LABEL } from "@/features/cashchain/labels";
import { SectorAssignments } from "@/features/collectors/CollectorPages";
import { AssignedPlacesSection } from "@/features/collectors/PlaceAssignments";
import { EmbeddedList } from "@/features/operations/EmbeddedList";
import { qs } from "@/lib/api";
import type { CollectorDetail, CollectorShopRow, PageResponse } from "@/lib/analytics";
import { useGlobalFilters, useUrlParam } from "@/lib/filters";
import { formatAgo, formatBucket, formatBucketLong, formatDate, formatDateTime, todayIso } from "@/lib/format";
import { formatMoney, formatPercent, formatUzs, formatUzsShort } from "@/lib/money";
import type {
  CashCollectedRow,
  CollectorAssignmentRow,
  CollectorLedger,
  CollectorOverview,
  CollectorVisits,
  Paginated,
} from "@/lib/types";
import { useApi } from "@/lib/useApi";

type TabKey =
  | "overview" | "collected" | "declarations" | "handovers" | "ledger"
  | "assignments" | "visits" | "issues" | "performance" | "audit";

const money = (value: number | null | undefined) => (value === null || value === undefined ? "—" : formatUzsShort(value));

export function Collector360Page() {
  const { id = "" } = useParams();
  const { can } = useAuth();
  const [tab, setTab] = useUrlParam("tab", "overview");
  // Umumiy kartalardan «?tab=declarations&status=…» bilan kelinganda filtr tayyor bo'lsin.
  const [declarationStatus] = useUrlParam("status", "");
  const overview = useApi<CollectorOverview>(`/admin/collectors/${id}/overview/`, { refreshMs: 60_000 });
  const data = overview.data;
  const showCash = can("cashbox.view");

  if (overview.error) {
    return (
      <Card>
        <ApiErrorState error={overview.error} title="Pattachi topilmadi" onRetry={overview.reload} />
      </Card>
    );
  }

  const k = data?.kpis;
  const tabs: Array<{ value: TabKey; label: string; count?: number | null }> = [
    { value: "overview", label: "Umumiy" },
    ...(showCash ? [{ value: "collected" as const, label: "Yig'ilgan naqd" }] : []),
    { value: "declarations", label: "Naqd e'lonlari", count: k?.waiting_declaration_count || null },
    ...(showCash
      ? [
          { value: "handovers" as const, label: "Kassaga topshirish", count: k?.pending_handover_count || null },
          { value: "ledger" as const, label: "Qoldiq jurnali" },
        ]
      : []),
    { value: "assignments", label: "Biriktirmalar" },
    { value: "visits", label: "Marshrut va tashrif" },
    { value: "issues", label: "Muammolar" },
    { value: "performance", label: "Samaradorlik" },
    ...(can("audit.view") ? [{ value: "audit" as const, label: "Audit" }] : []),
  ];
  const active = (tabs.some((t) => t.value === tab) ? tab : "overview") as TabKey;

  return (
    <>
      <EntityHeader
        backTo="/collectors"
        backLabel="Pattachilar ro'yxati"
        icon="collector"
        title={data?.collector.full_name ?? "Yuklanmoqda…"}
        status={data?.collector.status}
        subtitle={data ? `${data.collector.phone} · ${data.collector.markets.join(", ") || "bozor yo'q"}` : undefined}
        actions={
          data ? (
            <Link to={`/users/${data.collector.public_id}`}>
              <Button variant="secondary" size="sm" icon="user">Profil</Button>
            </Link>
          ) : null
        }
        facts={
          data
            ? [
                { label: "Sektorlar", value: data.collector.sectors.map((s) => s.code).join(", ") || "—" },
                { label: "Faol joylar", value: k?.assigned_shop_count ?? "—" },
                { label: "Telegram", value: data.collector.telegram_linked ? "ulangan" : "ulanmagan" },
                { label: "Reyting (oy)", value: k?.rank ? `${k.rank} / ${k.rank_of}` : "—" },
                { label: "Oxirgi faollik", value: formatAgo(data.collector.last_activity_at) },
              ]
            : []
        }
      />

      <div className="mb-4">
        <Tabs label="Pattachi bo'limlari" tabs={tabs} value={active} onChange={setTab} />
      </div>

      {active === "overview" ? <OverviewTab data={data} loading={overview.initialLoading} showCash={showCash} id={id} /> : null}
      {active === "collected" ? <CashCollectedTab id={id} /> : null}
      {active === "declarations" && data ? (
        <EmbeddedList kind="cash" fixed={{ collector: data.collector.id }} emptyTitle="Naqd e'loni yo'q" initialStatus={declarationStatus} />
      ) : null}
      {active === "handovers" && data ? (
        <EmbeddedList kind="handovers" fixed={{ collector: data.collector.id }} emptyTitle="Topshiriq yo'q" />
      ) : null}
      {active === "ledger" ? <LedgerTab id={id} /> : null}
      {active === "assignments" && data ? <AssignmentsTab id={id} data={data} onChanged={overview.reload} /> : null}
      {active === "visits" ? <VisitsTab id={id} /> : null}
      {active === "issues" && data ? (
        <EmbeddedList kind="issues" fixed={{ collector: data.collector.id }} emptyTitle="Muammo yuborilmagan" />
      ) : null}
      {active === "performance" ? <PerformanceTab id={id} /> : null}
      {active === "audit" ? <UserAuditPanel userId={id} /> : null}
    </>
  );
}

// ================================================================ umumiy
function OverviewTab({ data, loading, showCash, id }: { data: CollectorOverview | null; loading: boolean; showCash: boolean; id: string }) {
  const k = data?.kpis;
  return (
    <>
      {data?.alerts.length ? (
        <div className="mb-4 grid gap-2">
          {data.alerts.map((alert) => (
            <InlineAlert key={alert.title} tone={alert.severity === "high" ? "danger" : "warning"} title={alert.title}>
              {alert.detail}
            </InlineAlert>
          ))}
        </div>
      ) : null}
      {showCash ? (
        <StatGrid
          loading={loading}
          columns={4}
          className="mb-4"
          items={[
            { label: "Bugun yig'di", value: money(k?.collected_today_tiyin), tone: "cash" },
            { label: "Shu hafta", value: money(k?.collected_week_tiyin) },
            { label: "Shu oy", value: money(k?.collected_month_tiyin) },
            {
              label: "Qo'lida",
              value: money(k?.in_hand_tiyin),
              tone: (k?.in_hand_tiyin ?? 0) > 0 ? "warning" : "muted",
              info: "Tasdiqlangan naqd to'lovlar − kassir tasdiqlagan topshiriqlar. Tafsiloti «Qoldiq jurnali»da.",
              href: `/collectors/${id}?tab=ledger`,
            },
            { label: "Bugun topshirdi", value: money(k?.handed_over_today_tiyin), tone: "positive" },
            { label: "Jami topshirgan", value: money(k?.handed_over_total_tiyin) },
            {
              label: "Kassir kutmoqda",
              value: money(k?.pending_handover_tiyin),
              hint: `${k?.pending_handover_count ?? 0} ta topshiriq`,
              href: `/collectors/${id}?tab=handovers`,
            },
            {
              label: "Nizoli topshiriq",
              value: k?.disputed_handover_count ?? "—",
              tone: k?.disputed_handover_count ? "negative" : "muted",
              href: `/collectors/${id}?tab=handovers`,
            },
          ]}
        />
      ) : (
        <InlineAlert className="mb-4" tone="info">Naqd summalari cashbox.view ruxsatini talab qiladi.</InlineAlert>
      )}
      <StatGrid
        loading={loading}
        columns={4}
        className="mb-4"
        items={[
          {
            label: "Bugungi yig'im rejasi",
            value: money(k?.today_plan_tiyin),
            info: "Portfeldagi joylarning bugungi hisoblanmalari (backend hisoblaydi).",
            tone: "debt",
          },
          {
            label: "Bugun yig'ilgan naqd",
            value: money(k?.collected_today_tiyin),
            tone: "cash",
            href: `/collectors/${id}?tab=collected`,
          },
          {
            label: "Rejadan qoldiq",
            value: money(k?.today_remaining_tiyin),
            info: "Reja − shu pattachi bugun olgan naqd. Online/QR to'lovlar bu yerga kirmaydi.",
            tone: (k?.today_remaining_tiyin ?? 0) > 0 ? "warning" : "positive",
          },
          {
            label: "Portfel qarzi",
            value: money(k?.portfolio_outstanding_tiyin),
            hint: k ? `${k.debtor_shop_count} ta qarzdor joy` : undefined,
            tone: (k?.portfolio_outstanding_tiyin ?? 0) > 0 ? "debt" : "muted",
          },
        ]}
      />
      <StatGrid
        loading={loading}
        columns={4}
        className="mb-4"
        items={[
          {
            label: "Tasdiqlagan e'lon",
            value: k?.confirmed_declaration_count ?? "—",
            tone: "positive",
            href: `/collectors/${id}?tab=declarations&status=COLLECTOR_CONFIRMED`,
          },
          {
            label: "Sotuvchi bekor qilgan",
            value: k?.cancelled_declaration_count ?? "—",
            hint: k ? `jami ${k.declaration_count}` : undefined,
            tone: "muted",
            href: `/collectors/${id}?tab=declarations&status=CANCELLED`,
          },
          {
            label: "Nizoli e'lon",
            value: k?.disputed_declaration_count ?? "—",
            tone: k?.disputed_declaration_count ? "negative" : "muted",
            href: `/collectors/${id}?tab=declarations&status=DISPUTED`,
          },
          {
            label: "Reyting (shu oy)",
            value: k?.rank ? `${k.rank} / ${k.rank_of}` : "—",
            hint: "shu oy yig'ilgan naqd bo'yicha",
          },
        ]}
      />
      <StatGrid
        loading={loading}
        columns={4}
        items={[
          {
            label: "Tasdiq kutayotgan e'lon",
            value: k?.waiting_declaration_count ?? "—",
            hint: k ? `${formatUzsShort(k.waiting_declaration_tiyin)}` : undefined,
            tone: k?.waiting_declaration_count ? "warning" : "muted",
            href: `/collectors/${id}?tab=declarations`,
          },
          { label: "Rad etilgan e'lon", value: k?.rejected_declaration_count ?? "—", hint: k ? `jami ${k.declaration_count}` : undefined },
          { label: "Qarzdor joylar", value: k?.debtor_shop_count ?? "—", tone: k?.debtor_shop_count ? "debt" : "muted" },
          {
            label: "Bugungi tashrif",
            value: k ? `${k.visited_today} / ${k.assigned_shop_count}` : "—",
            hint: k?.efficiency_pct !== null && k?.efficiency_pct !== undefined ? `${k.efficiency_pct}% qamrov` : undefined,
            href: `/collectors/${id}?tab=visits`,
          },
        ]}
      />
    </>
  );
}

// ================================================================ yig'ilgan naqd
function CashCollectedTab({ id }: { id: string }) {
  const [status, setStatus] = useState("");
  const [search, setSearch] = useState("");
  const [range, setRange] = useState({ from: "", to: "" });
  const [page, setPage] = useState(1);
  const [open, setOpen] = useState<string | null>(null);
  const filters = { status, q: search, date_from: range.from, date_to: range.to };
  const base = `/admin/collectors/${id}/cash-collected/`;
  const { data, initialLoading, error, reload } = useApi<Paginated<CashCollectedRow>>(`${base}${qs({ ...filters, page, page_size: 25 })}`);
  const filtered = Boolean(status || search || range.from || range.to);
  const reset = () => { setStatus(""); setSearch(""); setRange({ from: "", to: "" }); setPage(1); };

  return (
    <Card padded={false}>
      <FilterBar
        activeCount={filtered ? 1 : 0}
        onReset={reset}
        resultCount={data?.count ?? null}
        actions={<ExportButton path={`${base}${qs(filters)}`} filename="pattachi-naqd.csv" />}
      >
        <SearchInput className="min-w-[12rem] flex-1" placeholder="Sotuvchi yoki joy" aria-label="Qidirish" value={search} onChange={(e) => { setSearch(e.target.value); setPage(1); }} />
        <Select className="w-40" aria-label="Holat" value={status} onChange={(e) => { setStatus(e.target.value); setPage(1); }}>
          <option value="">Barcha holat</option>
          {["CONFIRMED", "REVERSED", "PENDING", "FAILED"].map((s) => <option key={s} value={s}>{statusLabel(s)}</option>)}
        </Select>
        <DateRangeFilter from={range.from} to={range.to} onChange={(next) => { setRange(next); setPage(1); }} />
      </FilterBar>
      {error ? (
        <ApiErrorState error={error} title="Naqd to'lovlar yuklanmadi" onRetry={reload} />
      ) : initialLoading ? (
        <TableSkeleton rows={6} />
      ) : !data?.results.length ? (
        filtered ? <NoResults onReset={reset} /> : <EmptyState compact title="Naqd qabul qilinmagan" />
      ) : (
        <>
          <Table>
            <thead>
              <tr><Th>Vaqt</Th><Th>Sotuvchi</Th><Th>Joy</Th><Th>Manba</Th><Th align="right">Summa</Th><Th>Holat</Th><Th align="right">Qarz kunlari</Th></tr>
            </thead>
            <tbody>
              {data.results.map((row) => (
                <Fragment key={row.public_id}>
                  <Tr onClick={() => setOpen(open === row.public_id ? null : row.public_id)}>
                    <Td className="num whitespace-nowrap text-xs">{formatDateTime(row.confirmed_at)}</Td>
                    <Td className="font-medium">{row.seller ?? "—"}</Td>
                    <Td><span className="num">{row.shop ?? "—"}</span> <span className="text-xs text-[var(--color-ink-muted)]">{row.sector}</span></Td>
                    <Td><StatusBadge value={row.source} /></Td>
                    <Td align="right"><MoneyCell tiyin={row.amount_tiyin} className="font-medium" /></Td>
                    <Td><StatusBadge value={row.status} /></Td>
                    <Td align="right" className="num text-xs">{row.allocations.length} {open === row.public_id ? "▾" : "▸"}</Td>
                  </Tr>
                  {open === row.public_id ? (
                    <tr>
                      <td colSpan={7} className="border-t border-[var(--color-line-soft)] bg-[var(--color-surface-muted)] px-4 py-3 text-xs">
                        <p className="mb-2 text-[var(--color-ink-soft)]">
                          FIFO taqsimoti: eng eski qarz kunidan boshlab.{" "}
                          <Link className="text-[var(--color-brand)] hover:underline" to={`/payments/${row.public_id}`}>To'lov tafsiloti →</Link>
                        </p>
                        {row.allocations.length ? (
                          <div className="flex flex-wrap gap-1.5">
                            {row.allocations.map((a) => (
                              <span key={a.billing_date} className="num rounded border border-[var(--color-line)] bg-[var(--color-surface)] px-2 py-0.5">
                                {formatDate(a.billing_date)} · {formatUzs(a.amount_tiyin)}
                              </span>
                            ))}
                          </div>
                        ) : (
                          <span className="text-[var(--color-ink-muted)]">Taqsimot yo'q (to'lov tasdiqlanmagan yoki avans).</span>
                        )}
                        {row.amount_tiyin !== row.allocated_tiyin && row.status === "CONFIRMED" ? (
                          <p className="mt-2 text-[var(--color-warning)]">Taqsimlanmagan qoldiq: {formatMoney(row.amount_tiyin - row.allocated_tiyin)}</p>
                        ) : null}
                      </td>
                    </tr>
                  ) : null}
                </Fragment>
              ))}
            </tbody>
          </Table>
          <Pagination count={data.count} page={page} pageSize={25} onChange={setPage} />
        </>
      )}
    </Card>
  );
}

// ================================================================ qoldiq jurnali
function LedgerTab({ id }: { id: string }) {
  const [range, setRange] = useState({ from: "", to: "" });
  const [page, setPage] = useState(1);
  const dates = { date_from: range.from, date_to: range.to };
  const base = `/admin/collectors/${id}/cash-ledger/`;
  const { data, initialLoading, error, reload } = useApi<CollectorLedger>(`${base}${qs({ ...dates, page, page_size: 50 })}`);

  return (
    <>
      {data && !data.consistent ? (
        <InlineAlert className="mb-4" tone="danger" title="Jurnal va formula mos emas">
          Hodisalar yig'indisi joriy qoldiqqa teng emas. Bu ma'lumot yaxlitligi muammosi — texnik jamoaga xabar bering.
        </InlineAlert>
      ) : null}
      <StatGrid
        loading={initialLoading}
        columns={4}
        className="mb-4"
        items={[
          { label: "Boshlang'ich qoldiq", value: formatMoney(data?.opening_balance_tiyin ?? 0), info: "Tanlangan davrdan oldingi barcha hodisalar yig'indisi." },
          { label: "Kirim", value: formatMoney(data?.totals.in_tiyin ?? 0), tone: "cash" },
          { label: "Chiqim", value: formatMoney(data?.totals.out_tiyin ?? 0), tone: "positive" },
          {
            label: "Yakuniy qoldiq",
            value: formatMoney(data?.closing_balance_tiyin ?? 0),
            hint: data ? (data.consistent ? <Badge value="ok" label="formula bilan mos" tone="success" /> : <Badge value="bad" label="mos emas" tone="danger" />) : undefined,
          },
        ]}
      />
      <Card padded={false}>
        <FilterBar
          activeCount={range.from || range.to ? 1 : 0}
          onReset={() => { setRange({ from: "", to: "" }); setPage(1); }}
          resultCount={data?.count ?? null}
          actions={<ExportButton path={`${base}${qs(dates)}`} filename="pattachi-ledger.csv" />}
        >
          <DateRangeFilter from={range.from} to={range.to} onChange={(next) => { setRange(next); setPage(1); }} />
          {data ? (
            <span className="text-xs text-[var(--color-ink-muted)]">
              Joriy qoldiq: <b className="num">{formatMoney(data.current_balance_tiyin)}</b> · kassir kutmoqda {formatMoney(data.pending_handover_tiyin)}
              {data.disputed_handover_tiyin ? ` · nizoli ${formatMoney(data.disputed_handover_tiyin)}` : ""}
            </span>
          ) : null}
        </FilterBar>
        {error ? (
          <ApiErrorState error={error} title="Jurnal yuklanmadi" onRetry={reload} />
        ) : initialLoading ? (
          <TableSkeleton />
        ) : !data?.results.length ? (
          <EmptyState compact title="Bu davrda naqd hodisasi yo'q" />
        ) : (
          <>
            <Table sticky>
              <thead>
                <tr><Th>Vaqt</Th><Th>Hodisa</Th><Th>Yo'nalish</Th><Th>Sotuvchi / raqam</Th><Th align="right">Summa</Th><Th align="right">Ta'sir</Th><Th align="right">Qoldiq</Th></tr>
              </thead>
              <tbody>
                {data.results.map((row, index) => (
                  <Tr key={`${row.source_public_id}-${row.type}-${index}`}>
                    <Td className="num whitespace-nowrap text-xs">{formatDateTime(row.at)}</Td>
                    <Td>
                      <Link to={row.link} className="font-medium hover:underline">{LEDGER_LABEL[row.type] ?? row.type}</Link>
                      <span className="block max-w-[22rem] truncate text-xs text-[var(--color-ink-muted)]">{row.note}</span>
                    </Td>
                    <Td><DirectionBadge value={row.direction} /></Td>
                    <Td className="text-xs">{row.seller ? `${row.seller}${row.shop ? ` · ${row.shop}` : ""}` : row.reference ?? "—"}</Td>
                    <Td align="right"><MoneyCell tiyin={row.amount_tiyin} /></Td>
                    <Td align="right"><MoneyCell tiyin={row.effect_tiyin} tone="auto" zeroDash /></Td>
                    <Td align="right"><MoneyCell tiyin={row.balance_after_tiyin} className="font-semibold" /></Td>
                  </Tr>
                ))}
              </tbody>
            </Table>
            <Pagination count={data.count} page={page} pageSize={50} onChange={setPage} />
          </>
        )}
      </Card>
    </>
  );
}

// ================================================================ biriktirmalar
function AssignmentsTab({ id, data, onChanged }: { id: string; data: CollectorOverview; onChanged: () => void }) {
  const { can } = useAuth();
  const history = useApi<{ results: CollectorAssignmentRow[] }>(`/admin/collectors/${id}/assignments/list/`);
  const shops = useApi<PageResponse<CollectorShopRow>>(`/admin/analytics/collectors/${id}/shops/?page_size=200`);
  function changed() {
    onChanged();
    history.reload();
    shops.reload();
  }
  return (
    <div className="grid gap-4">
      <Section
        title="Faol sektorlar"
        description="Sektordan olish qo'ldagi naqdni o'zgartirmaydi — u topshirish orqali yopiladi."
        actions={can("role.assign") ? <SectorAssignments collectorId={id} sectors={data.collector.sectors} onChanged={changed} /> : undefined}
      >
        {data.collector.sectors.length ? (
          <div className="flex flex-wrap gap-2">
            {data.collector.sectors.map((s) => (
              <span key={s.id} className="rounded border border-[var(--color-line)] px-2 py-1 text-[13px]"><b>{s.code}</b> — {s.name}</span>
            ))}
          </div>
        ) : (
          <EmptyState compact title="Faol sektor yo'q" />
        )}
      </Section>

      <AssignedPlacesSection collectorId={id} collectorName={data.collector.full_name} onChanged={changed} />

      <Section title="Sektor biriktirmalari tarixi">
        {history.error ? (
          <ApiErrorState error={history.error} onRetry={history.reload} />
        ) : history.initialLoading ? (
          <TableSkeleton rows={3} />
        ) : !history.data?.results.length ? (
          <EmptyState compact title="Tarix yo'q" />
        ) : (
          <Table>
            <thead><tr><Th>Sektor</Th><Th>Bozor</Th><Th>Holat</Th><Th>Boshlangan</Th><Th>Tugagan</Th><Th>Kim biriktirdi</Th><Th>Sabab</Th></tr></thead>
            <tbody>
              {history.data.results.map((row) => (
                <Tr key={row.id}>
                  <Td><b>{row.sector}</b> <span className="text-xs text-[var(--color-ink-muted)]">{row.sector_name}</span></Td>
                  <Td className="text-xs">{row.market}</Td>
                  <Td><StatusBadge value={row.status} /></Td>
                  <Td className="num text-xs">{formatDateTime(row.valid_from)}</Td>
                  <Td className="num text-xs">{row.valid_to ? formatDateTime(row.valid_to) : "—"}</Td>
                  <Td className="text-xs">{row.assigned_by ?? "—"}</Td>
                  <Td className="text-xs">{row.revoke_reason ?? "—"}</Td>
                </Tr>
              ))}
            </tbody>
          </Table>
        )}
      </Section>

      <Section title="Portfel: savdo joylari" description="Sektorlardagi joylar (boshqa pattachiga berilganlarsiz) va aniq biriktirilgan joylar — qarz va oxirgi to'lov">
        {shops.error ? (
          <ApiErrorState error={shops.error} onRetry={shops.reload} />
        ) : shops.initialLoading ? (
          <TableSkeleton rows={5} />
        ) : !shops.data?.results.length ? (
          <EmptyState compact title="Savdo joyi yo'q" />
        ) : (
          <Table>
            <thead>
              <tr><Th>Joy</Th><Th>Sotuvchi</Th><Th align="right">Kunlik tarif</Th><Th align="right">Qarz</Th><Th>Bugun</Th><Th align="right">Oxirgi to'lov</Th></tr>
            </thead>
            <tbody>
              {shops.data.results.map((row) => (
                <Tr key={row.place_public_id}>
                  <Td><span className="num font-medium">{row.code}</span> <span className="text-xs text-[var(--color-ink-muted)]">{row.sector_code}</span></Td>
                  <Td>{row.seller_name ?? <span className="text-[var(--color-ink-muted)]">bo'sh</span>}</Td>
                  <Td align="right"><MoneyCell tiyin={row.daily_rate_tiyin} /></Td>
                  <Td align="right"><MoneyCell tiyin={row.debt_tiyin} tone={row.debt_tiyin > 0 ? "negative" : "muted"} zeroDash /></Td>
                  <Td><StatusBadge value={row.collection_status} /></Td>
                  <Td align="right" className="text-xs text-[var(--color-ink-muted)]">{formatAgo(row.last_payment_at)}</Td>
                </Tr>
              ))}
            </tbody>
          </Table>
        )}
      </Section>
    </div>
  );
}

// ================================================================ marshrut
function VisitsTab({ id }: { id: string }) {
  const [day, setDay] = useState(todayIso());
  const [result, setResult] = useState("");
  const { data, initialLoading, error, reload } = useApi<CollectorVisits>(`/admin/collectors/${id}/visits/${qs({ date: day, result })}`);
  return (
    <div className="grid gap-4">
      <InlineAlert tone="info">
        Joylashuv (GPS) saqlanmaydi — marshrut tartibi sektor va joy tartibidan, tashrif esa pattachi Mini App'da belgilagan natijadan olinadi.
      </InlineAlert>
      <Section
        title="Kunlik marshrut"
        description={data ? `${data.visited} / ${data.total} joyga tashrif buyurilgan` : undefined}
        actions={<Input type="date" aria-label="Sana" className="w-40" value={day} max={todayIso()} onChange={(e) => setDay(e.target.value || todayIso())} />}
      >
        {error ? (
          <ApiErrorState error={error} onRetry={reload} />
        ) : initialLoading ? (
          <TableSkeleton rows={5} />
        ) : !data?.route.length ? (
          <EmptyState compact title="Marshrutda joy yo'q" />
        ) : (
          <Table>
            <thead><tr><Th>#</Th><Th>Joy</Th><Th>Sotuvchi</Th><Th>Tashrif</Th><Th>Natija</Th><Th>Izoh</Th></tr></thead>
            <tbody>
              {data.route.map((row, index) => (
                <Tr key={row.place_public_id}>
                  <Td className="num text-xs text-[var(--color-ink-muted)]">{index + 1}</Td>
                  <Td><span className="num font-medium">{row.code}</span> <span className="text-xs text-[var(--color-ink-muted)]">{row.sector}</span></Td>
                  <Td>{row.seller ?? "—"}</Td>
                  <Td className="num text-xs">{row.visited_at ? formatDateTime(row.visited_at) : <span className="text-[var(--color-warning)]">tashrif yo'q</span>}</Td>
                  <Td>{row.result ? <StatusBadge value={row.result} /> : "—"}</Td>
                  <Td className="text-xs">{row.note || "—"}</Td>
                </Tr>
              ))}
            </tbody>
          </Table>
        )}
      </Section>
      <Section
        title="Tashrif tarixi"
        description="Oxirgi 500 ta tashrif"
        actions={
          <Select className="w-44" aria-label="Natija" value={result} onChange={(e) => setResult(e.target.value)}>
            <option value="">Barcha natija</option>
            {["PAID", "UNPAID", "SELLER_ABSENT", "SHOP_CLOSED", "REFUSED_TO_PAY", "ISSUE_REPORTED", "SKIPPED"].map((s) => <option key={s} value={s}>{statusLabel(s)}</option>)}
          </Select>
        }
      >
        {!data?.history.length ? (
          <EmptyState compact title="Tashrif qayd etilmagan" />
        ) : (
          <Table>
            <thead><tr><Th>Vaqt</Th><Th>Kun</Th><Th>Joy</Th><Th>Natija</Th><Th>Izoh</Th></tr></thead>
            <tbody>
              {data.history.map((row, index) => (
                <Tr key={`${row.visited_at}-${index}`}>
                  <Td className="num text-xs">{formatDateTime(row.visited_at)}</Td>
                  <Td className="num text-xs">{formatDate(row.billing_date)}</Td>
                  <Td><span className="num">{row.code}</span> <span className="text-xs text-[var(--color-ink-muted)]">{row.sector}</span></Td>
                  <Td><StatusBadge value={row.result} /></Td>
                  <Td className="text-xs">{row.note || "—"}</Td>
                </Tr>
              ))}
            </tbody>
          </Table>
        )}
      </Section>
    </div>
  );
}

// ================================================================ samaradorlik
function PerformanceTab({ id }: { id: string }) {
  const { can } = useAuth();
  const { query, ready } = useGlobalFilters("30d");
  const detail = useApi<CollectorDetail>(ready ? `/admin/analytics/collectors/${id}/?${query()}` : null);
  const data = detail.data;
  const series = data?.series ?? [];
  const chart = useMemo(
    () => ({
      labels: series.map((p) => formatBucket(p.date_from, data?.period.granularity ?? "day")),
      tooltipLabels: series.map((p) => formatBucketLong(p.date_from, p.date_to, data?.period.granularity ?? "day")),
      series: [
        { key: "expected", label: "Kutilgan", color: "var(--color-ink-muted)", values: series.map((p) => p.expected_tiyin) },
        { key: "collected", label: "Undirildi", color: "var(--color-series-total)", values: series.map((p) => p.collected_tiyin) },
      ],
    }),
    [series, data?.period.granularity],
  );
  if (!can("report.view")) return <Card><NoPermission /></Card>;
  if (detail.error) return <Card><ApiErrorState error={detail.error} onRetry={detail.reload} /></Card>;
  const kpis = data?.kpis;
  return (
    <div className="grid gap-4">
      <StatGrid
        loading={detail.initialLoading}
        columns={5}
        items={[
          { label: "Kutilgan", value: formatUzsShort(kpis?.expected.value ?? 0) },
          { label: "Undirildi", value: formatUzsShort(kpis?.collected.value ?? 0), tone: "positive" },
          { label: "Qoldiq", value: formatUzsShort(kpis?.remaining.value ?? 0), tone: "negative" },
          { label: "Undirish darajasi", value: formatPercent(kpis?.collection_rate.value ?? null) },
          { label: "Portfel qarzi", value: formatUzsShort(kpis?.portfolio_debt.value ?? 0), tone: "negative" },
        ]}
      />
      <Section title="Kutilgan va undirilgan" description="Yuqoridagi global davr bo'yicha">
        <ChartState loading={detail.initialLoading} error={detail.error} empty={!series.length}>
          <BarChart labels={chart.labels} tooltipLabels={chart.tooltipLabels} series={chart.series} ariaLabel="Kutilgan va undirilgan summa" height={240} />
        </ChartState>
      </Section>
      {data ? (
        <div className="grid gap-4 xl:grid-cols-2">
          <Section title="Tashriflar">
            <RankBars
              ariaLabel="Tashrif natijalari"
              format={(value) => String(value)}
              data={[
                { label: "Jami tashrif", value: data.performance.visits, valueLabel: String(data.performance.visits) },
                { label: "To'lov bilan", value: data.performance.paid_visits, valueLabel: String(data.performance.paid_visits) },
                { label: "To'lovsiz", value: data.performance.unpaid_visits, valueLabel: String(data.performance.unpaid_visits) },
                { label: "Qamrab olingan joylar", value: data.performance.visited_shops, valueLabel: String(data.performance.visited_shops) },
              ]}
            />
          </Section>
          <Section title="Naqd va topshirish">
            <StatGrid
              columns={2}
              items={[
                { label: "Naqd to'lovlar soni", value: data.performance.cash_payment_count },
                { label: "O'rtacha naqd", value: data.performance.average_cash_payment_tiyin === null ? "—" : `${formatUzs(data.performance.average_cash_payment_tiyin)} so'm` },
                { label: "Undirilgan qarz", value: formatUzsShort(data.performance.debt_recovered_tiyin), tone: "positive" },
                { label: "Tasdiqlangan topshiriq", value: data.performance.confirmed_handover_count },
                { label: "O'rtacha topshirish vaqti", value: data.performance.average_handover_hours === null ? "—" : `${data.performance.average_handover_hours} soat` },
                { label: "Nizo ulushi", value: formatPercent(data.performance.dispute_rate), tone: data.performance.dispute_count ? "negative" : "muted", hint: `${data.performance.dispute_count} ta nizo` },
              ]}
            />
          </Section>
        </div>
      ) : null}
    </div>
  );
}
