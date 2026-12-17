/**
 * Savdo joylari, shartnomalar, shartnoma 360° va tariflar.
 *
 * Moliyaviy tamoyil shu yerda eng muhim: shartnoma stavkasi va pauzasi
 * FAQAT oxirgi hisoblangan kundan KEYINGI kunlarga ta'sir qiladi. Backend
 * `first_changeable_date` ni qaytaradi — forma undan oldingi sanani
 * taklif ham qilmaydi (backend baribir rad etadi).
 */

import { useState, type FormEvent } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";

import { ApiErrorState } from "@/components/ApiErrorState";
import { EntityHeader } from "@/components/EntityHeader";
import { MarketSelect, SectorSelect } from "@/components/LookupSelect";
import { MoneyCell } from "@/components/MoneyCell";
import { PermissionGate } from "@/components/PermissionGate";
import { StatGrid } from "@/components/StatGrid";
import { StatusBadge } from "@/components/StatusBadge";
import { useToast } from "@/components/Toast";
import {
  Button,
  Card,
  EmptyState,
  Field,
  InlineAlert,
  Input,
  Modal,
  PageHeader,
  Pagination,
  SearchInput,
  Section,
  Segmented,
  Select,
  Table,
  TableSkeleton,
  Tabs,
  Td,
  Textarea,
  Th,
  Timeline,
  Toolbar,
  Tr,
} from "@/components/ui";
import { useAuth } from "@/features/auth/AuthProvider";
import { DebtTracePanel, PaymentCalendar } from "@/features/finance/DebtTrace";
import { BulkRateModal } from "@/features/structure/BulkRateModal";
import { ApiError, api, qs } from "@/lib/api";
import { useUrlParam } from "@/lib/filters";
import { useLookups } from "@/lib/lookups";
import { formatDate, formatPhone } from "@/lib/format";
import { formatMoney, formatUzs, uzsToTiyin } from "@/lib/money";
import type { ContractDetail, ContractRow, MarketPlaceRow, Paginated, RateRow } from "@/lib/types";
import { useApi } from "@/lib/useApi";

const PAGE_SIZE = 25;

function errorText(caught: unknown): string {
  return caught instanceof ApiError ? (caught.kind === "validation" ? caught.message : caught.friendlyMessage) : "Amal bajarilmadi.";
}

const RATE_SOURCE: Record<string, string> = {
  CONTRACT_BASE: "shartnoma bazasi",
  RATE_PERIOD: "stavka davri",
  CALENDAR_EXCEPTION: "kalendar istisnosi",
};

