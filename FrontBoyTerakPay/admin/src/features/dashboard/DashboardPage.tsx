/**
 * Dashboard — Command Center. Admin quyidagi savollarga 5 soniyada javob
 * topishi kerak (yuqoridan pastga, muhimlik tartibida):
 *
 *   1. Bugun nima qilishim kerak?      → «Bugungi navbat» + tezkor amallar
 *   2. Qancha pul tushdi / qancha qarz? → KPI qatori (taqqoslash bilan)
 *   3. Qayerda muammo bor?             → «E'tibor talab qiladi» (grafik yonida)
 *   4. Kassada / pattachilar qo'lida?  → pul oqimi + pattachilar reytingi
 *   5. Qaysi to'lovlar xato?           → so'nggi to'lovlar («Xato» filtri)
 *   6. Tizim sog'lommi?                → tizim holati kartalari
 *
 * Asosiy ma'lumot BITTA so'rovdan (`analytics/overview/`); ikkinchi darajali
 * vidjetlar parallel va mustaqil — biri xato bersa boshqalari ishlayveradi.
 * Yangilash: 5 daqiqada bir marta (faqat sahifa ko'rinib turganda) va qo'lda.
 */

import { Link } from "react-router-dom";

import { ApiErrorState } from "@/components/ApiErrorState";
import { KpiCard } from "@/components/KpiCard";
import { Button, InlineAlert, PageHeader, Section, Skeleton } from "@/components/ui";
import { useAuth } from "@/features/auth/AuthProvider";
import { MoneyFlowDiagram } from "@/features/dashboard/MoneyFlow";
import {
  ActivityFeedCard,
  CashChainStrip,
  CollectorRankingCard,
  type OpsSummary,
  QuickActions,
  RecentPaymentsCard,
  SystemHealthStrip,
  TodayQueue,
  WorkQueueCard,
} from "@/features/dashboard/operations";
import {
  AttentionPanel,
  ChargedCollectedCard,
  DebtAgingCard,
  PaymentMixCard,
  RevenueChartCard,
  SectorHeatTable,
  useChartSeries,
} from "@/features/dashboard/widgets";
import type { AttentionResponse, Overview, PerformanceResponse } from "@/lib/analytics";
import { rangeLabel, useGlobalFilters } from "@/lib/filters";
import { formatAgo } from "@/lib/format";
import { formatUzsShort } from "@/lib/money";
import { useApi } from "@/lib/useApi";

const REFRESH_MS = 5 * 60 * 1000;

function formatDay(iso: string | null | undefined): string {
  return iso ? iso.split("-").reverse().join(".") : "";
}

