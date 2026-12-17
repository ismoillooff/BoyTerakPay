import { useState } from "react";
import { Link, useNavigate } from "react-router-dom";

import { ApiErrorState } from "@/components/ApiErrorState";
import { MoneyCell } from "@/components/MoneyCell";
import { useToast } from "@/components/Toast";
import {
  Badge,
  Button,
  Card,
  Checkbox,
  EmptyState,
  Field,
  InlineAlert,
  KeyValueGrid,
  MetricCard,
  Modal,
  PageHeader,
  Pagination,
  Section,
  Segmented,
  Skeleton,
  Table,
  Td,
  Textarea,
  Th,
  Tr,
} from "@/components/ui";
import { BASE, ListState, errorText } from "@/features/kassir/shared";
import type { DayCloseRecord, DaySummary, KassirNotification, KassirProfile, Page } from "@/features/kassir/types";
import { api, qs } from "@/lib/api";
import { formatAgo, formatDateTime } from "@/lib/format";
import { formatMoney, formatUzs } from "@/lib/money";
import { useApi } from "@/lib/useApi";

// ================================================================ kunlik hisobot
export function KassirDayClosePage() {
  const toast = useToast();
  const state = useApi<{ summary: DaySummary; closed: DayCloseRecord | null; history: DayCloseRecord[] }>(`${BASE}/day-close/`);
  const [confirming, setConfirming] = useState(false);
  const [ack, setAck] = useState(false);
  const [note, setNote] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  if (state.error) return <Section title="Kunlik hisobot"><ApiErrorState error={state.error} onRetry={state.reload} /></Section>;
  const s = state.data?.summary;
  const closed = state.data?.closed;
  const hasOpen = Boolean(s && (s.pending_count || s.disputed_count));

  async function close() {
    setBusy(true);
    setError(null);
    try {
      await api.post(`${BASE}/day-close/`, { acknowledge_open: ack, note: note.trim() });
      toast.success("Kun yopildi. Hisobot saqlandi.");
      setConfirming(false);
      state.reload();
    } catch (caught) {
      setError(errorText(caught));
    } finally {
      setBusy(false);
    }
  }

  return (
    <>
      <PageHeader
        title="Kunlik hisobot"
        description={s ? `${s.market.name} · ${s.business_date.split("-").reverse().join(".")}` : "Yuklanmoqda…"}
        actions={closed ? <Badge value="CLOSED" tone="success" label={`Yopilgan: ${formatDateTime(closed.closed_at)}`} /> : (
          <Button size="md" icon="check" onClick={() => { setAck(false); setConfirming(true); }} disabled={!s}>Kunni yopish</Button>
        )}
      />
      {s && s.pending_count ? (
        <InlineAlert tone="warning" className="mb-3" title={`${s.pending_count} ta topshiriq hali qabul qilinmagan (${formatMoney(s.pending_tiyin)})`}>
          Kunni yopishdan oldin ularni <Link to="/kassir/handovers?status=PENDING" className="font-medium text-[var(--color-brand)] hover:underline">ko'rib chiqing</Link>.
        </InlineAlert>
      ) : null}
      {s && s.disputed_count ? (
        <InlineAlert tone="danger" className="mb-3" title={`${s.disputed_count} ta nizoli topshiriq (${formatMoney(s.disputed_tiyin)})`}>
          Administrator qarori kutilmoqda. <Link to="/kassir/disputes" className="font-medium text-[var(--color-brand)] hover:underline">Nizolar</Link>
        </InlineAlert>
      ) : null}

      <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 xl:grid-cols-3">
        <MetricCard label="Bugun qabul qilindi" icon="check" tone="positive" loading={state.initialLoading}
          value={s ? formatUzs(s.received_tiyin) : "—"} unit="so'm" hint={s ? `siz: ${formatUzs(s.received_by_me_tiyin)} so'm` : undefined} />
        <MetricCard label="Topshirishlar soni" icon="handover" loading={state.initialLoading}
          value={s ? s.received_count : "—"} hint={s ? `siz: ${s.received_by_me_count} ta` : undefined} />
        <MetricCard label="Bankka topshirildi" icon="wallet" tone="online" loading={state.initialLoading}
          value={s ? formatUzs(s.deposited_tiyin) : "—"} unit="so'm" />
        <MetricCard label="Kutilayotgan" icon="clock" tone={s?.pending_count ? "warning" : "muted"} loading={state.initialLoading}
          value={s ? s.pending_count : "—"} />
        <MetricCard label="Nizoli" icon="dispute" tone={s?.disputed_count ? "negative" : "muted"} loading={state.initialLoading}
          value={s ? s.disputed_count : "—"} />
        <MetricCard label="Kun oxiridagi kassa qoldig'i" icon="cashbox" tone="cash" loading={state.initialLoading}
          value={s ? formatUzs(s.ending_balance_tiyin) : "—"} unit="so'm" />
      </div>

      <Section title="Yopilgan kunlar" className="mt-4" bodyClassName="p-0">
        {!state.data ? <div className="p-4"><Skeleton className="h-24" /></div> : !state.data.history.length ? (
          <EmptyState compact title="Hali kun yopilmagan" />
        ) : (
          <Table>
            <thead>
              <tr><Th>Sana</Th><Th align="right">Qabul</Th><Th align="right">Bankka</Th><Th align="right">Qoldiq</Th><Th>Ochiq ishlar</Th><Th>Yopilgan</Th></tr>
            </thead>
            <tbody>
              {state.data.history.map((r) => (
                <Tr key={r.public_id}>
                  <Td className="num font-medium">{r.business_date.split("-").reverse().join(".")}</Td>
                  <Td align="right"><MoneyCell tiyin={r.received_tiyin} /></Td>
                  <Td align="right"><MoneyCell tiyin={r.deposited_tiyin} zeroDash /></Td>
                  <Td align="right"><MoneyCell tiyin={r.ending_balance_tiyin} className="font-semibold" /></Td>
                  <Td>{r.acknowledged_open ? <Badge value="OPEN" tone="warning" label={`${r.pending_count} kutilmoqda · ${r.disputed_count} nizo`} /> : <Badge value="CLEAR" tone="success" label="Yo'q" />}</Td>
                  <Td className="num text-caption">{formatDateTime(r.closed_at)}</Td>
                </Tr>
              ))}
            </tbody>
          </Table>
        )}
      </Section>

      {confirming && s ? (
        <Modal
          open
          onClose={busy ? () => undefined : () => setConfirming(false)}
          title="Kunni yopish"
          description="Hozirgi raqamlar hisobot sifatida saqlanadi va keyin o'zgartirilmaydi."
          footer={
            <>
              <Button variant="secondary" size="md" onClick={() => setConfirming(false)} disabled={busy}>Bekor qilish</Button>
              <Button size="md" icon="check" loading={busy} disabled={hasOpen && !ack} onClick={close}>Kunni yopish</Button>
            </>
          }
        >
          <KeyValueGrid items={[
            { label: "Qabul qilindi", value: `${formatMoney(s.received_tiyin)} · ${s.received_count} ta`, numeric: true },
            { label: "Bankka topshirildi", value: formatMoney(s.deposited_tiyin), numeric: true },
            { label: "Kassa qoldig'i", value: formatMoney(s.ending_balance_tiyin), numeric: true },
          ]} />
          {hasOpen ? (
            <div className="mt-4 space-y-3">
              <InlineAlert tone="warning">
                Ochiq ishlar bor: {s.pending_count} ta kutilmoqda, {s.disputed_count} ta nizoli. Ular keyingi kunga o'tadi.
              </InlineAlert>
              <Checkbox label="Ochiq topshiriqlarni ko'rib chiqdim" checked={ack} onChange={(e) => setAck(e.target.checked)} />
            </div>
          ) : null}
          <div className="mt-4">
            <Field label="Izoh" hint="Ixtiyoriy">
              <Textarea value={note} onChange={(e) => setNote(e.target.value)} maxLength={300} rows={2} />
            </Field>
          </div>
          {error ? <InlineAlert tone="danger" className="mt-3">{error}</InlineAlert> : null}
        </Modal>
      ) : null}
    </>
  );
}

