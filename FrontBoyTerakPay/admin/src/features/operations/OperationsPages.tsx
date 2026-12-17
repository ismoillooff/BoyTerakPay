/**
 * Operatsion console: ro'yxatlar, tafsilotlar, nizolar va hisobotlar.
 *
 * Moliyaviy himoya (backend majburlaydi, UI faqat aks ettiradi):
 *   • `CONFIRMED` ni qo'lda o'rnatib bo'lmaydi;
 *   • nizo yechimi, kassa tuzatishi va bankka topshirish — ruxsat + sabab +
 *     obyekt identifikatorini qo'lda kiritib tasdiqlash + idempotency kaliti;
 *   • hech narsa o'chirilmaydi — qaror auditda qoladi.
 */

import { useEffect, useMemo, useState, type FormEvent, type ReactNode } from "react";
import { Link, useNavigate, useParams, useSearchParams } from "react-router-dom";

import { ApiErrorState } from "@/components/ApiErrorState";
import { BarChart, ChartState, Donut } from "@/components/charts";
import { DateRangeFilter } from "@/components/DateRangeFilter";
import { EntityHeader } from "@/components/EntityHeader";
import { HandoverActions } from "@/features/cashchain/HandoverActions";
import { ExportButton } from "@/components/ExportButton";
import { CashierSelect, CollectorSelect, MarketSelect, ProviderSelect, SectorSelect } from "@/components/LookupSelect";
import { MoneyCell } from "@/components/MoneyCell";
import { PermissionGate } from "@/components/PermissionGate";
import { StatGrid } from "@/components/StatGrid";
import { StatusBadge } from "@/components/StatusBadge";
import { useToast } from "@/components/Toast";
import {
  Badge,
  Button,
  Card,
  DetailList,
  EmptyState,
  Field,
  FilterBar,
  InlineAlert,
  Input,
  Modal,
  NoResults,
  PageHeader,
  Pagination,
  SearchInput,
  Section,
  Select,
  Table,
  TableSkeleton,
  Td,
  Textarea,
  Th,
  Timeline,
  Tr,
  statusLabel,
} from "@/components/ui";
import { useAuth } from "@/features/auth/AuthProvider";
import {
  CONFIGS,
  REJECTION_REASON,
  SOURCE_OPTIONS,
  SUPPORT_CATEGORY,
  ISSUE_CATEGORY,
  TICKET_PRIORITY,
  type AuditEntry,
  type CashRow,
  type CashboxRow,
  type FilterKey,
  type HandoverRow,
  type IssueRow,
  type OpsKind,
  type QrRow,
  type TicketRow,
} from "@/features/operations/config";
import { PaymentDetailPage } from "@/features/payments/PaymentPages";
import { ApiError, api } from "@/lib/api";
import { CHANNEL_COLOR, CHANNEL_LABEL, type Channel } from "@/lib/analytics";
import { formatDate, formatDateTime } from "@/lib/format";
import { formatMoney, formatUzs, formatUzsShort, uzsToTiyin } from "@/lib/money";
import type { AdminAccountRow, Paginated } from "@/lib/types";
import { useApi } from "@/lib/useApi";

const PAGE_SIZE = 25;

/** URL'da saqlanadigan filtr kalitlari (sahifa almashsa ham yo'qolmaydi). */
const PARAM_KEYS = ["status", "priority", "assigned", "market", "sector", "collector", "cashier", "provider", "source", "method", "entry_type", "category", "date_from", "date_to"] as const;

function errorText(caught: unknown): string {
  return caught instanceof ApiError ? (caught.kind === "validation" ? caught.message : caught.friendlyMessage) : "Amal bajarilmadi.";
}

function useDebounced(input: string, delay = 350) {
  const [value, setValue] = useState(input);
  useEffect(() => {
    const timer = window.setTimeout(() => setValue(input), delay);
    return () => window.clearTimeout(timer);
  }, [input, delay]);
  return value;
}

