/**
 * Kunlik hisobot — qog'oz «kunlik hisobot» shaklidagi jadval.
 *
 * Tanlangan kuni to'lagan har bir savdogar — bitta qator (to'lov ijarachi
 * darajasida yuritiladi, shuning uchun bir nechta joyli sotuvchi bitta qatorda,
 * barcha joylari bilan). Naqd va plastik/online alohida, pastda «Jami».
 * Jadval to'liq (sahifalanmaydi) va A4 landshaftda chop etiladi.
 *
 * Summalar backendda hisoblanadi (`admin/daily-payments/report/`); bu yerda
 * faqat formatlash.
 */

import { Link } from "react-router-dom";

import { ApiErrorState } from "@/components/ApiErrorState";
import { ExportButton } from "@/components/ExportButton";
import { Button, Card, EmptyState, SearchInput, Segmented, Select, TableSkeleton, Toolbar } from "@/components/ui";
import { useAuth } from "@/features/auth/AuthProvider";
import { CHANNEL_LABEL, type DailyReportResponse, type DailyReportRow } from "@/lib/analytics";
import { qs } from "@/lib/api";
import { useUrlParam, useUrlPatch } from "@/lib/filters";
import { formatDateTime } from "@/lib/format";
import { formatUzs } from "@/lib/money";
import { useApi } from "@/lib/useApi";

const MONTHS = ["yanvar", "fevral", "mart", "aprel", "may", "iyun", "iyul", "avgust", "sentabr", "oktabr", "noyabr", "dekabr"];

const CELL = "border border-[var(--color-line)] px-3 py-2 align-middle print:border-black print:px-1.5 print:py-[3px]";
const HEAD = `${CELL} bg-[var(--color-surface-muted)] text-[11px] font-semibold uppercase leading-tight tracking-[0.04em] text-[var(--color-ink-soft)] print:bg-transparent print:text-[9pt] print:normal-case print:tracking-normal print:text-black`;
const NUM = "num whitespace-nowrap text-right";

function reportDate(iso: string): string {
  const [y, m, d] = iso.split("-").map(Number);
  return `${y}-yil ${d}-${MONTHS[m - 1]}`;
}

function money(tiyin: number) {
  return tiyin ? formatUzs(tiyin) : <span className="text-[var(--color-ink-muted)] print:text-black">—</span>;
}

/** Izoh: pul qayerga ketgani (eski qarz / avans), bir nechta to'lov va operator izohi. */
function noteParts(row: DailyReportRow): string[] {
  const parts: string[] = [];
  if (row.old_debt_tiyin) parts.push(`eski qarzga ${formatUzs(row.old_debt_tiyin)}`);
  if (row.advance_tiyin) parts.push(`avans ${formatUzs(row.advance_tiyin)}`);
  if (row.payment_count > 1) parts.push(`${row.payment_count} ta to'lov`);
  return [...parts, ...row.notes];
}

