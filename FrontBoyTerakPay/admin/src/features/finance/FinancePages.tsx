/**
 * Moliya: Finance Control, solishtirish (anomaliyalar) va qarzdorlar.
 *
 * Tamoyil: bu sahifalar FAQAT KO'RSATADI va manba yozuvga olib boradi.
 * Hech qaysi tugma to'lovni «majburan tasdiqlamaydi» — tuzatish har doim
 * manba obyektida, ruxsat va sabab bilan (reversal / adjustment / nizo
 * yechimi) bajariladi.
 */

import { Link, useNavigate } from "react-router-dom";

import { ApiErrorState } from "@/components/ApiErrorState";
import { ChartState, RankBars } from "@/components/charts";
import { MarketSelect, SectorSelect, CollectorSelect } from "@/components/LookupSelect";
import { MoneyCell } from "@/components/MoneyCell";
import { StatGrid } from "@/components/StatGrid";
import { StatusBadge } from "@/components/StatusBadge";
import {
  Badge,
  Button,
  Card,
  EmptyState,
  Input,
  PageHeader,
  Pagination,
  SearchInput,
  Section,
  Segmented,
  Select,
  Table,
  TableSkeleton,
  Td,
  Th,
  Toolbar,
  Tr,
} from "@/components/ui";
import { useAuth } from "@/features/auth/AuthProvider";
import { DebtAgingCard } from "@/features/dashboard/widgets";
import { MoneyFlowDiagram } from "@/features/dashboard/MoneyFlow";
import { api, qs } from "@/lib/api";
import {
  AGING_LABEL,
  type AgingBucket,
  type DebtAnalytics,
  type DebtorsResponse,
  type FinanceControl,
  type ReconciliationResponse,
} from "@/lib/analytics";
import { rangeLabel, useGlobalFilters, useUrlParam } from "@/lib/filters";
import { formatAge, formatAgo, formatDate, formatDateTime } from "@/lib/format";
import { formatPercent, formatUzsShort, uzsToTiyin } from "@/lib/money";
import { useApi } from "@/lib/useApi";

const PAGE_SIZE = 25;

function useExport() {
  return (path: string, filename: string) => void api.download(path, filename);
}

