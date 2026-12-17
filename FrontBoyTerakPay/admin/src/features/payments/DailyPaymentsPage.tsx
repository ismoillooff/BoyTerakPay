/**
 * Kunlik to'lov — bitta kun ijarasi qanday yopilgani.
 *
 * Uch savol: (1) shu kun hisoblangan ijaraning qancha qismi undirildi,
 * (2) kim to'lamadi — savdo joyi kesimidagi ro'yxat, (3) shu kuni tushgan pul
 * nimaga ketdi: shu kun ijarasiga, eski qarzga yoki avansga.
 *
 * Barcha summalar backendda hisoblanadi (`admin/daily-payments/`, formulalar
 * `metrics` bilan bir xil). Frontend faqat formatlaydi; ulush faqat chiziq
 * kengligi uchun ishlatiladi.
 */

import { useState } from "react";
import { Link, useNavigate } from "react-router-dom";

import { ApiErrorState } from "@/components/ApiErrorState";
import { ExportButton } from "@/components/ExportButton";
import { Icon } from "@/components/Icon";
import { CollectorSelect, MarketSelect, SectorSelect } from "@/components/LookupSelect";
import { MoneyCell } from "@/components/MoneyCell";
import { StatGrid } from "@/components/StatGrid";
import { StatusBadge } from "@/components/StatusBadge";
import {
  Badge,
  Button,
  ButtonLink,
  Card,
  EmptyState,
  IconButton,
  InfoTip,
  InlineAlert,
  Input,
  PageHeader,
  Pagination,
  ProgressBar,
  SearchInput,
  Section,
  Segmented,
  Select,
  Skeleton,
  Table,
  TableSkeleton,
  Tabs,
  Td,
  Th,
  Toolbar,
  Tr,
} from "@/components/ui";
import { useAuth } from "@/features/auth/AuthProvider";
import { DailyReport } from "@/features/payments/DailyReport";
import {
  CHANNEL_LABEL,
  type Channel,
  type CollectorRow,
  type DailyPaymentRow,
  type DailyPaymentsResponse,
  type DailyStatus,
  type DailyStatusFilter,
  type PageResponse,
  type PerformanceResponse,
} from "@/lib/analytics";
import { qs } from "@/lib/api";
import { useUrlParam, useUrlPatch } from "@/lib/filters";
import { todayIso } from "@/lib/format";
import { formatMoney, formatPercent, formatUzsShort } from "@/lib/money";
import { useApi } from "@/lib/useApi";

const PAGE_SIZE = 25;
const LIST_ID = "daily-payments-list";
const CHANNELS: Channel[] = ["CASH", "CLICK", "PAYME", "OTHER"];

type Summary = DailyPaymentsResponse["summary"];

const STATUS_TABS: Array<{ value: DailyStatusFilter; label: string }> = [
  { value: "ALL", label: "Hammasi" },
  { value: "OPEN", label: "Yopilmagan" },
  { value: "UNPAID", label: "To'lanmagan" },
  { value: "PARTIAL", label: "Qisman" },
  { value: "PAID", label: "To'langan" },
  { value: "EXEMPT", label: "Ozod" },
];

const PLACE_STATUS: Array<{ key: DailyStatus; label: string; color: string }> = [
  { key: "PAID", label: "To'liq to'lagan", color: "var(--color-success)" },
  { key: "PARTIAL", label: "Qisman to'lagan", color: "var(--color-warning)" },
  { key: "UNPAID", label: "To'lamagan", color: "var(--color-danger)" },
  { key: "EXEMPT", label: "Ozod qilingan", color: "var(--color-info)" },
];

const SORTS = [
  { value: "place", label: "Joy kodi" },
  { value: "remaining", label: "Qoldiq (ko'pdan)" },
  { value: "paid", label: "To'langan (ko'pdan)" },
  { value: "last_paid", label: "So'nggi to'lov" },
  { value: "name", label: "Sotuvchi" },
];