// ================================================================ bildirishnomalar
export function KassirNotificationsPage() {
  const toast = useToast();
  const navigate = useNavigate();
  const [filter, setFilter] = useState<"all" | "unread">("all");
  const [page, setPage] = useState(1);
  const list = useApi<Page<KassirNotification> & { unread_count: number }>(`${BASE}/notifications/${qs({ unread: filter === "unread" ? 1 : "", page })}`);
  const rows = list.data?.results ?? [];

  async function open(n: KassirNotification) {
    if (!n.read_at) {
      await api.post(`${BASE}/notifications/${n.public_id}/read/`).catch(() => undefined);
      list.reload();
    }
    const id = n.link && typeof n.link.public_id === "string" ? n.link.public_id : null;
    if (n.link?.screen === "handover" && id) navigate(`/kassir/handovers/${id}`);
  }

  async function readAll() {
    try {
      await api.post(`${BASE}/notifications/read-all/`);
      toast.success("Barcha xabarlar o'qildi.");
      list.reload();
    } catch (caught) {
      toast.error(errorText(caught));
    }
  }

  return (
    <>
      <PageHeader
        title="Bildirishnomalar"
        description="Yangi topshiriqlar, nizo javoblari, kun yopish eslatmalari va tizim xabarlari."
        actions={list.data?.unread_count ? <Button variant="secondary" size="md" icon="check" onClick={readAll}>Barchasini o'qildi deb belgilash</Button> : undefined}
      />
      <Card padded={false}>
        <div className="border-b border-[var(--color-line)] px-4 py-3">
          <Segmented label="Filtr" value={filter} onChange={(v) => { setFilter(v); setPage(1); }}
            options={[{ value: "all", label: "Barchasi" }, { value: "unread", label: `O'qilmagan${list.data?.unread_count ? ` (${list.data.unread_count})` : ""}` }]} />
        </div>
        <ListState error={list.error} loading={list.initialLoading} empty={!rows.length} onRetry={list.reload}
          emptyTitle={filter === "unread" ? "O'qilmagan xabar yo'q" : "Xabar yo'q"}>
          <ul className="divide-y divide-[var(--color-line-soft)]">
            {rows.map((n) => (
              <li key={n.public_id}>
                <button type="button" onClick={() => open(n)} className="flex w-full items-start gap-3 px-4 py-3 text-left hover:bg-[var(--color-surface-muted)]">
                  <span className={`mt-1.5 h-2 w-2 shrink-0 rounded-full ${n.read_at ? "bg-transparent" : "bg-[var(--color-brand)]"}`} aria-hidden="true" />
                  <span className="min-w-0 flex-1">
                    <span className={`block text-body ${n.read_at ? "" : "font-semibold"}`}>{n.title}{n.read_at ? null : <span className="sr-only"> (o'qilmagan)</span>}</span>
                    {n.body ? <span className="block text-label text-[var(--color-ink-soft)]">{n.body}</span> : null}
                    <span className="num mt-0.5 block text-caption text-[var(--color-ink-muted)]">{formatDateTime(n.created_at)}</span>
                  </span>
                </button>
              </li>
            ))}
          </ul>
          <Pagination count={list.data?.count ?? 0} page={page} pageSize={25} onChange={setPage} />
        </ListState>
      </Card>
    </>
  );
}

// ================================================================ profil
const ROLE_LABEL: Record<string, string> = { CASHIER: "Kassir" };

export function KassirProfilePage() {
  const profile = useApi<KassirProfile>(`${BASE}/profile/`);
  if (profile.error) return <Section title="Profil"><ApiErrorState error={profile.error} onRetry={profile.reload} /></Section>;
  const p = profile.data;
  if (!p) return <div className="space-y-3"><Skeleton className="h-32" /><Skeleton className="h-40" /></div>;
  return (
    <>
      <PageHeader title={p.full_name} description="Hisobingiz, qamrovingiz va faol kirish sessiyalari" />
      <div className="grid gap-4 lg:grid-cols-2">
        <Section title="Hisob">
          <KeyValueGrid items={[
            { label: "F.I.Sh.", value: p.full_name },
            { label: "Telefon", value: p.phone, numeric: true },
            { label: "Holat", value: <Badge value={p.status} /> },
            { label: "Telegram", value: p.telegram_linked ? <Badge value="LINKED" /> : <Badge value="UNLINKED" /> },
            { label: "Rol", value: p.roles.map((r) => ROLE_LABEL[r] ?? r).join(", ") },
            { label: "Oxirgi faollik", value: formatAgo(p.last_activity_at) },
          ]} />
        </Section>
        <Section title="Qamrov (bozorlar)">
          {p.markets.length ? (
            <KeyValueGrid items={p.markets.map((m) => ({ label: m.code, value: m.name, hint: m.organization_name }))} />
          ) : <EmptyState compact title="Bozor biriktirilmagan" description="Administratorga murojaat qiling." />}
        </Section>
      </div>
      <Section title="Faol sessiyalar" className="mt-4" bodyClassName="p-0">
        {!p.sessions.length ? <EmptyState compact title="Faol sessiya yo'q" /> : (
          <Table>
            <thead><tr><Th>Kirilgan</Th><Th>Oxirgi foydalanish</Th><Th>IP</Th><Th>Qurilma</Th><Th>Tugaydi</Th></tr></thead>
            <tbody>
              {p.sessions.map((s, i) => (
                <Tr key={i}>
                  <Td className="num text-caption">{formatDateTime(s.created_at)}</Td>
                  <Td className="text-caption">{formatAgo(s.last_used_at)}</Td>
                  <Td className="num font-mono text-caption">{s.ip_address ?? "—"}</Td>
                  <Td className="max-w-[18rem] truncate text-caption">{s.user_agent || "—"}</Td>
                  <Td className="num text-caption">{formatDateTime(s.expires_at)}</Td>
                </Tr>
              ))}
            </tbody>
          </Table>
        )}
      </Section>
    </>
  );
}
