/**
 * Tizim operatsiyalari: to'lov provayderlari, zaxira va texnik xizmat,
 * hisoblash kalendari istisnolari.
 *
 * Provayder xom so'rovlari backendda NIQOBLANADI (imzo, token, kalit, karta).
 * Qo'lda zaxira — faqat Egasi/Bosh administrator; mavjud `backup_database`
 * buyrug'i bilan bir xil, 10 daqiqada bir marta. Kalendar istisnosi faqat
 * hali hisoblanmagan kelajak kunlarga qo'shiladi va olib tashlanadi.
 */

import { useState, type FormEvent } from "react";
import { Link } from "react-router-dom";

import { ApiErrorState } from "@/components/ApiErrorState";
import { JsonBlock } from "@/components/AuditDiff";
import { DetailDrawer } from "@/components/DetailDrawer";
import { MarketSelect } from "@/components/LookupSelect";
import { MoneyCell } from "@/components/MoneyCell";
import { PermissionGate } from "@/components/PermissionGate";
import { StatGrid } from "@/components/StatGrid";
import { StatusBadge } from "@/components/StatusBadge";
import { useToast } from "@/components/Toast";
import {
  Badge,
  Button,
  ButtonLink,
  Card,
  DetailList,
  EmptyState,
  Field,
  FilterBar,
  InlineAlert,
  Input,
  Modal,
  PageHeader,
  Pagination,
  Section,
  Select,
  Skeleton,
  Switch,
  Table,
  TableSkeleton,
  Td,
  Textarea,
  Th,
  Tr,
} from "@/components/ui";
import { useAuth } from "@/features/auth/AuthProvider";
import { ApiError, api, qs } from "@/lib/api";
import { formatAgo, formatDate, formatDateTime, todayIso } from "@/lib/format";
import { formatMoney, formatPercent, uzsToTiyin } from "@/lib/money";
import type { CalendarExceptionRow, Maintenance, Paginated, ProviderOverview } from "@/lib/types";
import { useApi } from "@/lib/useApi";

function errorText(caught: unknown): string {
  return caught instanceof ApiError ? (caught.friendlyMessage) : "Amal bajarilmadi.";
}

function formatBytes(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 ** 2) return `${(bytes / 1024).toFixed(1)} KB`;
  if (bytes < 1024 ** 3) return `${(bytes / 1024 ** 2).toFixed(1)} MB`;
  return `${(bytes / 1024 ** 3).toFixed(2)} GB`;
}