// ---------------------------------------------------------------- sana
const WEEKDAYS = ["Yakshanba", "Dushanba", "Seshanba", "Chorshanba", "Payshanba", "Juma", "Shanba"];
const MONTHS = ["yanvar", "fevral", "mart", "aprel", "may", "iyun", "iyul", "avgust", "sentabr", "oktabr", "noyabr", "dekabr"];

function isIsoDate(value: string): boolean {
  return /^\d{4}-\d{2}-\d{2}$/.test(value);
}

function shiftDay(iso: string, days: number): string {
  const [y, m, d] = iso.split("-").map(Number);
  return new Date(Date.UTC(y, m - 1, d + days)).toISOString().slice(0, 10);
}

function dayLabel(iso: string): string {
  const [y, m, d] = iso.split("-").map(Number);
  return `${WEEKDAYS[new Date(Date.UTC(y, m - 1, d)).getUTCDay()]}, ${d}-${MONTHS[m - 1]} ${y}`;
}

/** To'lov vaqti: shu kunning o'zida bo'lsa soat, keyinroq bo'lsa sana bilan. */
function paidAtLabel(value: string | null, day: string): string | null {
  if (!value) return null;
  const moment = new Date(value);
  const local = new Intl.DateTimeFormat("en-CA", {
    timeZone: "Asia/Tashkent", year: "numeric", month: "2-digit", day: "2-digit",
  }).format(moment);
  const time = moment.toLocaleTimeString("ru-RU", { timeZone: "Asia/Tashkent", hour: "2-digit", minute: "2-digit" });
  return local === day ? time : `${local.slice(8, 10)}.${local.slice(5, 7)} ${time}`;
}

function scrollToList() {
  const reduce = window.matchMedia?.("(prefers-reduced-motion: reduce)").matches;
  document.getElementById(LIST_ID)?.scrollIntoView({ behavior: reduce ? "auto" : "smooth", block: "start" });
}

const dash = <span className="text-[var(--color-ink-muted)]">—</span>;

