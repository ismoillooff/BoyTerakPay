/**
 * Analitika — davr bo'yicha chuqur kesimlar.
 *
 * Dashboard «hozir nima bo'lyapti?» degan savolga javob beradi; bu sahifa
 * «qanday o'zgaryapti va qayerda?» degan savolga. Har bir tab o'z
 * endpointidan yuklanadi va faqat ochilganda (ortiqcha so'rov yo'q).
 *
 * Grafik HECH QANDAY moliyaviy hisob qilmaydi — backend bergan butun
 * sonlarni chizadi.
 */

import { useMemo } from "react";
import { useNavigate } from "react-router-dom";

import { ApiErrorState } from "@/components/ApiErrorState";
import { BarChart, ChartLegend, ChartState, Donut, LineChart, RankBars, useSeriesToggle } from "@/components/charts";
import { MoneyCell } from "@/components/MoneyCell";
import { StatGrid } from "@/components/StatGrid";
import {
  Button,
  EmptyState,
  PageHeader,
  ProgressBar,
  Section,
  Tabs,
  Table,
  TableSkeleton,
  Td,
  Th,
  Tr,
} from "@/components/ui";
import { ChargedCollectedCard, RevenueChartCard, SectorHeatTable, useChartSeries } from "@/features/dashboard/widgets";
import { api } from "@/lib/api";
import {
  CHANNEL_COLOR,
  CHANNEL_LABEL,
  type Channel,
  type DebtAnalytics,
  type PaymentAnalytics,
  type PerformanceResponse,
  type SellerAnalytics,
} from "@/lib/analytics";
import { rangeLabel, useGlobalFilters, useUrlParam } from "@/lib/filters";
import { formatBucket, formatBucketLong, formatDate } from "@/lib/format";
import { formatPercent, formatUzsShort } from "@/lib/money";
import { useApi } from "@/lib/useApi";

type TabKey = "revenue" | "debt" | "payments" | "sellers" | "structure";

const TABS: Array<{ value: TabKey; label: string }> = [
  { value: "revenue", label: "Tushum" },
  { value: "debt", label: "Qarz" },
  { value: "payments", label: "To'lovlar" },
  { value: "sellers", label: "Sotuvchilar" },
  { value: "structure", label: "Bozor va sektorlar" },
];

export function AnalyticsPage() {
  const { filters } = useGlobalFilters("30d");
  const [tab, setTab] = useUrlParam("tab", "revenue");
  const active = (TABS.some((t) => t.value === tab) ? tab : "revenue") as TabKey;

  return (
    <>
      <PageHeader title="Analitika" description={`Davr: ${rangeLabel(filters).toLowerCase()}. Bozor va sektor filtri yuqori paneldan.`} />
      <div className="mb-4">
        <Tabs label="Analitika bo'limlari" tabs={TABS} value={active} onChange={setTab} />
      </div>
      {active === "revenue" ? <RevenueTab /> : null}
      {active === "debt" ? <DebtTab /> : null}
      {active === "payments" ? <PaymentsTab /> : null}
      {active === "sellers" ? <SellersTab /> : null}
      {active === "structure" ? <StructureTab /> : null}
    </>
  );
}

// ---------------------------------------------------------------- tushum
function RevenueTab() {
  const chart = useChartSeries("30d");
  const s = chart.data?.summary;
  return (
    <>
      <StatGrid
        loading={chart.initialLoading}
        columns={5}
        className="mb-4"
        items={[
          { label: "Tushum", value: formatUzsShort(s?.received_tiyin ?? 0) },
          { label: "Hisoblandi", value: formatUzsShort(s?.charged_tiyin ?? 0) },
          { label: "Undirildi", value: formatUzsShort(s?.collected_tiyin ?? 0), tone: "positive" },
          { label: "Undirish darajasi", value: formatPercent(s?.collection_rate ?? null) },
          { label: "Kunlik o'rtacha tushum", value: formatUzsShort(s?.average_daily_received_tiyin ?? 0) },
        ]}
      />
      <div className="grid gap-4">
        <RevenueChartCard series={chart} />
        <ChargedCollectedCard series={chart} />
      </div>
    </>
  );
}

