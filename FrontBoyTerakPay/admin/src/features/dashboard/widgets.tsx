/**
 * Dashboard va Analitika uchun umumiy vidjetlar. Barchasi backend
 * agregatlarini chizadi — frontend hech qanday moliyaviy hisob qilmaydi
 * (faqat ulushni vizual kenglik uchun ishlatadi).
 */

import { useState } from "react";
import { Link, useNavigate } from "react-router-dom";

import { BarChart, ChartLegend, ChartState, Donut, LineChart, useSeriesToggle } from "@/components/charts";
import { Icon } from "@/components/Icon";
import { MoneyCell } from "@/components/MoneyCell";
import { ApiErrorState } from "@/components/ApiErrorState";
import { Badge, EmptyState, ProgressBar, Section, Segmented, Skeleton, Table, Td, Th, Tr } from "@/components/ui";
import {
  AGING_LABEL,
  CHANNEL_COLOR,
  CHANNEL_LABEL,
  type AgingBucket,
  type AttentionResponse,
  type MixChannel,
  type PerformanceRow,
  type Timeseries,
} from "@/lib/analytics";
import type { ApiError } from "@/lib/api";
import { filtersToQuery, useGlobalFilters, type RangePreset } from "@/lib/filters";
import { formatAge, formatBucket, formatBucketLong } from "@/lib/format";
import { formatMoney, formatPercent, formatUzs, formatUzsShort } from "@/lib/money";
import { useApi } from "@/lib/useApi";

export const CHART_RANGES: Array<{ value: RangePreset; label: string }> = [
  { value: "7d", label: "7K" },
  { value: "30d", label: "30K" },
  { value: "3m", label: "3O" },
  { value: "6m", label: "6O" },
  { value: "1y", label: "1Y" },
];

/**
 * Grafik o'z davr tanlagichiga ega (7K/30K/3O/6O/1Y) — global davr «Bugun»
 * bo'lsa ham trend ko'rinsin. Bozor/sektor filtri globaldan olinadi.
 * «Oraliq» globalda tanlangan bo'lsa, grafik ham aynan shu oraliqni ko'rsatadi.
 */
export function useChartSeries(initial: RangePreset = "30d") {
  const { filters } = useGlobalFilters();
  const [range, setRange] = useState<RangePreset>(filters.range === "custom" ? "custom" : initial);
  const effective = filters.range === "custom" ? { ...filters } : { ...filters, range, compare: "none" as const };
  const query = filtersToQuery(effective);
  const state = useApi<Timeseries>(`/admin/analytics/timeseries/?${query}`);
  return { ...state, range, setRange, query, customActive: filters.range === "custom" };
}

function RangeSwitch({ value, onChange, disabled }: { value: RangePreset; onChange: (v: RangePreset) => void; disabled?: boolean }) {
  if (disabled) return <span className="text-xs text-[var(--color-ink-muted)]">Global oraliq bo'yicha</span>;
  return <Segmented label="Grafik davri" options={CHART_RANGES} value={value} onChange={onChange} />;
}

// ---------------------------------------------------------------- tushum dinamikasi
export type ChartSeriesState = ReturnType<typeof useChartSeries>;