// ================================================================ sahifa
export function DailyPaymentsPage() {
  const { can } = useAuth();
  const navigate = useNavigate();
  const today = todayIso();

  const [dateParam, setDateParam] = useUrlParam("date");
  const [market] = useUrlParam("market");
  const [sector, setSector] = useUrlParam("sector");
  const [collector, setCollector] = useUrlParam("collector");
  const [status, setStatus] = useUrlParam("status", "ALL");
  const [search, setSearch] = useUrlParam("q");
  const [sort, setSort] = useUrlParam("sort", "place");
  const [page, setPage] = useUrlParam("page", "1");
  const [viewParam, setView] = useUrlParam("view");
  const patch = useUrlPatch();

  // Sukut — kunlik hisobot (shu kuni to'laganlar); `?view=places` — joylar nazorati.
  const view = viewParam === "places" || !can("payment.view") ? "places" : "report";
  const day = isIsoDate(dateParam) ? dateParam : today;
  const isToday = day === today;
  // Bugun — URL toza qoladi (`?date=` yo'q), shunda havola ertaga ham «bugun»ni ochadi.
  const setDay = (next: string) => setDateParam(next === today ? "" : next);

  const listPath = `/admin/daily-payments/${qs({
    date: day,
    market,
    sector,
    collector,
    status: status === "ALL" ? undefined : status,
    q: search,
    sort,
    page,
    page_size: PAGE_SIZE,
  })}`;
  // Bugungi kun jonli: to'lovlar kun davomida tushadi.
  const list = useApi<DailyPaymentsResponse>(listPath, { refreshMs: isToday ? 60_000 : undefined });
  const data = list.data;
  const summary = data?.summary;
  const loading = list.initialLoading;

  const showStatus = (next: DailyStatusFilter) => {
    patch({ view: "places", status: next === "ALL" ? "" : next });
    scrollToList();
  };
  const filtersActive = Boolean(search || collector || (status && status !== "ALL"));
  const resetFilters = () => patch({ q: "", collector: "", status: "" });

  const billable = summary ? summary.places.ALL - summary.places.EXEMPT : 0;

  return (
    <>
      <div className="print:hidden">
      <PageHeader
        title="Kunlik to'lov"
        description="Tanlangan kuni kim qancha to'lagani (kunlik hisobot), ijara qanchalik yopilgani va kim to'lamagani."
        meta={
          <>
            <span className="text-[13px] font-medium text-[var(--color-ink-soft)]">{dayLabel(day)}</span>
            {isToday ? <Badge value="today" label="Bugun · jonli" tone="brand" /> : null}
          </>
        }
        actions={
          <>
            <div className="flex items-center gap-1">
              <IconButton icon="chevron-left" label="Oldingi kun" variant="secondary" onClick={() => setDay(shiftDay(day, -1))} />
              <Input
                type="date"
                className="w-40"
                aria-label="Sana"
                value={day}
                max={today}
                onChange={(event) => {
                  if (isIsoDate(event.target.value)) setDay(event.target.value > today ? today : event.target.value);
                }}
              />
              <IconButton
                icon="chevron-right"
                label="Keyingi kun"
                variant="secondary"
                disabled={day >= today}
                onClick={() => setDay(shiftDay(day, 1))}
              />
              {!isToday ? (
                <Button size="sm" variant="ghost" onClick={() => setDay(today)}>
                  Bugun
                </Button>
              ) : null}
            </div>
          </>
        }
      />
      </div>

      {list.error && !data ? (
        <Card padded={false}>
          <ApiErrorState error={list.error} title="Kunlik to'lov yuklanmadi" onRetry={list.reload} />
        </Card>
      ) : (
        <>
          {summary?.missing_charge_count ? (
            <InlineAlert
              tone="warning"
              className="mb-4 print:hidden"
              title={`${summary.missing_charge_count} ta faol shartnoma uchun bu kunga hisoblanma yaratilmagan`}
              action={
                can("billing.health_view") ? (
                  <ButtonLink to="/billing" size="xs" variant="secondary">Hisoblash yugurishlari</ButtonLink>
                ) : undefined
              }
            >
              Hisoblash shu kun uchun to'liq ishlamagan bo'lishi mumkin — bu joylar quyidagi jamiga kirmagan.
            </InlineAlert>
          ) : null}

          <StatGrid
            loading={loading}
            columns={4}
            className="mb-4 print:hidden"
            items={[
              {
                label: "Hisoblandi",
                value: formatUzsShort(summary?.charged_tiyin ?? 0),
                hint: summary ? `${billable} ta joy` : undefined,
                info: "Shu kun uchun hisoblangan ijara. Ozod qilingan va bekor qilingan hisoblanmalar kirmaydi.",
              },
              {
                label: "Undirildi",
                value: formatUzsShort(summary?.collected_tiyin ?? 0),
                tone: "positive",
                hint: summary ? `undirish ${formatPercent(summary.collection_rate)}` : undefined,
                info: "Shu kun hisoblanmasiga taqsimlangan tasdiqlangan to'lovlar — qachon to'langanidan qat'i nazar.",
              },
              {
                label: "Qoldi",
                value: formatUzsShort(summary?.remaining_tiyin ?? 0),
                tone: summary?.remaining_tiyin ? "debt" : "muted",
                hint: summary ? `${summary.places.OPEN} ta joy yopilmagan` : undefined,
              },
              {
                label: "Kun tushumi",
                value: formatUzsShort(summary?.received.total_tiyin ?? 0),
                tone: summary?.received.total_tiyin ? "positive" : "muted",
                hint: summary ? `${summary.received.count} ta to'lov` : undefined,
                info: "Shu kuni tasdiqlangan barcha to'lovlar: shu kun ijarasi, eski qarz va avans birga.",
              },
            ]}
          />

          <div id={LIST_ID} className="mb-4 scroll-mt-4 print:hidden">
            <Tabs
              label="Ko'rinish"
              value={view}
              onChange={(next) => setView(next === "report" ? "" : next)}
              tabs={[
                ...(can("payment.view") ? [{ value: "report" as const, label: "Kunlik hisobot" }] : []),
                { value: "places" as const, label: "Joylar nazorati" },
              ]}
            />
          </div>

          {view === "report" ? (
            <DailyReport day={day} isToday={isToday} market={market} sector={sector} />
          ) : (
          <Card padded={false}>
            <div className="px-2 sm:px-3">
              <Tabs
                label="Holat bo'yicha"
                size="sm"
                value={(STATUS_TABS.some((t) => t.value === status) ? status : "ALL") as DailyStatusFilter}
                onChange={(next) => setStatus(next === "ALL" ? "" : next)}
                tabs={STATUS_TABS.map((tab) => ({ ...tab, count: data?.counts[tab.value] ?? null }))}
              />
            </div>
            <Toolbar end={<ExportButton path={listPath} filename={`kunlik-tolov-joylar-${day}.csv`} />}>
              <SearchInput
                className="min-w-[13rem] flex-1"
                placeholder="Joy kodi, sotuvchi yoki sektor"
                aria-label="Qidirish"
                value={search}
                onChange={(event) => setSearch(event.target.value)}
              />
              <MarketSelect className="w-40" value={market} onChange={(value) => patch({ market: value, sector: "" })} />
              <SectorSelect className="w-44" marketId={market} value={sector} onChange={setSector} />
              <CollectorSelect className="w-44" value={collector} onChange={setCollector} />
              <Select className="w-44" aria-label="Saralash" value={sort} onChange={(event) => setSort(event.target.value)}>
                {SORTS.map((option) => <option key={option.value} value={option.value}>{option.label}</option>)}
              </Select>
            </Toolbar>

            {loading ? (
              <TableSkeleton />
            ) : !summary?.places.ALL ? (
              <EmptyState
                title="Bu kunga hisoblanma yo'q"
                description={
                  summary?.missing_charge_count
                    ? "Faol shartnomalar bor, lekin hisoblash ishlamagan — yuqoridagi ogohlantirishga qarang."
                    : "Bozor yopiq yoki hisoblanmaydigan kun bo'lishi mumkin. Hisoblash kalendarini tekshiring."
                }
                action={can("billing.view") ? <ButtonLink to="/calendar" icon="calendar">Hisoblash kalendari</ButtonLink> : undefined}
              />
            ) : !data?.results.length ? (
              <EmptyState
                title="Mos joy topilmadi"
                description="Tanlangan filtr bo'yicha bu kunda yozuv yo'q."
                action={filtersActive ? <Button size="sm" variant="secondary" icon="x" onClick={resetFilters}>Filtrlarni tozalash</Button> : undefined}
              />
            ) : (
              <>
                <Table sticky>
                  <caption className="sr-only">Savdo joylari bo'yicha kunlik to'lov</caption>
                  <thead>
                    <tr>
                      <Th>Savdo joyi</Th>
                      <Th>Sotuvchi</Th>
                      <Th align="right">Hisoblandi</Th>
                      <Th align="right">To'landi</Th>
                      <Th align="right">Qoldi</Th>
                      <Th>Holat</Th>
                      <Th>Kanal</Th>
                      <Th>
                        <span className="inline-flex items-center gap-1">
                          Pattachi
                          <InfoTip text="Qalin — naqdni shaxsan olgan pattachi. Xira — joy biriktirilgan pattachi (hali naqd olmagan)." />
                        </span>
                      </Th>
                      <Th align="right">Vaqt</Th>
                    </tr>
                  </thead>
                  <tbody>
                    {data.results.map((row) => (
                      <DailyRow
                        key={row.charge_public_id}
                        row={row}
                        day={day}
                        onOpen={can("user.view") ? () => navigate(`/sellers/${row.user_public_id}`) : undefined}
                      />
                    ))}
                  </tbody>
                </Table>
                <Pagination count={data.count} page={Number(page) || 1} pageSize={PAGE_SIZE} onChange={(next) => setPage(String(next))} />
              </>
            )}
          </Card>
          )}

          <div className={`mt-4 grid gap-4 lg:grid-cols-2 print:hidden ${can("report.view") ? "xl:grid-cols-3" : ""}`}>
            <PlacesCard summary={summary} loading={loading} onStatus={showStatus} />
            <ReceiptsCard summary={summary} loading={loading} day={day} market={market} sector={sector} />
            {can("report.view") ? (
              <BreakdownCard
                day={day}
                market={market}
                sector={sector}
                collector={collector}
                onCollector={(value) => patch({ view: "places", collector: value })}
                onSector={setSector}
              />
            ) : null}
          </div>
        </>
      )}
    </>
  );
}

