/**
 * Kassirlar: ro'yxat, yaratish va 360° ko'rinish.
 *
 * Kassir — naqd zanjirining oxirgi bo'g'ini: pattachidan pulni sanab qabul
 * qiladi va kassa jurnaliga kirim yozadi. Kassir BOZOR darajasidagi rol.
 *
 * Backend: `GET /admin/analytics/cashiers/` · `GET .../{uuid}/` ·
 * `POST /admin/cashiers/` (ruxsat: `user.create` + `role.assign`).
 */

import { useMemo, useState, type FormEvent } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";

import { ApiErrorState } from "@/components/ApiErrorState";
import { BarChart, ChartState } from "@/components/charts";
import { EntityHeader } from "@/components/EntityHeader";
import { MarketSelect } from "@/components/LookupSelect";
import { MoneyCell } from "@/components/MoneyCell";
import { StatGrid } from "@/components/StatGrid";
import { StatusBadge } from "@/components/StatusBadge";
import { useToast } from "@/components/Toast";
import {
  Button,
  Card,
  EmptyState,
  Field,
  FormActions,
  FormSection,
  InlineAlert,
  Input,
  NoResults,
  PageHeader,
  Pagination,
  SearchInput,
  Section,
  Segmented,
  Select,
  Table,
  TableSkeleton,
  Tabs,
  Td,
  Th,
  Timeline,
  Toolbar,
  Tr,
} from "@/components/ui";
import { UserAuditPanel } from "@/features/audit/UserAuditPanel";
import { useAuth } from "@/features/auth/AuthProvider";
import { HandoverActions } from "@/features/cashchain/HandoverActions";
import type { HandoverRow } from "@/features/operations/config";
import { EmbeddedList } from "@/features/operations/EmbeddedList";
import { ApiError, api } from "@/lib/api";
import type { CashierDetail, CashierRow, PageResponse } from "@/lib/analytics";
import { useGlobalFilters, useUrlParam } from "@/lib/filters";
import { formatAgo, formatBucket, formatBucketLong, formatPhone } from "@/lib/format";
import { formatUzs, formatUzsShort } from "@/lib/money";
import { useApi } from "@/lib/useApi";

const PAGE_SIZE = 25;

