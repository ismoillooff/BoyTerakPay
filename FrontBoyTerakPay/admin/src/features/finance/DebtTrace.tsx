/**
 * Qarz izi: har bir hisoblangan kun → qancha to'langan, qaysi to'lov bilan
 * (FIFO), kim qabul qilgan, qancha qolgan. Qarz saqlanmaydi — backend uni
 * faqat TASDIQLANGAN taqsimotlardan hisoblaydi.
 *
 * Backend: `admin/sellers/<uuid>/debt-trace/` · `admin/contracts/<uuid>/debt-trace/`
 * (`billing.view`, qamrovdan tashqari — 404).
 */

import { Fragment, useState } from "react";
import { Link } from "react-router-dom";

import { ApiErrorState } from "@/components/ApiErrorState";
import { DateRangeFilter } from "@/components/DateRangeFilter";
import { ExportButton } from "@/components/ExportButton";
import { MoneyCell } from "@/components/MoneyCell";
import { StatGrid } from "@/components/StatGrid";
import { StatusBadge } from "@/components/StatusBadge";
import {
  Card,
  EmptyState,
  FilterBar,
  IconButton,
  NoPermission,
  NoResults,
  Pagination,
  Section,
  Select,
  Table,
  TableSkeleton,
  Td,
  Th,
  Tr,
  statusLabel,
} from "@/components/ui";
import { useAuth } from "@/features/auth/AuthProvider";
import { qs } from "@/lib/api";
import { formatDate, formatDateTime, todayIso } from "@/lib/format";
import { formatMoney, formatPercent } from "@/lib/money";
import type { DebtTrace, DebtTraceRow } from "@/lib/types";
import { useApi } from "@/lib/useApi";

const AGING_LABEL: Record<string, string> = {
  today: "Bugun",
  d1_3: "1–3 kun",
  d4_7: "4–7 kun",
  d8_30: "8–30 kun",
  d30_plus: "30+ kun",
};

const GAP_LABEL: Record<string, string> = {
  BILLING_PAUSED: "Hisoblash to'xtatilgan",
  MARKET_CLOSED: "Bozor yopiq",
  NON_BILLABLE_DAY: "Hisoblanmaydigan kun",
  MISSING: "Hisoblanma yo'q",
};

const PAGE_SIZE = 30;