// ---------------------------------------------------------------- qarz
function DebtTab() {
  const navigate = useNavigate();
  const { query, ready } = useGlobalFilters("30d");
  const { data, initialLoading, error, reload } = useApi<DebtAnalytics>(ready ? `/admin/analytics/debt/?${query()}` : null);
  const k = data?.kpis;
  const trend = data?.trend ?? [];
  const granularity = data?.period.granularity ?? "day";

  return (
    <>
      <StatGrid
        loading={initialLoading}
        columns={6}
        className="mb-4"
        items={[
          { label: "Jami qarz", value: formatUzsShort(k?.total_debt.value ?? 0), tone: "negative" },
          { label: "Yangi qarz", value: formatUzsShort(k?.new_debt.value ?? 0) },
          { label: "Undirilgan qarz", value: formatUzsShort(k?.recovered_debt.value ?? 0), tone: "positive" },
          { label: "Qarzdorlar", value: k?.debtor_count.value ?? "—" },
          { label: "O'rtacha qarz", value: k?.average_debt.value == null ? "—" : formatUzsShort(k.average_debt.value) },
          { label: "Eng eski", value: k?.oldest_debt_days.value == null ? "—" : `${k.oldest_debt_days.value} kun`, hint: k?.oldest_debt_days.date ? formatDate(k.oldest_debt_days.date) : undefined },
        ]}
      />
      <div className="grid gap-4 xl:grid-cols-3">
        <div className="min-w-0 xl:col-span-2">
          <Section title="Qarz dinamikasi" description="Har bo'lak oxiridagi ochiq qarz">
            <ChartState loading={initialLoading} error={error} onRetry={reload} empty={!trend.length}>
              <LineChart
                ariaLabel="Qarz dinamikasi"
                labels={trend.map((p) => formatBucket(p.date_from, granularity))}
                tooltipLabels={trend.map((p) => formatBucketLong(p.date_from, p.date_to, granularity))}
                series={[{ key: "debt", label: "Qarz", color: "var(--color-series-debt)", values: trend.map((p) => p.debt_tiyin), area: true }]}
              />
            </ChartState>
          </Section>
        </div>
        <Section title="Eng katta qarzdorlar" actions={<Button size="xs" variant="ghost" onClick={() => navigate("/debtors")}>Barchasi</Button>}>
          <ChartState loading={initialLoading} empty={!data?.top_debtors.length} height={200}>
            <RankBars
              ariaLabel="Eng katta qarzdorlar"
              color="var(--color-series-debt)"
              data={(data?.top_debtors ?? []).slice(0, 8).map((d) => ({
                key: String(d.tenant_id),
                label: d.name,
                sublabel: `${d.overdue_days} kun`,
                value: d.outstanding_tiyin,
                onClick: () => navigate(`/sellers/${d.user_public_id}`),
              }))}
            />
          </ChartState>
        </Section>
      </div>
    </>
  );
}

