/**
 * To'lov tafsiloti va provayder jurnali.
 *
 * Qoidalar:
 *   • `CONFIRMED` holatini admin qo'lda o'rnata OLMAYDI — faqat provayder
 *     webhook'i yoki pattachi/kassir tasdig'i.
 *   • Yagona tuzatish yo'li — REVERSAL: `payment.reverse` ruxsati, sabab va
 *     to'lov UUID sini qo'lda kiritib tasdiqlash (backend ham tekshiradi).
 *   • Provayder xom so'rovi (`raw_payload`) va sirlari hech qachon
 *     ko'rsatilmaydi — backend ularni qaytarmaydi.
 */

import { useState, type FormEvent } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";

import { ApiErrorState } from "@/components/ApiErrorState";
import { DateRangeFilter } from "@/components/DateRangeFilter";
import { EntityHeader } from "@/components/EntityHeader";
import { ProviderSelect } from "@/components/LookupSelect";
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
  InlineAlert,
  Input,
  PageHeader,
  Pagination,
  SearchInput,
  Section,
  Select,
  Table,
  TableSkeleton,
  Tabs,
  Td,
  Th,
  Timeline,
  Toolbar,
  Tr,
} from "@/components/ui";
import { ProviderTxDrawer } from "@/features/system/SystemPages";
import { ApiError, api, qs } from "@/lib/api";
import { useUrlParam } from "@/lib/filters";
import { formatDate, formatDateTime } from "@/lib/format";
import { formatMoney, formatUzs } from "@/lib/money";
import type { Paginated } from "@/lib/types";
import { useApi } from "@/lib/useApi";

// ---------------------------------------------------------------- tiplar
// Backend: apps/payments/admin_api.py → AdminPaymentDetailView
interface PaymentDetail {
  public_id: string;
  created_at: string;
  paid_at: string | null;
  business_date: string;
  amount_tiyin: number;
  method: string;
  provider: string | null;
  source: string;
  status: string;
  seller_name: string | null;
  market_place_code: string | null;
  provider_transaction_id: string | null;
  note: string;
  failure_reason: string | null;
  reversal_reason: string | null;
  reversed_at: string | null;
  collected_by: string | null;
  allocations: Array<{ billing_date: string; amount_tiyin: number; charge_public_id: string; charge_status: string; charge_payable_tiyin: number; created_at: string }>;
  allocated_tiyin: number;
  credit_entries: Array<{ kind: string; amount_tiyin: number; created_at: string; note: string }>;
  credited_tiyin: number;
  provider_transactions: Array<{
    provider: string;
    provider_event_id: string;
    provider_reference: string | null;
    status: string;
    provider_state: number | null;
    cancel_reason: number | null;
    amount_tiyin: number;
    received_at: string;
    performed_at: string | null;
    cancelled_at: string | null;
    fiscal_data: Record<string, unknown>;
  }>;
  webhook_events: Array<{ operation: string; event_identifier: string | null; processing_status: string; response_code: number; received_at: string; note: string | null }>;
  notifications: Array<{ kind: string; recipient_id: number; telegram_status: string; created_at: string }>;
  audit_timeline: Array<{ created_at: string; action: string; outcome: string; actor: string | null; metadata: Record<string, unknown> }>;
  financial_timeline: Array<{ at: string; event: string; source: string; detail: string }>;
  qr_session: { public_id: string; status: string; created_at: string; paid_at: string | null } | null;
  cash_declaration: { public_id: string; status: string; declared_at: string } | null;
  conservation: { amount_tiyin: number; allocated_tiyin: number; credited_tiyin: number; balanced: boolean };
}

type DetailTab = "allocation" | "provider" | "timeline" | "audit";