// ================================================================ ro'yxat
export function OperationsListPage({ kind }: { kind: OpsKind }) {
  const config = CONFIGS[kind];
  const navigate = useNavigate();
  const [params, setParams] = useSearchParams();
  const page = Number(params.get("page") || 1);
  const [search, setSearch] = useState(params.get("q") || "");
  const debounced = useDebounced(search);

  useEffect(() => {
    setParams((current) => {
      const next = new URLSearchParams(current);
      if (debounced) next.set("q", debounced);
      else next.delete("q");
      if ((current.get("q") || "") !== debounced) next.delete("page");
      return next;
    }, { replace: true });
  }, [debounced, setParams]);

  const get = (key: string) => params.get(key) || "";
  function set(key: string, value: string) {
    setParams((current) => {
      const next = new URLSearchParams(current);
      if (value) next.set(key, value);
      else next.delete(key);
      if (key === "market") next.delete("sector");
      next.delete("page");
      return next;
    });
  }
  function reset() {
    setSearch("");
    setParams(new URLSearchParams());
  }

  const has = (key: FilterKey) => config.filters.includes(key);
  const activeCount = PARAM_KEYS.filter((key) => get(key)).length + (debounced ? 1 : 0);
  const query = new URLSearchParams();
  params.forEach((value, key) => { if (value) query.set(key, value); });
  query.set("page_size", String(PAGE_SIZE));

  const { data, initialLoading, error, reload } = useApi<Paginated<Record<string, unknown>> & { summary?: { balance_tiyin: number; entry_count: number } }>(
    `${config.endpoint}?${query.toString()}`,
    { refreshMs: config.refreshMs },
  );
  const rows = (data?.results ?? []) as never[];

  return (
    <>
      <PageHeader
        title={config.title}
        description={config.description}
        actions={
          <>
            {config.exportName ? <ExportButton path={`${config.endpoint}?${query.toString()}`} filename={config.exportName} /> : null}
            {kind === "cashbox" ? <CashboxActions onDone={reload} /> : null}
          </>
        }
      />

      {kind === "cashbox" && data?.summary ? (
        <StatGrid
          columns={2}
          className="mb-4"
          items={[
            { label: "Filtr bo'yicha qoldiq", value: formatMoney(data.summary.balance_tiyin), info: "Tanlangan filtrdagi jurnal yozuvlari yig'indisi (belgili: kirim +, chiqim −)." },
            { label: "Jurnal yozuvlari", value: data.summary.entry_count },
          ]}
        />
      ) : null}

      <Card padded={false}>
        <FilterBar activeCount={activeCount} onReset={reset} resultCount={data?.count ?? null}>
          <SearchInput className="min-w-[13rem] flex-1" placeholder={config.searchPlaceholder} aria-label="Qidirish" value={search} onChange={(e) => setSearch(e.target.value)} />
          {has("status") && config.statuses.length ? (
            <Select className="w-48" aria-label="Holat" value={get("status")} onChange={(e) => set("status", e.target.value)}>
              <option value="">Barcha holatlar</option>
              {config.statuses.map((s) => <option key={s} value={s}>{statusLabel(s)}</option>)}
            </Select>
          ) : null}
          {has("priority") ? (
            <Select className="w-40" aria-label="Muhimlik" value={get("priority")} onChange={(e) => set("priority", e.target.value)}>
              <option value="">Har qanday muhimlik</option>
              {Object.entries(TICKET_PRIORITY).map(([value, label]) => <option key={value} value={value}>{label}</option>)}
            </Select>
          ) : null}
          {has("priority") ? (
            <Select className="w-44" aria-label="Operator" value={get("assigned")} onChange={(e) => set("assigned", e.target.value)}>
              <option value="">Barcha operatorlar</option>
              <option value="none">Biriktirilmagan</option>
            </Select>
          ) : null}
          {has("category") && config.categories ? (
            <Select className="w-44" aria-label="Tur" value={get("category")} onChange={(e) => set("category", e.target.value)}>
              <option value="">Barcha turlar</option>
              {Object.entries(config.categories).map(([value, label]) => <option key={value} value={value}>{label}</option>)}
            </Select>
          ) : null}
          {has("entry_type") ? (
            <Select className="w-40" aria-label="Yozuv turi" value={get("entry_type")} onChange={(e) => set("entry_type", e.target.value)}>
              <option value="">Barcha turlar</option>
              {["HANDOVER", "DEPOSIT", "ADJUSTMENT", "REVERSAL"].map((s) => <option key={s} value={s}>{statusLabel(s)}</option>)}
            </Select>
          ) : null}
          {has("method") ? (
            <Select className="w-32" aria-label="Usul" value={get("method")} onChange={(e) => set("method", e.target.value)}>
              <option value="">Barcha usul</option>
              <option value="ONLINE">Online</option>
              <option value="CASH">Naqd</option>
            </Select>
          ) : null}
          {has("provider") ? <ProviderSelect className="w-40" value={get("provider")} onChange={(v) => set("provider", v)} /> : null}
          {has("source") ? (
            <Select className="w-44" aria-label="Manba" value={get("source")} onChange={(e) => set("source", e.target.value)}>
              <option value="">Barcha manbalar</option>
              {SOURCE_OPTIONS.map((s) => <option key={s} value={s}>{statusLabel(s)}</option>)}
            </Select>
          ) : null}
          {has("market") ? <MarketSelect className="w-40" value={get("market")} onChange={(v) => set("market", v)} /> : null}
          {has("sector") ? <SectorSelect className="w-40" marketId={get("market")} value={get("sector")} onChange={(v) => set("sector", v)} /> : null}
          {has("collector") ? <CollectorSelect className="w-44" value={get("collector")} onChange={(v) => set("collector", v)} /> : null}
          {has("cashier") ? <CashierSelect className="w-44" value={get("cashier")} onChange={(v) => set("cashier", v)} /> : null}
          {has("dates") || kind === "cashbox" ? (
            <DateRangeFilter
              from={get("date_from")}
              to={get("date_to")}
              onChange={(next) => setParams((current) => {
                const copy = new URLSearchParams(current);
                for (const [key, value] of [["date_from", next.from], ["date_to", next.to]] as const) {
                  if (value) copy.set(key, value);
                  else copy.delete(key);
                }
                copy.delete("page");
                return copy;
              })}
            />
          ) : null}
        </FilterBar>

        {error ? (
          <ApiErrorState error={error} title="Ma'lumot yuklanmadi" onRetry={reload} />
        ) : initialLoading ? (
          <TableSkeleton />
        ) : !rows.length ? (
          activeCount ? <NoResults onReset={reset} /> : <EmptyState title="Hozircha yozuv yo'q" />
        ) : (
          <>
            <Table sticky>
              <thead>
                <tr>{config.columns.map((c) => <Th key={c.label} align={c.align}>{c.label}</Th>)}</tr>
              </thead>
              <tbody>
                {rows.map((row: { public_id: string }) => (
                  <Tr key={row.public_id} onClick={() => navigate(`${config.detailBase}/${row.public_id}`)}>
                    {config.columns.map((c) => <Td key={c.label} align={c.align}>{c.render(row as never)}</Td>)}
                  </Tr>
                ))}
              </tbody>
            </Table>
            <Pagination count={data?.count ?? 0} page={page} pageSize={PAGE_SIZE} onChange={(next) => setParams((current) => { const copy = new URLSearchParams(current); copy.set("page", String(next)); return copy; })} />
          </>
        )}
      </Card>
    </>
  );
}

// ================================================================ kassa amallari
function CashboxActions({ onDone }: { onDone: () => void }) {
  const [open, setOpen] = useState<"adjust" | "deposit" | null>(null);
  return (
    <PermissionGate permission="cashbox.adjust">
      <Button variant="secondary" icon="download" onClick={() => setOpen("deposit")}>Bankka topshirish</Button>
      <Button variant="secondary" icon="plus" onClick={() => setOpen("adjust")}>Tuzatish</Button>
      {open ? <CashboxModal mode={open} onClose={() => setOpen(null)} onDone={() => { setOpen(null); onDone(); }} /> : null}
    </PermissionGate>
  );
}