export function DashboardPage() {
  const { can } = useAuth();
  const { filters, query, ready } = useGlobalFilters("today");
  const q = query();
  const overview = useApi<Overview>(ready ? `/admin/analytics/overview/?${q}` : null, { refreshMs: REFRESH_MS });
  const attention = useApi<AttentionResponse>(
    can("report.view") ? `/admin/analytics/attention/?${query({ range: undefined })}` : null,
    { refreshMs: REFRESH_MS },
  );
  const ops = useApi<OpsSummary>(can("report.view") ? "/admin/operations/summary/" : null, { refreshMs: REFRESH_MS });
  const sectors = useApi<PerformanceResponse>(ready ? `/admin/analytics/sectors/?${q}` : null);
  const chart = useChartSeries();

  const data = overview.data;
  const k = data?.kpis;
  const loading = overview.initialLoading;
  const period = data?.period;
  const periodQuery = period ? `date_from=${period.date_from}&date_to=${period.date_to}` : "";
  const noActivity = data && !k?.charged.value && !k?.received.value && !k?.debt.value;

  function refreshAll() {
    overview.reload();
    attention.reload();
    ops.reload();
    sectors.reload();
    chart.reload();
  }

  return (
    <>
      <PageHeader
        title="Dashboard"
        description={`Moliyaviy holat — ${rangeLabel(filters).toLowerCase()}${
          period?.compare_from ? `, taqqoslash: ${formatDay(period.compare_from)} – ${formatDay(period.compare_to)}` : ""
        }`}
        actions={
          <>
            <span className="hidden text-caption text-[var(--color-ink-muted)] sm:inline" aria-live="polite">
              {overview.refreshing ? "Yangilanmoqda…" : overview.updatedAt ? `Yangilandi: ${formatAgo(new Date(overview.updatedAt).toISOString())}` : null}
            </span>
            <Button variant="secondary" size="sm" icon="refresh" onClick={refreshAll} loading={overview.refreshing}>
              Yangilash
            </Button>
          </>
        }
      />

      {/* ------------------------------------------------ 1. bugun nima qilish kerak */}
      {can("report.view") ? (
        <div className="mb-4 space-y-3">
          <TodayQueue state={ops} />
          <QuickActions />
        </div>
      ) : null}

      {overview.error ? (
        <Section title="Moliyaviy ko'rsatkichlar" className="mb-4">
          <ApiErrorState compact error={overview.error} title="Dashboard yuklanmadi" onRetry={overview.reload} />
        </Section>
      ) : null}

      {noActivity ? (
        <InlineAlert tone="info" className="mb-4" title="Tanlangan davrda hisoblanma, to'lov yoki qarz yo'q">
          Boshqa davrni tanlang yoki{" "}
          <Link to="/settings" className="font-medium text-[var(--color-brand)] hover:underline">
            hisoblash holatini
          </Link>{" "}
          tekshiring.
        </InlineAlert>
      ) : null}

      {/* ------------------------------------------------ 2. pul va qarz */}
      <h2 className="sr-only">Asosiy ko'rsatkichlar</h2>
      {/* Telefonda (<480px) ikki ustunli kartada to'liq summa («987 654 320 000
          so'm») sig'mas va «987 654…» bo'lib qirqilardi — bitta ustun. */}
      <div className="grid grid-cols-1 gap-3 min-[480px]:grid-cols-2 lg:grid-cols-4">
        <KpiCard
          label="Hisoblandi"
          value={k?.charged.value}
          kpi={k?.charged}
          loading={loading}
          info="Davrdagi kunlar uchun hisoblangan ijara (to'lanmagan, qisman va to'langan). Bekor qilingan va ozod qilinganlar kirmaydi."
          href={period ? `/charges?date_from=${period.date_from}&date_to=${period.date_to}` : undefined}
          sparkColor="var(--color-ink-muted)"
        />
        <KpiCard
          label="Tushum"
          value={k?.received.value}
          kpi={k?.received}
          loading={loading}
          info="Davrda kelgan tasdiqlangan to'lovlar (pul kelgan kun bo'yicha): online + naqd. Eski qarzni yopgan va avansga tushgan pul ham kiradi."
          href={`/payments?status=CONFIRMED&${periodQuery}`}
          sparkColor="var(--color-series-total)"
        />
        <KpiCard
          label="Undirish darajasi"
          kind="percent"
          value={k?.collection_rate.value}
          changePp={k?.collection_rate.change_pp}
          loading={loading}
          info="Undirildi ÷ Hisoblandi: davr kunlari uchun hisoblangan summaning qancha qismi yopilgani. Hisoblanma yo'q bo'lsa «—»."
          sub={k ? `undirildi ${formatUzsShort(k.collected.value)}` : undefined}
          href="/analytics?tab=revenue"
        />
        <KpiCard
          label="Jami qarzdorlik"
          value={k?.debt.value}
          kpi={k?.debt}
          invert
          loading={loading}
          info="Davr oxiri holatidagi ochiq qarz: hisoblangan − taqsimlangan to'lovlar. Qisman to'langan kunlarning to'langan qismi ayrilgan."
          sub={k ? `${k.debtor_count.value ?? 0} qarzdor` : undefined}
          href="/debtors"
          sparkColor="var(--color-series-debt)"
          valueTone="debt"
        />
        <KpiCard
          label="Online tushum"
          value={k?.online.value}
          kpi={k?.online}
          loading={loading}
          info="Click, Payme va boshqa online kanallar orqali tasdiqlangan to'lovlar."
          href={`/payments?method=ONLINE&status=CONFIRMED&${periodQuery}`}
          sparkColor="var(--color-series-click)"
        />
        <KpiCard
          label="Naqd tushum"
          value={k?.cash.value}
          kpi={k?.cash}
          loading={loading}
          info="Pattachi qabul qilgan va tasdiqlangan naqd to'lovlar. Sotuvchining «berdim» e'loni pattachi tasdiqlamaguncha kirmaydi."
          href={`/payments?method=CASH&status=CONFIRMED&${periodQuery}`}
          sparkColor="var(--color-series-cash)"
        />
        <KpiCard
          label="Pattachilar qo'lida"
          value={k?.collector_cash_in_hand?.value}
          loading={loading}
          unavailable={Boolean(data && !data.cash_chain_available)}
          info="Joriy holat: tasdiqlangan naqd − kassir tasdiqlagan topshiriqlar. Kutilayotgan topshiriq qo'ldagi naqdni kamaytirmaydi."
          sub={k?.pending_handovers ? `yo'lda ${formatUzsShort(k.pending_handovers.value ?? 0)} · ${k.pending_handovers.count ?? 0} ta` : undefined}
          href="/collectors?sort=-cash_in_hand_tiyin"
          valueTone="cash"
        />
        <KpiCard
          label="Kassada"
          value={k?.cashbox_balance?.value}
          loading={loading}
          unavailable={Boolean(data && !data.cash_chain_available)}
          info="Kassa jurnali yig'indisi (joriy). Pastda — davrda kassir tasdiqlagan topshiriqlar."
          sub={k?.handed_over ? `davrda topshirildi ${formatUzsShort(k.handed_over.value)}` : undefined}
          href="/cashbox"
        />
      </div>


      {/* ------------------------------------------------ 3. dinamika + muammolar */}
      <div className="mt-4 grid gap-4 xl:grid-cols-3">
        <div className="min-w-0 xl:col-span-2">
          <RevenueChartCard series={chart} />
        </div>
        <AttentionPanel data={attention.data} loading={attention.loading} error={attention.error} onRetry={attention.reload} />
      </div>

      <div className="mt-4 grid gap-4 xl:grid-cols-3">
        <div className="min-w-0 xl:col-span-2">
          <ChargedCollectedCard series={chart} />
        </div>
        <PaymentMixCard
          channels={data?.payment_mix?.channels}
          total={data?.payment_mix?.total_tiyin}
          count={data?.payment_mix?.count}
          loading={loading}
          query={periodQuery}
        />
      </div>

      {/* ------------------------------------------------ 4. naqd zanjiri */}
      <div className="mt-4">
        <Section title="Pul oqimi va naqd zanjiri" description="Sotuvchidan kanal orqali — naqd bo'lsa pattachi, topshirish va kassagacha">
          {loading ? <Skeleton className="h-40" /> : data ? <MoneyFlowDiagram data={data.money_flow} query={periodQuery} /> : null}
        </Section>
      </div>

      {can("cashbox.view") ? (
        <div className="mt-4">
          <CashChainStrip />
        </div>
      ) : null}

      <div className="mt-4 grid gap-4 xl:grid-cols-3">
        <div className="min-w-0 xl:col-span-2">
          <WorkQueueCard />
        </div>
        <ActivityFeedCard />
      </div>

      <div className="mt-4 grid gap-4 xl:grid-cols-3">
        <div className="min-w-0 xl:col-span-2">
          <CollectorRankingCard />
        </div>
        <DebtAgingCard buckets={data?.debt_aging} loading={loading} asOf={period?.date_to} />
      </div>

      {/* ------------------------------------------------ 5. sektorlar + to'lovlar */}
      <div className="mt-4 grid gap-4 xl:grid-cols-3">
        <div className="min-w-0 xl:col-span-2">
          <SectorHeatTable rows={sectors.data?.results} loading={sectors.loading} error={sectors.error} onRetry={sectors.reload} limit={10} />
        </div>
        {can("payment.view") ? <RecentPaymentsCard /> : null}
      </div>

      {/* ------------------------------------------------ 6. tizim holati */}
      <div className="mt-4">
        <SystemHealthStrip />
      </div>
    </>
  );
}