// ---------------------------------------------------------------- tafsilot
export function PaymentDetailPage() {
  const { id = "" } = useParams();
  const [tab, setTab] = useState<DetailTab>("allocation");
  const { data, initialLoading, error, reload } = useApi<PaymentDetail>(`/admin/payments/${id}/`);

  if (error) {
    return <Card><ApiErrorState error={error} title="To'lov topilmadi" onRetry={reload} /></Card>;
  }
  if (initialLoading || !data) {
    return <Card><TableSkeleton rows={6} /></Card>;
  }

  const c = data.conservation;
  const channel = data.provider ?? (data.method === "CASH" ? "CASH" : data.method);

  return (
    <>
      <EntityHeader
        backTo="/payments"
        backLabel="To'lovlar"
        icon="payment"
        title={formatMoney(data.amount_tiyin)}
        status={data.status}
        badges={<><StatusBadge value={channel} /><StatusBadge value={data.source} /></>}
        subtitle={<span className="font-mono text-[12px]">{data.public_id}</span>}
        facts={[
          { label: "Sotuvchi", value: data.seller_name ?? "—" },
          { label: "Savdo joyi", value: data.market_place_code ?? "—" },
          { label: "Biznes kuni", value: formatDate(data.business_date) },
          { label: "Pul kelgan vaqt", value: data.paid_at ? formatDateTime(data.paid_at) : "—" },
          { label: data.method === "CASH" ? "Qabul qilgan" : "Provayder ID", value: data.method === "CASH" ? data.collected_by ?? "—" : data.provider_transaction_id ?? "—" },
        ]}
      />

      {data.status === "REVERSED" ? (
        <Card className="mb-4 border-[var(--color-danger)]">
          <p className="text-[13px] font-semibold text-[var(--color-danger)]">To'lov bekor qilingan (reversal)</p>
          <p className="mt-1 text-[13px]">{formatDateTime(data.reversed_at)} · {data.reversal_reason}</p>
          <p className="mt-1 text-xs text-[var(--color-ink-muted)]">Yozuv o'chirilmagan: taqsimotlar tarixda qoladi, lekin qarz hisobida sanalmaydi.</p>
        </Card>
      ) : null}
      {data.status === "FAILED" && data.failure_reason ? (
        <Card className="mb-4"><p className="text-[13px]"><span className="font-semibold">Muvaffaqiyatsizlik sababi:</span> {data.failure_reason}</p></Card>
      ) : null}

      <StatGrid
        columns={4}
        className="mb-4"
        items={[
          { label: "To'lov summasi", value: formatMoney(c.amount_tiyin) },
          { label: "Kunlarga taqsimlangan", value: formatMoney(c.allocated_tiyin), tone: "positive" },
          { label: "Avansga", value: formatMoney(c.credited_tiyin), tone: "muted" },
          {
            label: "Balans",
            value: c.balanced ? "Mos" : "Nomuvofiq",
            tone: c.balanced ? "positive" : "negative",
            info: "Tasdiqlangan to'lov uchun: taqsimlangan + avans = to'lov summasi bo'lishi shart.",
          },
        ]}
      />

      <div className="grid gap-4 xl:grid-cols-3">
        <div className="min-w-0 space-y-4 xl:col-span-2">
          <Tabs
            label="To'lov bo'limlari"
            value={tab}
            onChange={setTab}
            tabs={[
              { value: "allocation", label: "FIFO taqsimot", count: data.allocations.length + data.credit_entries.length },
              { value: "provider", label: "Provayder", count: data.provider_transactions.length + data.webhook_events.length },
              { value: "timeline", label: "Moliyaviy timeline", count: data.financial_timeline.length },
              { value: "audit", label: "Audit", count: data.audit_timeline.length },
            ]}
          />
          {tab === "allocation" ? <AllocationTab data={data} /> : null}
          {tab === "provider" ? <ProviderTab data={data} /> : null}
          {tab === "timeline" ? (
            <Section title="Moliyaviy timeline" description="Audit, provayder, webhook, taqsimot va bildirishnomalar — vaqt tartibida">
              <Timeline
                items={data.financial_timeline.map((row) => ({
                  at: row.at,
                  title: row.event,
                  actor: row.source,
                  description: row.detail,
                  tone: row.event.includes("REVERSED") || row.event === "FAILED" ? "danger" : row.event.includes("CONFIRMED") || row.event === "SUCCEEDED" ? "success" : "neutral",
                }))}
              />
            </Section>
          ) : null}
          {tab === "audit" ? (
            <Section title="Audit" bodyClassName="p-0">
              {!data.audit_timeline.length ? <EmptyState compact title="Audit yozuvi yo'q" /> : (
                <Table>
                  <thead><tr><Th>Vaqt</Th><Th>Hodisa</Th><Th>Natija</Th><Th>Kim</Th></tr></thead>
                  <tbody>
                    {data.audit_timeline.map((row, i) => (
                      <Tr key={i}>
                        <Td className="num whitespace-nowrap text-xs">{formatDateTime(row.created_at)}</Td>
                        <Td className="font-medium">{row.action}</Td>
                        <Td><StatusBadge value={row.outcome} /></Td>
                        <Td className="text-xs">{row.actor ?? "tizim"}</Td>
                      </Tr>
                    ))}
                  </tbody>
                </Table>
              )}
            </Section>
          ) : null}
        </div>

        <div className="space-y-4">
          <Section title="Bog'liq yozuvlar">
            <DetailList
              columns={2}
              items={[
                { label: "QR sessiya", value: data.qr_session ? <Link className="text-[var(--color-brand)] hover:underline" to={`/qr/${data.qr_session.public_id}`}><StatusBadge value={data.qr_session.status} /> ochish</Link> : "—" },
                { label: "Naqd e'loni", value: data.cash_declaration ? <Link className="text-[var(--color-brand)] hover:underline" to={`/cash/${data.cash_declaration.public_id}`}><StatusBadge value={data.cash_declaration.status} /> ochish</Link> : "—" },
                { label: "Yaratilgan", value: formatDateTime(data.created_at) },
                { label: "Izoh", value: data.note || "—" },
              ]}
            />
          </Section>
          {data.status === "CONFIRMED" ? (
            <PermissionGate permission="payment.reverse">
              <ReverseForm paymentId={data.public_id} onDone={reload} />
            </PermissionGate>
          ) : null}
        </div>
      </div>
    </>
  );
}