// ================================================================ savdo joylari
export function PlacesPage() {
  const [search, setSearch] = useUrlParam("search");
  const [status, setStatus] = useUrlParam("status");
  const [market, setMarket] = useUrlParam("market");
  const [sector, setSector] = useUrlParam("sector");
  const [page, setPage] = useUrlParam("page", "1");
  const [editing, setEditing] = useState<MarketPlaceRow | "new" | null>(null);

  const { data, initialLoading, error, reload } = useApi<Paginated<MarketPlaceRow>>(
    `/admin/market-places/${qs({ search, status, market, sector, page })}`,
  );

  return (
    <>
      <PageHeader
        title="Savdo joylari"
        description="Fizik joylar va ularning joriy ijarachilari. «Band» holatini shartnoma belgilaydi — qo'lda o'zgartirilmaydi."
        actions={
          <PermissionGate permission="structure.manage">
            <Button icon="plus" onClick={() => setEditing("new")}>Joy qo'shish</Button>
          </PermissionGate>
        }
      />
      <Card padded={false}>
        <Toolbar>
          <SearchInput className="min-w-[12rem] flex-1" placeholder="Kod: A-024" aria-label="Qidirish" value={search} onChange={(e) => setSearch(e.target.value)} />
          <MarketSelect className="w-44" value={market} onChange={(value) => { setMarket(value); setSector(""); }} />
          <SectorSelect className="w-44" marketId={market} value={sector} onChange={setSector} />
          <Segmented
            label="Holat"
            value={status || "all"}
            onChange={(value) => setStatus(value === "all" ? "" : value)}
            options={[{ value: "all", label: "Barchasi" }, { value: "OCCUPIED", label: "Band" }, { value: "AVAILABLE", label: "Bo'sh" }, { value: "CLOSED", label: "Yopiq" }]}
          />
        </Toolbar>
        {error ? (
          <ApiErrorState error={error} title="Savdo joylari yuklanmadi" onRetry={reload} />
        ) : initialLoading ? (
          <TableSkeleton />
        ) : !data?.results.length ? (
          <EmptyState title="Savdo joyi topilmadi" description="Filtrni o'zgartiring yoki yangi joy qo'shing." />
        ) : (
          <>
            <Table sticky>
              <thead>
                <tr><Th>Kod</Th><Th>Bozor / sektor</Th><Th>Holat</Th><Th>Ijarachi</Th><Th align="right">Kunlik tarif</Th><Th align="right">Aylanish</Th><Th>Tavsif</Th><Th align="right" /></tr>
              </thead>
              <tbody>
                {data.results.map((place) => (
                  <Tr key={place.id}>
                    <Td className="num font-medium">{place.code}</Td>
                    <Td className="text-xs">{place.market_name} · {place.sector_code}</Td>
                    <Td><StatusBadge value={place.status} /></Td>
                    <Td>{place.tenant_name ?? <span className="text-[var(--color-ink-muted)]">—</span>}</Td>
                    <Td align="right"><MoneyCell tiyin={place.daily_rate_tiyin} /></Td>
                    <Td align="right" className="num text-xs">{place.collection_order}</Td>
                    <Td className="max-w-[16rem] truncate text-xs text-[var(--color-ink-soft)]">{place.description || "—"}</Td>
                    <Td align="right">
                      <PermissionGate permission="structure.manage">
                        <Button size="xs" variant="ghost" onClick={() => setEditing(place)}>Tahrirlash</Button>
                      </PermissionGate>
                    </Td>
                  </Tr>
                ))}
              </tbody>
            </Table>
            <Pagination count={data.count} page={Number(page) || 1} pageSize={PAGE_SIZE} onChange={(next) => setPage(String(next))} />
          </>
        )}
      </Card>
      {editing ? <PlaceForm place={editing === "new" ? null : editing} initialSector={sector} onClose={() => setEditing(null)} onSaved={() => { setEditing(null); reload(); }} /> : null}
    </>
  );
}