export function RevenueChartCard({ series, title = "Tushum dinamikasi" }: { series: ChartSeriesState; title?: string }) {
  const { hidden, toggle } = useSeriesToggle(["OTHER"]);
  const navigate = useNavigate();
  const buckets = series.data?.buckets ?? [];
  const granularity = series.data?.period?.granularity ?? "day";
  const labels = buckets.map((b) => formatBucket(b.date_from, granularity));
  const tooltipLabels = buckets.map((b) => formatBucketLong(b.date_from, b.date_to, granularity));
  const defs = [
    { key: "total", label: "Jami", color: "var(--color-series-total)", values: buckets.map((b) => b.received.total), area: true },
    { key: "CLICK", label: CHANNEL_LABEL.CLICK, color: CHANNEL_COLOR.CLICK, values: buckets.map((b) => b.received.CLICK) },
    { key: "PAYME", label: CHANNEL_LABEL.PAYME, color: CHANNEL_COLOR.PAYME, values: buckets.map((b) => b.received.PAYME) },
    { key: "CASH", label: CHANNEL_LABEL.CASH, color: CHANNEL_COLOR.CASH, values: buckets.map((b) => b.received.CASH) },
    { key: "OTHER", label: CHANNEL_LABEL.OTHER, color: CHANNEL_COLOR.OTHER, values: buckets.map((b) => b.received.OTHER) },
  ];
  const summary = series.data?.summary;
  const empty = !buckets.some((b) => b.received.total > 0);

  return (
    <Section
      title={title}
      description={summary ? `Jami ${formatMoney(summary.received_tiyin)} · kuniga o'rtacha ${formatMoney(summary.average_daily_received_tiyin)}` : "Tasdiqlangan to'lovlar, pul kelgan kun bo'yicha"}
      actions={<RangeSwitch value={series.range} onChange={series.setRange} disabled={series.customActive} />}
    >
      <ChartState loading={series.initialLoading} error={series.error} onRetry={series.reload} empty={!series.initialLoading && empty} height={260}>
        <LineChart
          labels={labels}
          tooltipLabels={tooltipLabels}
          series={defs}
          hidden={hidden}
          height={260}
          ariaLabel="Tushum dinamikasi: jami va kanallar bo'yicha"
          onPointClick={(index) => {
            const b = buckets[index];
            if (b) navigate(`/payments?status=CONFIRMED&date_from=${b.date_from}&date_to=${b.date_to}`);
          }}
        />
      </ChartState>
      <div className="mt-3 flex flex-wrap items-center justify-between gap-2">
        <ChartLegend items={defs.map((d) => ({ key: d.key, label: d.label, color: d.color }))} hidden={hidden} onToggle={toggle} />
        {!empty ? <span className="text-[11px] text-[var(--color-ink-muted)]">Nuqtani bosing — o'sha kun to'lovlari</span> : null}
      </div>
    </Section>
  );
}

// ---------------------------------------------------------------- hisoblandi vs undirildi
export function ChargedCollectedCard({ series }: { series: ChartSeriesState }) {
  const { hidden, toggle } = useSeriesToggle();
  const buckets = series.data?.buckets ?? [];
  const granularity = series.data?.period?.granularity ?? "day";
  const s = series.data?.summary;
  const defs = [
    { key: "charged", label: "Hisoblandi", color: "var(--color-series-charged)", values: buckets.map((b) => b.charged_tiyin) },
    { key: "collected", label: "Undirildi", color: "var(--color-series-collected)", values: buckets.map((b) => b.collected_tiyin) },
  ];
  return (
    <Section
      title="Hisoblandi vs undirildi"
      description="Davr uchun hisoblangan ijara va uning qancha qismi yopilgani (qisman to'lovlar ham)"
      actions={<RangeSwitch value={series.range} onChange={series.setRange} disabled={series.customActive} />}
    >
      <dl className="mb-4 grid grid-cols-2 gap-3 sm:grid-cols-4">
        {[
          ["Hisoblandi", s ? formatUzsShort(s.charged_tiyin) : null],
          ["Undirildi", s ? formatUzsShort(s.collected_tiyin) : null],
          ["Qoldiq", s ? formatUzsShort(s.remaining_tiyin) : null],
          ["Undirish", s ? formatPercent(s.collection_rate) : null],
        ].map(([label, value]) => (
          <div key={label}>
            <dt className="text-xs text-[var(--color-ink-muted)]">{label}</dt>
            <dd className="num mt-0.5 text-[16px] font-semibold">{value ?? <Skeleton className="h-5 w-16" />}</dd>
          </div>
        ))}
      </dl>
      <ChartState loading={series.initialLoading} error={series.error} onRetry={series.reload} empty={!series.initialLoading && !buckets.some((b) => b.charged_tiyin > 0)} height={220}>
        <BarChart
          labels={buckets.map((b) => formatBucket(b.date_from, granularity))}
          tooltipLabels={buckets.map((b) => formatBucketLong(b.date_from, b.date_to, granularity))}
          series={defs}
          hidden={hidden}
          height={220}
          ariaLabel="Hisoblangan va undirilgan summa bo'laklar bo'yicha"
          extraTooltip={(index) => [
            { color: "transparent", label: "Undirish", value: formatPercent(buckets[index]?.collection_rate) },
          ]}
        />
      </ChartState>
      <div className="mt-3">
        <ChartLegend items={defs.map((d) => ({ key: d.key, label: d.label, color: d.color }))} hidden={hidden} onToggle={toggle} />
      </div>
    </Section>
  );
}