// ---------------------------------------------------------------- ro'yxat
export function CashiersPage() {
  const { can } = useAuth();
  const navigate = useNavigate();
  const { filters, update, query, ready } = useGlobalFilters("today");
  const [search, setSearch] = useUrlParam("q");
  const [status, setStatus] = useUrlParam("status");
  const [flag, setFlag] = useUrlParam("flag");
  const [sort, setSort] = useUrlParam("sort", "full_name");
  const [page, setPage] = useUrlParam("page", "1");

  const { data, initialLoading, error, reload } = useApi<PageResponse<CashierRow>>(
    ready
      ? `/admin/analytics/cashiers/?${query({
          q: search,
          status,
          sort,
          page,
          page_size: PAGE_SIZE,
          has_pending: flag === "pending" ? 1 : undefined,
          has_dispute: flag === "dispute" ? 1 : undefined,
        })}`
      : null,
  );
  const rows = data?.results ?? [];
  const canCreate = can("user.create") && can("role.assign");

  const totals = useMemo(
    () => ({
      received: rows.reduce((sum, row) => sum + row.received_tiyin, 0),
      pending: rows.reduce((sum, row) => sum + row.market_pending_count, 0),
      disputed: rows.reduce((sum, row) => sum + row.disputed_count, 0),
    }),
    [rows],
  );

  return (
    <>
      <PageHeader
        title="Kassirlar"
        description="Pattachilardan naqd qabul qilish, nizolar va kassa qoldig'i"
        actions={canCreate ? <Link to="/cashiers/new"><Button icon="plus">Kassir qo'shish</Button></Link> : null}
      />

      <StatGrid
        loading={initialLoading}
        columns={4}
        className="mb-4"
        items={[
          { label: "Kassirlar", value: data?.count ?? 0 },
          { label: "Davrda qabul qilingan", value: formatUzsShort(totals.received), hint: "sahifadagi kassirlar bo'yicha" },
          { label: "Kutilayotgan topshiriq", value: totals.pending, tone: totals.pending ? "warning" : "muted" },
          { label: "Nizoli topshiriq", value: totals.disputed, tone: totals.disputed ? "negative" : "muted" },
        ]}
      />

      <Card padded={false}>
        <Toolbar
          end={
            <Segmented
              label="Tezkor filtr"
              value={flag || "all"}
              onChange={(value) => setFlag(value === "all" ? "" : value)}
              options={[
                { value: "all", label: "Barchasi" },
                { value: "pending", label: "Kutilayotgan" },
                { value: "dispute", label: "Nizoli" },
              ]}
            />
          }
        >
          <SearchInput className="min-w-[14rem] flex-1" placeholder="Ism yoki telefon" aria-label="Qidirish" value={search} onChange={(e) => setSearch(e.target.value)} />
          <MarketSelect className="w-44" value={filters.market} onChange={(value) => update({ market: value })} />
          <Select className="w-40" aria-label="Holat" value={status} onChange={(e) => setStatus(e.target.value)}>
            <option value="">Barcha holatlar</option>
            <option value="ACTIVE">Faol</option>
            <option value="INVITED">Taklif qilingan</option>
            <option value="SUSPENDED">Bloklangan</option>
          </Select>
          <Select className="w-48" aria-label="Saralash" value={sort} onChange={(e) => setSort(e.target.value)}>
            <option value="full_name">Ism (A–Z)</option>
            <option value="-received_tiyin">Qabul qilgan (ko'p)</option>
            <option value="-disputed_count">Nizolar</option>
            <option value="-market_pending_count">Kutilayotgan</option>
            <option value="-cashbox_balance_tiyin">Kassa qoldig'i</option>
            <option value="-last_activity_at">Oxirgi faollik</option>
          </Select>
        </Toolbar>

        {error ? (
          <ApiErrorState error={error} title="Kassirlar yuklanmadi" onRetry={reload} />
        ) : initialLoading ? (
          <TableSkeleton />
        ) : !rows.length && (search || status || flag || filters.market) ? (
          <NoResults onReset={() => { setSearch(""); setStatus(""); setFlag(""); update({ market: "" }); }} />
        ) : !rows.length ? (
          <EmptyState
            title="Kassir topilmadi"
            description="Kassir bozorga biriktiriladi va pattachilardan naqd qabul qiladi."
            action={canCreate ? <Link to="/cashiers/new"><Button>Kassir qo'shish</Button></Link> : undefined}
          />
        ) : (
          <>
            <Table sticky>
              <thead>
                <tr>
                  <Th>Kassir</Th>
                  <Th>Bozor</Th>
                  <Th align="right">Qabul qilgan</Th>
                  <Th align="right">Topshiriqlar</Th>
                  <Th align="right">Nizoli</Th>
                  <Th align="right">Bozorda kutilmoqda</Th>
                  <Th align="right">Kassa qoldig'i</Th>
                  <Th align="right">Oxirgi faollik</Th>
                </tr>
              </thead>
              <tbody>
                {rows.map((row) => (
                  <Tr key={row.public_id} onClick={() => navigate(`/cashiers/${row.public_id}`)}>
                    <Td>
                      <span className="block font-medium">{row.full_name}</span>
                      <span className="num block text-xs text-[var(--color-ink-muted)]">{formatPhone(row.phone)}</span>
                    </Td>
                    <Td>{row.markets.map((m) => m.name).join(", ") || "—"}</Td>
                    <Td align="right"><MoneyCell tiyin={row.received_tiyin} short /></Td>
                    <Td align="right" className="num">{row.confirmed_count}</Td>
                    <Td align="right">
                      {row.disputed_count ? (
                        <span className="num text-[var(--color-danger)]">{row.disputed_count} · {formatUzsShort(row.disputed_tiyin)}</span>
                      ) : (
                        <span className="text-[var(--color-ink-muted)]">—</span>
                      )}
                    </Td>
                    <Td align="right">
                      <MoneyCell tiyin={row.market_pending_tiyin} short zeroDash />
                      {row.market_pending_count ? <span className="num ml-1 text-[11px] text-[var(--color-ink-muted)]">×{row.market_pending_count}</span> : null}
                    </Td>
                    <Td align="right"><MoneyCell tiyin={row.cashbox_balance_tiyin} short /></Td>
                    <Td align="right" className="text-xs text-[var(--color-ink-muted)]">
                      <StatusBadge value={row.status} /> <span className="ml-1">{formatAgo(row.last_activity_at)}</span>
                    </Td>
                  </Tr>
                ))}
              </tbody>
            </Table>
            <Pagination count={data?.count ?? 0} page={Number(page) || 1} pageSize={PAGE_SIZE} onChange={(next) => setPage(String(next))} />
          </>
        )}
      </Card>
    </>
  );
}

// ---------------------------------------------------------------- yaratish
export function CreateCashierPage() {
  const navigate = useNavigate();
  const toast = useToast();
  const [fullName, setFullName] = useState("");
  const [phone, setPhone] = useState("");
  const [marketId, setMarketId] = useState("");
  const [notes, setNotes] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  async function handleSubmit(event: FormEvent) {
    event.preventDefault();
    if (fullName.trim().length < 3) {
      setError("F.I.SH kamida 3 belgi bo'lishi kerak.");
      return;
    }
    if (!/^\+?998\d{9}$/.test(phone.replace(/[\s()-]/g, ""))) {
      setError("Telefon +998XXXXXXXXX formatida bo'lishi kerak.");
      return;
    }
    if (!marketId) {
      setError("Bozorni tanlang.");
      return;
    }
    setBusy(true);
    setError(null);
    try {
      const result = await api.post<{ public_id: string; full_name: string; created: boolean }>("/admin/cashiers/", {
        full_name: fullName.trim(),
        phone,
        market_id: Number(marketId),
        notes,
      });
      toast.success(result.created ? `${result.full_name} kassir sifatida qo'shildi` : `${result.full_name} ga kassir roli berildi`);
      navigate(`/cashiers/${result.public_id}`);
    } catch (caught) {
      const message = caught instanceof ApiError ? (caught.kind === "validation" ? caught.message : caught.friendlyMessage) : "Xatolik yuz berdi.";
      setError(message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <>
      <PageHeader
        title="Kassir qo'shish"
        description="Kassir bozor darajasida ishlaydi. Telefon mavjud hisobga tegishli bo'lsa, unga kassir roli qo'shiladi."
      />
      <Card className="max-w-3xl">
        <form onSubmit={handleSubmit} noValidate>
          <FormSection title="Shaxs" description="Telefon — kassirning login identifikatori. Mavjud hisob bo'lsa, unga kassir roli qo'shiladi.">
            <Field label="F.I.SH" required>
              <Input value={fullName} onChange={(e) => setFullName(e.target.value)} autoFocus required />
            </Field>
            <Field label="Telefon" required>
              <Input type="tel" value={phone} onChange={(e) => setPhone(e.target.value)} placeholder="+998 __ ___ __ __" required />
            </Field>
          </FormSection>
          <FormSection title="Kassa" description="Kassir bozor darajasida ishlaydi va shu bozor kassasiga kirim yozadi.">
            <Field label="Bozor" required hint="Faqat sizning qamrovingizdagi bozorlar">
              <MarketSelect value={marketId} onChange={setMarketId} allLabel="Tanlang" />
            </Field>
            <Field label="Izoh" hint="Ixtiyoriy">
              <Input value={notes} onChange={(e) => setNotes(e.target.value)} />
            </Field>
          </FormSection>
          {error ? <InlineAlert tone="danger" className="mt-4">{error}</InlineAlert> : null}
          <FormActions>
            <Button variant="secondary" onClick={() => navigate("/cashiers")}>Bekor qilish</Button>
            <Button type="submit" loading={busy}>Yaratish</Button>
          </FormActions>
        </form>
      </Card>
    </>
  );
}

// ---------------------------------------------------------------- 360°
const MOVEMENT_LABEL: Record<string, string> = {
  HANDOVER: "Topshiriqlardan kirim",
  DEPOSIT: "Bankka topshirilgan",
  ADJUSTMENT: "Tuzatishlar",
  REVERSAL: "Teskari yozuvlar",
};

const CASHIER_TABS = ["overview", "pending", "accepted", "cashbox", "deposits", "disputes", "timeline", "audit"];

export function Cashier360Page() {
  const { id = "" } = useParams();
  const { query, ready } = useGlobalFilters("30d");
  const { can } = useAuth();
  const [tab, setTab] = useUrlParam("tab", "overview");
  const active = CASHIER_TABS.includes(tab) ? tab : "overview";
  const { data, initialLoading, error, reload } = useApi<CashierDetail>(
    ready ? `/admin/analytics/cashiers/${id}/?${query()}` : null,
  );

  const chart = useMemo(() => {
    const series = data?.series ?? [];
    const granularity = data?.period.granularity ?? "day";
    return {
      labels: series.map((p) => formatBucket(p.date_from, granularity)),
      tooltipLabels: series.map((p) => formatBucketLong(p.date_from, p.date_to, granularity)),
      series: [{ key: "received", label: "Qabul qilingan", color: "var(--color-series-cash)", values: series.map((p) => p.received_tiyin) }],
      empty: !series.some((p) => p.received_tiyin),
    };
  }, [data]);

  if (error) {
    return (
      <Card>
        <ApiErrorState error={error} title="Kassir topilmadi" onRetry={reload} />
      </Card>
    );
  }

  const k = data?.kpis;

  return (
    <>
      <EntityHeader
        backTo="/cashiers"
        backLabel="Kassirlar ro'yxati"
        icon="cashier"
        title={data?.cashier.full_name ?? "Yuklanmoqda…"}
        status={data?.cashier.status}
        subtitle={data ? formatPhone(data.cashier.phone) : undefined}
        actions={data ? <Link to={`/users/${data.cashier.public_id}`}><Button variant="secondary" size="sm" icon="user">Profil va rollar</Button></Link> : null}
        facts={
          data
            ? [
                { label: "Bozorlar", value: data.cashier.markets.map((m) => m.name).join(", ") || "—" },
                { label: "Rollar", value: data.cashier.roles.join(", ") || "—" },
                { label: "Oxirgi faollik", value: formatAgo(data.cashier.last_activity_at) },
              ]
            : []
        }
      />

      <StatGrid
        loading={initialLoading}
        columns={6}
        className="mb-4"
        items={[
          { label: "Qabul qilgan", value: formatUzsShort(k?.received.value ?? 0), tone: "positive" },
          { label: "Tasdiqlangan topshiriq", value: k?.confirmed_count.value ?? 0 },
          { label: "Nizoli", value: formatUzsShort(k?.disputed.value ?? 0), hint: `${k?.disputed.count ?? 0} ta`, tone: k?.disputed.count ? "negative" : "muted" },
          { label: "Bozorda kutilmoqda", value: formatUzsShort(k?.market_pending.value ?? 0), hint: `${k?.market_pending.count ?? 0} ta`, tone: k?.market_pending.count ? "warning" : "muted" },
          { label: "O'rtacha topshiriq", value: k?.average_handover_tiyin.value == null ? "—" : formatUzsShort(k.average_handover_tiyin.value) },
          { label: "Kassa qoldig'i", value: formatUzsShort(k?.cashbox_balance.value ?? 0), info: "Kassa jurnali yig'indisi (joriy holat, davrga bog'liq emas)." },
        ]}
      />

      <div className="mb-4">
        <Tabs
          label="Kassir bo'limlari"
          value={active}
          onChange={setTab}
          tabs={[
            { value: "overview", label: "Dinamika" },
            { value: "pending", label: "Kutilayotgan topshiriqlar", count: k?.market_pending.count || null },
            { value: "accepted", label: "Qabul qilingan" },
            { value: "cashbox", label: "Kassa yozuvlari" },
            { value: "deposits", label: "Bankka topshirish" },
            { value: "disputes", label: "Nizolar", count: k?.disputed.count || null },
            { value: "timeline", label: "Hodisalar" },
            ...(can("audit.view") ? [{ value: "audit", label: "Audit" }] : []),
          ]}
        />
      </div>

      {active === "pending" && data ? <PendingHandovers markets={data.cashier.markets} onDone={reload} /> : null}
      {active === "accepted" && data ? <EmbeddedList kind="handovers" fixed={{ cashier: data.cashier.id }} initialStatus="CONFIRMED" emptyTitle="Qabul qilingan topshiriq yo'q" /> : null}
      {active === "cashbox" && data ? <EmbeddedList kind="cashbox" fixed={{ cashier: data.cashier.id }} emptyTitle="Kassa yozuvi yo'q" /> : null}
      {active === "deposits" && data ? <EmbeddedList kind="cashbox" fixed={{ cashier: data.cashier.id, entry_type: "DEPOSIT" }} emptyTitle="Bankka topshirish qayd etilmagan" /> : null}
      {active === "disputes" && data ? <EmbeddedList kind="handovers" fixed={{ cashier: data.cashier.id }} initialStatus="DISPUTED" emptyTitle="Nizo yo'q" /> : null}
      {active === "audit" ? <UserAuditPanel userId={id} /> : null}

      {active === "overview" ? (
        <div className="grid gap-4 xl:grid-cols-3">
          <div className="min-w-0 xl:col-span-2">
            <Section title="Qabul qilingan naqd" description="Kassir tasdiqlagan topshiriqlar, davr bo'yicha">
              <ChartState loading={initialLoading} empty={chart.empty}>
                <BarChart labels={chart.labels} tooltipLabels={chart.tooltipLabels} series={chart.series} ariaLabel="Qabul qilingan naqd" height={240} />
              </ChartState>
            </Section>
          </div>
          <Section title="Kassa harakati" description="Davrdagi jurnal yozuvlari turi bo'yicha">
            {data && Object.keys(data.cashbox_movement).length ? (
              <ul className="divide-y divide-[var(--color-line-soft)]">
                {Object.entries(data.cashbox_movement).map(([kind, row]) => (
                  <li key={kind} className="flex items-center justify-between gap-3 py-2.5 text-[13px]">
                    <span>
                      <span className="font-medium">{MOVEMENT_LABEL[kind] ?? kind}</span>
                      <span className="num ml-2 text-xs text-[var(--color-ink-muted)]">{row.count} ta</span>
                    </span>
                    <MoneyCell tiyin={row.amount_tiyin} tone="auto" />
                  </li>
                ))}
              </ul>
            ) : (
              <EmptyState compact title="Harakat yo'q" description="Tanlangan davrda kassa jurnalida yozuv yo'q." />
            )}
          </Section>
        </div>
      ) : null}
      {active === "timeline" ? (
        <Section title="Hodisalar" description="Topshiriqlar va kassa yozuvlari — eng yangisi yuqorida">
          <Timeline
            empty="Tanlangan davrda hodisa yo'q"
            items={(data?.timeline ?? []).map((event) => ({
              at: event.at,
              tone: event.status === "DISPUTED" ? "danger" : event.status === "CONFIRMED" ? "success" : event.status === "PENDING" ? "warning" : "neutral",
              title: (
                <Link to={event.link} className="hover:text-[var(--color-brand)]">
                  {event.kind === "HANDOVER" ? "Topshiriq" : "Kassa yozuvi"} {event.reference ?? ""} · {formatUzs(event.amount_tiyin)} so'm
                </Link>
              ),
              actor: event.counterparty,
              description: (
                <>
                  <StatusBadge value={event.status} />
                  {event.counted_amount_tiyin !== null && event.counted_amount_tiyin !== event.amount_tiyin ? (
                    <span className="ml-2 text-[var(--color-danger)]">sanalgan: {formatUzs(event.counted_amount_tiyin)} so'm</span>
                  ) : null}
                </>
              ),
            }))}
          />
        </Section>
      ) : null}
    </>
  );
}

// ---------------------------------------------------------------- kutilayotgan topshiriqlar
/**
 * Kassir bozorlaridagi PENDING topshiriqlar. Qabul/nizo amalini tizimga
 * kirgan foydalanuvchi bajaradi (u kassir sifatida auditga yoziladi).
 */
function PendingHandovers({ markets, onDone }: { markets: Array<{ id: number; name: string }>; onDone: () => void }) {
  const navigate = useNavigate();
  const [market, setMarket] = useState(markets[0] ? String(markets[0].id) : "");
  const { data, initialLoading, error, reload } = useApi<PageResponse<HandoverRow>>(
    market ? `/admin/handovers/?status=PENDING&market=${market}&page_size=100` : null,
    { refreshMs: 30_000 },
  );
  if (!markets.length) {
    return <Card><EmptyState compact title="Kassirga bozor biriktirilmagan" description="Kassir rolini bozor darajasida bering." /></Card>;
  }
  const rows = data?.results ?? [];
  const total = rows.reduce((sum, row) => sum + row.amount_tiyin, 0);
  return (
    <Card padded={false}>
      <Toolbar end={<span className="num text-xs text-[var(--color-ink-muted)]">{rows.length} ta · {formatUzs(total)} so'm</span>}>
        <Select className="w-52" aria-label="Bozor" value={market} onChange={(e) => setMarket(e.target.value)}>
          {markets.map((m) => <option key={m.id} value={m.id}>{m.name}</option>)}
        </Select>
      </Toolbar>
      {error ? (
        <ApiErrorState error={error} title="Topshiriqlar yuklanmadi" onRetry={reload} />
      ) : initialLoading ? (
        <TableSkeleton rows={4} />
      ) : !rows.length ? (
        <EmptyState compact title="Kutilayotgan topshiriq yo'q" description="Bu bozorda barcha topshiriqlar ko'rib chiqilgan." />
      ) : (
        <Table>
          <thead><tr><Th>Raqam</Th><Th>Yuborildi</Th><Th>Pattachi</Th><Th align="right">Summa</Th><Th align="right">To'lovlar</Th><Th align="right">Amal</Th></tr></thead>
          <tbody>
            {rows.map((row) => (
              <Tr key={row.public_id} onClick={() => navigate(`/handovers/${row.public_id}`)}>
                <Td className="num font-medium">{row.reference}</Td>
                <Td className="text-xs">{formatAgo(row.created_at)}</Td>
                <Td>{row.collector}</Td>
                <Td align="right"><MoneyCell tiyin={row.amount_tiyin} className="font-medium" /></Td>
                <Td align="right" className="num text-xs">{row.payment_count}</Td>
                <Td align="right"><HandoverActions row={row} onDone={() => { reload(); onDone(); }} /></Td>
              </Tr>
            ))}
          </tbody>
        </Table>
      )}
    </Card>
  );
}