function PlaceForm({ place, initialSector, onClose, onSaved }: { place: MarketPlaceRow | null; initialSector: string; onClose: () => void; onSaved: () => void }) {
  const toast = useToast();
  const { lookups } = useLookups();
  const [sectorId, setSectorId] = useState(initialSector);
  const [code, setCode] = useState(place?.code ?? "");
  const [description, setDescription] = useState(place?.description ?? "");
  const [order, setOrder] = useState(place ? String(place.collection_order) : "");
  const [status, setStatus] = useState<string>(place?.status ?? "AVAILABLE");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function submit(event: FormEvent) {
    event.preventDefault();
    setBusy(true);
    setError(null);
    try {
      const orderValue = order.trim() === "" ? undefined : Number(order);
      if (place) {
        await api.patch(`/admin/structure/places/${place.public_id}/`, {
          description,
          ...(orderValue !== undefined ? { collection_order: orderValue } : {}),
          ...(place.status !== "OCCUPIED" && status !== place.status ? { status } : {}),
        });
      } else {
        await api.post("/admin/structure/places/", { sector_id: Number(sectorId), code, description, collection_order: orderValue });
      }
      toast.success(place ? "Joy yangilandi" : "Joy qo'shildi");
      onSaved();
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
      title={place ? `${place.code} — tahrirlash` : "Yangi savdo joyi"}
      footer={<><Button variant="secondary" onClick={onClose}>Bekor qilish</Button><Button type="submit" form="place-form" loading={busy}>Saqlash</Button></>}
    >
      <form id="place-form" onSubmit={submit} className="space-y-4">
        {place ? null : (
          <>
            <Field label="Sektor" required>
              <Select value={sectorId} onChange={(e) => setSectorId(e.target.value)} required>
                <option value="">Tanlang</option>
                {(lookups?.sectors ?? []).filter((s) => s.is_active).map((s) => <option key={s.id} value={s.id}>{s.code} — {s.name}</option>)}
              </Select>
            </Field>
            <Field label="Kod" required hint="Masalan: A-024. Keyin o'zgartirilmaydi"><Input value={code} onChange={(e) => setCode(e.target.value)} maxLength={32} required autoFocus /></Field>
          </>
        )}
        <Field label="Tavsif"><Input value={description} onChange={(e) => setDescription(e.target.value)} maxLength={200} /></Field>
        <Field label="Aylanish tartibi" hint="Pattachi marshrutidagi o'rin (bo'sh — oxiriga)"><Input inputMode="numeric" value={order} onChange={(e) => setOrder(e.target.value.replace(/[^0-9]/g, ""))} /></Field>
        {place ? (
          place.status === "OCCUPIED" ? (
            <InlineAlert tone="info">Joy band — holatni amaldagi shartnoma belgilaydi.</InlineAlert>
          ) : (
            <Field label="Holat">
              <Select value={status} onChange={(e) => setStatus(e.target.value)}>
                <option value="AVAILABLE">Bo'sh</option>
                <option value="CLOSED">Yopiq</option>
              </Select>
            </Field>
          )
        ) : null}
        {error ? <InlineAlert tone="danger">{error}</InlineAlert> : null}
      </form>
    </Modal>
  );
}

// ================================================================ shartnomalar
export function ContractsPage() {
  const navigate = useNavigate();
  const [search, setSearch] = useUrlParam("search");
  const [status, setStatus] = useUrlParam("status", "ACTIVE");
  const [market, setMarket] = useUrlParam("market");
  const [sector, setSector] = useUrlParam("sector");
  const [page, setPage] = useUrlParam("page", "1");
  const { data, initialLoading, error, reload } = useApi<Paginated<ContractRow>>(
    `/admin/contracts/${qs({ search, status, market, sector, page })}`,
  );

  return (
    <>
      <PageHeader
        title="Shartnomalar"
        description="Ijarachi va savdo joyi orasidagi vaqtga bog'langan aloqa. Qarz shartnomaga bog'lanadi — joy egasi almashganda meros bo'lmaydi."
        actions={<PermissionGate permission="user.create"><Link to="/sellers/new"><Button icon="plus">Yangi sotuvchi va shartnoma</Button></Link></PermissionGate>}
      />
      <Card padded={false}>
        <Toolbar>
          <SearchInput className="min-w-[13rem] flex-1" placeholder="Joy kodi yoki ijarachi" aria-label="Qidirish" value={search} onChange={(e) => setSearch(e.target.value)} />
          <MarketSelect className="w-44" value={market} onChange={(value) => { setMarket(value); setSector(""); }} />
          <SectorSelect className="w-44" marketId={market} value={sector} onChange={setSector} />
          <Segmented
            label="Holat"
            value={status || "all"}
            onChange={(value) => setStatus(value === "all" ? "" : value)}
            options={[{ value: "ACTIVE", label: "Amalda" }, { value: "ENDED", label: "Tugagan" }, { value: "CANCELLED", label: "Bekor" }, { value: "all", label: "Barchasi" }]}
          />
        </Toolbar>
        {error ? (
          <ApiErrorState error={error} title="Shartnomalar yuklanmadi" onRetry={reload} />
        ) : initialLoading ? (
          <TableSkeleton />
        ) : !data?.results.length ? (
          <EmptyState title="Shartnoma topilmadi" />
        ) : (
          <>
            <Table sticky>
              <thead>
                <tr><Th>Joy</Th><Th>Ijarachi</Th><Th>Savdo turi</Th><Th>Bozor</Th><Th align="right">Kunlik tarif</Th><Th align="right">Joriy qarz</Th><Th>Davr</Th><Th>Holat</Th></tr>
              </thead>
              <tbody>
                {data.results.map((c) => (
                  <Tr key={c.public_id} onClick={() => navigate(`/contracts/${c.public_id}`)}>
                    <Td><span className="num font-medium">{c.market_place_code}</span><span className="ml-2 text-xs text-[var(--color-ink-muted)]">{c.sector_code}</span></Td>
                    <Td>
                      <span className="block">{c.tenant_name}</span>
                      <span className="num block text-xs text-[var(--color-ink-muted)]">{formatPhone(c.tenant_phone)}</span>
                    </Td>
                    <Td className="text-xs">{c.trade_type || "—"}</Td>
                    <Td className="text-xs">{c.market_name}</Td>
                    <Td align="right"><MoneyCell tiyin={c.daily_rate_tiyin} /></Td>
                    <Td align="right"><MoneyCell tiyin={c.current_debt_tiyin} tone={c.current_debt_tiyin ? "negative" : "muted"} zeroDash /></Td>
                    <Td className="num text-xs">{formatDate(c.start_date)} → {c.end_date ? formatDate(c.end_date) : "muddatsiz"}</Td>
                    <Td><StatusBadge value={c.status} /></Td>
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

// ================================================================ shartnoma 360°
type ContractModal = "rate" | "pause" | "end" | "note" | null;

export function ContractDetailPage() {
  const { id = "" } = useParams();
  const { can } = useAuth();
  const toast = useToast();
  const [modal, setModal] = useState<ContractModal>(null);
  const [tab, setTab] = useUrlParam("tab", "overview");
  const { data, initialLoading, error, reload } = useApi<ContractDetail>(`/admin/contracts/${id}/`);

  if (error) return <Card><ApiErrorState error={error} title="Shartnoma topilmadi" onRetry={reload} /></Card>;
  if (initialLoading || !data) return <Card><TableSkeleton rows={6} /></Card>;

  const active = data.status === "ACTIVE";
  const rate = data.effective_rate_today;
  const activePause = data.billing_pauses.find((p) => p.active);

  async function endPause(pauseId: number, endDate: string) {
    try {
      await api.post(`/admin/contracts/${id}/pauses/${pauseId}/end/`, { end_date: endDate });
      toast.success("Hisoblash qayta yoqildi");
      reload();
    } catch (caught) {
      toast.error(errorText(caught));
    }
  }

  function done(message: string) {
    setModal(null);
    toast.success(message);
    reload();
  }

  return (
    <>
      <EntityHeader
        backTo="/contracts"
        backLabel="Shartnomalar"
        icon="contract"
        title={`${data.place.code} · ${data.seller.name}`}
        status={data.status}
        badges={activePause ? <StatusBadge value="PAUSED" label="Hisoblash to'xtatilgan" tone="warning" /> : null}
        subtitle={`${data.place.market_name} · ${data.place.sector_code} · ${data.seller.phone}`}
        actions={
          active ? (
            <>
              {data.can_manage_rates ? <Button size="sm" variant="secondary" onClick={() => setModal("rate")}>Tarifni o'zgartirish</Button> : null}
              {data.can_manage ? <Button size="sm" variant="secondary" onClick={() => setModal("pause")}>Hisoblashni to'xtatish</Button> : null}
              {data.can_manage ? <Button size="sm" variant="secondary" onClick={() => setModal("note")}>Izoh</Button> : null}
              {data.can_manage ? <Button size="sm" variant="danger" onClick={() => setModal("end")}>Yakunlash</Button> : null}
            </>
          ) : null
        }
        facts={[
          { label: "Savdo turi", value: data.trade_type || "—" },
          { label: "Boshlangan", value: formatDate(data.start_date) },
          { label: "Tugagan", value: data.end_date ? formatDate(data.end_date) : "muddatsiz" },
          { label: "Oxirgi hisoblangan kun", value: formatDate(data.last_billed_date) },
          { label: "O'zgartirish mumkin", value: data.first_changeable_date ? `${formatDate(data.first_changeable_date)} dan` : "—" },
          { label: "Ijarachi", value: can("user.view") ? <Link className="text-[var(--color-brand)] hover:underline" to={`/sellers/${data.seller.user_public_id}`}>{data.seller.name}</Link> : data.seller.name },
        ]}
      />

      {rate.error ? (
        <InlineAlert tone="danger" className="mb-4" title="Stavka jadvalida xato — bugungi hisoblash bu shartnoma uchun to'xtaydi">
          {rate.error}
        </InlineAlert>
      ) : null}

      <StatGrid
        columns={4}
        className="mb-4"
        items={[
          { label: "Bugungi tarif", value: rate.amount_tiyin === null ? "—" : formatMoney(rate.amount_tiyin), hint: rate.source ? RATE_SOURCE[rate.source] : undefined },
          { label: "Bazaviy tarif", value: formatMoney(data.daily_rate_tiyin), tone: "muted" },
          { label: "Joriy qarz", value: formatMoney(data.current_debt_tiyin), tone: data.current_debt_tiyin ? "negative" : "positive" },
          { label: "Avans", value: formatMoney(data.available_credit_tiyin), tone: "muted" },
        ]}
      />

      <div className="mb-4">
        <Tabs
          label="Shartnoma bo'limlari"
          value={tab}
          onChange={setTab}
          tabs={[
            { value: "overview", label: "Umumiy" },
            { value: "debt", label: "Qarz izi" },
            { value: "calendar", label: "Kalendar" },
          ]}
        />
      </div>

      {tab === "debt" ? <DebtTracePanel endpoint={`/admin/contracts/${id}/debt-trace/`} exportName="shartnoma-qarz-izi.csv" /> : null}
      {tab === "calendar" ? <PaymentCalendar endpoint={`/admin/contracts/${id}/debt-trace/`} /> : null}

      {tab === "overview" ? (
      <div className="grid gap-4 xl:grid-cols-3">
        <div className="min-w-0 space-y-4 xl:col-span-2">
          <Section title="Stavka davrlari" description="Tarif o'zgarishi yangi davr qo'shish orqali — eski davrlar o'zgarmaydi" bodyClassName="p-0">
            {!data.rate_periods.length ? (
              <p className="px-4 py-4 text-[13px] text-[var(--color-ink-muted)]">Jadval yo'q — har kuni bazaviy tarif ({formatMoney(data.daily_rate_tiyin)}) qo'llaniladi.</p>
            ) : (
              <Table>
                <thead><tr><Th>Boshlanish</Th><Th>Tugash</Th><Th align="right">Kunlik</Th><Th>Sabab</Th></tr></thead>
                <tbody>
                  {data.rate_periods.map((p) => (
                    <Tr key={p.valid_from}>
                      <Td className="num">{formatDate(p.valid_from)}</Td>
                      <Td className="num">{p.valid_to ? formatDate(p.valid_to) : <StatusBadge value="ACTIVE" label="muddatsiz" />}</Td>
                      <Td align="right"><MoneyCell tiyin={p.amount_tiyin} /></Td>
                      <Td className="text-xs">{p.reason || "—"}</Td>
                    </Tr>
                  ))}
                </tbody>
              </Table>
            )}
          </Section>

          <Section title="Hisoblash pauzalari" description="Pauza davridagi kunlar uchun hisoblanma yaratilmaydi" bodyClassName="p-0">
            {!data.billing_pauses.length ? (
              <p className="px-4 py-4 text-[13px] text-[var(--color-ink-muted)]">Pauza bo'lmagan.</p>
            ) : (
              <Table>
                <thead><tr><Th>Boshlanish</Th><Th>Tugash</Th><Th>Sabab</Th><Th>Kim</Th><Th align="right" /></tr></thead>
                <tbody>
                  {data.billing_pauses.map((p) => (
                    <Tr key={p.id}>
                      <Td className="num">{formatDate(p.start_date)}</Td>
                      <Td className="num">{p.end_date ? formatDate(p.end_date) : <StatusBadge value="PENDING" label="ochiq" />}</Td>
                      <Td className="text-xs">{p.reason}</Td>
                      <Td className="text-xs">{p.created_by ?? "—"}</Td>
                      <Td align="right">
                        {data.can_manage && (!p.end_date || p.active) ? <EndPauseButton minDate={p.start_date} onEnd={(date) => endPause(p.id, date)} /> : null}
                      </Td>
                    </Tr>
                  ))}
                </tbody>
              </Table>
            )}
          </Section>

          <Section title="So'nggi hisoblanmalar" bodyClassName="p-0" actions={<Link to={`/charges?date_from=${data.start_date}`} className="text-xs font-medium text-[var(--color-brand)] hover:underline">Barchasi</Link>}>
            {!data.recent_charges.length ? <EmptyState compact title="Hisoblanma yo'q" /> : (
              <Table>
                <thead><tr><Th>Kun</Th><Th align="right">Stavka</Th><Th align="right">To'lanadi</Th><Th>Holat</Th></tr></thead>
                <tbody>
                  {data.recent_charges.map((c) => (
                    <Tr key={c.billing_date}>
                      <Td className="num">{formatDate(c.billing_date)}</Td>
                      <Td align="right"><MoneyCell tiyin={c.rate_snapshot_tiyin} /></Td>
                      <Td align="right"><MoneyCell tiyin={c.payable_tiyin} /></Td>
                      <Td><StatusBadge value={c.status} /></Td>
                    </Tr>
                  ))}
                </tbody>
              </Table>
            )}
          </Section>
        </div>

        <div className="space-y-4">
          <Section title="Izoh">
            <p className="whitespace-pre-wrap text-[13px]">{data.note || <span className="text-[var(--color-ink-muted)]">Izoh yo'q</span>}</p>
          </Section>
          <Section title="Audit">
            <Timeline
              empty="Hodisa yo'q"
              items={data.audit_timeline.slice().reverse().map((row) => ({
                at: row.created_at,
                title: row.action,
                actor: row.actor,
                tone: row.outcome === "FAILURE" ? "danger" : "neutral",
                description: typeof row.metadata?.reason === "string" ? row.metadata.reason : undefined,
              }))}
            />
          </Section>
        </div>
      </div>
      ) : null}

      {modal === "rate" ? <RateChangeModal contract={data} onClose={() => setModal(null)} onDone={() => done("Tarif o'zgartirildi")} /> : null}
      {modal === "pause" ? <PauseModal contract={data} onClose={() => setModal(null)} onDone={() => done("Hisoblash to'xtatildi")} /> : null}
      {modal === "note" ? <NoteModal contract={data} onClose={() => setModal(null)} onDone={() => done("Izoh saqlandi")} /> : null}
      {modal === "end" ? <EndContractModal contract={data} onClose={() => setModal(null)} onDone={() => done("Shartnoma yakunlandi")} /> : null}
    </>
  );
}

function EndPauseButton({ minDate, onEnd }: { minDate: string; onEnd: (date: string) => void }) {
  const [open, setOpen] = useState(false);
  const [date, setDate] = useState("");
  if (!open) return <Button size="xs" variant="ghost" onClick={() => setOpen(true)}>Yakunlash</Button>;
  return (
    <span className="inline-flex items-center gap-1">
      <Input type="date" className="h-7 w-36 text-xs" min={minDate} value={date} onChange={(e) => setDate(e.target.value)} aria-label="Pauza tugash kuni" />
      <Button size="xs" disabled={!date} onClick={() => onEnd(date)}>OK</Button>
    </span>
  );
}

function useModalSubmit(onDone: () => void) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  async function run(action: () => Promise<unknown>) {
    setBusy(true);
    setError(null);
    try {
      await action();
      onDone();
    } catch (caught) {
      setError(errorText(caught));
    } finally {
      setBusy(false);
    }
  }
  return { busy, error, setError, run };
}

function RateChangeModal({ contract, onClose, onDone }: { contract: ContractDetail; onClose: () => void; onDone: () => void }) {
  const [amount, setAmount] = useState("");
  const [from, setFrom] = useState(contract.first_changeable_date ?? "");
  const [reason, setReason] = useState("");
  const { busy, error, setError, run } = useModalSubmit(onDone);
  const current = contract.effective_rate_today.amount_tiyin;

  function submit(event: FormEvent) {
    event.preventDefault();
    const tiyin = uzsToTiyin(amount);
    if (tiyin === null || tiyin <= 0) return setError("Tarifni so'mda to'g'ri kiriting.");
    void run(() => api.post(`/admin/contracts/${contract.public_id}/rates/`, { amount_tiyin: tiyin, valid_from: from, reason: reason.trim() }));
  }

  const preview = uzsToTiyin(amount);
  return (
    <Modal
      open
      onClose={onClose}
      title="Tarifni o'zgartirish"
      description={`Yangi tarif tanlangan kundan boshlab muddatsiz amal qiladi. Oldingi kunlar (${formatDate(contract.last_billed_date)} gacha hisoblangan) o'zgarmaydi.`}
      footer={<><Button variant="secondary" onClick={onClose}>Bekor qilish</Button><Button type="submit" form="rate-form" loading={busy}>Saqlash</Button></>}
    >
      <form id="rate-form" onSubmit={submit} className="space-y-4">
        <Field label="Yangi kunlik tarif (so'm)" required hint={current !== null ? `Hozirgi: ${formatUzs(current)} so'm` : undefined}>
          <Input inputMode="decimal" value={amount} onChange={(e) => setAmount(e.target.value)} required autoFocus />
        </Field>
        <Field label="Qaysi kundan" required>
          <Input type="date" min={contract.first_changeable_date ?? undefined} value={from} onChange={(e) => setFrom(e.target.value)} required />
        </Field>
        <Field label="Sabab" required><Input value={reason} onChange={(e) => setReason(e.target.value)} maxLength={200} required /></Field>
        {preview !== null && current !== null && preview !== current ? (
          <InlineAlert tone="info">
            {formatUzs(current)} → {formatUzs(preview)} so'm ({preview > current ? "+" : "−"}{formatUzs(Math.abs(preview - current))} so'm kuniga)
          </InlineAlert>
        ) : null}
        {error ? <InlineAlert tone="danger">{error}</InlineAlert> : null}
      </form>
    </Modal>
  );
}

function PauseModal({ contract, onClose, onDone }: { contract: ContractDetail; onClose: () => void; onDone: () => void }) {
  const [start, setStart] = useState(contract.first_changeable_date ?? "");
  const [end, setEnd] = useState("");
  const [reason, setReason] = useState("");
  const { busy, error, run } = useModalSubmit(onDone);

  return (
    <Modal
      open
      onClose={onClose}
      title="Hisoblashni to'xtatish"
      description="Shartnoma amalda qoladi, lekin pauza kunlari uchun ijara hisoblanmaydi (ta'mir, kasallik, kelishuv)."
      footer={<><Button variant="secondary" onClick={onClose}>Bekor qilish</Button><Button type="submit" form="pause-form" loading={busy}>To'xtatish</Button></>}
    >
      <form
        id="pause-form"
        onSubmit={(e) => { e.preventDefault(); void run(() => api.post(`/admin/contracts/${contract.public_id}/pauses/`, { start_date: start, end_date: end || undefined, reason: reason.trim() })); }}
        className="space-y-4"
      >
        <div className="grid gap-4 sm:grid-cols-2">
          <Field label="Boshlanish" required><Input type="date" min={contract.first_changeable_date ?? undefined} value={start} onChange={(e) => setStart(e.target.value)} required /></Field>
          <Field label="Tugash" hint="Bo'sh — ochiq pauza"><Input type="date" min={start || undefined} value={end} onChange={(e) => setEnd(e.target.value)} /></Field>
        </div>
        <Field label="Sabab" required><Input value={reason} onChange={(e) => setReason(e.target.value)} maxLength={200} required /></Field>
        <InlineAlert tone="warning">Allaqachon hisoblangan kunni kechirish uchun pauza emas — «Hisoblanmalar» dagi «Ozod qilish» ishlatiladi.</InlineAlert>
        {error ? <InlineAlert tone="danger">{error}</InlineAlert> : null}
      </form>
    </Modal>
  );
}

function NoteModal({ contract, onClose, onDone }: { contract: ContractDetail; onClose: () => void; onDone: () => void }) {
  const [note, setNote] = useState(contract.note);
  const { busy, error, run } = useModalSubmit(onDone);
  return (
    <Modal
      open
      onClose={onClose}
      title="Shartnoma izohi"
      footer={<><Button variant="secondary" onClick={onClose}>Bekor qilish</Button><Button type="submit" form="note-form" loading={busy}>Saqlash</Button></>}
    >
      <form id="note-form" onSubmit={(e) => { e.preventDefault(); void run(() => api.patch(`/admin/contracts/${contract.public_id}/note/`, { note })); }} className="space-y-3">
        <Textarea value={note} onChange={(e) => setNote(e.target.value)} maxLength={300} rows={4} aria-label="Izoh" />
        {error ? <InlineAlert tone="danger">{error}</InlineAlert> : null}
      </form>
    </Modal>
  );
}

function EndContractModal({ contract, onClose, onDone }: { contract: ContractDetail; onClose: () => void; onDone: () => void }) {
  const [reason, setReason] = useState("");
  const [confirmation, setConfirmation] = useState("");
  const { busy, error, run } = useModalSubmit(onDone);
  return (
    <Modal
      open
      onClose={onClose}
      title="Shartnomani yakunlash"
      description={
        contract.last_billed_date
          ? `Tugash sanasi — oxirgi hisoblangan kun (${formatDate(contract.last_billed_date)}). Joy bo'shaydi; qarz shartnomada qoladi va undiriladi.`
          : "Shartnoma hali hisoblanmagan — u bekor qilinadi."
      }
      footer={
        <>
          <Button variant="secondary" onClick={onClose}>Bekor qilish</Button>
          <Button type="submit" form="end-form" variant="danger" loading={busy} disabled={confirmation.trim() !== contract.place.code || reason.trim().length < 3}>Yakunlash</Button>
        </>
      }
    >
      <form
        id="end-form"
        onSubmit={(e) => { e.preventDefault(); void run(() => api.post(`/admin/contracts/${contract.public_id}/end/`, { reason: reason.trim(), confirmation: confirmation.trim(), end_date: contract.last_billed_date ?? undefined })); }}
        className="space-y-4"
      >
        {contract.current_debt_tiyin ? (
          <InlineAlert tone="warning">Ochiq qarz: {formatMoney(contract.current_debt_tiyin)} — yakunlangandan keyin ham undiriladi.</InlineAlert>
        ) : null}
        <Field label="Sabab" required><Input value={reason} onChange={(e) => setReason(e.target.value)} maxLength={300} required /></Field>
        <Field label={`Tasdiqlash uchun joy kodini kiriting: ${contract.place.code}`} required>
          <Input value={confirmation} onChange={(e) => setConfirmation(e.target.value)} autoComplete="off" required />
        </Field>
        {error ? <InlineAlert tone="danger">{error}</InlineAlert> : null}
      </form>
    </Modal>
  );
}

// ================================================================ tariflar
export function RatesPage() {
  const navigate = useNavigate();
  const [search, setSearch] = useUrlParam("q");
  const [issues, setIssues] = useUrlParam("issues");
  const [market, setMarket] = useUrlParam("market");
  const [sector, setSector] = useUrlParam("sector");
  const [page, setPage] = useUrlParam("page", "1");
  const [bulk, setBulk] = useState(false);
  const { can } = useAuth();
  const { data, initialLoading, error, reload } = useApi<{ count: number; page: number; page_size: number; results: RateRow[] }>(
    `/admin/rates/${qs({ q: search, issues: issues ? 1 : undefined, market, sector, page, page_size: PAGE_SIZE })}`,
  );

  return (
    <>
      <PageHeader
        title="Tariflar"
        description="Amaldagi shartnomalar bo'yicha bugungi kunlik tarif — billing bilan aynan bir xil funksiyadan hisoblanadi. Bitta shartnoma — shartnoma sahifasida, ko'plab — ommaviy o'zgarish orqali."
        actions={can("billing.rate_manage") ? <Button icon="rate" onClick={() => setBulk(true)}>Ommaviy o'zgarish</Button> : null}
      />
      {bulk ? <BulkRateModal onClose={() => setBulk(false)} onDone={() => { setBulk(false); reload(); }} /> : null}
      <Card padded={false}>
        <Toolbar
          end={
            <Segmented
              label="Ko'rinish"
              value={issues ? "issues" : "all"}
              onChange={(value) => setIssues(value === "issues" ? "1" : "")}
              options={[{ value: "all", label: "Barchasi" }, { value: "issues", label: "Jadvalda xato" }]}
            />
          }
        >
          <SearchInput className="min-w-[13rem] flex-1" placeholder="Joy kodi yoki sotuvchi" aria-label="Qidirish" value={search} onChange={(e) => setSearch(e.target.value)} />
          <MarketSelect className="w-44" value={market} onChange={(value) => { setMarket(value); setSector(""); }} />
          <SectorSelect className="w-44" marketId={market} value={sector} onChange={setSector} />
        </Toolbar>
        {error ? (
          <ApiErrorState error={error} title="Tariflar yuklanmadi" onRetry={reload} />
        ) : initialLoading ? (
          <TableSkeleton />
        ) : !data?.results.length ? (
          <EmptyState title={issues ? "Stavka jadvalida xato yo'q" : "Amaldagi shartnoma yo'q"} />
        ) : (
          <>
            <Table sticky>
              <thead>
                <tr><Th>Joy</Th><Th>Sotuvchi</Th><Th align="right">Bazaviy</Th><Th align="right">Bugun</Th><Th>Manba</Th><Th align="right">Davrlar</Th><Th>Keyingi o'zgarish</Th></tr>
              </thead>
              <tbody>
                {data.results.map((row) => (
                  <Tr key={row.contract_public_id} onClick={() => navigate(`/contracts/${row.contract_public_id}`)}>
                    <Td><span className="num font-medium">{row.place_code}</span><span className="ml-2 text-xs text-[var(--color-ink-muted)]">{row.market_name} · {row.sector_code}</span></Td>
                    <Td>{row.seller_name}</Td>
                    <Td align="right"><MoneyCell tiyin={row.base_rate_tiyin} tone="muted" /></Td>
                    <Td align="right">
                      {row.effective_today.error ? <StatusBadge value="FAILED" label="Xato" /> : <MoneyCell tiyin={row.effective_today.amount_tiyin} className="font-semibold" />}
                    </Td>
                    <Td className="text-xs">
                      {row.effective_today.error ? <span className="text-[var(--color-danger)]">{row.effective_today.error}</span> : RATE_SOURCE[row.effective_today.source ?? ""] ?? "—"}
                    </Td>
                    <Td align="right" className="num">{row.period_count || "—"}</Td>
                    <Td className="text-xs">{row.next_change ? <>{formatDate(row.next_change.valid_from)} → <span className="num font-medium">{formatUzs(row.next_change.amount_tiyin)}</span></> : "—"}</Td>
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