function CashboxModal({ mode, onClose, onDone }: { mode: "adjust" | "deposit"; onClose: () => void; onDone: () => void }) {
  const toast = useToast();
  const [market, setMarket] = useState("");
  const [amount, setAmount] = useState("");
  const [direction, setDirection] = useState<"IN" | "OUT">("IN");
  const [document, setDocument] = useState("");
  const [reason, setReason] = useState("");
  const [confirmation, setConfirmation] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  // Bitta modal ochilishi = bitta kalit: ikki marta bosish ikki yozuv yaratmaydi.
  const [idempotencyKey] = useState(() => crypto.randomUUID());
  const { data: lookups } = useApi<{ markets: Array<{ id: number; code: string }> }>("/admin/lookups/");
  const marketCode = lookups?.markets.find((m) => String(m.id) === market)?.code ?? "";

  async function submit(event: FormEvent) {
    event.preventDefault();
    const tiyin = uzsToTiyin(amount);
    if (tiyin === null || tiyin === 0) return setError("Summani so'mda to'g'ri kiriting.");
    setBusy(true);
    setError(null);
    try {
      if (mode === "deposit") {
        await api.post("/admin/cashbox/deposits/", { market_id: Number(market), amount_tiyin: tiyin, document_reference: document.trim(), reason: reason.trim(), confirmation, idempotency_key: idempotencyKey });
        toast.success("Bankka topshirish qayd etildi");
      } else {
        await api.post("/admin/cashbox/adjustments/", { market_id: Number(market), amount_tiyin: tiyin, direction, reason: reason.trim(), confirmation, idempotency_key: idempotencyKey });
        toast.success("Kassa tuzatildi");
      }
      onDone();
    } catch (caught) {
      setError(errorText(caught));
    } finally {
      setBusy(false);
    }
  }

  return (
    <Modal
      open
      onClose={onClose}
      title={mode === "deposit" ? "Kassadan bankka topshirish" : "Kassaga tuzatish kiritish"}
      description={mode === "deposit" ? "Kassadan chiqim. Qoldiqdan ko'p bo'lishi mumkin emas; bank hujjati raqami keyin ko'chirma bilan solishtiriladi." : "Qoldiq to'g'ridan-to'g'ri o'rnatilmaydi — belgili append-only yozuv qo'shiladi. Faqat xatoni tuzatish uchun."}
      footer={
        <>
          <Button variant="secondary" onClick={onClose}>Bekor qilish</Button>
          <Button type="submit" form="cashbox-form" variant={mode === "adjust" ? "danger" : "primary"} loading={busy} disabled={!market || confirmation !== marketCode || reason.trim().length < (mode === "adjust" ? 3 : 0)}>Tasdiqlash</Button>
        </>
      }
    >
      <form id="cashbox-form" onSubmit={submit} className="space-y-4">
        <Field label="Bozor kassasi" required><MarketSelect value={market} onChange={setMarket} allLabel="Tanlang" /></Field>
        <div className="grid gap-4 sm:grid-cols-2">
          <Field label="Summa (so'm)" required><Input inputMode="decimal" value={amount} onChange={(e) => setAmount(e.target.value)} required /></Field>
          {mode === "adjust" ? (
            <Field label="Yo'nalish">
              <Select value={direction} onChange={(e) => setDirection(e.target.value as "IN" | "OUT")}>
                <option value="IN">Kirim (+)</option>
                <option value="OUT">Chiqim (−)</option>
              </Select>
            </Field>
          ) : (
            <Field label="Bank hujjati raqami" required><Input value={document} onChange={(e) => setDocument(e.target.value)} required /></Field>
          )}
        </div>
        <Field label="Sabab" required={mode === "adjust"}><Input value={reason} onChange={(e) => setReason(e.target.value)} maxLength={200} /></Field>
        <Field label={`Tasdiqlash uchun bozor kodini kiriting${marketCode ? `: ${marketCode}` : ""}`} required>
          <Input value={confirmation} onChange={(e) => setConfirmation(e.target.value)} autoComplete="off" required />
        </Field>
        {error ? <InlineAlert tone="danger">{error}</InlineAlert> : null}
      </form>
    </Modal>
  );
}

// ================================================================ tafsilot
export function OperationDetailPage({ kind }: { kind: OpsKind }) {
  if (kind === "payments") return <PaymentDetailPage />;
  return <GenericDetail kind={kind} />;
}

function GenericDetail({ kind }: { kind: Exclude<OpsKind, "payments"> }) {
  const { id = "" } = useParams();
  const config = CONFIGS[kind];
  const { data, initialLoading, error, reload } = useApi<Record<string, unknown> & { audit_timeline?: AuditEntry[] }>(`${config.endpoint}${id}/`);

  if (error) return <Card><ApiErrorState error={error} title="Tafsilot yuklanmadi" onRetry={reload} /></Card>;
  if (initialLoading || !data) return <Card><TableSkeleton rows={6} /></Card>;

  const audit = data.audit_timeline ?? [];
  const body = {
    qr: <QrDetail row={data as unknown as QrRow} />,
    cash: <CashDetail row={data as unknown as CashRow} onChanged={reload} />,
    handovers: <HandoverDetail row={data as unknown as HandoverRow & { cashbox_entries: CashboxRow[] }} onChanged={reload} />,
    cashbox: <CashboxDetail row={data as unknown as CashboxRow} />,
    support: <SupportDetail row={data as unknown as TicketRow & { messages: Array<{ created_at: string; author: string; author_role: string; body: string }> }} onChanged={reload} />,
    issues: <IssueDetail row={data as unknown as IssueRow} onChanged={reload} />,
  }[kind];

  return (
    <>
      {body}
      <div className="mt-4">
        <AuditSection entries={audit} />
      </div>
    </>
  );
}

function AuditSection({ entries }: { entries: AuditEntry[] }) {
  return (
    <Section title="Audit" description="O'zgarmas hodisalar — kim, qachon, nima qildi">
      <Timeline
        empty="Audit yozuvi yo'q"
        items={entries.slice().reverse().map((e) => ({
          at: e.created_at,
          title: e.action,
          actor: e.actor,
          tone: e.outcome === "FAILURE" ? "danger" : "neutral",
          description: typeof e.metadata?.reason === "string" ? e.metadata.reason : undefined,
        }))}
      />
    </Section>
  );
}