function AllocationTab({ data }: { data: PaymentDetail }) {
  const navigate = useNavigate();
  return (
    <>
      <Section title="Yopilgan kunlar" description="FIFO: eng eski ochiq kun birinchi yopiladi" bodyClassName="p-0">
        {!data.allocations.length ? <EmptyState compact title="Taqsimot yo'q" description="To'lov hali tasdiqlanmagan yoki butunlay avansga tushgan." /> : (
          <Table>
            <thead><tr><Th>Kun</Th><Th align="right">Kun summasi</Th><Th align="right">Shu to'lovdan</Th><Th>Kun holati</Th></tr></thead>
            <tbody>
              {data.allocations.map((a) => (
                <Tr key={`${a.charge_public_id}-${a.created_at}`} onClick={() => navigate(`/charges?date=${a.billing_date}`)}>
                  <Td className="num">{formatDate(a.billing_date)}</Td>
                  <Td align="right"><MoneyCell tiyin={a.charge_payable_tiyin} /></Td>
                  <Td align="right"><MoneyCell tiyin={a.amount_tiyin} tone="positive" /></Td>
                  <Td><StatusBadge value={a.charge_status} /></Td>
                </Tr>
              ))}
            </tbody>
          </Table>
        )}
      </Section>
      {data.credit_entries.length ? (
        <Section title="Avans jurnali" bodyClassName="p-0">
          <Table>
            <thead><tr><Th>Vaqt</Th><Th>Tur</Th><Th align="right">Summa</Th><Th>Izoh</Th></tr></thead>
            <tbody>
              {data.credit_entries.map((c, i) => (
                <Tr key={i}>
                  <Td className="num text-xs">{formatDateTime(c.created_at)}</Td>
                  <Td><Badge value={c.kind} /></Td>
                  <Td align="right"><MoneyCell tiyin={c.amount_tiyin} tone="auto" /></Td>
                  <Td className="text-xs">{c.note || "—"}</Td>
                </Tr>
              ))}
            </tbody>
          </Table>
        </Section>
      ) : null}
    </>
  );
}