// ---------------------------------------------------------------- jadval qatori
function DailyRow({ row, day, onOpen }: { row: DailyPaymentRow; day: string; onOpen?: () => void }) {
  const paidAt = paidAtLabel(row.last_paid_at, day);
  return (
    <Tr onClick={onOpen}>
      <Td className="whitespace-nowrap">
        <span className="num font-medium">{row.market_place_code}</span>
        <span className="num ml-2 text-xs text-[var(--color-ink-muted)]">{row.sector_code}</span>
      </Td>
      <Td>
        <span className="block font-medium">{row.tenant_name || "—"}</span>
        {row.phone ? <span className="num block text-xs text-[var(--color-ink-muted)]">{row.phone}</span> : null}
      </Td>
      <Td align="right"><MoneyCell tiyin={row.payable_tiyin} /></Td>
      <Td align="right"><MoneyCell tiyin={row.paid_tiyin} tone="positive" zeroDash /></Td>
      <Td align="right"><MoneyCell tiyin={row.remaining_tiyin} tone="debt" zeroDash /></Td>
      <Td><StatusBadge value={row.status} /></Td>
      <Td>
        {row.channels.length ? (
          <span className="flex flex-wrap gap-1">
            {row.channels.map((channel) => (
              <Badge key={channel} value={channel} label={CHANNEL_LABEL[channel]} tone={channel === "CASH" ? "cash" : "online"} />
            ))}
          </span>
        ) : dash}
      </Td>
      <Td className="text-xs">
        {row.cash_collectors.length ? (
          <span className="font-medium" title="Naqdni olgan pattachi">
            {row.cash_collectors.map((p) => p.full_name).join(", ")}
          </span>
        ) : row.assigned_collectors.length ? (
          <span className="text-[var(--color-ink-muted)]" title="Biriktirilgan pattachi">
            {row.assigned_collectors.map((p) => p.full_name).join(", ")}
          </span>
        ) : dash}
      </Td>
      <Td align="right" className="whitespace-nowrap text-xs">
        {paidAt ? (
          <span title={row.payment_count > 1 ? `${row.payment_count} ta to'lov; so'nggisi` : undefined}>{paidAt}</span>
        ) : dash}
      </Td>
    </Tr>
  );
}