// ---------------------------------------------------------------- to'lovlar
function PaymentsTab() {
  const { query, ready } = useGlobalFilters("30d");
  const { data, initialLoading, error, reload } = useApi<PaymentAnalytics>(ready ? `/admin/analytics/payments/?${query()}` : null);
  const { hidden, toggle } = useSeriesToggle();
  const k = data?.kpis;
  const granularity = data?.period.granularity ?? "day";
  const channels: Channel[] = ["CLICK", "PAYME", "CASH", "OTHER"];

  const chart = useMemo(() => {
    const series = data?.series ?? [];
    return {
      labels: series.map((p) => formatBucket(p.date_from, granularity)),
      tooltipLabels: series.map((p) => formatBucketLong(p.date_from, p.date_to, granularity)),
      series: channels.map((key) => ({ key, label: CHANNEL_LABEL[key], color: CHANNEL_COLOR[key], values: series.map((p) => p[key]) })),
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [data, granularity]);

  return (
    <>
      <StatGrid
        loading={initialLoading}
        columns={6}
        className="mb-4"
        items={[
          { label: "Tasdiqlangan", value: formatUzsShort(k?.confirmed.amount_tiyin ?? 0), hint: `${k?.confirmed.count ?? 0} ta`, tone: "positive" },
          { label: "Kutilmoqda", value: formatUzsShort(k?.pending.amount_tiyin ?? 0), hint: `${k?.pending.count ?? 0} ta`, tone: k?.pending.count ? "warning" : "muted" },
          { label: "Muvaffaqiyatsiz", value: formatUzsShort(k?.failed.amount_tiyin ?? 0), hint: `${k?.failed.count ?? 0} ta`, tone: k?.failed.count ? "negative" : "muted" },
          { label: "Reversal", value: formatUzsShort(k?.reversed.amount_tiyin ?? 0), hint: `${k?.reversed.count ?? 0} ta`, tone: k?.reversed.count ? "negative" : "muted" },
          { label: "O'rtacha to'lov", value: k?.average_tiyin.value == null ? "—" : formatUzsShort(k.average_tiyin.value) },
          { label: "Muvaffaqiyat", value: formatPercent(k?.success_rate.value ?? null) },
        ]}
      />
      <div className="grid gap-4 xl:grid-cols-3">
        <div className="min-w-0 xl:col-span-2">
          <Section title="Kanallar bo'yicha tushum" actions={<ChartLegend items={chart.series} hidden={hidden} onToggle={toggle} />}>
            <ChartState loading={initialLoading} error={error} onRetry={reload} empty={!data?.series.length}>
              <BarChart mode="stacked" ariaLabel="Kanallar bo'yicha tushum" labels={chart.labels} tooltipLabels={chart.tooltipLabels} series={chart.series} hidden={hidden} />
            </ChartState>
          </Section>
        </div>
        <Section title="Provayderlar" bodyClassName="p-0">
          {!data?.providers.length ? (
            <EmptyState compact title="Ma'lumot yo'q" />
          ) : (
            <Table>
              <thead><tr><Th>Kanal</Th><Th align="right">Summa</Th><Th align="right">Ulush</Th><Th align="right">Muvaff.</Th></tr></thead>
              <tbody>
                {data.providers.map((p) => (
                  <Tr key={p.key}>
                    <Td>
                      <span className="flex items-center gap-1.5 font-medium">
                        <span className="h-2 w-2 rounded-sm" style={{ background: CHANNEL_COLOR[p.key] }} aria-hidden="true" />
                        {CHANNEL_LABEL[p.key]}
                      </span>
                      <span className="num text-xs text-[var(--color-ink-muted)]">{p.confirmed_count} ta · {p.failed_count} xato</span>
                    </Td>
                    <Td align="right"><MoneyCell tiyin={p.confirmed_tiyin} short /></Td>
                    <Td align="right" className="num">{formatPercent(p.share_pct)}</Td>
                    <Td align="right" className="num">{formatPercent(p.success_rate)}</Td>
                  </Tr>
                ))}
              </tbody>
            </Table>
          )}
        </Section>
      </div>
    </>
  );
}

// ---------------------------------------------------------------- sotuvchilar
const FREQUENCY_LABEL: Record<string, string> = {
  "0": "To'lov qilmagan",
  "1": "1 marta",
  "2_5": "2–5 marta",
  "6_15": "6–15 marta",
  "16_plus": "16+ marta",
};

function SellersTab() {
  const navigate = useNavigate();
  const { query, ready } = useGlobalFilters("30d");
  const { data, initialLoading, error, reload } = useApi<SellerAnalytics>(ready ? `/admin/analytics/sellers/?${query()}` : null);
  const k = data?.kpis;

  if (error) return <ApiErrorState error={error} title="Sotuvchi analitikasi yuklanmadi" onRetry={reload} />;

  const methodTotal = (data?.method_distribution ?? []).reduce((sum, m) => sum + m.seller_count, 0);

  return (
    <>
      <StatGrid
        loading={initialLoading}
        columns={6}
        className="mb-4"
        items={[
          { label: "Faol sotuvchilar", value: k?.active_sellers.value ?? "—" },
          { label: "Qarzdorlar", value: k?.debtors.value ?? "—", tone: "negative" },
          { label: "Kun oxirida to'lagan", value: k?.paid_on_day.value ?? "—", hint: k ? formatDate(k.paid_on_day.date) : undefined, tone: "positive" },
          { label: "To'lamagan", value: k?.unpaid_on_day.value ?? "—", hint: k ? formatDate(k.unpaid_on_day.date) : undefined },
          { label: "Avansi borlar", value: k?.credit_holders.value ?? "—", hint: k ? formatUzsShort(k.credit_holders.amount_tiyin) : undefined },
          { label: "O'rtacha qarz", value: k?.average_debt.value == null ? "—" : formatUzsShort(k.average_debt.value) },
        ]}
      />
      <div className="grid gap-4 xl:grid-cols-3">
        <Section title="To'lov usuli" description="Sotuvchilar asosan qaysi kanaldan to'laydi">
          <ChartState loading={initialLoading} empty={!methodTotal} height={180}>
            <Donut
              ariaLabel="To'lov usuli bo'yicha sotuvchilar"
              centerLabel="sotuvchi"
              centerValue={methodTotal}
              segments={(data?.method_distribution ?? []).map((m) => ({ key: m.key, label: CHANNEL_LABEL[m.key], value: m.seller_count, color: CHANNEL_COLOR[m.key] }))}
            />
          </ChartState>
        </Section>
        <Section title="To'lov chastotasi" description="Davrda nechta to'lov qilgan">
          <ChartState loading={initialLoading} empty={!data?.payment_frequency.length} height={180}>
            <RankBars
              ariaLabel="To'lov chastotasi"
              format={(v) => `${v} ta`}
              data={(data?.payment_frequency ?? []).map((f) => ({ label: FREQUENCY_LABEL[f.bucket] ?? f.bucket, value: f.seller_count }))}
            />
          </ChartState>
        </Section>
        <Section title="Eng katta qarzdorlar">
          <ChartState loading={initialLoading} empty={!data?.top_debtors.length} height={180}>
            <RankBars
              ariaLabel="Eng katta qarzdorlar"
              color="var(--color-series-debt)"
              data={(data?.top_debtors ?? []).slice(0, 6).map((d) => ({ key: String(d.tenant_id), label: d.name, value: d.outstanding_tiyin, onClick: () => navigate(`/sellers/${d.user_public_id}`) }))}
            />
          </ChartState>
        </Section>
      </div>
    </>
  );
}

// ---------------------------------------------------------------- tuzilma
function StructureTab() {
  const navigate = useNavigate();
  const { query, ready } = useGlobalFilters("30d");
  const sectors = useApi<PerformanceResponse>(ready ? `/admin/analytics/sectors/?${query()}` : null);
  const markets = useApi<PerformanceResponse>(ready ? `/admin/analytics/markets/?${query()}` : null);
  const download = (kind: "sectors" | "markets") => void api.download(`/admin/analytics/export/${kind}.csv?${query()}`, `${kind}.csv`);

  return (
    <div className="space-y-4">
      <Section
        title="Bozorlar"
        bodyClassName="p-0"
        actions={<Button size="xs" variant="secondary" icon="download" onClick={() => download("markets")}>CSV</Button>}
      >
        {markets.error ? (
          <ApiErrorState compact error={markets.error} title="Bozorlar yuklanmadi" onRetry={markets.reload} />
        ) : markets.initialLoading ? (
          <TableSkeleton rows={3} />
        ) : !markets.data?.results.length ? (
          <EmptyState compact title="Bozor yo'q" />
        ) : (
          <Table>
            <thead>
              <tr><Th>Bozor</Th><Th align="right">Hisoblandi</Th><Th align="right">Undirildi</Th><Th>Undirish</Th><Th align="right">Qarz</Th><Th align="right">Qarzdorlar</Th><Th align="right">Faol joylar</Th><Th align="right">Naqd / online</Th></tr>
            </thead>
            <tbody>
              {markets.data.results.map((row) => (
                <Tr key={row.id} onClick={() => navigate(`/sectors?market=${row.id}`)}>
                  <Td className="font-medium">{row.name}</Td>
                  <Td align="right"><MoneyCell tiyin={row.charged_tiyin} short /></Td>
                  <Td align="right"><MoneyCell tiyin={row.collected_tiyin} short /></Td>
                  <Td className="w-[16%]">
                    <div className="flex items-center gap-2">
                      <span className="num w-12 text-right text-[12.5px] font-semibold">{formatPercent(row.collection_rate)}</span>
                      <div className="flex-1"><ProgressBar value={row.collection_rate} /></div>
                    </div>
                  </Td>
                  <Td align="right"><MoneyCell tiyin={row.debt_tiyin} short tone={row.debt_tiyin ? "negative" : "muted"} /></Td>
                  <Td align="right" className="num">{row.debtor_count}</Td>
                  <Td align="right" className="num">{row.active_shops}</Td>
                  <Td align="right" className="num text-xs">{formatUzsShort(row.cash_tiyin)} / {formatUzsShort(row.online_tiyin)}</Td>
                </Tr>
              ))}
            </tbody>
          </Table>
        )}
      </Section>
      <div className="flex justify-end">
        <Button size="xs" variant="secondary" icon="download" onClick={() => download("sectors")}>Sektorlar CSV</Button>
      </div>
      <SectorHeatTable rows={sectors.data?.results} loading={sectors.loading} error={sectors.error} onRetry={sectors.reload} />
    </div>
  );
}
