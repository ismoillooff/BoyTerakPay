/**
 * Ko'rsatkichlar (40, 41-bo'limlar).
 *
 * ATAYLAB reyting va «liderlar jadvali» YO'Q. Panel — ish quroli, o'yin
 * emas. Pattachi o'z natijasini ko'radi; taqqoslash kerak bo'lsa u admin
 * panelida bo'ladi.
 */

import { useState } from "react";

import { paths } from "@/features/collector/api";
import { useCollector } from "@/features/collector/CollectorContext";
import { Page, Stack } from "@/features/collector/components/Page";
import { DetailRow, SectionHeader } from "@/features/collector/components/ui";
import type { PeriodStats, Performance } from "@/features/collector/types";
import { useResource } from "@/shared/lib/useResource";
import { formatDate } from "@/shared/lib/format";
import { formatUzs } from "@/shared/lib/money";
import { SegmentedControl } from "@/shared/ui/primitives";
import { BlockSkeleton, RetryState } from "@/shared/ui/states";

const PERIODS = [
  { value: "today", label: "Bugun", title: "Bugun" },
  { value: "week", label: "Hafta", title: "Shu hafta" },
  { value: "month", label: "Oy", title: "Shu oy" },
] as const;

type PeriodKey = (typeof PERIODS)[number]["value"];

export function PerformancePage() {
  const { sector } = useCollector();
  const performance = useResource<Performance>(paths.performance(sector));
  const data = performance.data;
  const [period, setPeriod] = useState<PeriodKey>("today");
  const active = PERIODS.find((item) => item.value === period)!;

  return (
    <Page title="Mening natijam" subtitle="Bugun · hafta · oy ko'rsatkichlari" back>
      {performance.loading && !data ? (
        <Stack gap="lg">
          <div className="grid grid-cols-3 gap-2">
            <BlockSkeleton height={84} />
            <BlockSkeleton height={84} />
            <BlockSkeleton height={84} />
          </div>
          <BlockSkeleton height={40} />
          <BlockSkeleton height={320} />
        </Stack>
      ) : performance.error ? (
        <RetryState
          description={performance.error.message}
          requestId={performance.error.requestId}
          code={performance.error.code}
          status={performance.error.status}
          onRetry={performance.reload}
        />
      ) : data ? (
        <Stack gap="lg">
          <section aria-labelledby="perf-rates-title">
            <SectionHeader id="perf-rates-title" title="Reja bajarilishi" />
            <div className="col-rate-grid">
              {PERIODS.map((item) => (
                <RateCell key={item.value} label={item.label} stats={data[item.value]} />
              ))}
            </div>
          </section>

          <section aria-labelledby="perf-detail-title">
            <SectionHeader id="perf-detail-title" title={active.title} hint={periodHint(data[period])} />
            <SegmentedControl
              options={PERIODS.map(({ value, label }) => ({ value, label }))}
              value={period}
              onChange={setPeriod}
              className="mb-2.5"
            />
            <PeriodCard stats={data[period]} />
          </section>
        </Stack>
      ) : null}
    </Page>
  );
}

function periodHint(stats: PeriodStats): string | undefined {
  if (!stats.date_from || !stats.date_to) return undefined;
  return stats.date_from === stats.date_to
    ? formatDate(stats.date_from)
    : `${formatDate(stats.date_from)} — ${formatDate(stats.date_to)}`;
}

function clamp(rate: number | null): number {
  return Math.min(100, Math.max(0, rate ?? 0));
}

function RateCell({ label, stats }: { label: string; stats: PeriodStats }) {
  const rate = stats.collection_rate;
  return (
    <div className="col-rate">
      <span className="col-rate-label">{label}</span>
      <strong className="col-rate-value">{rate === null ? "—" : `${rate}%`}</strong>
      <span
        className="col-meter"
        role="progressbar"
        aria-label={`${label}: reja bajarilishi`}
        aria-valuenow={clamp(rate)}
        aria-valuemin={0}
        aria-valuemax={100}
      >
        <span style={{ width: `${clamp(rate)}%` }} />
      </span>
    </div>
  );
}

function PeriodCard({ stats }: { stats: PeriodStats }) {
  return (
    <div className="col-card">
      <div className="col-card-head">
        <div>
          <p className="col-card-sub" style={{ marginTop: 0 }}>Yig'ildi</p>
          <strong className="col-card-amount" style={{ marginTop: 2 }}>
            {formatUzs(stats.collected_tiyin, { withCurrency: false })}
            <small> so'm</small>
          </strong>
        </div>
        <span className="col-pill">{stats.collection_rate === null ? "—" : `${stats.collection_rate}%`}</span>
      </div>
      <span
        className="col-meter"
        style={{ display: "block", marginTop: 10 }}
        role="progressbar"
        aria-label="Reja bajarilishi"
        aria-valuenow={clamp(stats.collection_rate)}
        aria-valuemin={0}
        aria-valuemax={100}
      >
        <span style={{ width: `${clamp(stats.collection_rate)}%` }} />
      </span>

      <dl className="col-kv" style={{ marginTop: 14 }}>
        <DetailRow label="Yig'ilishi kerak" value={formatUzs(stats.expected_tiyin)} />
        <DetailRow label="Qoldi" value={formatUzs(stats.remaining_tiyin)} />
        <DetailRow label="Naqd" value={formatUzs(stats.cash_tiyin)} />
        <DetailRow label="Online" value={formatUzs(stats.online_tiyin)} />
        <div className="col-kv-row is-total">
          <dt>Men qabul qilganim</dt>
          <dd style={{ color: "var(--col-green)" }}>{formatUzs(stats.my_collected_tiyin)}</dd>
        </div>
      </dl>

      <div className="col-mini-stats">
        <div className="col-mini-stat">
          <strong>{stats.my_payment_count}</strong>
          <span>To'lovlar</span>
        </div>
        <div className="col-mini-stat">
          <strong>{stats.shops_visited}</strong>
          <span>Aylanildi</span>
        </div>
        <div className={`col-mini-stat ${stats.shops_unpaid > 0 ? "danger" : ""}`}>
          <strong>{stats.shops_unpaid}</strong>
          <span>To'lamagan</span>
        </div>
      </div>
    </div>
  );
}