// ---------------------------------------------------------------- chiziq
function StackedBar({ parts, label }: { parts: Array<{ key: string; value: number; color: string }>; label: string }) {
  const total = parts.reduce((sum, part) => sum + part.value, 0);
  return (
    <div
      role="img"
      aria-label={label}
      className={`flex h-2.5 w-full gap-[2px] overflow-hidden rounded-full ${total ? "" : "bg-[var(--color-surface-sunken)]"}`}
    >
      {total
        ? parts
            .filter((part) => part.value > 0)
            .map((part) => (
              <span
                key={part.key}
                className="h-full transition-[width] duration-300 ease-out"
                style={{ width: `${(part.value / total) * 100}%`, background: part.color }}
              />
            ))
        : null}
    </div>
  );
}

function CardSkeleton() {
  return (
    <div className="space-y-3">
      <Skeleton className="h-7 w-32" />
      <Skeleton className="h-2.5" />
      {Array.from({ length: 3 }).map((_, i) => <Skeleton key={i} className="h-8" />)}
    </div>
  );
}

// ---------------------------------------------------------------- joylar holati
function PlacesCard({
  summary,
  loading,
  onStatus,
}: {
  summary: Summary | undefined;
  loading: boolean;
  onStatus: (status: DailyStatusFilter) => void;
}) {
  const places = summary?.places;
  const billable = places ? places.ALL - places.EXEMPT : 0;
  const rows = PLACE_STATUS.filter((s) => s.key !== "EXEMPT" || (places?.EXEMPT ?? 0) > 0);
  return (
    <Section title="Joylar holati" description="Shu kun hisoblanmasi joylar kesimida">
      {loading ? (
        <CardSkeleton />
      ) : !places?.ALL ? (
        <EmptyState compact icon="place" title="Hisoblanma yo'q" />
      ) : (
        <>
          <p className="flex items-baseline gap-1.5">
            <span className="num text-[22px] font-semibold leading-none tracking-[-0.01em]">{places.PAID}</span>
            <span className="num text-[13px] text-[var(--color-ink-soft)]">/ {billable} joy to'liq to'ladi</span>
          </p>
          <div className="mt-3">
            <StackedBar
              label={`To'langan ${places.PAID}, qisman ${places.PARTIAL}, to'lanmagan ${places.UNPAID}, ozod ${places.EXEMPT}`}
              parts={PLACE_STATUS.map((s) => ({ key: s.key, value: places[s.key], color: s.color }))}
            />
          </div>
          <ul className="mt-3 space-y-0.5">
            {rows.map((s) => (
              <li key={s.key}>
                <button
                  type="button"
                  onClick={() => onStatus(s.key)}
                  className="-mx-2 flex w-[calc(100%+1rem)] items-center justify-between gap-3 rounded-md px-2 py-1.5 text-left text-[13px] transition-colors hover:bg-[var(--color-surface-muted)]"
                >
                  <span className="flex items-center gap-2">
                    <span className="h-2.5 w-2.5 rounded-[3px]" style={{ background: s.color }} aria-hidden="true" />
                    {s.label}
                  </span>
                  <span className="flex items-center gap-1.5">
                    <span className="num font-semibold">{places[s.key]}</span>
                    <span className="text-xs text-[var(--color-ink-muted)]">joy</span>
                    <Icon name="chevron-right" size={14} className="text-[var(--color-ink-muted)]" />
                  </span>
                </button>
              </li>
            ))}
          </ul>
        </>
      )}
    </Section>
  );
}