function ProviderTab({ data }: { data: PaymentDetail }) {
  return (
    <>
      <Section title="Provayder tranzaksiyalari" description="Faqat xavfsiz metama'lumot — so'rov tanasi ko'rsatilmaydi" bodyClassName="p-0">
        {!data.provider_transactions.length ? <EmptyState compact title="Provayder tranzaksiyasi yo'q" /> : (
          <Table>
            <thead><tr><Th>Qabul qilindi</Th><Th>Provayder</Th><Th>Tranzaksiya ID</Th><Th>Holat</Th><Th align="right">Summa</Th><Th>O'tkazildi / bekor</Th></tr></thead>
            <tbody>
              {data.provider_transactions.map((t) => (
                <Tr key={t.provider_event_id}>
                  <Td className="num text-xs">{formatDateTime(t.received_at)}</Td>
                  <Td><StatusBadge value={t.provider} /></Td>
                  <Td className="font-mono text-[11.5px]">{t.provider_event_id}{t.provider_reference ? <span className="block text-[var(--color-ink-muted)]">{t.provider_reference}</span> : null}</Td>
                  <Td>
                    <StatusBadge value={t.status} />
                    {t.provider_state !== null ? <span className="num ml-1 text-[11px] text-[var(--color-ink-muted)]">state {t.provider_state}</span> : null}
                  </Td>
                  <Td align="right">
                    <MoneyCell tiyin={t.amount_tiyin} tone={t.amount_tiyin === data.amount_tiyin ? "default" : "negative"} />
                  </Td>
                  <Td className="num text-xs">
                    {t.performed_at ? formatDateTime(t.performed_at) : "—"}
                    {t.cancelled_at ? <span className="block text-[var(--color-danger)]">bekor: {formatDateTime(t.cancelled_at)} {t.cancel_reason !== null ? `(${t.cancel_reason})` : ""}</span> : null}
                  </Td>
                </Tr>
              ))}
            </tbody>
          </Table>
        )}
      </Section>
      <Section title="Callback'lar (webhook)" bodyClassName="p-0">
        {!data.webhook_events.length ? <EmptyState compact title="Callback yo'q" /> : (
          <Table>
            <thead><tr><Th>Vaqt</Th><Th>Operatsiya</Th><Th>Holat</Th><Th align="right">Javob kodi</Th><Th>Izoh</Th></tr></thead>
            <tbody>
              {data.webhook_events.map((w, i) => (
                <Tr key={i}>
                  <Td className="num text-xs">{formatDateTime(w.received_at)}</Td>
                  <Td className="font-medium">{w.operation}</Td>
                  <Td><StatusBadge value={w.processing_status} /></Td>
                  <Td align="right" className={`num ${w.response_code !== 0 ? "text-[var(--color-danger)]" : ""}`}>{w.response_code}</Td>
                  <Td className="text-xs">{w.note ?? "—"}</Td>
                </Tr>
              ))}
            </tbody>
          </Table>
        )}
      </Section>
    </>
  );
}

