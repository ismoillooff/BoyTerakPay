/**
 * Kunlik hisob: hisoblanmalar, qo'lda hisoblanma va hisoblash yugurishlari.
 *
 * O'ZGARMASLIK QOIDASI: hisoblanma summasi hech qachon tahrirlanmaydi.
 * Xato bo'lsa — bekor qilinadi (`CANCELLED`, sabab bilan) va yangi
 * to'g'rilangan yozuv yaratiladi (`replaces` zanjiri). Bu sahifa aynan shu
 * oqimni beradi, boshqasini emas.
 */

import { useState, type FormEvent } from "react";

import { ApiErrorState } from "@/components/ApiErrorState";
import { ConfirmModal, useConfirm } from "@/components/ConfirmModal";
import { DateRangeFilter } from "@/components/DateRangeFilter";
import { MarketSelect, SectorSelect } from "@/components/LookupSelect";
import { MoneyCell } from "@/components/MoneyCell";
import { PermissionGate } from "@/components/PermissionGate";
import { StatGrid } from "@/components/StatGrid";
import { StatusBadge } from "@/components/StatusBadge";
import { useToast } from "@/components/Toast";
import {
  Button,
  Card,
  Drawer,
  EmptyState,
  Field,
  Input,
  PageHeader,
  Pagination,
  SearchInput,
  Select,
  Table,
  TableSkeleton,
  Td,
  Th,
  Toolbar,
  Tr,
} from "@/components/ui";
import { useAuth } from "@/features/auth/AuthProvider";
import { ApiError, api, qs } from "@/lib/api";
import { useUrlParam } from "@/lib/filters";
import { formatDate, formatDateTime, todayIso } from "@/lib/format";
import { formatMoney, formatUzs, uzsToTiyin } from "@/lib/money";
import type { Charge, ContractRow, Paginated } from "@/lib/types";
import { useApi } from "@/lib/useApi";

const PAGE_SIZE = 25;