export function DailyReport({ day, isToday, market, sector }: { day: string; isToday: boolean; market: string; sector: string }) {
  const { can, session } = useAuth();
  const [search, setSearch] = useUrlParam("q");
  const [channel, setChannel] = useUrlParam("channel");
  const [order, setOrder] = useUrlParam("order", "place");
  const patch = useUrlPatch();

  const path = `/admin/daily-payments/report/${qs({
    date: day,
    market,
    sector,
    q: search,
    channel,
    sort: order === "place" ? undefined : order,
  })}`;
  // Bugungi hisobot jonli: to'lovlar kun davomida tushadi.
  const report = useApi<DailyReportResponse>(path, { refreshMs: isToday ? 60_000 : undefined });
  const data = report.data;
  const marketName = data?.markets.length ? data.markets.join(", ") : "Bozor";
  const filtered = Boolean(search || channel);

  return (
    <Card padded={false} className="print:border-0 print:shadow-none">
      <div className="print:hidden">
        <Toolbar
          end={
            <>
              <Button variant="secondary" size="sm" icon="printer" disabled={!data?.count} onClick={() => window.print()}>
                Chop etish
              </Button>
              <ExportButton path={path} filename={`kunlik-hisobot-${day}.csv`} />
            </>
          }
        >
          <SearchInput
            className="min-w-[13rem] flex-1"
            placeholder="Savdogar, joy yoki savdo turi"
            aria-label="Hisobotdan qidirish"
            value={search}
            onChange={(event) => setSearch(event.target.value)}
          />
          <Segmented
            label="To'lov turi"
            value={channel || "ALL"}
            onChange={(next) => setChannel(next === "ALL" ? "" : next)}
            options={[
              { value: "ALL", label: "Hammasi" },
              { value: "CASH", label: "Naqd" },
              { value: "ONLINE", label: "Plastik / online" },
            ]}
          />
          <Select className="w-44" aria-label="Tartib" value={order} onChange={(event) => setOrder(event.target.value)}>
            <option value="place">Joy raqami bo'yicha</option>
            <option value="total">Summa (ko'pdan)</option>
            <option value="name">Savdogar (A–Z)</option>
          </Select>
        </Toolbar>
      </div>

      {report.error && !data ? (
        <ApiErrorState error={report.error} title="Kunlik hisobot yuklanmadi" onRetry={report.reload} />
      ) : (
        <div className="px-4 pb-5 pt-6 sm:px-6 print:p-0">
          <h2 className="mx-auto mb-5 max-w-3xl text-balance text-center text-[14px] font-medium leading-snug text-[var(--color-ink-soft)] print:mb-3 print:text-[12pt] print:text-black">
            {reportDate(day)} kuni «<span className="font-semibold text-[var(--color-ink)] print:text-black">{marketName}</span>» bo'yicha
            <span className="mt-1 block text-[19px] font-semibold uppercase tracking-[0.1em] text-[var(--color-ink)] print:text-[15pt] print:text-black">
              Kunlik hisobot
            </span>
          </h2>

          {report.initialLoading ? (
            <TableSkeleton rows={8} />
          ) : !data?.count ? (
            <EmptyState
              title={filtered ? "Filtr bo'yicha to'lov topilmadi" : "Bu kuni to'lov qayd etilmagan"}
              description={
                filtered
                  ? "Qidiruv yoki to'lov turini o'zgartiring."
                  : isToday
                    ? "Pattachi naqd qabul qilganda yoki online to'lov tushganda ro'yxat o'zi yangilanadi."
                    : "Boshqa kunni tanlang."
              }
              action={
                filtered ? (
                  <Button size="sm" variant="secondary" icon="x" onClick={() => patch({ q: "", channel: "" })}>
                    Filtrni tozalash
                  </Button>
                ) : undefined
              }
            />
          ) : (
            <>
              <div className="scrollbar-thin overflow-x-auto print:overflow-visible">
                <table className="w-full min-w-[880px] border-collapse text-[13px] print:min-w-0 print:text-[9.5pt] print:text-black">
                  <caption className="sr-only">{`${reportDate(day)} kuni to'lagan savdogarlar`}</caption>
                  <thead>
                    <tr>
                      <th scope="col" rowSpan={2} className={`${HEAD} w-11 text-center`}>№</th>
                      <th scope="col" rowSpan={2} className={`${HEAD} text-left`}>
                        Savdogar
                        <span className="block text-[10.5px] font-medium normal-case tracking-normal text-[var(--color-ink-muted)] print:text-black">familiya, ism, sharif</span>
                      </th>
                      <th scope="col" rowSpan={2} className={`${HEAD} text-left`}>Joy raqami</th>
                      <th scope="col" rowSpan={2} className={`${HEAD} text-left`}>Savdo turi</th>
                      <th scope="colgroup" colSpan={2} className={`${HEAD} text-center`}>To'lov turi</th>
                      <th scope="col" rowSpan={2} className={`${HEAD} text-right`}>Jami summa</th>
                      <th scope="col" rowSpan={2} className={`${HEAD} text-left`}>Izoh</th>
                    </tr>
                    <tr>
                      <th scope="col" className={`${HEAD} text-right`}>Naqd tushumi</th>
                      <th scope="col" className={`${HEAD} text-right`}>Plastik / online</th>
                    </tr>
                  </thead>
                  <tbody>
                    {data.results.map((row) => {
                      const online = row.channels.filter((c) => c !== "CASH").map((c) => CHANNEL_LABEL[c]);
                      const notes = noteParts(row);
                      return (
                        <tr key={row.tenant_id} className="transition-colors duration-100 hover:bg-[var(--color-surface-muted)] print:break-inside-avoid">
                          <td className={`${CELL} num text-center text-[var(--color-ink-muted)] print:text-black`}>{row.n}</td>
                          <td className={`${CELL} font-medium`}>
                            {can("user.view") ? (
                              <Link
                                to={`/sellers/${row.user_public_id}`}
                                className="underline-offset-2 hover:text-[var(--color-brand)] hover:underline print:text-black print:no-underline"
                              >
                                {row.name}
                              </Link>
                            ) : row.name}
                          </td>
                          <td className={`${CELL} num`}>{row.places.join(", ") || "—"}</td>
                          <td className={CELL}>{row.trade_types.join(", ") || <span className="text-[var(--color-ink-muted)]">—</span>}</td>
                          <td className={`${CELL} ${NUM}`}>{money(row.cash_tiyin)}</td>
                          <td className={`${CELL} ${NUM}`}>
                            {money(row.online_tiyin)}
                            {online.length ? <span className="block text-[11px] text-[var(--color-ink-muted)] print:text-black">{online.join(", ")}</span> : null}
                          </td>
                          <td className={`${CELL} ${NUM} font-semibold`}>{formatUzs(row.total_tiyin)}</td>
                          <td className={`${CELL} max-w-[16rem] text-xs text-[var(--color-ink-soft)] print:max-w-none print:text-[8.5pt] print:text-black`}>
                            {notes.length ? notes.join(" · ") : null}
                          </td>
                        </tr>
                      );
                    })}
                  </tbody>
                  <tfoot>
                    <tr className="print-exact bg-[var(--color-warning-soft)] font-semibold">
                      <td colSpan={4} className={`${CELL} text-right`}>
                        <span className="mr-2 font-normal text-[var(--color-ink-soft)] print:text-black">
                          {data.totals.payer_count} savdogar · {data.totals.payment_count} ta to'lov
                        </span>
                        Jami:
                      </td>
                      <td className={`${CELL} ${NUM}`}>{money(data.totals.cash_tiyin)}</td>
                      <td className={`${CELL} ${NUM}`}>{money(data.totals.online_tiyin)}</td>
                      <td className={`${CELL} ${NUM}`}>{formatUzs(data.totals.total_tiyin)}</td>
                      <td className={CELL} />
                    </tr>
                  </tfoot>
                </table>
              </div>

              <div className="mt-6 flex flex-wrap items-end justify-between gap-x-10 gap-y-3 text-[13px] print:mt-5 print:text-[10.5pt] print:text-black">
                <p>
                  «{marketName}» bo'yicha hisobot tuzdi:
                  <span className="ml-3 inline-block min-w-[11rem] border-b border-[var(--color-line-strong)] pb-0.5 text-center font-semibold print:border-black">
                    {session?.user.full_name ?? ""}
                  </span>
                </p>
                {data.collectors.length ? (
                  <p className="text-[var(--color-ink-soft)] print:text-black">
                    Naqd qabul qildi:{" "}
                    {data.collectors.map((c, index) => (
                      <span key={c.id}>
                        {index ? "; " : ""}
                        <span className="font-medium text-[var(--color-ink)] print:text-black">{c.full_name}</span>
                        <span className="num"> — {formatUzs(c.cash_tiyin)} so'm ({c.payment_count} ta)</span>
                      </span>
                    ))}
                  </p>
                ) : null}
              </div>
              <p className="mt-3 text-caption text-[var(--color-ink-muted)] print:text-[8pt] print:text-black">
                Summalar so'mda · tizimdan olindi: {formatDateTime(new Date().toISOString())}
                {report.refreshing ? " · yangilanmoqda…" : ""}
              </p>
            </>
          )}
        </div>
      )}
    </Card>
  );
}