export function ReverseForm({ paymentId, onDone }: { paymentId: string; onDone: () => void }) {
  const toast = useToast();
  const [reason, setReason] = useState("");
  const [confirmation, setConfirmation] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  // Naqd allaqachon kassaga topshirilgan bo'lsa backend 409 qaytaradi: admin
  // pattachi qoldig'i manfiy bo'lishini ONGLI tasdiqlashi kerak.
  const [shortfall, setShortfall] = useState<number | null>(null);
  const [acknowledged, setAcknowledged] = useState(false);

  async function submit(event: FormEvent) {
    event.preventDefault();
    setBusy(true);
    setError(null);
    try {
      await api.post(`/admin/payments/${paymentId}/reverse/`, {
        reason: reason.trim(),
        confirmation: confirmation.trim(),
        ...(shortfall !== null && acknowledged ? { acknowledge_handed_over_cash: true } : {}),
      });
      toast.success("To'lov bekor qilindi (reversal)");
      onDone();
    } catch (caught) {
      if (caught instanceof ApiError && caught.code === "cash_already_handed_over") {
        const details = (caught.details ?? {}) as { shortfall_tiyin?: number };
        setShortfall(details.shortfall_tiyin ?? 0);
        setAcknowledged(false);
        setError(null);
        return;
      }
      setError(caught instanceof ApiError ? (caught.kind === "validation" ? caught.message : caught.friendlyMessage) : "Amal bajarilmadi.");
    } finally {
      setBusy(false);
    }
  }

  const ready = reason.trim().length >= 3 && confirmation.trim() === paymentId && (shortfall === null || acknowledged);

  return (
    <Section title="To'lovni bekor qilish (reversal)" description="Yozuv o'chirilmaydi. Taqsimotlar qarz hisobidan chiqadi va qarz qayta ochiladi.">
      <form onSubmit={submit} className="space-y-3">
        <Field label="Sabab" required>
          <Input value={reason} onChange={(e) => setReason(e.target.value)} minLength={3} maxLength={300} required />
        </Field>
        <Field label="Tasdiqlash uchun to'lov ID sini kiriting" required hint={paymentId}>
          <Input value={confirmation} onChange={(e) => setConfirmation(e.target.value)} className="font-mono text-[12px]" autoComplete="off" required />
        </Field>
        {shortfall !== null ? (
          <InlineAlert tone="danger" title="Bu naqd allaqachon kassaga topshirilgan">
            <p>
              Bekor qilinsa, <strong className="num">{formatUzs(shortfall)}</strong> kassadan qaytarilgan deb
              yoziladi (kassa jurnalida «Teskari yozuv», kassa qoldig'i kamayadi). Pattachi qoldig'i o'zgarmaydi.
            </p>
            <label className="mt-2 flex items-center gap-2 text-[13px]">
              <input type="checkbox" checked={acknowledged} onChange={(e) => setAcknowledged(e.target.checked)} />
              Tushundim — pul kassadan sotuvchiga qaytariladi
            </label>
          </InlineAlert>
        ) : null}
        {error ? <p role="alert" className="text-[13px] text-[var(--color-danger)]">{error}</p> : null}
        <Button type="submit" variant="danger" loading={busy} disabled={!ready}>
          Reversal qilish
        </Button>
      </form>
    </Section>
  );
}

// ---------------------------------------------------------------- provayder jurnali
interface ProviderTransactionRow {
  id: number;
  received_at: string;
  provider: string;
  provider_event_id: string;
  provider_reference: string | null;
  status: string;
  provider_state: number | null;
  amount_tiyin: number;
  payment_amount_tiyin: number;
  amount_matches: boolean;
  payment_status: string;
  payment_public_id: string;
  performed_at: string | null;
  cancelled_at: string | null;
}

interface WebhookRow {
  id: number;
  received_at: string;
  provider: string;
  operation: string | null;
  event_identifier: string | null;
  processing_status: string;
  response_code: number;
  remote_ip: string | null;
  note: string | null;
  payment_public_id: string | null;
}

export function ProviderEventsPage() {
  const navigate = useNavigate();
  const [kind, setKind] = useUrlParam("kind", "transactions");
  const [provider, setProvider] = useUrlParam("provider");
  const [status, setStatus] = useUrlParam("status");
  const [search, setSearch] = useUrlParam("q");
  const [from, setFrom] = useUrlParam("date_from");
  const [to, setTo] = useUrlParam("date_to");
  const [page, setPage] = useUrlParam("page", "1");
  const [txId, setTxId] = useState<number | null>(null);

  const path = `/admin/payments/provider-events/${qs({ kind, provider, status, q: kind === "transactions" ? search : undefined, date_from: from, date_to: to, page })}`;
  const { data, initialLoading, error, reload } = useApi<Paginated<ProviderTransactionRow | WebhookRow>>(path);
  const statuses = kind === "webhooks" ? ["ACCEPTED", "DUPLICATE", "REJECTED", "FAILED"] : ["CREATED", "SUCCEEDED", "FAILED", "CANCELLED"];

  return (
    <>
      <PageHeader title="Provayder jurnali" description="Payme / Click tranzaksiyalari va callback'lari. So'rov tanasi va sirlar hech qachon ko'rsatilmaydi." />
      <div className="mb-4">
        <Tabs
          label="Jurnal turi"
          value={kind}
          onChange={(value) => { setKind(value); setStatus(""); }}
          tabs={[{ value: "transactions", label: "Tranzaksiyalar" }, { value: "webhooks", label: "Callback'lar" }]}
        />
      </div>
      <Card padded={false}>
        <Toolbar>
          {kind === "transactions" ? <SearchInput className="min-w-[14rem] flex-1" placeholder="Tranzaksiya ID yoki havola" aria-label="Qidirish" value={search} onChange={(e) => setSearch(e.target.value)} /> : null}
          <ProviderSelect className="w-44" value={provider} onChange={setProvider} />
          <Select className="w-40" aria-label="Holat" value={status} onChange={(e) => setStatus(e.target.value)}>
            <option value="">Barcha holatlar</option>
            {statuses.map((s) => <option key={s} value={s}>{s}</option>)}
          </Select>
          <DateRangeFilter from={from} to={to} onChange={(next) => { setFrom(next.from); setTo(next.to); }} />
        </Toolbar>
        {error ? (
          <ApiErrorState error={error} title="Jurnal yuklanmadi" onRetry={reload} />
        ) : initialLoading ? (
          <TableSkeleton />
        ) : !data?.results.length ? (
          <EmptyState title="Yozuv topilmadi" description="Filtrlarni o'zgartirib ko'ring." />
        ) : (
          <>
            {kind === "webhooks" ? (
              <Table sticky>
                <thead><tr><Th>Vaqt</Th><Th>Provayder</Th><Th>Operatsiya</Th><Th>Holat</Th><Th align="right">Javob kodi</Th><Th>IP</Th><Th>Izoh</Th></tr></thead>
                <tbody>
                  {(data.results as WebhookRow[]).map((w) => (
                    <Tr key={w.id} onClick={w.payment_public_id ? () => navigate(`/payments/${w.payment_public_id}`) : undefined}>
                      <Td className="num whitespace-nowrap text-xs">{formatDateTime(w.received_at)}</Td>
                      <Td><StatusBadge value={w.provider} /></Td>
                      <Td className="font-medium">{w.operation ?? "—"}</Td>
                      <Td><StatusBadge value={w.processing_status} /></Td>
                      <Td align="right" className={`num ${w.response_code !== 0 ? "text-[var(--color-danger)]" : ""}`}>{w.response_code}</Td>
                      <Td className="num text-xs">{w.remote_ip ?? "—"}</Td>
                      <Td className="text-xs">{w.note ?? (w.payment_public_id ? "" : "to'lovga bog'lanmagan")}</Td>
                    </Tr>
                  ))}
                </tbody>
              </Table>
            ) : (
              <Table sticky>
                <thead><tr><Th>Qabul qilindi</Th><Th>Provayder</Th><Th>Tranzaksiya ID</Th><Th>Holat</Th><Th align="right">Summa</Th><Th>To'lov holati</Th></tr></thead>
                <tbody>
                  {(data.results as ProviderTransactionRow[]).map((t) => (
                    <Tr key={t.id} onClick={() => setTxId(t.id)}>
                      <Td className="num whitespace-nowrap text-xs">{formatDateTime(t.received_at)}</Td>
                      <Td><StatusBadge value={t.provider} /></Td>
                      <Td className="font-mono text-[11.5px]">{t.provider_event_id}</Td>
                      <Td><StatusBadge value={t.status} /></Td>
                      <Td align="right">
                        <MoneyCell tiyin={t.amount_tiyin} tone={t.amount_matches ? "default" : "negative"} />
                        {!t.amount_matches ? <span className="block text-[11px] text-[var(--color-danger)]">to'lov: {formatMoney(t.payment_amount_tiyin)}</span> : null}
                      </Td>
                      <Td><StatusBadge value={t.payment_status} /></Td>
                    </Tr>
                  ))}
                </tbody>
              </Table>
            )}
            <Pagination count={data.count} page={Number(page) || 1} pageSize={25} onChange={(next) => setPage(String(next))} />
          </>
        )}
      </Card>
      <ProviderTxDrawer id={txId} onClose={() => setTxId(null)} />
    </>
  );
}