// ================================================================ hisoblanmalar
export function ChargesPage() {
  const { can } = useAuth();
  const toast = useToast();
  const { request, confirm, close } = useConfirm();

  // Bitta kun (sukut: bugun) yoki oraliq — dashboard havolalari oraliq bilan keladi.
  const [date, setDate] = useUrlParam("date");
  const [from, setFrom] = useUrlParam("date_from");
  const [to, setTo] = useUrlParam("date_to");
  const [status, setStatus] = useUrlParam("status");
  const [market, setMarket] = useUrlParam("market");
  const [sector, setSector] = useUrlParam("sector");
  const [page, setPage] = useUrlParam("page", "1");
  const [manualOpen, setManualOpen] = useState(false);

  const rangeMode = Boolean(from || to);
  const day = date || (rangeMode ? "" : todayIso());

  const { data, initialLoading, error, reload } = useApi<Paginated<Charge>>(
    `/billing/charges/${qs({
      date: rangeMode ? undefined : day,
      date_from: rangeMode ? from : undefined,
      date_to: rangeMode ? to : undefined,
      status,
      market_id: market,
      sector_id: sector,
      page,
    })}`,
  );

  const rows = data?.results ?? [];
  const pageTotal = rows.reduce((sum, c) => sum + c.payable_amount_tiyin, 0);
  const openCount = rows.filter((c) => c.status === "UNPAID" || c.status === "PARTIAL").length;

  async function act(charge: Charge, action: "cancel" | "exempt", reason: string) {
    try {
      await api.post(`/billing/charges/${charge.public_id}/${action}/`, { reason });
      toast.success(action === "cancel" ? "Hisoblanma bekor qilindi" : "Hisoblanmadan ozod qilindi");
      reload();
    } catch (caught) {
      toast.error(caught instanceof ApiError ? caught.friendlyMessage : "Amal bajarilmadi.");
    }
  }

  return (
    <>
      <PageHeader
        title="Hisoblanmalar"
        description="Summa o'zgartirilmaydi. Xato bo'lsa — bekor qiling va to'g'risini qo'lda yarating; tarix saqlanadi."
        actions={
          <PermissionGate permission="billing.charge_manual">
            <Button icon="plus" onClick={() => setManualOpen(true)}>Qo'lda hisoblanma</Button>
          </PermissionGate>
        }
      />

      <StatGrid
        loading={initialLoading}
        columns={3}
        className="mb-4"
        items={[
          { label: "Yozuvlar", value: data?.count ?? 0 },
          { label: "Sahifadagi to'lanadigan", value: `${formatUzs(pageTotal)} so'm` },
          { label: "Sahifada ochiq", value: openCount, tone: openCount ? "warning" : "muted" },
        ]}
      />

      <Card padded={false}>
        <Toolbar>
          {rangeMode ? (
            <DateRangeFilter from={from} to={to} onChange={(next) => { setFrom(next.from); setTo(next.to); }} />
          ) : (
            <Input type="date" className="w-44" aria-label="Sana" value={day} onChange={(e) => setDate(e.target.value)} />
          )}
          <Button size="xs" variant="ghost" onClick={() => { if (rangeMode) { setFrom(""); setTo(""); } else { setFrom(day); setTo(day); } }}>
            {rangeMode ? "Bitta kun" : "Oraliq"}
          </Button>
          <MarketSelect className="w-40" value={market} onChange={(value) => { setMarket(value); setSector(""); }} />
          <SectorSelect className="w-44" marketId={market} value={sector} onChange={setSector} />
          <Select className="w-44" aria-label="Holat" value={status} onChange={(e) => setStatus(e.target.value)}>
            <option value="">Barcha holatlar</option>
            <option value="UNPAID">To'lanmagan</option>
            <option value="PARTIAL">Qisman</option>
            <option value="PAID">To'langan</option>
            <option value="EXEMPT">Ozod</option>
            <option value="CANCELLED">Bekor qilingan</option>
          </Select>
        </Toolbar>

        {error ? (
          <ApiErrorState error={error} title="Hisoblanmalar yuklanmadi" onRetry={reload} />
        ) : initialLoading ? (
          <TableSkeleton />
        ) : !rows.length ? (
          <EmptyState title="Hisoblanma yo'q" description="Boshqa sana yoki filtrni tanlang. Hisoblash ishlaganini «Hisoblash yugurishlari» bo'limida tekshiring." />
        ) : (
          <>
            <Table sticky>
              <thead>
                <tr>
                  <Th>Sana</Th>
                  <Th>Savdo joyi</Th>
                  <Th>Ijarachi</Th>
                  <Th>Manba</Th>
                  <Th align="right">Stavka</Th>
                  <Th align="right">Chegirma</Th>
                  <Th align="right">To'lanadi</Th>
                  <Th>Holat</Th>
                  <Th align="right">Amallar</Th>
                </tr>
              </thead>
              <tbody>
                {rows.map((charge) => {
                  const open = charge.status === "UNPAID" || charge.status === "PARTIAL";
                  return (
                    <Tr key={charge.public_id}>
                      <Td className="num whitespace-nowrap">{formatDate(charge.billing_date)}</Td>
                      <Td>
                        <span className="num font-medium">{charge.market_place_code}</span>
                        <span className="num ml-2 text-xs text-[var(--color-ink-muted)]">{charge.sector_code}</span>
                      </Td>
                      <Td>{charge.tenant_name}</Td>
                      <Td><StatusBadge value={charge.source} /></Td>
                      <Td align="right"><MoneyCell tiyin={charge.rate_snapshot_tiyin} /></Td>
                      <Td align="right"><MoneyCell tiyin={charge.discount_amount_tiyin} zeroDash /></Td>
                      <Td align="right"><MoneyCell tiyin={charge.payable_amount_tiyin} className="font-semibold" /></Td>
                      <Td><StatusBadge value={charge.status} /></Td>
                      <Td align="right">
                        {can("billing.charge_cancel") && open ? (
                          <div className="flex justify-end gap-1">
                            <Button
                              size="xs"
                              variant="ghost"
                              onClick={() =>
                                confirm({
                                  title: "Hisoblanmadan ozod qilish",
                                  description: `${charge.market_place_code} · ${formatDate(charge.billing_date)} — bu summa qarzga kirmaydi.`,
                                  confirmLabel: "Ozod qilish",
                                  requireReason: true,
                                  onConfirm: (reason) => act(charge, "exempt", reason),
                                })
                              }
                            >
                              Ozod
                            </Button>
                            <Button
                              size="xs"
                              variant="ghost"
                              onClick={() =>
                                confirm({
                                  title: "Hisoblanmani bekor qilish",
                                  description: `${charge.market_place_code} · ${formatDate(charge.billing_date)} — yozuv o'chirilmaydi, faqat bekor qilinadi. Kerak bo'lsa to'g'risini qo'lda yarating.`,
                                  confirmLabel: "Bekor qilish",
                                  tone: "danger",
                                  requireReason: true,
                                  onConfirm: (reason) => act(charge, "cancel", reason),
                                })
                              }
                            >
                              Bekor
                            </Button>
                          </div>
                        ) : null}
                      </Td>
                    </Tr>
                  );
                })}
              </tbody>
            </Table>
            <Pagination count={data?.count ?? 0} page={Number(page) || 1} pageSize={PAGE_SIZE} onChange={(next) => setPage(String(next))} />
          </>
        )}
      </Card>

      <ManualChargeDrawer open={manualOpen} onClose={() => setManualOpen(false)} onCreated={reload} />
      <ConfirmModal request={request} onClose={close} />
    </>
  );
}