/** Nizo yechimi: natija + sabab + obyekt identifikatorini qo'lda kiritib tasdiqlash. */
function ResolveForm({
  title,
  description,
  confirmHint,
  outcomes,
  onSubmit,
}: {
  title: string;
  description: string;
  confirmHint: string;
  outcomes: Array<[string, string]>;
  onSubmit: (body: { outcome: string; reason: string; confirmation: string }) => Promise<unknown>;
}) {
  const toast = useToast();
  const [outcome, setOutcome] = useState(outcomes[0][0]);
  const [reason, setReason] = useState("");
  const [confirmation, setConfirmation] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function submit(event: FormEvent) {
    event.preventDefault();
    setBusy(true);
    setError(null);
    try {
      await onSubmit({ outcome, reason: reason.trim(), confirmation: confirmation.trim() });
      toast.success("Nizo hal qilindi");
    } catch (caught) {
      setError(errorText(caught));
    } finally {
      setBusy(false);
    }
  }

  return (
    <Section title={title} description={description}>
      <form onSubmit={submit} className="space-y-3">
        <Field label="Yechim">
          <Select value={outcome} onChange={(e) => setOutcome(e.target.value)}>
            {outcomes.map(([value, label]) => <option key={value} value={value}>{label}</option>)}
          </Select>
        </Field>
        <Field label="Sabab" required><Input value={reason} onChange={(e) => setReason(e.target.value)} minLength={3} maxLength={300} required /></Field>
        <Field label={`Tasdiqlash uchun kiriting: ${confirmHint}`} required><Input value={confirmation} onChange={(e) => setConfirmation(e.target.value)} className="font-mono text-[12px]" autoComplete="off" required /></Field>
        {error ? <InlineAlert tone="danger">{error}</InlineAlert> : null}
        <Button type="submit" variant="danger" loading={busy} disabled={confirmation.trim() !== confirmHint || reason.trim().length < 3}>Amalni tasdiqlash</Button>
      </form>
    </Section>
  );
}

function QrDetail({ row }: { row: QrRow }) {
  return (
    <>
      <EntityHeader backTo="/qr" backLabel="QR to'lovlar" icon="qr" title={formatMoney(row.amount_tiyin)} status={row.status} subtitle={`${row.shop} · ${row.sector} · ${row.collector}`} />
      <Section title="Sessiya">
        <DetailList
          items={[
            { label: "Yaratildi", value: formatDateTime(row.created_at) },
            { label: "Tugash muddati", value: formatDateTime(row.expires_at) },
            { label: "Birinchi ochilgan", value: formatDateTime(row.first_opened_at) },
            { label: "Necha marta ochilgan", value: row.open_count },
            { label: "To'langan", value: formatDateTime(row.paid_at) },
            { label: "To'lov", value: row.payment_public_id ? <Link className="text-[var(--color-brand)] hover:underline" to={`/payments/${row.payment_public_id}`}>ochish →</Link> : "—" },
          ]}
        />
        <p className="mt-3 text-xs text-[var(--color-ink-muted)]">QR tokeni bazada faqat SHA-256 xesh sifatida saqlanadi va hech qayerda ko'rsatilmaydi. Sessiyani faqat provayder webhook'i yopadi.</p>
      </Section>
    </>
  );
}

function CashDetail({ row, onChanged }: { row: CashRow; onChanged: () => void }) {
  const { can } = useAuth();
  return (
    <>
      <EntityHeader backTo="/cash" backLabel="Naqd e'lonlari" icon="cash" title={formatMoney(row.amount_tiyin)} status={row.status} badges={<StatusBadge value={row.source} />} subtitle={`${row.seller} → ${row.collector}`} />
      <div className="grid gap-4 xl:grid-cols-3">
        <div className="xl:col-span-2">
          <Section title="E'lon">
            <DetailList
              items={[
                { label: "Sotuvchi", value: row.seller },
                { label: "Joy", value: row.shop ? `${row.shop} · ${row.sector}` : "—" },
                { label: "Pattachi", value: row.collector },
                { label: "E'lon qilindi", value: formatDateTime(row.declared_at) },
                { label: "Biznes kuni", value: formatDate(row.business_date) },
                { label: "Hal qilindi", value: formatDateTime(row.resolved_at) },
                { label: "Rad etish sababi", value: row.rejection_reason ? REJECTION_REASON[row.rejection_reason] ?? row.rejection_reason : "—" },
                { label: "Izoh", value: row.rejection_note || "—" },
                { label: "To'lov", value: row.payment_public_id ? <Link className="text-[var(--color-brand)] hover:underline" to={`/payments/${row.payment_public_id}`}>ochish →</Link> : "hali yaratilmagan" },
              ]}
            />
          </Section>
        </div>
        {row.status === "DISPUTED" && can("cash.dispute_resolve") ? (
          <ResolveForm
            title="Nizoni hal qilish"
            description="Tasdiqlash to'lovni yaratadi va qarzga taqsimlaydi; rad etish e'lonni yopadi."
            confirmHint={row.public_id}
            outcomes={[["CONFIRM", "E'lonni tasdiqlash (to'lov yaratiladi)"], ["REJECT", "E'lonni rad etish"]]}
            onSubmit={async (body) => { await api.post(`/admin/cash/${row.public_id}/resolve/`, body); onChanged(); }}
          />
        ) : null}
      </div>
    </>
  );
}