// ---------------------------------------------------------------- to'lov tarkibi
export function PaymentMixCard({
  channels,
  total,
  count,
  loading,
  query,
}: {
  channels: MixChannel[] | undefined;
  total: number | undefined;
  count: number | undefined;
  loading: boolean;
  query: string;
}) {
  const navigate = useNavigate();
  const visible = (channels ?? []).filter((c) => c.key !== "OTHER" || c.amount_tiyin > 0);
  const href = (key: string) =>
    key === "CASH" ? `/payments?method=CASH&status=CONFIRMED&${query}` : `/payments?provider=${key}&status=CONFIRMED&${query}`;
  return (
    <Section title="To'lov tarkibi" description="Davrdagi tasdiqlangan tushum kanallar bo'yicha">
      {loading ? (
        <Skeleton className="mx-auto h-40 w-40 rounded-full" />
      ) : !total ? (
        <EmptyState compact title="Bu davrda to'lov yo'q" />
      ) : (
        <>
          <Donut
            ariaLabel="To'lov kanallari ulushi"
            centerLabel={`${count ?? 0} ta to'lov`}
            centerValue={formatUzsShort(total)}
            segments={visible.map((c) => ({ key: c.key, label: CHANNEL_LABEL[c.key], value: c.amount_tiyin, color: CHANNEL_COLOR[c.key] }))}
            onSegmentClick={(key) => key !== "OTHER" && navigate(href(key))}
          />
          <ul className="mt-4 space-y-1">
            {visible.map((c) => {
              const row = (
                <>
                  <span className="flex items-center gap-2 text-[13px]">
                    <span className="h-2.5 w-2.5 rounded-[3px]" style={{ background: CHANNEL_COLOR[c.key] }} aria-hidden="true" />
                    {CHANNEL_LABEL[c.key]}
                    <span className="num text-xs text-[var(--color-ink-muted)]">{c.count} ta</span>
                  </span>
                  <span className="text-right">
                    <span className="num block text-[13px] font-semibold">{formatUzs(c.amount_tiyin)}</span>
                    <span className="num block text-[11px] text-[var(--color-ink-muted)]">{formatPercent(c.share_pct)}</span>
                  </span>
                </>
              );
              return (
                <li key={c.key}>
                  {c.key === "OTHER" ? (
                    <div className="flex items-center justify-between rounded-md px-2 py-1.5">{row}</div>
                  ) : (
                    <Link to={href(c.key)} className="flex items-center justify-between rounded-md px-2 py-1.5 hover:bg-[var(--color-surface-muted)]">
                      {row}
                    </Link>
                  )}
                </li>
              );
            })}
          </ul>
        </>
      )}
    </Section>
  );
}