// ---------------------------------------------------------------- qo'lda hisoblanma
/**
 * Qo'lda hisoblanma: masalan, yo'qolgan kunni tiklash yoki bekor qilingan
 * yozuv o'rniga to'g'risini yaratish. Summa bo'sh qoldirilsa — shartnoma
 * stavkasi olinadi (backend hisoblaydi). Sabab majburiy.
 */
function ManualChargeDrawer({ open, onClose, onCreated }: { open: boolean; onClose: () => void; onCreated: () => void }) {
  const toast = useToast();
  const [search, setSearch] = useState("");
  const [contract, setContract] = useState<ContractRow | null>(null);
  const [billingDate, setBillingDate] = useState(todayIso());
  const [amount, setAmount] = useState("");
  const [discount, setDiscount] = useState("");
  const [replaces, setReplaces] = useState("");
  const [reason, setReason] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const contracts = useApi<Paginated<ContractRow>>(open && search.trim().length >= 2 && !contract ? `/admin/contracts/${qs({ search, status: "ACTIVE" })}` : null);

  function reset() {
    setSearch(""); setContract(null); setAmount(""); setDiscount(""); setReplaces(""); setReason(""); setError(null);
  }

  async function submit(event: FormEvent) {
    event.preventDefault();
    setError(null);
    if (!contract) return setError("Shartnomani tanlang.");
    const amountTiyin = amount ? uzsToTiyin(amount) : null;
    const discountTiyin = discount ? uzsToTiyin(discount) : 0;
    if (amount && amountTiyin === null) return setError("Summa noto'g'ri kiritilgan.");
    if (discount && discountTiyin === null) return setError("Chegirma noto'g'ri kiritilgan.");
    if (reason.trim().length < 3) return setError("Sabab majburiy.");
    setBusy(true);
    try {
      await api.post("/billing/charges/manual/", {
        contract_public_id: contract.public_id,
        billing_date: billingDate,
        amount_tiyin: amountTiyin ?? undefined,
        discount_tiyin: discountTiyin ?? 0,
        replaces_public_id: replaces.trim() || undefined,
        reason: reason.trim(),
      });
      toast.success("Hisoblanma yaratildi");
      reset();
      onClose();
      onCreated();
    } catch (caught) {
      setError(caught instanceof ApiError ? (caught.kind === "validation" ? caught.message : caught.friendlyMessage) : "Yaratilmadi.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <Drawer
      open={open}
      onClose={() => { reset(); onClose(); }}
      title="Qo'lda hisoblanma"
      subtitle="Faqat ruxsatli rol. Bir shartnoma + kun uchun faqat bitta amaldagi hisoblanma bo'ladi."
    >
      <form id="manual-charge" onSubmit={submit} className="space-y-4">
        <Field label="Shartnoma" required hint="Savdo joyi kodi yoki ijarachi nomi bo'yicha qidiring">
          {contract ? (
            <div className="flex items-center justify-between rounded-[var(--radius-control)] border border-[var(--color-line)] px-3 py-2 text-[13px]">
              <span>
                <span className="num font-medium">{contract.market_place_code}</span> · {contract.tenant_name}
                <span className="ml-2 text-xs text-[var(--color-ink-muted)]">stavka {formatMoney(contract.daily_rate_tiyin)}</span>
              </span>
              <Button size="xs" variant="ghost" onClick={() => setContract(null)}>O'zgartirish</Button>
            </div>
          ) : (
            <>
              <SearchInput value={search} onChange={(e) => setSearch(e.target.value)} placeholder="A-024 yoki ism" aria-label="Shartnoma qidirish" />
              {contracts.data?.results.length ? (
                <ul className="mt-1 max-h-48 overflow-y-auto rounded-[var(--radius-control)] border border-[var(--color-line)]">
                  {contracts.data.results.slice(0, 10).map((row) => (
                    <li key={row.public_id}>
                      <button type="button" onClick={() => setContract(row)} className="flex w-full justify-between px-3 py-2 text-left text-[13px] hover:bg-[var(--color-surface-muted)]">
                        <span><span className="num font-medium">{row.market_place_code}</span> · {row.tenant_name}</span>
                        <span className="num text-xs text-[var(--color-ink-muted)]">{formatUzs(row.daily_rate_tiyin)}</span>
                      </button>
                    </li>
                  ))}
                </ul>
              ) : search.trim().length >= 2 && !contracts.loading ? (
                <p className="mt-1 text-xs text-[var(--color-ink-muted)]">Faol shartnoma topilmadi.</p>
              ) : null}
            </>
          )}
        </Field>
        <Field label="Hisoblash kuni" required>
          <Input type="date" value={billingDate} max={todayIso()} onChange={(e) => setBillingDate(e.target.value)} required />
        </Field>
        <div className="grid gap-4 sm:grid-cols-2">
          <Field label="Summa (so'm)" hint="Bo'sh — shartnoma stavkasi">
            <Input inputMode="decimal" value={amount} onChange={(e) => setAmount(e.target.value)} placeholder="50 000" />
          </Field>
          <Field label="Chegirma (so'm)">
            <Input inputMode="decimal" value={discount} onChange={(e) => setDiscount(e.target.value)} placeholder="0" />
          </Field>
        </div>
        <Field label="Almashtiriladigan hisoblanma ID" hint="Ixtiyoriy: bekor qilingan yozuv o'rniga yaratilsa">
          <Input value={replaces} onChange={(e) => setReplaces(e.target.value)} className="font-mono text-[12px]" />
        </Field>
        <Field label="Sabab" required>
          <Input value={reason} onChange={(e) => setReason(e.target.value)} maxLength={300} required />
        </Field>
        {error ? <p role="alert" className="text-[13px] text-[var(--color-danger)]">{error}</p> : null}
        <div className="flex gap-2 border-t border-[var(--color-line)] pt-4">
          <Button type="submit" loading={busy}>Yaratish</Button>
          <Button variant="secondary" onClick={() => { reset(); onClose(); }}>Bekor qilish</Button>
        </div>
      </form>
    </Drawer>
  );
}

// ================================================================ yugurishlar
interface BillingRunRow {
  run_id: string;
  batch_id: string;
  billing_date: string;
  status: string;
  dry_run: boolean;
  contracts_scanned: number;
  charges_created: number;
  charges_skipped: number;
  errors_count: number;
  skip_breakdown: Record<string, number>;
  errors: string[];
  started_at: string;
  finished_at: string | null;
  duration_seconds: number | null;
  triggered_by: string | null;
}

const SKIP_LABEL: Record<string, string> = {
  ALREADY_EXISTS: "Allaqachon bor",
  OUT_OF_CONTRACT_RANGE: "Shartnoma davridan tashqari",
  CONTRACT_NOT_ACTIVE: "Shartnoma faol emas",
  BILLING_PAUSED: "To'xtatilgan",
  NON_BILLABLE_DAY: "Hisoblanmaydigan kun",
  MARKET_CLOSED: "Bozor yopiq",
};

export function BillingRunsPage() {
  const [status, setStatus] = useUrlParam("status");
  const [from, setFrom] = useUrlParam("date_from");
  const [to, setTo] = useUrlParam("date_to");
  const [page, setPage] = useUrlParam("page", "1");
  const [open, setOpen] = useState<BillingRunRow | null>(null);
  const { data, initialLoading, error, reload } = useApi<Paginated<BillingRunRow>>(
    `/billing/runs/${qs({ status, date_from: from, date_to: to, page })}`,
  );
  const rows = data?.results ?? [];
  const failed = rows.filter((r) => r.status === "FAILED" || r.errors_count > 0).length;

  return (
    <>
      <PageHeader
        title="Hisoblash yugurishlari"
        description="Kunlik hisoblash (scheduler) jurnali. Scheduler jimgina to'xtasa — shu yerda bo'shliq ko'rinadi."
      />
      <StatGrid
        loading={initialLoading}
        columns={3}
        className="mb-4"
        items={[
          { label: "Yugurishlar", value: data?.count ?? 0 },
          { label: "Sahifada xatoli", value: failed, tone: failed ? "negative" : "positive" },
          { label: "Oxirgi yugurish", value: rows[0] ? formatDateTime(rows[0].started_at) : "—", hint: rows[0] ? `kun: ${formatDate(rows[0].billing_date)}` : undefined },
        ]}
      />
      <Card padded={false}>
        <Toolbar>
          <Select className="w-52" aria-label="Holat" value={status} onChange={(e) => setStatus(e.target.value)}>
            <option value="">Barcha holatlar</option>
            <option value="COMPLETED">Tugallandi</option>
            <option value="COMPLETED_WITH_ERRORS">Xatolar bilan</option>
            <option value="FAILED">Muvaffaqiyatsiz</option>
            <option value="RUNNING">Bajarilmoqda</option>
          </Select>
          <DateRangeFilter from={from} to={to} onChange={(next) => { setFrom(next.from); setTo(next.to); }} />
        </Toolbar>
        {error ? (
          <ApiErrorState error={error} title="Jurnal yuklanmadi" onRetry={reload} />
        ) : initialLoading ? (
          <TableSkeleton />
        ) : !rows.length ? (
          <EmptyState title="Yugurish topilmadi" description="Scheduler ishlaganini systemd timer holatidan tekshiring." />
        ) : (
          <>
            <Table sticky>
              <thead>
                <tr><Th>Hisoblash kuni</Th><Th>Holat</Th><Th align="right">Tekshirildi</Th><Th align="right">Yaratildi</Th><Th align="right">O'tkazildi</Th><Th align="right">Xato</Th><Th>Boshlandi</Th><Th align="right">Davomiylik</Th><Th>Kim</Th></tr>
              </thead>
              <tbody>
                {rows.map((run) => (
                  <Tr key={run.run_id} onClick={() => setOpen(run)}>
                    <Td className="num font-medium">{formatDate(run.billing_date)}</Td>
                    <Td><StatusBadge value={run.status} /></Td>
                    <Td align="right" className="num">{run.contracts_scanned}</Td>
                    <Td align="right" className="num">{run.charges_created}</Td>
                    <Td align="right" className="num">{run.charges_skipped}</Td>
                    <Td align="right" className={`num ${run.errors_count ? "font-semibold text-[var(--color-danger)]" : ""}`}>{run.errors_count}</Td>
                    <Td className="num text-xs">{formatDateTime(run.started_at)}</Td>
                    <Td align="right" className="num text-xs">{run.duration_seconds === null ? "—" : `${run.duration_seconds.toFixed(1)} s`}</Td>
                    <Td className="text-xs">{run.triggered_by ?? "scheduler"}</Td>
                  </Tr>
                ))}
              </tbody>
            </Table>
            <Pagination count={data?.count ?? 0} page={Number(page) || 1} pageSize={PAGE_SIZE} onChange={(next) => setPage(String(next))} />
          </>
        )}
      </Card>

      <Drawer open={open !== null} onClose={() => setOpen(null)} title={open ? `Yugurish · ${formatDate(open.billing_date)}` : ""} subtitle={open?.run_id}>
        {open ? (
          <div className="space-y-4">
            <div>
              <p className="mb-2 text-[12px] font-semibold uppercase tracking-[0.04em] text-[var(--color-ink-muted)]">O'tkazib yuborish sabablari</p>
              {Object.keys(open.skip_breakdown).length ? (
                <ul className="divide-y divide-[var(--color-line-soft)] text-[13px]">
                  {Object.entries(open.skip_breakdown).map(([key, count]) => (
                    <li key={key} className="flex justify-between py-1.5"><span>{SKIP_LABEL[key] ?? key}</span><span className="num">{count}</span></li>
                  ))}
                </ul>
              ) : <p className="text-[13px] text-[var(--color-ink-muted)]">Yo'q</p>}
            </div>
            <div>
              <p className="mb-2 text-[12px] font-semibold uppercase tracking-[0.04em] text-[var(--color-ink-muted)]">Xatolar</p>
              {open.errors.length ? (
                <ul className="space-y-1 text-[12.5px] text-[var(--color-danger)]">{open.errors.map((e, i) => <li key={i} className="font-mono">{e}</li>)}</ul>
              ) : <p className="text-[13px] text-[var(--color-ink-muted)]">Xato yo'q</p>}
            </div>
            {open.errors_count ? (
              <p className="rounded-[var(--radius-control)] bg-[var(--color-surface-sunken)] p-3 text-xs">
                Qayta ishga tushirish serverda (idempotent — mavjud hisoblanmalar takrorlanmaydi):<br />
                <code>manage.py generate_daily_charges --date={open.billing_date}</code>
              </p>
            ) : null}
          </div>
        ) : null}
      </Drawer>
    </>
  );
}