export function DebtTracePanel({ endpoint, extra = {}, exportName = "qarz-izi.csv" }: { endpoint: string; extra?: Record<string, string>; exportName?: string }) {
  const { can } = useAuth();
  const [status, setStatus] = useState("OPEN");
  const [range, setRange] = useState({ from: "", to: "" });
  const [page, setPage] = useState(1);
  const [open, setOpen] = useState<string | null>(null);
  const filters = { ...extra, status, date_from: range.from, date_to: range.to };
  const { data, initialLoading, error, reload } = useApi<DebtTrace>(
    can("billing.view") ? `${endpoint}${qs({ ...filters, page, page_size: PAGE_SIZE })}` : null,
  );
  if (!can("billing.view")) return <Card><NoPermission description="Qarz izi billing.view ruxsatini talab qiladi." /></Card>;
  const filtered = status !== "OPEN" || Boolean(range.from || range.to);
  const reset = () => { setStatus("OPEN"); setRange({ from: "", to: "" }); setPage(1); };

  return (
    <div className="grid gap-4">
      <StatGrid
        loading={initialLoading}
        columns={2}
        items={[
          { label: "Joriy qarz", value: formatMoney(data?.summary.outstanding_tiyin ?? 0), tone: (data?.summary.outstanding_tiyin ?? 0) > 0 ? "debt" : "muted", info: "Tasdiqlangan to'lovlar taqsimotidan hisoblanadi (filtrga bog'liq emas)." },
          { label: "Ochiq kunlar", value: data?.summary.open_charges ?? 0 },
        ]}
      />
      {data?.aging.some((a) => a.amount_tiyin > 0) ? (
        <Section title="Qarz yoshi" description="Eng eski qarz birinchi yopiladi (FIFO)">
          <div className="grid gap-2 sm:grid-cols-5">
            {data.aging.map((bucket) => (
              <div key={bucket.key} className="rounded-[var(--radius-control)] border border-[var(--color-line)] px-3 py-2">
                <p className="text-xs text-[var(--color-ink-muted)]">{AGING_LABEL[bucket.key] ?? bucket.key}</p>
                <p className="num font-semibold"><MoneyCell tiyin={bucket.amount_tiyin} tone={bucket.amount_tiyin > 0 ? "debt" : "muted"} zeroDash /></p>
                <p className="num text-[11px] text-[var(--color-ink-muted)]">{bucket.charge_count} kun · {formatPercent(bucket.share_pct)}</p>
              </div>
            ))}
          </div>
        </Section>
      ) : null}
      {data?.gaps?.length ? (
        <Section title="Hisoblanmagan kunlar" description="Shartnoma davridagi hisoblanma yaratilmagan kunlar va sababi">
          <div className="flex flex-wrap gap-1.5">
            {data.gaps.map((gap) => (
              <span
                key={gap.date}
                title={gap.detail}
                className={`num rounded border px-2 py-0.5 text-xs ${gap.reason === "MISSING" ? "border-[var(--color-danger)] text-[var(--color-danger)]" : "border-[var(--color-line)]"}`}
              >
                {formatDate(gap.date)} · {GAP_LABEL[gap.reason] ?? gap.reason}
              </span>
            ))}
          </div>
        </Section>
      ) : null}
      <Card padded={false}>
        <FilterBar
          activeCount={filtered ? 1 : 0}
          onReset={reset}
          resultCount={data?.count ?? null}
          actions={<ExportButton path={`${endpoint}${qs(filters)}`} filename={exportName} />}
        >
          <Select className="w-44" aria-label="Holat" value={status} onChange={(e) => { setStatus(e.target.value); setPage(1); }}>
            <option value="OPEN">Ochiq (qarz)</option>
            <option value="">Barcha kunlar</option>
            {["PAID", "PARTIAL", "UNPAID", "EXEMPT", "CANCELLED"].map((s) => <option key={s} value={s}>{statusLabel(s)}</option>)}
          </Select>
          <DateRangeFilter from={range.from} to={range.to} onChange={(next) => { setRange(next); setPage(1); }} />
        </FilterBar>
        {error ? (
          <ApiErrorState error={error} title="Qarz izi yuklanmadi" onRetry={reload} />
        ) : initialLoading ? (
          <TableSkeleton />
        ) : !data?.results.length ? (
          filtered ? <NoResults onReset={reset} /> : <EmptyState compact title="Ochiq qarz yo'q" description="Barcha hisoblangan kunlar to'langan." />
        ) : (
          <>
            <Table sticky>
              <thead>
                <tr><Th>Kun</Th><Th>Joy</Th><Th align="right">To'lanadi</Th><Th align="right">To'langan</Th><Th align="right">Qoldiq</Th><Th>Holat</Th><Th align="right">Yoshi</Th><Th /></tr>
              </thead>
              <tbody>
                {data.results.map((row) => (
                  <ChargeRow key={row.public_id} row={row} open={open === row.public_id} onToggle={() => setOpen(open === row.public_id ? null : row.public_id)} />
                ))}
              </tbody>
            </Table>
            <Pagination count={data.count} page={page} pageSize={PAGE_SIZE} onChange={setPage} />
          </>
        )}
      </Card>
    </div>
  );
}