// ---------------------------------------------------------------- qarz yoshi
export function DebtAgingCard({ buckets, loading, asOf }: { buckets: AgingBucket[] | undefined; loading: boolean; asOf?: string }) {
  const total = (buckets ?? []).reduce((sum, b) => sum + b.amount_tiyin, 0);
  const max = Math.max(...(buckets ?? []).map((b) => b.amount_tiyin), 1);
  const tone = (key: AgingBucket["key"]) =>
    ({ today: "var(--color-aging-0)", d1_3: "var(--color-aging-1)", d4_7: "var(--color-aging-2)", d8_30: "var(--color-aging-3)", d30_plus: "var(--color-aging-4)" })[key];
  return (
    <Section
      title="Qarz yoshi"
      description={asOf ? `Joriy ochiq qarz, ${asOf.split("-").reverse().join(".")} holatiga` : "Joriy ochiq qarz yoshi bo'yicha"}
      actions={<Link to="/debtors" className="-my-1 inline-flex min-h-6 items-center text-xs font-medium text-[var(--color-brand)] hover:underline">Qarzdorlar</Link>}
    >
      {loading ? (
        <div className="space-y-3">{Array.from({ length: 5 }).map((_, i) => <Skeleton key={i} className="h-8" />)}</div>
      ) : !total ? (
        <EmptyState compact title="Ochiq qarz yo'q" description="Barcha hisoblanmalar yopilgan." />
      ) : (
        <ul className="space-y-2.5" aria-label="Qarz yoshi bo'laklari">
          {(buckets ?? []).map((b) => (
            <li key={b.key}>
              <Link to={`/debtors?aging=${b.key}`} className="block rounded-md px-1 py-0.5 hover:bg-[var(--color-surface-muted)]">
                <div className="mb-1 flex items-baseline justify-between gap-2 text-[13px]">
                  <span className="font-medium">{AGING_LABEL[b.key]}</span>
                  <span className="num text-[var(--color-ink-soft)]">
                    {formatUzsShort(b.amount_tiyin)} · {b.debtor_count} qarzdor · {formatPercent(b.share_pct, 0)}
                  </span>
                </div>
                <div className="h-2 overflow-hidden rounded-full bg-[var(--color-surface-sunken)]">
                  <div className="h-full rounded-full" style={{ width: `${(b.amount_tiyin / max) * 100}%`, background: tone(b.key) }} />
                </div>
              </Link>
            </li>
          ))}
        </ul>
      )}
    </Section>
  );
}

// ---------------------------------------------------------------- e'tibor
const SEVERITY_ICON = { high: "alert", medium: "clock", low: "info" } as const;

export function AttentionPanel({
  data,
  loading,
  error,
  onRetry,
}: {
  data: AttentionResponse | null;
  loading: boolean;
  error: ApiError | null;
  onRetry: () => void;
}) {
  return (
    <Section
      title="E'tibor talab qiladi"
      description="Faqat bazadagi dalil bilan tasdiqlangan holatlar"
      bodyClassName="p-0"
      actions={data?.count ? <Badge value="high" label={`${data.count} ta`} tone={data.results.some((a) => a.severity === "high") ? "danger" : "warning"} /> : null}
    >
      {error ? (
        <ApiErrorState compact error={error} title="Ogohlantirishlar yuklanmadi" onRetry={onRetry} />
      ) : loading && !data ? (
        <div className="space-y-2 p-4">{Array.from({ length: 4 }).map((_, i) => <Skeleton key={i} className="h-14" />)}</div>
      ) : !data?.results.length ? (
        <EmptyState compact title="Hammasi joyida" description="Hozir aralashuv talab qiladigan holat yo'q." />
      ) : (
        <ul className="divide-y divide-[var(--color-line-soft)]">
          {data.results.map((alert) => (
            <li key={alert.key}>
              <Link to={alert.link ?? "/"} className="flex gap-3 px-4 py-3 hover:bg-[var(--color-surface-muted)]">
                <span
                  className={`mt-0.5 flex h-7 w-7 shrink-0 items-center justify-center rounded-md ${
                    { high: "bg-[var(--color-danger-soft)] text-[var(--color-danger)]", medium: "bg-[var(--color-warning-soft)] text-[var(--color-warning)]", low: "bg-[var(--color-info-soft)] text-[var(--color-info)]" }[alert.severity]
                  }`}
                >
                  <Icon name={SEVERITY_ICON[alert.severity]} size={15} />
                </span>
                <span className="min-w-0 flex-1">
                  <span className="flex flex-wrap items-center gap-x-2">
                    <span className="text-[13px] font-medium">{alert.title}</span>
                    <Badge value={alert.severity} />
                  </span>
                  <span className="mt-0.5 block text-xs text-[var(--color-ink-soft)]">{alert.description}</span>
                  <span className="num mt-1 flex flex-wrap gap-x-3 text-[11.5px] text-[var(--color-ink-muted)]">
                    {alert.amount_tiyin ? <span>{formatMoney(alert.amount_tiyin)}</span> : null}
                    {alert.age_seconds !== null ? <span>eng eskisi: {formatAge(alert.age_seconds)}</span> : null}
                  </span>
                </span>
                <Icon name="chevron-right" size={16} className="mt-1 text-[var(--color-ink-muted)]" />
              </Link>
            </li>
          ))}
        </ul>
      )}
    </Section>
  );
}