// ================================================================ provayderlar
export function ProvidersPage() {
  const { data, initialLoading, error, reload } = useApi<ProviderOverview>("/admin/providers/overview/", { refreshMs: 60_000 });
  return (
    <>
      <PageHeader
        title="Provayder operatsiyalari"
        description="Payme va Click: muvaffaqiyat darajasi, callback javob kodlari, takrorlar. Xom so'rovlar niqoblangan holda ko'rsatiladi."
        actions={<ButtonLink to="/provider-transactions" variant="secondary" size="sm">Tranzaksiya jurnali →</ButtonLink>}
      />
      {error ? (
        <Card><ApiErrorState error={error} title="Provayder holati yuklanmadi" onRetry={reload} /></Card>
      ) : initialLoading || !data ? (
        <div className="grid gap-4 xl:grid-cols-2"><Skeleton className="h-64" /><Skeleton className="h-64" /></div>
      ) : (
        <>
          {data.settings.mock_provider_enabled ? (
            <InlineAlert tone="danger" className="mb-4" title="Sinov (mock) provayderi yoqilgan">
              Productionda bu sozlama o'chirilgan bo'lishi shart.
            </InlineAlert>
          ) : null}
          <div className="grid gap-4 xl:grid-cols-2">
            {data.providers.map((p) => (
              <Section
                key={p.provider}
                title={p.provider === "PAYME" ? "Payme" : "Click"}
                description={`Muhit: ${p.environment || "—"} · oxirgi callback ${formatAgo(p.last_callback_at)}`}
                actions={<Badge value={p.enabled ? "ON" : "OFF"} label={p.enabled ? "Yoqilgan" : "O'chirilgan"} tone={p.enabled ? "success" : "neutral"} />}
              >
                <StatGrid
                  columns={3}
                  className="mb-4"
                  items={[
                    { label: "Muvaffaqiyat (7 kun)", value: formatPercent(p.success_rate), tone: p.success_rate !== null && p.success_rate < 80 ? "negative" : "default" },
                    { label: "Tasdiqlangan", value: p.stats_7d.confirmed, tone: "positive" },
                    { label: "Kutilmoqda", value: p.stats_7d.pending, tone: p.stats_7d.pending ? "warning" : "muted" },
                    { label: "Xato / bekor", value: `${p.stats_7d.failed} / ${p.stats_7d.reversed}` },
                    { label: "Callback (24 soat)", value: p.callbacks_24h, hint: p.failed_callbacks_24h ? `${p.failed_callbacks_24h} ta rad/xato` : undefined, tone: p.failed_callbacks_24h ? "negative" : "default" },
                    { label: "Takroriy (7 kun)", value: p.duplicates_7d, tone: p.duplicates_7d ? "warning" : "muted" },
                  ]}
                />
                <p className="mb-2 text-xs text-[var(--color-ink-muted)]">Oxirgi muvaffaqiyatli to'lov: {formatDateTime(p.last_success_at)}</p>
                {p.response_codes_7d.length ? (
                  <Table>
                    <thead><tr><Th>Javob kodi</Th><Th>Qayta ishlash</Th><Th align="right">Soni</Th></tr></thead>
                    <tbody>
                      {p.response_codes_7d.map((c) => (
                        <Tr key={`${c.response_code}-${c.processing_status}`}>
                          <Td className={`num ${c.response_code !== 0 ? "text-[var(--color-danger)]" : ""}`}>{c.response_code}</Td>
                          <Td><StatusBadge value={c.processing_status} /></Td>
                          <Td align="right" className="num">{c.n}</Td>
                        </Tr>
                      ))}
                    </tbody>
                  </Table>
                ) : (
                  <EmptyState compact title="7 kunda callback yo'q" />
                )}
                <div className="mt-3 flex gap-3 text-xs">
                  <Link className="text-[var(--color-brand)] hover:underline" to={`/provider-transactions?provider=${p.provider}`}>Tranzaksiyalar →</Link>
                  <Link className="text-[var(--color-brand)] hover:underline" to={`/provider-transactions?kind=webhooks&provider=${p.provider}`}>Callback'lar →</Link>
                  <Link className="text-[var(--color-brand)] hover:underline" to={`/payments?provider=${p.provider}&status=PENDING`}>Kutilayotgan to'lovlar →</Link>
                </div>
              </Section>
            ))}
          </div>
          <Section title="To'lov sozlamalari" className="mt-4" description="Faqat ko'rish — o'zgartirish server muhit o'zgaruvchilari orqali">
            <DetailList
              items={[
                { label: "Payme fiskal (IKPU)", value: data.settings.payme_fiscal_configured ? "sozlangan" : "sozlanmagan" },
                { label: "To'lov sessiyasi muddati", value: `${Math.round(data.settings.payment_session_ttl_seconds / 60)} daqiqa` },
                { label: "Kutilayotgan to'lov ogohlantirishi", value: `${data.settings.pending_alert_minutes} daqiqa` },
                { label: "Minimal summa", value: formatMoney(data.settings.min_amount_tiyin) },
                { label: "Maksimal summa", value: formatMoney(data.settings.max_amount_tiyin) },
                { label: "Tekshirildi", value: formatDateTime(data.checked_at) },
              ]}
            />
          </Section>
        </>
      )}
    </>
  );
}

interface ProviderTxDetail {
  id: number;
  provider: string;
  provider_event_id: string;
  provider_reference: string | null;
  status: string;
  provider_state: number | null;
  cancel_reason: number | null;
  amount_tiyin: number;
  received_at: string | null;
  performed_at: string | null;
  cancelled_at: string | null;
  payment_public_id: string;
  payment_status: string;
  raw_payload: Record<string, unknown>;
  fiscal_data: Record<string, unknown>;
}