function ChargeRow({ row, open, onToggle }: { row: DebtTraceRow; open: boolean; onToggle: () => void }) {
  return (
    <Fragment>
      <Tr onClick={onToggle}>
        <Td className="num whitespace-nowrap">{formatDate(row.billing_date)}</Td>
        <Td className="num">{row.place}</Td>
        <Td align="right"><MoneyCell tiyin={row.payable_tiyin} />{row.discount_tiyin ? <span className="num block text-[11px] text-[var(--color-ink-muted)]">chegirma {formatMoney(row.discount_tiyin)}</span> : null}</Td>
        <Td align="right"><MoneyCell tiyin={row.paid_tiyin} tone="positive" zeroDash /></Td>
        <Td align="right"><MoneyCell tiyin={row.remaining_tiyin} tone={row.remaining_tiyin > 0 ? "debt" : "muted"} zeroDash /></Td>
        <Td><StatusBadge value={row.status} /></Td>
        <Td align="right" className="num text-xs">{row.age_days === null ? "—" : `${row.age_days} kun`}</Td>
        <Td align="right" className="text-xs text-[var(--color-ink-muted)]">{row.allocations.length ? (open ? "▾" : "▸") : ""}</Td>
      </Tr>
      {open ? (
        <tr>
          <td colSpan={8} className="border-t border-[var(--color-line-soft)] bg-[var(--color-surface-muted)] px-4 py-3">
            {row.allocations.length ? (
              <Table>
                <thead><tr><Th>To'lov</Th><Th>Vaqt</Th><Th>Usul</Th><Th>Kim qabul qildi</Th><Th align="right">Shu kunga</Th><Th>Hisobda</Th></tr></thead>
                <tbody>
                  {row.allocations.map((a) => (
                    <Tr key={`${a.payment_public_id}-${a.amount_tiyin}`}>
                      <Td><Link className="num text-[var(--color-brand)] hover:underline" to={`/payments/${a.payment_public_id}`}>{a.payment_public_id.slice(0, 8)} →</Link></Td>
                      <Td className="num text-xs">{formatDateTime(a.paid_at)}</Td>
                      <Td><StatusBadge value={a.provider ?? a.method} /></Td>
                      <Td className="text-xs">{a.collector ?? (a.method === "ONLINE" ? "online" : "—")}</Td>
                      <Td align="right"><MoneyCell tiyin={a.amount_tiyin} /></Td>
                      <Td>{a.counted ? <StatusBadge value="CONFIRMED" /> : <StatusBadge value={a.payment_status} />}</Td>
                    </Tr>
                  ))}
                </tbody>
              </Table>
            ) : (
              <p className="text-xs text-[var(--color-ink-muted)]">Bu kunga hali to'lov taqsimlanmagan.</p>
            )}
            {row.note ? <p className="mt-2 text-xs text-[var(--color-ink-soft)]">Izoh: {row.note}</p> : null}
          </td>
        </tr>
      ) : null}
    </Fragment>
  );
}

// ================================================================ kalendar
const MONTH_FMT = new Intl.DateTimeFormat("uz-UZ", { month: "long", year: "numeric" });

function monthBounds(month: string) {
  const [y, m] = month.split("-").map(Number);
  const last = new Date(Date.UTC(y, m, 0)).getUTCDate();
  return { from: `${month}-01`, to: `${month}-${String(last).padStart(2, "0")}`, last, firstWeekday: (new Date(Date.UTC(y, m - 1, 1)).getUTCDay() + 6) % 7 };
}

function shiftMonth(month: string, delta: number) {
  const [y, m] = month.split("-").map(Number);
  const d = new Date(Date.UTC(y, m - 1 + delta, 1));
  return `${d.getUTCFullYear()}-${String(d.getUTCMonth() + 1).padStart(2, "0")}`;
}

const DAY_TONE: Record<string, string> = {
  PAID: "bg-[var(--color-success-soft)] text-[var(--color-success)]",
  PARTIAL: "bg-[var(--color-warning-soft)] text-[var(--color-warning)]",
  UNPAID: "bg-[var(--color-danger-soft)] text-[var(--color-danger)]",
  EXEMPT: "bg-[var(--color-surface-sunken)] text-[var(--color-ink-muted)]",
  CANCELLED: "bg-[var(--color-surface-sunken)] text-[var(--color-ink-muted)] line-through",
};