// ---------------------------------------------------------------- sektor samaradorligi
export function rateLevel(rate: number | null): { label: string; tone: "success" | "warning" | "danger" | "neutral" } {
  if (rate === null) return { label: "Hisoblanma yo'q", tone: "neutral" };
  if (rate >= 90) return { label: "Yaxshi", tone: "success" };
  if (rate >= 70) return { label: "O'rta", tone: "warning" };
  return { label: "Past", tone: "danger" };
}

export function SectorHeatTable({
  rows,
  loading,
  error,
  onRetry,
  limit,
}: {
  rows: PerformanceRow[] | undefined;
  loading: boolean;
  error: ApiError | null;
  onRetry: () => void;
  limit?: number;
}) {
  const navigate = useNavigate();
  const [sort, setSort] = useState<"rate" | "debt" | "code">("rate");
  const sorted = [...(rows ?? [])].sort((a, b) =>
    sort === "rate"
      ? (a.collection_rate ?? 101) - (b.collection_rate ?? 101)
      : sort === "debt"
        ? b.debt_tiyin - a.debt_tiyin
        : a.code.localeCompare(b.code),
  );
  const shown = limit ? sorted.slice(0, limit) : sorted;
  return (
    <Section
      title="Sektorlar samaradorligi"
      description="Undirish darajasi (hisoblandi → undirildi), joriy qarz va qarzdorlar"
      bodyClassName="p-0"
      actions={
        <Segmented
          label="Saralash"
          value={sort}
          onChange={setSort}
          options={[
            { value: "rate", label: "Undirish" },
            { value: "debt", label: "Qarz" },
            { value: "code", label: "Kod" },
          ]}
        />
      }
    >
      {error ? (
        <ApiErrorState compact error={error} title="Sektorlar yuklanmadi" onRetry={onRetry} />
      ) : loading && !rows ? (
        <div className="space-y-2 p-4">{Array.from({ length: 5 }).map((_, i) => <Skeleton key={i} className="h-9" />)}</div>
      ) : !shown.length ? (
        <EmptyState compact title="Sektorlar yo'q" />
      ) : (
        <Table>
          <caption className="sr-only">Sektorlar samaradorligi</caption>
          <thead>
            <tr>
              <Th>Sektor</Th>
              <Th width="34%">Undirish</Th>
              <Th align="right">Hisoblandi</Th>
              <Th align="right">Undirildi</Th>
              <Th align="right">Qarz</Th>
              <Th align="right">Qarzdor</Th>
            </tr>
          </thead>
          <tbody>
            {shown.map((row) => {
              const level = rateLevel(row.collection_rate);
              return (
                <Tr key={row.id} onClick={() => navigate(`/contracts?sector=${row.id}`)}>
                  <Td>
                    <span className="font-medium">{row.code}</span>
                    <span className="ml-2 inline-block max-w-[10rem] truncate align-bottom text-caption text-[var(--color-ink-muted)]" title={row.market_name ?? row.name}>
                      {row.market_name ?? row.name}
                    </span>
                  </Td>
                  <Td>
                    <div className="flex items-center gap-2">
                      <span className="num w-12 shrink-0 text-right font-semibold">{formatPercent(row.collection_rate)}</span>
                      <div className="min-w-16 flex-1"><ProgressBar value={row.collection_rate} label={`${row.code} undirish darajasi`} /></div>
                      <Badge value={level.label} tone={level.tone} />
                    </div>
                  </Td>
                  <Td align="right"><MoneyCell tiyin={row.charged_tiyin} short /></Td>
                  <Td align="right"><MoneyCell tiyin={row.collected_tiyin} short tone="positive" zeroDash /></Td>
                  <Td align="right"><MoneyCell tiyin={row.debt_tiyin} short tone={row.debt_tiyin > 0 ? "debt" : "muted"} zeroDash /></Td>
                  <Td align="right">{row.debtor_count || <span className="text-[var(--color-ink-muted)]">—</span>}</Td>
                </Tr>
              );
            })}
          </tbody>
        </Table>
      )}
    </Section>
  );
}