/** Tranzaksiya tafsiloti — niqoblangan xom so'rov bilan. */
export function ProviderTxDrawer({ id, onClose }: { id: number | null; onClose: () => void }) {
  const { data, initialLoading, error, reload } = useApi<ProviderTxDetail>(id ? `/admin/payments/provider-events/transactions/${id}/` : null);
  return (
    <DetailDrawer
      open={id !== null}
      onClose={onClose}
      title={data ? `${data.provider} · ${data.provider_event_id}` : "Tranzaksiya"}
      subtitle="Maxfiy maydonlar (imzo, token, kalit, karta) *** bilan niqoblangan"
      loading={initialLoading}
      error={error}
      onRetry={reload}
      footer={data ? <ButtonLink to={`/payments/${data.payment_public_id}`} size="sm">To'lovni ochish →</ButtonLink> : undefined}
    >
      {data ? (
        <div className="space-y-4">
          <DetailList
            items={[
              { label: "Holat", value: <StatusBadge value={data.status} /> },
              { label: "Provayder holati", value: data.provider_state ?? "—" },
              { label: "Summa", value: <MoneyCell tiyin={data.amount_tiyin} currency /> },
              { label: "To'lov holati", value: <StatusBadge value={data.payment_status} /> },
              { label: "Havola", value: data.provider_reference ?? "—" },
              { label: "Qabul qilindi", value: formatDateTime(data.received_at) },
              { label: "Bajarildi", value: formatDateTime(data.performed_at) },
              { label: "Bekor qilindi", value: data.cancelled_at ? `${formatDateTime(data.cancelled_at)} (sabab ${data.cancel_reason ?? "—"})` : "—" },
            ]}
          />
          <div>
            <p className="mb-1 text-[11px] font-semibold uppercase tracking-[0.04em] text-[var(--color-ink-muted)]">Xom so'rov</p>
            <JsonBlock value={data.raw_payload} />
          </div>
          {Object.keys(data.fiscal_data).length ? (
            <div>
              <p className="mb-1 text-[11px] font-semibold uppercase tracking-[0.04em] text-[var(--color-ink-muted)]">Fiskal ma'lumot</p>
              <JsonBlock value={data.fiscal_data} />
            </div>
          ) : null}
        </div>
      ) : null}
    </DetailDrawer>
  );
}

// ================================================================ texnik xizmat
export function MaintenancePage() {
  const { data, initialLoading, error, reload } = useApi<Maintenance>("/admin/maintenance/", { refreshMs: 60_000 });
  const [backupOpen, setBackupOpen] = useState(false);
  const backupAgeHours = data?.latest_backup_at ? (Date.now() - new Date(data.latest_backup_at).getTime()) / 3_600_000 : null;
  return (
    <>
      <PageHeader
        title="Zaxira va texnik xizmat"
        description="Baza hajmi, zaxira nusxalari, fon servislari va texnik jurnal."
        actions={data?.can_trigger_backup ? <Button icon="download" onClick={() => setBackupOpen(true)}>Hozir zaxira olish</Button> : null}
      />
      {error ? (
        <Card><ApiErrorState error={error} title="Ma'lumot yuklanmadi" onRetry={reload} /></Card>
      ) : initialLoading || !data ? (
        <Skeleton className="h-64" />
      ) : (
        <div className="grid gap-4">
          {backupAgeHours === null ? (
            <InlineAlert tone="danger" title="Zaxira topilmadi">BACKUP_DIR sozlanmagan yoki unda nusxa yo'q.</InlineAlert>
          ) : backupAgeHours > 26 ? (
            <InlineAlert tone="warning" title="Oxirgi zaxira eskirgan">Oxirgi nusxa {formatAgo(data.latest_backup_at)} olingan — kunlik taymerni tekshiring.</InlineAlert>
          ) : null}
          <StatGrid
            columns={4}
            items={[
              { label: "Baza hajmi", value: formatBytes(data.database.size_bytes), hint: `WAL ${formatBytes(data.database.wal_bytes)}` },
              { label: "Kesh yozuvlari", value: data.cache.entries ?? "—", hint: `${data.cache.backend}${data.cache.max_entries ? ` · maks ${data.cache.max_entries}` : ""}` },
              { label: "Oxirgi zaxira", value: formatAgo(data.latest_backup_at), tone: backupAgeHours !== null && backupAgeHours <= 26 ? "positive" : "negative" },
              { label: "Saqlash muddati", value: `${data.retention_days} kun`, hint: data.offsite_enabled ? "offsite nusxa yoqilgan" : "offsite nusxa o'chirilgan" },
            ]}
          />
          <div className="grid gap-4 xl:grid-cols-2">
            <Section title="Fon servislari" description="systemd holati (faqat ko'rish)" bodyClassName="p-0">
              <Table>
                <thead><tr><Th>Servis</Th><Th>Holat</Th><Th>Qachondan</Th></tr></thead>
                <tbody>
                  {data.services.map((s) => (
                    <Tr key={s.unit}>
                      <Td className="font-mono text-[12px]">{s.unit}</Td>
                      <Td>
                        {s.active === null ? <span className="text-xs text-[var(--color-ink-muted)]">aniqlanmadi</span> : (
                          <Badge value={s.active} label={`${s.active}${s.sub ? ` / ${s.sub}` : ""}`} tone={s.active === "active" ? "success" : s.active === "failed" ? "danger" : "warning"} />
                        )}
                      </Td>
                      <Td className="text-xs">{s.since || "—"}</Td>
                    </Tr>
                  ))}
                </tbody>
              </Table>
            </Section>
            <Section title="Zaxira nusxalari" description="Oxirgi 10 ta" bodyClassName="p-0">
              {!data.backups.length ? <EmptyState compact title="Nusxa yo'q" /> : (
                <Table>
                  <thead><tr><Th>Fayl</Th><Th align="right">Hajm</Th><Th>SHA-256</Th></tr></thead>
                  <tbody>
                    {data.backups.map((b) => (
                      <Tr key={b.name}>
                        <Td className="font-mono text-[12px]">{b.name}</Td>
                        <Td align="right" className="num text-xs">{formatBytes(b.size_bytes)}</Td>
                        <Td>{b.checksum_file ? <Badge value="ok" label="bor" tone="success" /> : <Badge value="no" label="yo'q" tone="warning" />}</Td>
                      </Tr>
                    ))}
                  </tbody>
                </Table>
              )}
            </Section>
          </div>
          <MaintenanceNotes notes={data.notes} canWrite={data.can_trigger_backup} onAdded={reload} />
        </div>
      )}
      {backupOpen ? <BackupModal onClose={() => setBackupOpen(false)} onDone={() => { setBackupOpen(false); reload(); }} /> : null}
    </>
  );
}

function BackupModal({ onClose, onDone }: { onClose: () => void; onDone: () => void }) {
  const toast = useToast();
  const [reason, setReason] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  async function submit(e: FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      const result = await api.post<{ result: string }>("/admin/maintenance/backup/", { reason: reason.trim() });
      toast.success(result.result || "Zaxira yaratildi");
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
      title="Qo'lda zaxira olish"
      description="Kunlik taymer bilan bir xil buyruq (butunlik tekshiruvi, saqlash muddati, offsite). 10 daqiqada bir martadan ko'p emas."
      footer={
        <>
          <Button variant="secondary" onClick={onClose}>Bekor qilish</Button>
          <Button type="submit" form="backup-form" loading={busy} disabled={reason.trim().length < 3}>Zaxira olish</Button>
        </>
      }
    >
      <form id="backup-form" onSubmit={submit} className="space-y-4">
        <Field label="Sabab" required hint="Masalan: migratsiyadan oldin"><Input value={reason} onChange={(e) => setReason(e.target.value)} maxLength={200} autoFocus /></Field>
        {error ? <InlineAlert tone="danger">{error}</InlineAlert> : null}
      </form>
    </Modal>
  );
}

function MaintenanceNotes({ notes, canWrite, onAdded }: { notes: Maintenance["notes"]; canWrite: boolean; onAdded: () => void }) {
  const toast = useToast();
  const [body, setBody] = useState("");
  const [category, setCategory] = useState("GENERAL");
  const [busy, setBusy] = useState(false);
  async function add(e: FormEvent) {
    e.preventDefault();
    setBusy(true);
    try {
      await api.post("/admin/maintenance/notes/", { body: body.trim(), category });
      setBody("");
      toast.success("Izoh qo'shildi");
      onAdded();
    } catch (caught) {
      toast.error(errorText(caught));
    } finally {
      setBusy(false);
    }
  }
  return (
    <Section title="Texnik jurnal" description="Faqat qo'shiladi — tahrirlanmaydi va o'chirilmaydi">
      {canWrite ? (
        <form onSubmit={add} className="mb-4 grid gap-2 sm:grid-cols-[10rem_1fr_auto] sm:items-start">
          <Select aria-label="Tur" value={category} onChange={(e) => setCategory(e.target.value)}>
            <option value="GENERAL">Umumiy</option>
            <option value="DEPLOY">Deploy</option>
            <option value="INCIDENT">Hodisa</option>
            <option value="BACKUP">Zaxira</option>
          </Select>
          <Textarea rows={2} aria-label="Izoh" placeholder="Nima qilindi va nima uchun" value={body} onChange={(e) => setBody(e.target.value)} maxLength={2000} />
          <Button type="submit" loading={busy} disabled={body.trim().length < 3}>Qo'shish</Button>
        </form>
      ) : null}
      {!notes.length ? <EmptyState compact title="Yozuv yo'q" /> : (
        <ul className="divide-y divide-[var(--color-line-soft)]">
          {notes.map((n) => (
            <li key={n.id} className="py-2.5 text-[13px]">
              <p className="flex flex-wrap items-center gap-2 text-xs text-[var(--color-ink-muted)]">
                <Badge value={n.category} label={n.category} tone="neutral" />
                <span>{n.author}</span>
                <span className="num">{formatDateTime(n.created_at)}</span>
              </p>
              <p className="mt-1 whitespace-pre-line">{n.body}</p>
            </li>
          ))}
        </ul>
      )}
    </Section>
  );
}

// ================================================================ kalendar istisnolari
const KIND_LABEL: Record<string, string> = {
  NO_CHARGE: "Hisoblanmaydi",
  MARKET_CLOSED: "Bozor yopiq",
  ALTERNATE_RATE: "Boshqa stavka",
};

export function CalendarExceptionsPage() {
  const toast = useToast();
  const { can } = useAuth();
  const [market, setMarket] = useState("");
  const [upcoming, setUpcoming] = useState(true);
  const [page, setPage] = useState(1);
  const [creating, setCreating] = useState(false);
  const [removing, setRemoving] = useState<CalendarExceptionRow | null>(null);
  const { data, initialLoading, error, reload } = useApi<Paginated<CalendarExceptionRow>>(
    `/admin/billing/calendar-exceptions/${qs({ market, upcoming: upcoming ? 1 : "", page })}`,
  );
  return (
    <>
      <PageHeader
        title="Hisoblash kalendari"
        description="Bayram, bozor yopilishi yoki maxsus stavka kunlari. Istisno faqat hali hisoblanmagan kunlarga qo'shiladi — o'tgan hisoblanmalar o'zgarmaydi."
        actions={can("billing.rate_manage") ? <Button icon="plus" onClick={() => setCreating(true)}>Istisno qo'shish</Button> : null}
      />
      <Card padded={false}>
        <FilterBar resultCount={data?.count ?? null}>
          <MarketSelect className="w-48" value={market} onChange={(v) => { setMarket(v); setPage(1); }} />
          <Switch checked={upcoming} onChange={(v) => { setUpcoming(v); setPage(1); }} label="Faqat kelgusi kunlar" />
        </FilterBar>
        {error ? (
          <ApiErrorState error={error} title="Kalendar yuklanmadi" onRetry={reload} />
        ) : initialLoading ? (
          <TableSkeleton />
        ) : !data?.results.length ? (
          <EmptyState title="Istisno yo'q" description={upcoming ? "Kelgusi kunlar uchun istisno qo'shilmagan." : "Hali istisno kiritilmagan."} />
        ) : (
          <>
            <Table>
              <thead><tr><Th>Sana</Th><Th>Bozor</Th><Th>Tur</Th><Th align="right">Stavka</Th><Th>Sabab</Th><Th>Kim</Th><Th align="right" /></tr></thead>
              <tbody>
                {data.results.map((row) => (
                  <Tr key={row.id}>
                    <Td className="num font-medium">{formatDate(row.date)}</Td>
                    <Td>{row.market}</Td>
                    <Td><Badge value={row.kind} label={KIND_LABEL[row.kind] ?? row.kind} tone={row.kind === "ALTERNATE_RATE" ? "info" : "warning"} /></Td>
                    <Td align="right">{row.alternate_rate_tiyin === null ? "—" : <MoneyCell tiyin={row.alternate_rate_tiyin} />}</Td>
                    <Td className="text-xs">{row.reason}</Td>
                    <Td className="text-xs">{row.created_by ?? "—"}</Td>
                    <Td align="right">
                      <PermissionGate permission="billing.rate_manage">
                        {row.removable ? <Button size="sm" variant="ghost" onClick={() => setRemoving(row)}>Olib tashlash</Button> : <span className="text-xs text-[var(--color-ink-muted)]">hisoblangan</span>}
                      </PermissionGate>
                    </Td>
                  </Tr>
                ))}
              </tbody>
            </Table>
            <Pagination count={data.count} page={page} pageSize={25} onChange={setPage} />
          </>
        )}
      </Card>
      {creating ? <CalendarCreateModal onClose={() => setCreating(false)} onDone={() => { setCreating(false); toast.success("Istisno qo'shildi"); reload(); }} /> : null}
      {removing ? <CalendarRemoveModal row={removing} onClose={() => setRemoving(null)} onDone={() => { setRemoving(null); toast.success("Istisno olib tashlandi"); reload(); }} /> : null}
    </>
  );
}

function tomorrowIso(): string {
  const d = new Date(`${todayIso()}T00:00:00`);
  d.setDate(d.getDate() + 1);
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
}

function CalendarCreateModal({ onClose, onDone }: { onClose: () => void; onDone: () => void }) {
  const [market, setMarket] = useState("");
  const [date, setDate] = useState(tomorrowIso());
  const [kind, setKind] = useState("MARKET_CLOSED");
  const [rate, setRate] = useState("");
  const [reason, setReason] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const rateTiyin = kind === "ALTERNATE_RATE" ? uzsToTiyin(rate) : null;
  const ready = market && date && reason.trim().length >= 3 && (kind !== "ALTERNATE_RATE" || (rateTiyin !== null && rateTiyin > 0));
  async function submit(e: FormEvent) {
    e.preventDefault();
    if (!ready) return;
    setBusy(true);
    setError(null);
    try {
      await api.post("/admin/billing/calendar-exceptions/", { market_id: Number(market), date, kind, alternate_rate_tiyin: rateTiyin, reason: reason.trim() });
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
      title="Kalendar istisnosi"
      description="Tanlangan kunda bozordagi barcha faol shartnomalar uchun hisoblash qoidasi o'zgaradi."
      footer={
        <>
          <Button variant="secondary" onClick={onClose}>Bekor qilish</Button>
          <Button type="submit" form="calendar-form" loading={busy} disabled={!ready}>Saqlash</Button>
        </>
      }
    >
      <form id="calendar-form" onSubmit={submit} className="space-y-4">
        <Field label="Bozor" required><MarketSelect value={market} onChange={setMarket} allLabel="Tanlang" /></Field>
        <div className="grid gap-4 sm:grid-cols-2">
          <Field label="Sana" required hint="Faqat kelajak kun"><Input type="date" min={tomorrowIso()} value={date} onChange={(e) => setDate(e.target.value)} /></Field>
          <Field label="Tur">
            <Select value={kind} onChange={(e) => setKind(e.target.value)}>
              {Object.entries(KIND_LABEL).map(([value, label]) => <option key={value} value={value}>{label}</option>)}
            </Select>
          </Field>
        </div>
        {kind === "ALTERNATE_RATE" ? (
          <Field label="Shu kungi kunlik stavka (so'm)" required><Input inputMode="decimal" value={rate} onChange={(e) => setRate(e.target.value)} /></Field>
        ) : null}
        <Field label="Sabab" required><Input value={reason} onChange={(e) => setReason(e.target.value)} maxLength={200} placeholder="Masalan: Navro'z bayrami" /></Field>
        {error ? <InlineAlert tone="danger">{error}</InlineAlert> : null}
      </form>
    </Modal>
  );
}

function CalendarRemoveModal({ row, onClose, onDone }: { row: CalendarExceptionRow; onClose: () => void; onDone: () => void }) {
  const [reason, setReason] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  async function submit(e: FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      await api.post(`/admin/billing/calendar-exceptions/${row.id}/remove/`, { reason: reason.trim() });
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
      title={`${formatDate(row.date)} istisnosini olib tashlash`}
      description={`${row.market}: ${KIND_LABEL[row.kind] ?? row.kind}. Bu kun oddiy qoidalar bo'yicha hisoblanadi. Amal auditga yoziladi.`}
      footer={
        <>
          <Button variant="secondary" onClick={onClose}>Yopish</Button>
          <Button type="submit" form="calendar-remove" variant="danger" loading={busy} disabled={reason.trim().length < 3}>Olib tashlash</Button>
        </>
      }
    >
      <form id="calendar-remove" onSubmit={submit} className="space-y-4">
        <Field label="Sabab" required><Input value={reason} onChange={(e) => setReason(e.target.value)} maxLength={200} autoFocus /></Field>
        {error ? <InlineAlert tone="danger">{error}</InlineAlert> : null}
      </form>
    </Modal>
  );
}