function HandoverDetail({ row, onChanged }: { row: HandoverRow & { cashbox_entries: CashboxRow[] }; onChanged: () => void }) {
  const { can } = useAuth();
  const navigate = useNavigate();
  return (
    <>
      <EntityHeader backTo="/handovers" backLabel="Topshirishlar" icon="handover" title={row.reference} status={row.status} subtitle={`${row.collector} → ${row.cashier ?? "kassir kutilmoqda"} · ${row.market}`} actions={<HandoverActions row={row} onDone={onChanged} />} />
      {row.mismatch_tiyin ? (
        <InlineAlert tone="danger" className="mb-4" title={`Farq: ${formatMoney(row.mismatch_tiyin)}`}>
          Pattachi {formatMoney(row.amount_tiyin)} e'lon qilgan, kassir {formatMoney(row.counted_amount_tiyin)} sanagan.
        </InlineAlert>
      ) : null}
      <StatGrid
        columns={4}
        className="mb-4"
        items={[
          { label: "E'lon qilingan", value: formatMoney(row.amount_tiyin) },
          { label: "Sanalgan", value: formatMoney(row.counted_amount_tiyin), tone: row.mismatch_tiyin ? "negative" : "default" },
          { label: "To'lovlar soni", value: row.payment_count },
          { label: "Topshirishdagi qoldiq", value: formatMoney(row.balance_snapshot_tiyin), tone: "muted", info: "Topshiriq yaratilgan paytdagi pattachi qo'lidagi naqd." },
        ]}
      />
      <div className="grid gap-4 xl:grid-cols-3">
        <div className="space-y-4 xl:col-span-2">
          <Section title="Topshiriq">
            <DetailList
              items={[
                { label: "Yaratildi", value: formatDateTime(row.created_at) },
                { label: "Biznes kuni", value: formatDate(row.business_date) },
                { label: "Tasdiqlandi", value: formatDateTime(row.confirmed_at) },
                { label: "Nizo ochildi", value: formatDateTime(row.disputed_at) },
                { label: "Nizo izohi", value: row.dispute_note || "—" },
                { label: "Yechim", value: row.resolution_note || row.cancel_reason || "—" },
              ]}
            />
          </Section>
          <Section title="Kassa yozuvlari" bodyClassName="p-0">
            {!row.cashbox_entries.length ? <EmptyState compact title="Kassaga hali kirim yo'q" /> : (
              <Table>
                <thead><tr><Th>Vaqt</Th><Th>Tur</Th><Th align="right">Summa</Th><Th>Operator</Th></tr></thead>
                <tbody>
                  {row.cashbox_entries.map((e) => (
                    <Tr key={e.public_id} onClick={() => navigate(`/cashbox/${e.public_id}`)}>
                      <Td className="num text-xs">{formatDateTime(e.created_at)}</Td>
                      <Td><StatusBadge value={e.entry_type} /></Td>
                      <Td align="right"><MoneyCell tiyin={e.amount_tiyin} tone="auto" /></Td>
                      <Td>{e.actor ?? "—"}</Td>
                    </Tr>
                  ))}
                </tbody>
              </Table>
            )}
          </Section>
        </div>
        {row.status === "DISPUTED" && can("cash.dispute_resolve") ? (
          <ResolveForm
            title="Nizoni hal qilish"
            description="E'lon summasini tasdiqlash kassaga kirim yozadi; bekor qilish naqdni pattachi javobgarligida qoldiradi."
            confirmHint={row.reference}
            outcomes={[["CONFIRM_DECLARED", "E'lon summasini tasdiqlash"], ["CANCEL", "Topshiriqni bekor qilish"]]}
            onSubmit={async (body) => { await api.post(`/admin/handovers/${row.public_id}/resolve/`, body); onChanged(); }}
          />
        ) : null}
      </div>
    </>
  );
}

function CashboxDetail({ row }: { row: CashboxRow }) {
  return (
    <>
      <EntityHeader backTo="/cashbox" backLabel="Kassa jurnali" icon="cashbox" title={formatMoney(row.amount_tiyin)} status={row.entry_type} subtitle={row.market} />
      <Section title="Jurnal yozuvi" description="Append-only: yozuv o'zgartirilmaydi va o'chirilmaydi. Xato bo'lsa — teskari tuzatish kiritiladi.">
        <DetailList
          items={[
            { label: "Vaqt", value: formatDateTime(row.created_at) },
            { label: "Biznes kuni", value: formatDate(row.business_date) },
            { label: "Operator", value: row.actor ?? "tizim" },
            { label: "Topshiriq", value: row.handover_public_id ? <Link className="text-[var(--color-brand)] hover:underline" to={`/handovers/${row.handover_public_id}`}>{row.reference}</Link> : "—" },
            { label: "Izoh", value: row.note || "—" },
          ]}
        />
      </Section>
    </>
  );
}