// ---------------------------------------------------------------- kun tushumi
function ReceiptsCard({
  summary,
  loading,
  day,
  market,
  sector,
}: {
  summary: Summary | undefined;
  loading: boolean;
  day: string;
  market: string;
  sector: string;
}) {
  const received = summary?.received;
  const split = received
    ? [
        { key: "for_day", label: "Shu kun ijarasiga", value: received.for_day_tiyin, color: "var(--color-series-collected)" },
        { key: "old_debt", label: "Eski qarzga", value: received.old_debt_tiyin, color: "var(--color-series-debt)" },
        { key: "advance", label: "Avans (oldindan)", value: received.advance_tiyin, color: "var(--color-series-other)" },
      ]
    : [];
  const channels = received ? CHANNELS.filter((c) => c !== "OTHER" || received.channels.OTHER.count > 0) : [];
  const paymentsHref = (channel: Channel) =>
    `/payments${qs({
      date_from: day,
      date_to: day,
      status: "CONFIRMED",
      method: channel === "CASH" ? "CASH" : undefined,
      provider: channel === "CASH" ? undefined : channel,
      market,
      sector,
    })}`;

  return (
    <Section title="Kun tushumi" description="Shu kuni tasdiqlangan to'lovlar nimaga ketdi">
      {loading ? (
        <CardSkeleton />
      ) : !received?.total_tiyin ? (
        <EmptyState compact icon="payment" title="Bu kuni to'lov tushmagan" />
      ) : (
        <>
          <p className="flex items-baseline gap-1.5" title={formatMoney(received.total_tiyin)}>
            <span className="num text-[22px] font-semibold leading-none tracking-[-0.01em]">{formatUzsShort(received.total_tiyin)}</span>
            <span className="num text-[13px] text-[var(--color-ink-soft)]">so'm · {received.count} ta to'lov</span>
          </p>
          <div className="mt-3">
            <StackedBar label="Tushum taqsimoti" parts={split} />
          </div>
          <ul className="mt-3 space-y-1">
            {split.map((part) => (
              <li key={part.key} className="flex items-center justify-between gap-3 text-[13px]">
                <span className="flex items-center gap-2">
                  <span className="h-2.5 w-2.5 rounded-[3px]" style={{ background: part.color }} aria-hidden="true" />
                  {part.label}
                </span>
                <MoneyCell tiyin={part.value} short zeroDash className="font-semibold" />
              </li>
            ))}
          </ul>
          <ul className="mt-3 grid grid-cols-2 gap-1 border-t border-[var(--color-line-soft)] pt-3">
            {channels.map((channel) => {
              const info = received.channels[channel];
              const body = (
                <>
                  <Badge value={channel} label={CHANNEL_LABEL[channel]} tone={channel === "CASH" ? "cash" : "online"} />
                  <span className="text-right">
                    <span className="num block text-[13px] font-semibold">{info.amount_tiyin ? formatUzsShort(info.amount_tiyin) : "—"}</span>
                    <span className="num block text-[11px] text-[var(--color-ink-muted)]">{info.count} ta</span>
                  </span>
                </>
              );
              return (
                <li key={channel}>
                  {channel === "OTHER" ? (
                    <div className="flex items-center justify-between gap-2 rounded-md px-2 py-1">{body}</div>
                  ) : (
                    <Link
                      to={paymentsHref(channel)}
                      className="flex items-center justify-between gap-2 rounded-md px-2 py-1 transition-colors hover:bg-[var(--color-surface-muted)]"
                      aria-label={`${CHANNEL_LABEL[channel]} to'lovlari ro'yxati`}
                    >
                      {body}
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

// ---------------------------------------------------------------- kim qancha yig'di
interface BreakdownItem {
  key: string;
  label: string;
  sublabel?: string;
  expected: number;
  collected: number;
  rate: number | null;
  active: boolean;
  onClick: () => void;
}

function BreakdownCard({
  day,
  market,
  sector,
  collector,
  onCollector,
  onSector,
}: {
  day: string;
  market: string;
  sector: string;
  collector: string;
  onCollector: (value: string) => void;
  onSector: (value: string) => void;
}) {
  const [mode, setMode] = useState<"collectors" | "sectors">("collectors");
  const period = { range: "custom", date_from: day, date_to: day, market };
  const collectors = useApi<PageResponse<CollectorRow>>(
    mode === "collectors" ? `/admin/analytics/collectors/${qs({ ...period, sector, page_size: 200 })}` : null,
  );
  // Sektor ro'yxati sektor filtri bilan toraymaydi — tanlangani belgilanib turadi.
  const sectors = useApi<PerformanceResponse>(mode === "sectors" ? `/admin/analytics/sectors/${qs(period)}` : null);
  const source = mode === "collectors" ? collectors : sectors;

  const items: BreakdownItem[] =
    mode === "collectors"
      ? (collectors.data?.results ?? [])
          .filter((c) => c.expected_tiyin > 0 || c.collected_tiyin > 0)
          .map((c) => ({
            key: String(c.id),
            label: c.full_name,
            sublabel: c.sectors.map((s) => s.code).join(", "),
            expected: c.expected_tiyin,
            collected: c.collected_tiyin,
            rate: c.collection_rate,
            active: collector === String(c.id),
            onClick: () => {
              onCollector(collector === String(c.id) ? "" : String(c.id));
              scrollToList();
            },
          }))
      : (sectors.data?.results ?? [])
          .filter((s) => s.charged_tiyin > 0 || s.collected_tiyin > 0)
          .map((s) => ({
            key: String(s.id),
            label: s.code,
            sublabel: s.market_name ?? s.name,
            expected: s.charged_tiyin,
            collected: s.collected_tiyin,
            rate: s.collection_rate,
            active: sector === String(s.id),
            onClick: () => onSector(sector === String(s.id) ? "" : String(s.id)),
          }));
  // Eng past undirish yuqorida — e'tibor kerak bo'lgani birinchi ko'rinsin.
  items.sort((a, b) => (a.rate ?? 101) - (b.rate ?? 101) || b.expected - a.expected);

  return (
    <Section
      title="Kim qancha yig'di"
      description="Kutilgan ijara va undirilgan qismi"
      bodyClassName="p-0"
      className="lg:col-span-2 xl:col-span-1"
      actions={
        <Segmented
          label="Guruhlash"
          value={mode}
          onChange={setMode}
          options={[
            { value: "collectors", label: "Pattachilar" },
            { value: "sectors", label: "Sektorlar" },
          ]}
        />
      }
    >
      {source.error ? (
        <ApiErrorState compact error={source.error} title="Ma'lumot yuklanmadi" onRetry={source.reload} />
      ) : source.initialLoading ? (
        <div className="space-y-2 p-4">{Array.from({ length: 4 }).map((_, i) => <Skeleton key={i} className="h-10" />)}</div>
      ) : !items.length ? (
        <EmptyState
          compact
          icon={mode === "collectors" ? "collector" : "sector"}
          title={mode === "collectors" ? "Bu kunga pattachi portfeli yo'q" : "Bu kunga sektor hisoblanmasi yo'q"}
        />
      ) : (
        <ul className="scrollbar-thin max-h-[19rem] divide-y divide-[var(--color-line-soft)] overflow-y-auto">
          {items.map((item) => (
            // Tugma butun qatorni qoplaydi (`after:inset-0`), progress esa tugmadan
            // tashqarida — `<button>` ichida blok element bo'lmasin.
            <li
              key={item.key}
              className={`relative px-4 py-2.5 transition-colors ${
                item.active ? "bg-[var(--color-brand-soft)]" : "hover:bg-[var(--color-surface-muted)]"
              }`}
            >
              <button
                type="button"
                aria-pressed={item.active}
                onClick={item.onClick}
                className="flex w-full items-baseline justify-between gap-3 text-left after:absolute after:inset-0 after:content-['']"
              >
                <span className="min-w-0 truncate text-[13px] font-medium">
                  {item.label}
                  {item.sublabel ? <>{" "}<span className="ml-1 text-caption font-normal text-[var(--color-ink-muted)]">{item.sublabel}</span></> : null}
                </span>
                <span className="num shrink-0 text-xs text-[var(--color-ink-soft)]" title={`${formatMoney(item.collected)} / ${formatMoney(item.expected)}`}>
                  <span className="font-semibold text-[var(--color-ink)]">{formatUzsShort(item.collected)}</span> / {formatUzsShort(item.expected)}
                </span>
              </button>
              <div className="mt-1.5 flex items-center gap-2">
                <div className="min-w-0 flex-1">
                  <ProgressBar value={item.rate} label={`${item.label} undirish darajasi`} />
                </div>
                <span className="num w-10 shrink-0 text-right text-xs font-semibold">{formatPercent(item.rate, 0)}</span>
              </div>
            </li>
          ))}
        </ul>
      )}
    </Section>
  );
}