// ================================================================ FINANCE CONTROL
export function FinanceControlPage() {
  const { filters, query, ready } = useGlobalFilters("today");
  const q = query();
  const { data, initialLoading, error, reload, refreshing } = useApi<FinanceControl>(
    ready ? `/admin/analytics/finance-control/?${q}` : null,
    { refreshMs: 5 * 60 * 1000 },
  );
  const t = data?.totals;
  const chain = data?.cash_chain;
  const period = data?.period;
  const periodQuery = period ? `date_from=${period.date_from}&date_to=${period.date_to}` : "";

  return (
    <>
      <PageHeader
        title="Finance Control"
        description={`Moliyaviy nazorat markazi — ${rangeLabel(filters).toLowerCase()}`}
        actions={<Button variant="secondary" size="sm" icon="refresh" loading={refreshing} onClick={reload}>Yangilash</Button>}
      />

      {error ? (
        <Card className="mb-4"><ApiErrorState error={error} title="Moliyaviy ma'lumot yuklanmadi" onRetry={reload} /></Card>
      ) : null}

      <h2 className="mb-2 text-[12px] font-semibold uppercase tracking-[0.04em] text-[var(--color-ink-muted)]">Hisoblash va undirish</h2>
      <StatGrid
        loading={initialLoading}
        columns={5}
        className="mb-4"
        items={[
          { label: "Hisoblandi", value: formatUzsShort(t?.charged_tiyin ?? 0), href: "/charges" },
          { label: "Undirildi", value: formatUzsShort(t?.collected_tiyin ?? 0), tone: "positive", info: "Aynan shu davr kunlariga taqsimlangan tasdiqlangan to'lovlar." },
          { label: "Undirilmagan", value: formatUzsShort(t?.outstanding_tiyin ?? 0), tone: "negative" },
          { label: "Undirish darajasi", value: formatPercent(t?.collection_rate ?? null) },
          { label: "Jami qarz", value: formatUzsShort(t?.debt_tiyin ?? 0), tone: "negative", info: "Davr oxiridagi barcha ochiq qarz (davrdan oldingilari ham)." },
        ]}
      />

      <h2 className="mb-2 text-[12px] font-semibold uppercase tracking-[0.04em] text-[var(--color-ink-muted)]">Tushum</h2>
      <StatGrid
        loading={initialLoading}
        columns={5}
        className="mb-4"
        items={[
          { label: "Jami tushum (brutto)", value: formatUzsShort(t?.received_tiyin ?? 0), info: "Tasdiqlangan to'lovlar, pul kelgan kun bo'yicha. Provayder komissiyasi ayrilmagan — komissiya ma'lumoti tizimda yo'q." },
          { label: "Online", value: formatUzsShort(t?.online_tiyin ?? 0) },
          { label: "Naqd", value: formatUzsShort(t?.cash_tiyin ?? 0) },
          { label: "Avans qoldig'i", value: formatUzsShort(t?.credit_balance_tiyin ?? 0), tone: "muted", info: "Ortiqcha to'lovlar — keyingi kunlarga qo'llaniladi, qaytarilmaydi." },
          { label: "Provayderda kutilmoqda", value: formatUzsShort(t?.pending_provider_tiyin ?? 0), hint: `${t?.pending_provider_count ?? 0} ta`, tone: t?.pending_provider_count ? "warning" : "muted" },
        ]}
      />

      <h2 className="mb-2 text-[12px] font-semibold uppercase tracking-[0.04em] text-[var(--color-ink-muted)]">Tuzatishlar va xavf</h2>
      <StatGrid
        loading={initialLoading}
        columns={4}
        className="mb-4"
        items={[
          { label: "Muvaffaqiyatsiz", value: formatUzsShort(t?.failed_tiyin ?? 0), hint: `${t?.failed_count ?? 0} ta`, tone: t?.failed_count ? "warning" : "muted" },
          { label: "Reversal", value: formatUzsShort(t?.reversed_tiyin ?? 0), hint: `${t?.reversed_count ?? 0} ta`, tone: t?.reversed_count ? "negative" : "muted" },
          { label: "Nizoli naqd", value: formatUzsShort(t?.disputed_cash_tiyin ?? 0), hint: `${t?.disputed_cash_count ?? 0} ta`, tone: t?.disputed_cash_count ? "negative" : "muted" },
          { label: "Nizoli topshiriq", value: formatUzsShort(chain?.disputed_handovers_tiyin ?? 0), hint: `${chain?.disputed_handovers_count ?? 0} ta`, tone: chain?.disputed_handovers_count ? "negative" : "muted" },
        ]}
      />

      <div className="grid gap-4 xl:grid-cols-3">
        <div className="min-w-0 xl:col-span-2">
          <Section title="Naqd zanjiri" description="Pattachidan kassagacha — joriy holat">
            {!data ? (
              <ChartState loading height={160}><span /></ChartState>
            ) : !chain ? (
              <EmptyState compact title="Naqd zanjiri ko'rinmaydi" description="cashbox.view ruxsati kerak yoki zanjir hali ishga tushmagan." />
            ) : (
              <StatGrid
                columns={3}
                items={[
                  { label: "Pattachilar qabul qilgan", value: formatUzsShort(chain.collector_cash_received_tiyin) },
                  { label: "Kassir tasdiqlagan", value: formatUzsShort(chain.handed_over_confirmed_tiyin), tone: "positive" },
                  { label: "Pattachilar qo'lida", value: formatUzsShort(chain.collector_cash_in_hand_tiyin), tone: chain.collector_cash_in_hand_tiyin ? "warning" : "muted", href: "/collectors?sort=-cash_in_hand_tiyin" },
                  { label: "Yo'lda (kutilmoqda)", value: formatUzsShort(chain.pending_handovers_tiyin), hint: `${chain.pending_handovers_count} ta`, href: "/handovers?status=PENDING" },
                  { label: "Topshirishga tayyor", value: formatUzsShort(chain.available_to_hand_over_tiyin) },
                  { label: "Kassada", value: formatUzsShort(chain.cashbox_balance_tiyin), href: "/cashbox" },
                ]}
              />
            )}
          </Section>
        </div>
        <Section title="Provayderlar" description="Online to'lov kanallari holati" bodyClassName="p-0">
          {!data?.providers.length ? (
            <EmptyState compact title="Provayder faol emas" />
          ) : (
            <ul className="divide-y divide-[var(--color-line-soft)]">
              {data.providers.map((p) => {
                const bad = p.failed_callbacks_24h > 0 || (p.success_rate !== null && p.success_rate < 90);
                return (
                  <li key={p.provider} className="px-4 py-3">
                    <div className="flex items-center justify-between gap-2">
                      <span className="flex items-center gap-2 font-medium">
                        <span className={`h-2 w-2 rounded-full ${bad ? "bg-[var(--color-danger)]" : "bg-[var(--color-success)]"}`} aria-hidden="true" />
                        {p.provider === "CLICK" ? "Click" : "Payme"}
                      </span>
                      <MoneyCell tiyin={p.confirmed_tiyin} short />
                    </div>
                    <p className="mt-1 text-xs text-[var(--color-ink-muted)]">
                      {p.confirmed_count} tasdiqlangan · {p.pending_count} kutilmoqda · {p.failed_count} xato · muvaffaqiyat {formatPercent(p.success_rate)}
                    </p>
                    <p className="text-xs text-[var(--color-ink-muted)]">
                      Oxirgi muvaffaqiyat: {formatAgo(p.last_success_at)} · callback 24s: {p.callbacks_24h}
                      {p.failed_callbacks_24h ? <span className="text-[var(--color-danger)]"> ({p.failed_callbacks_24h} xato)</span> : null}
                    </p>
                  </li>
                );
              })}
            </ul>
          )}
        </Section>
      </div>

      {data ? (
        <div className="mt-4">
          <Section title="Pul oqimi" description="Kanal bo'yicha: sotuvchi → provayder yoki pattachi → kassa">
            <MoneyFlowDiagram data={data.money_flow} query={periodQuery} />
          </Section>
        </div>
      ) : null}

      <div className="mt-4">
        <Section title="So'nggi moliyaviy hodisalar" bodyClassName="p-0" actions={<Link to="/payments" className="text-xs font-medium text-[var(--color-brand)] hover:underline">Barcha to'lovlar</Link>}>
          {!data?.recent_events.length ? (
            <EmptyState compact title="Hodisa yo'q" />
          ) : (
            <Table>
              <thead>
                <tr><Th>Vaqt</Th><Th>Tur</Th><Th>Hodisa</Th><Th>Tafsilot</Th><Th align="right">Summa</Th><Th>Holat</Th></tr>
              </thead>
              <tbody>
                {data.recent_events.map((e, i) => (
                  <Tr key={`${e.link}-${i}`}>
                    <Td className="num whitespace-nowrap text-xs">{formatDateTime(e.at)}</Td>
                    <Td><Badge value={e.kind} label={{ PAYMENT: "To'lov", CASH: "Naqd", HANDOVER: "Topshiriq" }[e.kind]} tone="neutral" /></Td>
                    <Td><Link to={e.link} className="font-medium hover:text-[var(--color-brand)]">{e.title}</Link></Td>
                    <Td className="text-xs text-[var(--color-ink-soft)]">{e.detail}</Td>
                    <Td align="right"><MoneyCell tiyin={e.amount_tiyin} /></Td>
                    <Td><StatusBadge value={e.status} /></Td>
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

// ================================================================ SOLISHTIRISH
const SECTION_LABEL: Record<string, string> = {
  provider: "Provayder",
  allocations: "Taqsimot",
  billing: "Hisoblash",
  handovers: "Topshirish",
  cash: "Naqd",
  notifications: "Bildirishnoma",
};

export function ReconciliationPage() {
  const navigate = useNavigate();
  const download = useExport();
  const [section, setSection] = useUrlParam("section");
  const [severity, setSeverity] = useUrlParam("severity");
  const [type, setType] = useUrlParam("type");
  const [page, setPage] = useUrlParam("page", "1");
  const { data, initialLoading, error, reload, refreshing } = useApi<ReconciliationResponse>(
    `/admin/analytics/reconciliation/${qs({ section, severity, type, page, page_size: PAGE_SIZE })}`,
  );
  const summary = data?.summary;
  const bySection = (summary?.types ?? []).reduce<Record<string, number>>((acc, row) => {
    acc[row.section] = (acc[row.section] ?? 0) + row.count;
    return acc;
  }, {});

  return (
    <>
      <PageHeader
        title="Solishtirish"
        description="Kutilgan va haqiqiy holat o'rtasidagi nomuvofiqliklar. Bu sahifa hech narsani avtomatik tuzatmaydi — har bir qator manba yozuvga olib boradi."
        actions={
          <>
            <Button variant="secondary" size="sm" icon="refresh" loading={refreshing} onClick={reload}>Qayta tekshirish</Button>
            <Button variant="secondary" size="sm" icon="download" onClick={() => download("/admin/analytics/export/reconciliation.csv", "reconciliation.csv")}>CSV</Button>
          </>
        }
      />

      <StatGrid
        loading={initialLoading}
        columns={6}
        className="mb-4"
        items={Object.keys(SECTION_LABEL).map((key) => ({
          label: SECTION_LABEL[key],
          value: bySection[key] ?? 0,
          tone: bySection[key] ? "negative" : "positive",
        }))}
      />

      {summary?.types.length ? (
        <Card className="mb-4">
          <p className="mb-2 text-[12px] font-semibold uppercase tracking-[0.04em] text-[var(--color-ink-muted)]">Nomuvofiqlik turlari</p>
          <div className="flex flex-wrap gap-2">
            {summary.types.map((row) => (
              <button
                key={row.type}
                type="button"
                onClick={() => setType(type === row.type ? "" : row.type)}
                aria-pressed={type === row.type}
                className={`rounded-[var(--radius-control)] border px-2.5 py-1.5 text-left text-[12.5px] ${type === row.type ? "border-[var(--color-brand)] bg-[var(--color-brand-soft)]" : "border-[var(--color-line)] hover:border-[var(--color-line-strong)]"}`}
              >
                <span className="font-medium">{row.label}</span>
                <span className="num ml-2 text-[var(--color-danger)]">{row.count}</span>
                {row.amount_tiyin ? <span className="num ml-1 text-xs text-[var(--color-ink-muted)]">· {formatUzsShort(row.amount_tiyin)}</span> : null}
              </button>
            ))}
          </div>
        </Card>
      ) : null}

      <Card padded={false}>
        <Toolbar end={summary ? <span className="text-xs text-[var(--color-ink-muted)]">Tekshirildi: {formatDateTime(summary.checked_at)}</span> : null}>
          <Select className="w-44" aria-label="Bo'lim" value={section} onChange={(e) => setSection(e.target.value)}>
            <option value="">Barcha bo'limlar</option>
            {Object.entries(SECTION_LABEL).map(([key, label]) => <option key={key} value={key}>{label}</option>)}
          </Select>
          <Segmented
            label="Jiddiylik"
            value={severity || "all"}
            onChange={(value) => setSeverity(value === "all" ? "" : value)}
            options={[{ value: "all", label: "Barchasi" }, { value: "high", label: "Yuqori" }, { value: "medium", label: "O'rta" }, { value: "low", label: "Past" }]}
          />
        </Toolbar>
        {error ? (
          <ApiErrorState error={error} title="Solishtirish yuklanmadi" onRetry={reload} />
        ) : initialLoading ? (
          <TableSkeleton />
        ) : !data?.results.length ? (
          <EmptyState title="Nomuvofiqlik topilmadi" description="Tanlangan filtr bo'yicha hamma narsa mos keladi." />
        ) : (
          <>
            <Table sticky>
              <thead>
                <tr><Th>Jiddiylik</Th><Th>Bo'lim</Th><Th>Nomuvofiqlik</Th><Th>Obyekt</Th><Th>Provayder / havola</Th><Th align="right">Summa</Th><Th align="right">Yoshi</Th></tr>
              </thead>
              <tbody>
                {data.results.map((row, index) => (
                  <Tr key={`${row.type}-${row.entity_public_id ?? index}`} onClick={() => navigate(row.link)}>
                    <Td><StatusBadge value={row.severity} /></Td>
                    <Td className="text-xs">{SECTION_LABEL[row.section] ?? row.section}</Td>
                    <Td className="font-medium">{row.label}</Td>
                    <Td className="text-xs">
                      {row.entity_type}
                      {row.entity_public_id ? <span className="ml-1 font-mono text-[11px] text-[var(--color-ink-muted)]">{row.entity_public_id.slice(0, 8)}</span> : null}
                    </Td>
                    <Td className="text-xs">{[row.provider, row.reference].filter(Boolean).join(" · ") || "—"}</Td>
                    <Td align="right"><MoneyCell tiyin={row.amount_tiyin} /></Td>
                    <Td align="right" className="num text-xs text-[var(--color-ink-muted)]">{formatAge(row.age_seconds)}</Td>
                  </Tr>
                ))}
              </tbody>
            </Table>
            <Pagination count={data.count} page={Number(page) || 1} pageSize={PAGE_SIZE} onChange={(next) => setPage(String(next))} />
          </>
        )}
      </Card>
    </>
  );
}

// ================================================================ QARZDORLAR
export function DebtorsPage() {
  const { can } = useAuth();
  const navigate = useNavigate();
  const download = useExport();
  const { filters, update, query, ready } = useGlobalFilters("30d");
  const [search, setSearch] = useUrlParam("q");
  const [aging, setAging] = useUrlParam("aging");
  const [collector, setCollector] = useUrlParam("collector");
  const [minAmount, setMinAmount] = useUrlParam("min");
  const [sort, setSort] = useUrlParam("sort", "debt");
  const [page, setPage] = useUrlParam("page", "1");

  const minTiyin = minAmount ? uzsToTiyin(minAmount) : null;
  const list = useApi<DebtorsResponse>(
    `/admin/debtors/${qs({
      q: search,
      aging,
      collector,
      min_amount: minTiyin ?? undefined,
      sort,
      page,
      page_size: PAGE_SIZE,
      market: filters.market,
      sector: filters.sector,
    })}`,
  );
  const analytics = useApi<DebtAnalytics>(ready ? `/admin/analytics/debt/?${query()}` : null);
  const k = analytics.data?.kpis;
  const summary = list.data?.summary;

  return (
    <>
      <PageHeader
        title="Qarzdorlar"
        description="Yopilmagan hisoblanmalar bo'yicha. Qarz saqlanmaydi — har safar hisoblanadi."
        actions={
          <Button variant="secondary" size="sm" icon="download" onClick={() => download(`/admin/analytics/export/debtors.csv?${query({ q: search, aging, collector })}`, "qarzdorlar.csv")}>
            CSV
          </Button>
        }
      />

      <StatGrid
        loading={analytics.initialLoading && list.initialLoading}
        columns={6}
        className="mb-4"
        items={[
          { label: "Jami qarz", value: formatUzsShort(summary?.outstanding_tiyin ?? 0), tone: "negative", hint: summary ? `holat: ${formatDate(summary.as_of)}` : undefined },
          { label: "Qarzdorlar", value: summary?.debtor_count ?? 0 },
          { label: "Davrda yangi qarz", value: formatUzsShort(k?.new_debt.value ?? 0) },
          { label: "Davrda undirilgan", value: formatUzsShort(k?.recovered_debt.value ?? 0), tone: "positive" },
          { label: "O'rtacha qarz", value: k?.average_debt.value == null ? "—" : formatUzsShort(k.average_debt.value) },
          { label: "Eng eski qarz", value: k?.oldest_debt_days.value == null ? "—" : `${k.oldest_debt_days.value} kun`, tone: (k?.oldest_debt_days.value ?? 0) > 30 ? "negative" : "default" },
        ]}
      />

      <div className="mb-4 grid gap-4 xl:grid-cols-3">
        <DebtAgingCard buckets={analytics.data?.aging} loading={analytics.initialLoading} asOf={analytics.data?.period.date_to} />
        <Section title="Bozorlar bo'yicha">
          <ChartState loading={analytics.initialLoading} empty={!analytics.data?.by_market.length} height={160}>
            <RankBars
              ariaLabel="Bozorlar bo'yicha qarz"
              data={(analytics.data?.by_market ?? []).slice(0, 6).map((m) => ({ key: String(m.id), label: m.name, sublabel: `${m.open_charges} kun`, value: m.outstanding_tiyin, onClick: () => update({ market: String(m.id) }) }))}
              color="var(--color-series-debt)"
            />
          </ChartState>
        </Section>
        <Section title="Sektorlar bo'yicha">
          <ChartState loading={analytics.initialLoading} empty={!analytics.data?.by_sector.length} height={160}>
            <RankBars
              ariaLabel="Sektorlar bo'yicha qarz"
              data={(analytics.data?.by_sector ?? []).slice(0, 6).map((s) => ({ key: String(s.id), label: s.code, sublabel: s.market_name, value: s.outstanding_tiyin, onClick: () => update({ sector: String(s.id) }) }))}
              color="var(--color-series-debt)"
            />
          </ChartState>
        </Section>
      </div>

      <Card padded={false}>
        <Toolbar>
          <SearchInput className="min-w-[13rem] flex-1" placeholder="Sotuvchi yoki joy kodi" aria-label="Qidirish" value={search} onChange={(e) => setSearch(e.target.value)} />
          <MarketSelect className="w-40" value={filters.market} onChange={(value) => update({ market: value })} />
          <SectorSelect className="w-44" marketId={filters.market} value={filters.sector} onChange={(value) => update({ sector: value })} />
          <CollectorSelect className="w-44" value={collector} onChange={setCollector} />
          <Select className="w-36" aria-label="Qarz yoshi" value={aging} onChange={(e) => setAging(e.target.value)}>
            <option value="">Barcha yoshlar</option>
            {(Object.keys(AGING_LABEL) as Array<AgingBucket["key"]>).map((key) => <option key={key} value={key}>{AGING_LABEL[key]}</option>)}
          </Select>
          <Input className="w-36" inputMode="decimal" placeholder="Min. so'm" aria-label="Minimal qarz" value={minAmount} onChange={(e) => setMinAmount(e.target.value)} />
          <Select className="w-40" aria-label="Saralash" value={sort} onChange={(e) => setSort(e.target.value)}>
            <option value="debt">Qarz (ko'pdan)</option>
            <option value="oldest">Eng eski</option>
            <option value="name">Ism</option>
          </Select>
        </Toolbar>
        {list.error ? (
          <ApiErrorState error={list.error} title="Qarzdorlar yuklanmadi" onRetry={list.reload} />
        ) : list.initialLoading ? (
          <TableSkeleton />
        ) : !list.data?.results.length ? (
          <EmptyState title="Qarzdor yo'q" description="Tanlangan filtr bo'yicha ochiq qarz topilmadi." />
        ) : (
          <>
            <Table sticky>
              <thead>
                <tr><Th>Sotuvchi</Th><Th>Bozor</Th><Th>Joylar</Th><Th align="right">Qarz</Th><Th align="right">Kunlar</Th><Th>Eng eski kun</Th><Th align="right">Kechikish</Th></tr>
              </thead>
              <tbody>
                {list.data.results.map((row) => (
                  <Tr key={row.tenant_id} onClick={can("user.view") ? () => navigate(`/sellers/${row.user_public_id}`) : undefined}>
                    <Td>
                      <span className="block font-medium">{row.name}</span>
                      {row.phone ? <span className="num block text-xs text-[var(--color-ink-muted)]">{row.phone}</span> : null}
                    </Td>
                    <Td className="text-xs">{row.market_name}</Td>
                    <Td className="num text-xs">{row.places.join(", ") || "—"}</Td>
                    <Td align="right"><MoneyCell tiyin={row.outstanding_tiyin} tone="negative" /></Td>
                    <Td align="right" className="num">{row.unpaid_charge_count}</Td>
                    <Td className="num text-xs">{formatDate(row.oldest_unpaid_date)}</Td>
                    <Td align="right">
                      <span className={`num text-[13px] font-medium ${row.overdue_days > 30 ? "text-[var(--color-danger)]" : row.overdue_days > 7 ? "text-[var(--color-warning)]" : ""}`}>
                        {row.overdue_days} kun
                      </span>
                    </Td>
                  </Tr>
                ))}
              </tbody>
            </Table>
            <Pagination count={list.data.count} page={Number(page) || 1} pageSize={PAGE_SIZE} onChange={(next) => setPage(String(next))} />
          </>
        )}
      </Card>
    </>
  );
}