function SupportDetail({ row, onChanged }: { row: TicketRow & { messages: Array<{ created_at: string; author: string; author_role: string; body: string }> }; onChanged: () => void }) {
  const { can } = useAuth();
  const toast = useToast();
  const [body, setBody] = useState("");
  const [busy, setBusy] = useState(false);
  const staff = useApi<{ results: AdminAccountRow[] }>(can("user.update") && can("user.view") ? "/admin/security/admins/" : null);
  const closed = row.status === "CLOSED";

  async function send(payload: Record<string, unknown>, message: string) {
    setBusy(true);
    try {
      await api.post(`/admin/support/${row.public_id}/action/`, payload);
      toast.success(message);
      setBody("");
      onChanged();
    } catch (caught) {
      toast.error(errorText(caught));
    } finally {
      setBusy(false);
    }
  }

  return (
    <>
      <EntityHeader
        backTo="/support"
        backLabel="Murojaatlar"
        icon="support"
        title={`${row.reference} · ${row.subject}`}
        status={row.status}
        subtitle={`${row.seller} · ${row.market}${row.shop ? ` · ${row.shop}` : ""} · ${SUPPORT_CATEGORY[row.category] ?? row.category}`}
      />
      <div className="grid gap-4 xl:grid-cols-3">
        <div className="xl:col-span-2">
          <Section title="Yozishma" bodyClassName="p-0">
            <ul className="space-y-3 p-4">
              {row.messages.map((m, i) => {
                const staffMessage = m.author_role === "STAFF";
                return (
                  <li key={i} className={`flex ${staffMessage ? "justify-end" : "justify-start"}`}>
                    <div className={`max-w-[80%] rounded-[var(--radius-card)] px-3 py-2 text-[13px] ${staffMessage ? "bg-[var(--color-brand-soft)]" : m.author_role === "SYSTEM" ? "bg-[var(--color-surface-sunken)] italic" : "border border-[var(--color-line)] bg-[var(--color-surface)]"}`}>
                      <p className="mb-0.5 text-[11px] text-[var(--color-ink-muted)]">{m.author} · {formatDateTime(m.created_at)}</p>
                      <p className="whitespace-pre-wrap">{m.body}</p>
                    </div>
                  </li>
                );
              })}
            </ul>
            {!closed && can("user.update") ? (
              <form
                onSubmit={(e) => { e.preventDefault(); void send({ action: "REPLY", body: body.trim() }, "Javob yuborildi"); }}
                className="border-t border-[var(--color-line)] p-4"
              >
                <Textarea value={body} onChange={(e) => setBody(e.target.value)} rows={3} maxLength={4000} placeholder="Sotuvchiga javob…" aria-label="Javob" />
                <div className="mt-2 flex justify-end">
                  <Button type="submit" loading={busy} disabled={body.trim().length < 2}>Javob yuborish</Button>
                </div>
              </form>
            ) : null}
          </Section>
        </div>
        <Section title="Boshqarish">
          <DetailList
            columns={2}
            items={[
              { label: "Yaratildi", value: formatDateTime(row.created_at) },
              { label: "Oxirgi xabar", value: formatDateTime(row.last_message_at) },
              { label: "Operator", value: row.assigned_to ?? "biriktirilmagan" },
              { label: "Muhimlik", value: TICKET_PRIORITY[row.priority] ?? row.priority },
            ]}
          />
          {can("user.update") && !closed ? (
            <div className="mt-4 space-y-3 border-t border-[var(--color-line)] pt-4">
              {staff.data?.results.length ? (
                <Field label="Operatorga biriktirish">
                  <Select value="" onChange={(e) => e.target.value && void send({ action: "ASSIGN", assigned_to: e.target.value }, "Operator biriktirildi")} disabled={busy}>
                    <option value="">Tanlang…</option>
                    {staff.data.results.map((s) => <option key={s.public_id} value={s.public_id}>{s.full_name}</option>)}
                  </Select>
                </Field>
              ) : null}
              <Field label="Muhimlik">
                <Select value={row.priority} onChange={(e) => void send({ action: "PRIORITY", priority: e.target.value }, "Muhimlik o'zgartirildi")} disabled={busy}>
                  {Object.entries(TICKET_PRIORITY).map(([value, label]) => <option key={value} value={value}>{label}</option>)}
                </Select>
              </Field>
              <div className="flex flex-wrap gap-2">
                {row.status !== "IN_REVIEW" ? <Button size="sm" variant="secondary" loading={busy} onClick={() => void send({ action: "STATUS", status: "IN_REVIEW" }, "Ko'rib chiqishga olindi")}>Ko'rib chiqishga</Button> : null}
                <Button size="sm" variant="danger" loading={busy} onClick={() => void send({ action: "STATUS", status: "CLOSED" }, "Murojaat yopildi")}>Yopish</Button>
              </div>
            </div>
          ) : null}
        </Section>
      </div>
    </>
  );
}

function IssueDetail({ row, onChanged }: { row: IssueRow; onChanged: () => void }) {
  const { can } = useAuth();
  const toast = useToast();
  const [note, setNote] = useState("");
  const [busy, setBusy] = useState(false);
  const open = row.status !== "RESOLVED" && row.status !== "CLOSED";

  async function act(action: "REVIEW" | "RESOLVE") {
    setBusy(true);
    try {
      await api.post(`/admin/issues/${row.public_id}/resolve/`, { action, note: note.trim() });
      toast.success(action === "REVIEW" ? "Ko'rib chiqishga olindi" : "Muammo hal qilindi");
      setNote("");
      onChanged();
    } catch (caught) {
      toast.error(errorText(caught));
    } finally {
      setBusy(false);
    }
  }

  return (
    <>
      <EntityHeader backTo="/issues" backLabel="Muammolar" icon="issue" title={ISSUE_CATEGORY[row.category] ?? row.category} status={row.status} subtitle={`${row.collector} · ${row.market} · ${row.shop ?? row.sector}`} />
      <div className="grid gap-4 xl:grid-cols-3">
        <div className="xl:col-span-2">
          <Section title="Muammo">
            <p className="mb-4 whitespace-pre-wrap text-[13.5px]">{row.description || <span className="text-[var(--color-ink-muted)]">Tavsif yo'q</span>}</p>
            <DetailList
              items={[
                { label: "Yuborildi", value: formatDateTime(row.created_at) },
                { label: "Sotuvchi", value: row.seller ?? "—" },
                { label: "Hal qilindi", value: formatDateTime(row.resolved_at) },
                { label: "Operator izohi", value: row.resolution_note || "—" },
              ]}
            />
          </Section>
        </div>
        {open && can("user.update") ? (
          <Section title="Boshqarish">
            <Field label="Izoh" hint="Hal qilish uchun majburiy"><Textarea value={note} onChange={(e) => setNote(e.target.value)} rows={3} maxLength={500} /></Field>
            <div className="mt-3 flex flex-wrap gap-2">
              {row.status === "OPEN" ? <Button size="sm" variant="secondary" loading={busy} onClick={() => void act("REVIEW")}>Ko'rib chiqishga</Button> : null}
              <Button size="sm" loading={busy} disabled={note.trim().length < 3} onClick={() => void act("RESOLVE")}>Hal qilindi</Button>
            </div>
          </Section>
        ) : null}
      </div>
    </>
  );
}

// ================================================================ nizolar
type DisputeKind = "CASH" | "HANDOVER" | "SUPPORT" | "ISSUE";

const DISPUTE_KIND: Record<DisputeKind, { label: string; path: string; tone: "warning" | "info" | "neutral" | "danger" }> = {
  CASH: { label: "Naqd e'loni", path: "cash", tone: "warning" },
  HANDOVER: { label: "Topshiriq", path: "handovers", tone: "info" },
  SUPPORT: { label: "To'lov murojaati", path: "support", tone: "neutral" },
  ISSUE: { label: "To'lov muammosi", path: "issues", tone: "danger" },
};

interface DisputeRow {
  kind: DisputeKind;
  public_id: string;
  declared_at?: string;
  created_at?: string;
  disputed_at?: string | null;
  seller?: string;
  collector: string;
  cashier?: string | null;
  reference?: string;
  shop?: string | null;
  amount_tiyin: number;
  counted_amount_tiyin?: number | null;
  mismatch_tiyin?: number | null;
  rejection_reason?: string;
  dispute_note?: string;
  subject?: string;
  description?: string;
  category?: string;
}

function disputeParties(r: DisputeRow): string {
  if (r.kind === "CASH") return `${r.seller} → ${r.collector}`;
  if (r.kind === "HANDOVER") return `${r.collector} → ${r.cashier ?? "kassir"}`;
  if (r.kind === "SUPPORT") return r.seller ?? "—";
  return `${r.collector}${r.seller ? ` · ${r.seller}` : ""}`;
}

function disputeReason(r: DisputeRow): string {
  if (r.kind === "CASH") return REJECTION_REASON[r.rejection_reason ?? ""] ?? "—";
  if (r.kind === "HANDOVER") return r.dispute_note || "—";
  if (r.kind === "SUPPORT") return r.subject || "—";
  return `${ISSUE_CATEGORY[r.category ?? ""] ?? r.category ?? ""}${r.description ? `: ${r.description}` : ""}`;
}

function ageDays(iso: string | null | undefined): number | null {
  if (!iso) return null;
  return Math.floor((Date.now() - new Date(iso).getTime()) / 86_400_000);
}

export function DisputesPage() {
  const navigate = useNavigate();
  const [kind, setKind] = useState<"" | DisputeKind>("");
  const { data, initialLoading, error, reload } = useApi<{ count: number; results: DisputeRow[] }>("/admin/disputes/", { refreshMs: 60_000 });
  const rows = useMemo(() => (data?.results ?? []).filter((r) => !kind || r.kind === kind), [data, kind]);
  const total = rows.reduce((sum, r) => sum + (r.amount_tiyin ?? 0), 0);
  const countOf = (k: DisputeKind) => (data?.results ?? []).filter((r) => r.kind === k).length;
  const oldest = rows.reduce<number | null>((max, r) => {
    const age = ageDays(r.disputed_at ?? r.declared_at ?? r.created_at);
    return age === null ? max : Math.max(max ?? 0, age);
  }, null);

  return (
    <>
      <PageHeader title="Nizolar markazi" description="Naqd e'lonlari, kassaga topshirish, to'lov murojaatlari va pattachi to'lov muammolari — yagona navbat. Yechim manba yozuvda, ruxsat va sabab bilan qilinadi." />
      <StatGrid
        loading={initialLoading}
        columns={6}
        className="mb-4"
        items={[
          { label: "Ochiq nizolar", value: data?.count ?? 0, tone: data?.count ? "negative" : "positive" },
          { label: "Naqd e'lonlari", value: countOf("CASH") },
          { label: "Topshirishlar", value: countOf("HANDOVER") },
          { label: "To'lov murojaatlari", value: countOf("SUPPORT") },
          { label: "To'lov muammolari", value: countOf("ISSUE") },
          { label: "Nizodagi summa", value: formatUzsShort(total), hint: oldest !== null ? `eng eskisi ${oldest} kun` : undefined, tone: oldest !== null && oldest > 3 ? "negative" : "default" },
        ]}
      />
      <Card padded={false}>
        <FilterBar resultCount={rows.length}>
          <Select className="w-48" aria-label="Tur" value={kind} onChange={(e) => setKind(e.target.value as typeof kind)}>
            <option value="">Barcha turlar</option>
            <option value="CASH">Naqd e'lonlari</option>
            <option value="HANDOVER">Topshirishlar</option>
            <option value="SUPPORT">To'lov murojaatlari</option>
            <option value="ISSUE">To'lov muammolari</option>
          </Select>
        </FilterBar>
        {error ? (
          <ApiErrorState error={error} title="Nizolar yuklanmadi" onRetry={reload} />
        ) : initialLoading ? (
          <TableSkeleton />
        ) : !rows.length ? (
          <EmptyState title="Ochiq nizo yo'q" description="Barcha naqd e'lonlari va topshirishlar kelishilgan." />
        ) : (
          <Table sticky>
            <thead><tr><Th>Tur</Th><Th>Ochilgan</Th><Th align="right">Yoshi</Th><Th>Ishtirokchilar</Th><Th align="right">Summa</Th><Th>Sabab</Th></tr></thead>
            <tbody>
              {rows.map((r) => {
                const at = r.disputed_at ?? r.declared_at ?? r.created_at ?? null;
                const age = ageDays(at);
                return (
                  <Tr key={`${r.kind}-${r.public_id}`} onClick={() => navigate(`/${DISPUTE_KIND[r.kind].path}/${r.public_id}`)}>
                    <Td><Badge value={r.kind} label={`${DISPUTE_KIND[r.kind].label}${r.reference ? ` ${r.reference}` : ""}`} tone={DISPUTE_KIND[r.kind].tone} /></Td>
                    <Td className="num whitespace-nowrap text-xs">{formatDateTime(at)}</Td>
                    <Td align="right" className={`num ${age !== null && age > 3 ? "font-semibold text-[var(--color-danger)]" : ""}`}>{age === null ? "—" : `${age} kun`}</Td>
                    <Td className="text-xs">{disputeParties(r)}</Td>
                    <Td align="right">
                      {r.amount_tiyin ? <MoneyCell tiyin={r.amount_tiyin} /> : <span className="text-[var(--color-ink-muted)]">—</span>}
                      {r.mismatch_tiyin ? <span className="block text-[11px] text-[var(--color-danger)]">farq {formatUzs(r.mismatch_tiyin)}</span> : null}
                    </Td>
                    <Td className="max-w-[22rem] truncate text-xs">{disputeReason(r)}</Td>
                  </Tr>
                );
              })}
            </tbody>
          </Table>
        )}
      </Card>
    </>
  );
}

// ================================================================ hisobotlar
interface Report {
  payments: { count: number; amount_tiyin: number | null };
  confirmed: { count: number; amount_tiyin: number | null };
  reversed: { count: number; amount_tiyin: number | null };
  cashbox: { balance_tiyin: number | null; entries: number };
  core: { billed_tiyin: number; collected_tiyin: number; outstanding_tiyin: number; collection_rate: number | null; advance_tiyin: number; pending_tiyin: number };
  by_method: Array<{ method: string; amount_tiyin: number; count: number }>;
  by_provider: Array<{ provider: string | null; amount_tiyin: number; count: number }>;
  by_collector: Array<{ collector: string | null; amount_tiyin: number; count: number }>;
  by_market_sector: Array<{ market: string; sector: string | null; amount_tiyin: number; count: number }>;
  by_day: Array<{ business_date: string; amount_tiyin: number; count: number }>;
}

function BreakdownTable({ title, rows, label }: { title: string; rows: Array<{ amount_tiyin: number; count: number }>; label: (row: never) => ReactNode }) {
  if (!rows.length) return null;
  const total = rows.reduce((sum, r) => sum + r.amount_tiyin, 0);
  return (
    <Section title={title} bodyClassName="p-0">
      <Table>
        <thead><tr><Th>Kesim</Th><Th align="right">Soni</Th><Th align="right">Summa</Th><Th align="right">Ulush</Th></tr></thead>
        <tbody>
          {rows.map((row, i) => (
            <Tr key={i}>
              <Td>{label(row as never)}</Td>
              <Td align="right" className="num">{row.count}</Td>
              <Td align="right"><MoneyCell tiyin={row.amount_tiyin} /></Td>
              <Td align="right" className="num text-xs">{total ? `${Math.round((row.amount_tiyin * 1000) / total) / 10}%` : "—"}</Td>
            </Tr>
          ))}
        </tbody>
      </Table>
    </Section>
  );
}

export function ReportsPage() {
  const [params, setParams] = useSearchParams();
  const get = (key: string) => params.get(key) || "";
  function set(key: string, value: string) {
    setParams((current) => {
      const next = new URLSearchParams(current);
      if (value) next.set(key, value);
      else next.delete(key);
      if (key === "market") next.delete("sector");
      return next;
    });
  }
  const suffix = params.toString() ? `?${params}` : "";
  const { data, initialLoading, error, reload } = useApi<Report>(`/admin/reports/${suffix}`);
  const days = data?.by_day ?? [];
  const methodSegments = (data?.by_method ?? []).map((m) => {
    const key: Channel = m.method === "CASH" ? "CASH" : "OTHER";
    return { key: m.method, label: m.method === "CASH" ? "Naqd" : "Online", value: m.amount_tiyin, color: CHANNEL_COLOR[key === "OTHER" ? "CLICK" : key] };
  });

  return (
    <>
      <PageHeader
        title="Moliyaviy hisobotlar"
        description="Serverda hisoblangan kesimlar. CSV eksport qamrovingiz bilan cheklangan va formula injection'dan himoyalangan."
        actions={<Button variant="secondary" icon="download" onClick={() => void api.download(`/admin/reports/export.csv${suffix}`, "boyterak-payments.csv")}>CSV eksport</Button>}
      />
      <Card padded={false} className="mb-4">
        <FilterBar activeCount={[...params.keys()].length} onReset={() => setParams(new URLSearchParams())}>
          <DateRangeFilter from={get("date_from")} to={get("date_to")} onChange={(next) => { set("date_from", next.from); set("date_to", next.to); }} />
          <MarketSelect className="w-40" value={get("market")} onChange={(v) => set("market", v)} />
          <SectorSelect className="w-40" marketId={get("market")} value={get("sector")} onChange={(v) => set("sector", v)} />
          <CollectorSelect className="w-44" value={get("collector")} onChange={(v) => set("collector", v)} />
          <ProviderSelect className="w-40" value={get("provider")} onChange={(v) => set("provider", v)} />
          <Select className="w-44" aria-label="Manba" value={get("source")} onChange={(e) => set("source", e.target.value)}>
            <option value="">Barcha manbalar</option>
            {SOURCE_OPTIONS.map((s) => <option key={s} value={s}>{statusLabel(s)}</option>)}
          </Select>
        </FilterBar>
      </Card>

      {error ? (
        <Card><ApiErrorState error={error} title="Hisobot yuklanmadi" onRetry={reload} /></Card>
      ) : (
        <>
          <StatGrid
            loading={initialLoading}
            columns={4}
            className="mb-4"
            items={[
              { label: "Hisoblangan", value: formatUzsShort(data?.core.billed_tiyin ?? 0) },
              { label: "Yig'ilgan", value: formatUzsShort(data?.core.collected_tiyin ?? 0), tone: "positive" },
              { label: "Qoldiq qarz", value: formatUzsShort(data?.core.outstanding_tiyin ?? 0), tone: "negative" },
              { label: "Yig'im darajasi", value: data?.core.collection_rate == null ? "—" : `${data.core.collection_rate}%` },
              { label: "Online + naqd", value: formatUzsShort(data?.confirmed.amount_tiyin ?? 0), hint: `${data?.confirmed.count ?? 0} ta to'lov` },
              { label: "Avans", value: formatUzsShort(data?.core.advance_tiyin ?? 0), tone: "muted" },
              { label: "PENDING", value: formatUzsShort(data?.core.pending_tiyin ?? 0), tone: data?.core.pending_tiyin ? "warning" : "muted" },
              { label: "Reversal", value: formatUzsShort(data?.reversed.amount_tiyin ?? 0), hint: `${data?.reversed.count ?? 0} ta`, tone: data?.reversed.count ? "negative" : "muted" },
            ]}
          />
          <div className="mb-4 grid gap-4 xl:grid-cols-3">
            <div className="min-w-0 xl:col-span-2">
              <Section title="Kunlik yig'im">
                <ChartState loading={initialLoading} empty={!days.length}>
                  <BarChart
                    ariaLabel="Kunlik yig'im"
                    labels={days.map((d) => d.business_date.slice(5).split("-").reverse().join("."))}
                    tooltipLabels={days.map((d) => formatDate(d.business_date))}
                    series={[{ key: "amount", label: "Yig'ilgan", color: "var(--color-series-total)", values: days.map((d) => d.amount_tiyin) }]}
                  />
                </ChartState>
              </Section>
            </div>
            <Section title="Naqd va online taqsimoti">
              <ChartState loading={initialLoading} empty={!methodSegments.some((s) => s.value)} height={180}>
                <Donut ariaLabel="Naqd va online" centerLabel="jami" centerValue={formatUzsShort(methodSegments.reduce((n, s) => n + s.value, 0))} segments={methodSegments} />
              </ChartState>
            </Section>
          </div>
          <div className="grid gap-4 xl:grid-cols-2">
            <BreakdownTable title="Provayderlar" rows={data?.by_provider ?? []} label={(r: { provider: string | null }) => (r.provider ? CHANNEL_LABEL[r.provider as Channel] ?? r.provider : "Naqd")} />
            <BreakdownTable title="Pattachilar" rows={data?.by_collector ?? []} label={(r: { collector: string | null }) => r.collector ?? "—"} />
            <BreakdownTable title="Bozor / sektor" rows={data?.by_market_sector ?? []} label={(r: { market: string; sector: string | null }) => `${r.market}${r.sector ? ` · ${r.sector}` : ""}`} />
            <BreakdownTable title="Kunlar" rows={days} label={(r: { business_date: string }) => formatDate(r.business_date)} />
          </div>
        </>
      )}
    </>
  );
}