/** Oylik to'lov kalendari: har kun hisoblanma holati (bir nechta joy bo'lsa — eng yomoni). */
export function PaymentCalendar({ endpoint, extra = {} }: { endpoint: string; extra?: Record<string, string> }) {
  const { can } = useAuth();
  const [month, setMonth] = useState(todayIso().slice(0, 7));
  const bounds = monthBounds(month);
  const { data, initialLoading, error, reload } = useApi<DebtTrace>(
    can("billing.view") ? `${endpoint}${qs({ ...extra, date_from: bounds.from, date_to: bounds.to, page_size: 200 })}` : null,
  );
  if (!can("billing.view")) return <Card><NoPermission /></Card>;

  const rank: Record<string, number> = { UNPAID: 4, PARTIAL: 3, PAID: 2, EXEMPT: 1, CANCELLED: 0 };
  const byDay = new Map<string, { status: string; payable: number; remaining: number }>();
  for (const row of data?.results ?? []) {
    const prev = byDay.get(row.billing_date);
    const worse = !prev || (rank[row.status] ?? 0) > (rank[prev.status] ?? 0) ? row.status : prev.status;
    byDay.set(row.billing_date, { status: worse, payable: (prev?.payable ?? 0) + row.payable_tiyin, remaining: (prev?.remaining ?? 0) + row.remaining_tiyin });
  }
  const cells: Array<string | null> = [...Array(bounds.firstWeekday).fill(null)];
  for (let d = 1; d <= bounds.last; d += 1) cells.push(`${month}-${String(d).padStart(2, "0")}`);
  const today = todayIso();

  return (
    <Section
      title={MONTH_FMT.format(new Date(`${month}-01T00:00:00`))}
      description="Yashil — to'langan, sariq — qisman, qizil — to'lanmagan, kulrang — ozod/bekor. Bo'sh — hisoblanma yo'q."
      actions={
        <div className="flex gap-1">
          <IconButton icon="chevron-left" label="Oldingi oy" onClick={() => setMonth(shiftMonth(month, -1))} />
          <IconButton icon="chevron-right" label="Keyingi oy" onClick={() => setMonth(shiftMonth(month, 1))} disabled={month >= today.slice(0, 7)} />
        </div>
      }
    >
      {error ? (
        <ApiErrorState error={error} onRetry={reload} />
      ) : initialLoading ? (
        <TableSkeleton rows={5} />
      ) : (
        <div className="grid grid-cols-7 gap-1.5 text-center">
          {["Du", "Se", "Ch", "Pa", "Ju", "Sh", "Ya"].map((d) => <span key={d} className="text-[11px] font-semibold text-[var(--color-ink-muted)]">{d}</span>)}
          {cells.map((day, index) => {
            if (!day) return <span key={`blank-${index}`} />;
            const info = byDay.get(day);
            return (
              <div
                key={day}
                title={info ? `${statusLabel(info.status)} · ${formatMoney(info.payable)}${info.remaining ? ` · qoldiq ${formatMoney(info.remaining)}` : ""}` : "Hisoblanma yo'q"}
                className={`flex h-12 flex-col items-center justify-center rounded-[var(--radius-control)] border text-xs ${info ? DAY_TONE[info.status] ?? "" : "border-dashed border-[var(--color-line)] text-[var(--color-ink-muted)]"} ${day === today ? "ring-2 ring-[var(--color-brand)]" : ""} ${info ? "border-transparent" : ""}`}
              >
                <span className="num font-semibold">{Number(day.slice(8))}</span>
                {info?.remaining ? <span className="num text-[10px]">−{Math.round(info.remaining / 100_000)}k</span> : null}
              </div>
            );
          })}
        </div>
      )}
    </Section>
  );
}
