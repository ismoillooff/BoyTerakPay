/**
 * Bozorlar va sektorlar — tuzilma + davr ko'rsatkichlari + boshqaruv.
 *
 * Tuzilma `GET /admin/structure/overview/` dan (joylar, bandlik, pattachilar),
 * pul ko'rsatkichlari `GET /admin/analytics/{markets,sectors}/` dan (global
 * davr bo'yicha). Ikkalasi id bo'yicha birlashtiriladi — frontend hech
 * qanday summani hisoblamaydi.
 *
 * O'chirish YO'Q: bozor/sektor faolsizlantiriladi. Faol shartnoma bor
 * joyni backend faolsizlantirishga yo'l qo'ymaydi.
 */

import { useMemo, useState, type FormEvent } from "react";
import { useNavigate } from "react-router-dom";

import { ApiErrorState } from "@/components/ApiErrorState";
import { MarketSelect } from "@/components/LookupSelect";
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
  ProgressBar,
  SearchInput,
  Switch,
  Table,
  TableSkeleton,
  Td,
  Th,
  Toolbar,
  Tr,
} from "@/components/ui";
import { ApiError, api } from "@/lib/api";
import type { PerformanceResponse, PerformanceRow } from "@/lib/analytics";
import { rangeLabel, useGlobalFilters, useUrlParam } from "@/lib/filters";
import { useLookups } from "@/lib/lookups";
import { formatPercent } from "@/lib/money";
import type { StructureOverview, StructureOverviewMarket, StructureOverviewSector } from "@/lib/types";
import { useApi } from "@/lib/useApi";

function errorText(caught: unknown): string {
  return caught instanceof ApiError ? (caught.kind === "validation" ? caught.message : caught.friendlyMessage) : "Amal bajarilmadi.";
}

function RateCell({ row }: { row: PerformanceRow | undefined }) {
  if (!row) return <span className="text-[var(--color-ink-muted)]">—</span>;
  return (
    <div className="flex items-center gap-2">
      <span className="num w-12 text-right text-[12.5px] font-semibold">{formatPercent(row.collection_rate)}</span>
      <div className="flex-1"><ProgressBar value={row.collection_rate} /></div>
    </div>
  );
}

// ================================================================ bozorlar
export function MarketsPage() {
  const navigate = useNavigate();
  const { filters, query, ready } = useGlobalFilters("30d");
  const { reload: reloadLookups } = useLookups();
  const structure = useApi<StructureOverview>("/admin/structure/overview/");
  const stats = useApi<PerformanceResponse>(ready ? `/admin/analytics/markets/?${query({ market: undefined, sector: undefined })}` : null);
  const [editing, setEditing] = useState<StructureOverviewMarket | "new" | null>(null);

  const byId = useMemo(() => new Map((stats.data?.results ?? []).map((r) => [r.id, r])), [stats.data]);
  const markets = structure.data?.markets ?? [];

  function done() {
    setEditing(null);
    structure.reload();
    stats.reload();
    reloadLookups();
  }

  return (
    <>
      <PageHeader
        title="Bozorlar"
        description={`Tuzilma va ko'rsatkichlar — ${rangeLabel(filters).toLowerCase()}`}
        actions={
          structure.data?.can_create_market ? (
            <Button icon="plus" onClick={() => setEditing("new")}>Bozor qo'shish</Button>
          ) : null
        }
      />

      <StatGrid
        loading={structure.initialLoading}
        columns={4}
        className="mb-4"
        items={[
          { label: "Bozorlar", value: markets.length },
          { label: "Sektorlar", value: markets.reduce((n, m) => n + m.sectors.length, 0) },
          { label: "Savdo joylari", value: markets.reduce((n, m) => n + m.sectors.reduce((k, s) => k + s.places, 0), 0) },
          { label: "Band joylar", value: markets.reduce((n, m) => n + m.sectors.reduce((k, s) => k + s.occupied, 0), 0) },
        ]}
      />

      <Card padded={false}>
        {structure.error ? (
          <ApiErrorState error={structure.error} title="Bozorlar yuklanmadi" onRetry={structure.reload} />
        ) : structure.initialLoading ? (
          <TableSkeleton rows={4} />
        ) : !markets.length ? (
          <EmptyState title="Bozor yo'q" description="Qamrovingizda bozor topilmadi." />
        ) : (
          <Table>
            <thead>
              <tr>
                <Th>Bozor</Th>
                <Th align="right">Sektorlar</Th>
                <Th>Bandlik</Th>
                <Th align="right">Hisoblandi</Th>
                <Th>Undirish</Th>
                <Th align="right">Qarz</Th>
                <Th align="right">Qarzdorlar</Th>
                <Th align="right" />
              </tr>
            </thead>
            <tbody>
              {markets.map((market) => {
                const places = market.sectors.reduce((n, s) => n + s.places, 0);
                const occupied = market.sectors.reduce((n, s) => n + s.occupied, 0);
                const row = byId.get(market.id);
                return (
                  <Tr key={market.id} onClick={() => navigate(`/sectors?market=${market.id}`)}>
                    <Td>
                      <span className="block font-medium">
                        {market.name} <span className="ml-1 font-mono text-[11px] text-[var(--color-ink-muted)]">{market.code}</span>
                      </span>
                      <span className="block text-xs text-[var(--color-ink-muted)]">
                        {market.address || "manzil kiritilmagan"}
                        {!market.is_active ? <span className="ml-2"><StatusBadge value="CLOSED" label="Faol emas" /></span> : null}
                      </span>
                    </Td>
                    <Td align="right" className="num">{market.sectors.length}</Td>
                    <Td className="w-[14%]">
                      <span className="num text-xs">{occupied} / {places}</span>
                      <ProgressBar value={places ? Math.round((occupied / places) * 100) : null} tone="brand" />
                    </Td>
                    <Td align="right"><MoneyCell tiyin={row?.charged_tiyin} short /></Td>
                    <Td className="w-[14%]"><RateCell row={row} /></Td>
                    <Td align="right"><MoneyCell tiyin={row?.debt_tiyin} short tone={row?.debt_tiyin ? "negative" : "muted"} /></Td>
                    <Td align="right" className="num">{row?.debtor_count ?? "—"}</Td>
                    <Td align="right">
                      {market.full_access ? (
                        <PermissionGate permission="structure.manage">
                          <Button size="xs" variant="ghost" onClick={(e) => { e.stopPropagation(); setEditing(market); }}>Tahrirlash</Button>
                        </PermissionGate>
                      ) : null}
                    </Td>
                  </Tr>
                );
              })}
            </tbody>
          </Table>
        )}
      </Card>

      {editing ? <MarketForm market={editing === "new" ? null : editing} onClose={() => setEditing(null)} onSaved={done} /> : null}
    </>
  );
}

function MarketForm({ market, onClose, onSaved }: { market: StructureOverviewMarket | null; onClose: () => void; onSaved: () => void }) {
  const toast = useToast();
  const [name, setName] = useState(market?.name ?? "");
  const [code, setCode] = useState(market?.code ?? "");
  const [address, setAddress] = useState(market?.address ?? "");
  const [active, setActive] = useState(market?.is_active ?? true);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function submit(event: FormEvent) {
    event.preventDefault();
    setBusy(true);
    setError(null);
    try {
      if (market) {
        await api.patch(`/admin/structure/markets/${market.public_id}/`, { name, address, is_active: active });
      } else {
        await api.post("/admin/structure/markets/", { name, code, address });
      }
      toast.success(market ? "Bozor yangilandi" : "Bozor yaratildi");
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
      title={market ? `${market.name} — tahrirlash` : "Yangi bozor"}
      footer={
        <>
          <Button variant="secondary" onClick={onClose}>Bekor qilish</Button>
          <Button type="submit" form="market-form" loading={busy}>Saqlash</Button>
        </>
      }
    >
      <form id="market-form" onSubmit={submit} className="space-y-4">
        <Field label="Nomi" required><Input value={name} onChange={(e) => setName(e.target.value)} required autoFocus /></Field>
        {market ? null : (
          <Field label="Kod" required hint="Lotin harf/raqam, keyin o'zgartirilmaydi"><Input value={code} onChange={(e) => setCode(e.target.value)} required /></Field>
        )}
        <Field label="Manzil"><Input value={address} onChange={(e) => setAddress(e.target.value)} /></Field>
        {market ? <Switch checked={active} onChange={setActive} label="Faol" hint="Faolsizlantirilgan bozorda yangi shartnoma ochilmaydi" /> : null}
        {error ? <InlineAlert tone="danger">{error}</InlineAlert> : null}
      </form>
    </Modal>
  );
}

// ================================================================ sektorlar
export function SectorsPage() {
  const { filters, update, query, ready } = useGlobalFilters("30d");
  const { reload: reloadLookups } = useLookups();
  const [search, setSearch] = useUrlParam("q");
  const structure = useApi<StructureOverview>("/admin/structure/overview/");
  const stats = useApi<PerformanceResponse>(ready ? `/admin/analytics/sectors/?${query({ sector: undefined })}` : null);
  const [editing, setEditing] = useState<{ sector: StructureOverviewSector | null; marketId: number } | null>(null);
  const navigate = useNavigate();

  const byId = useMemo(() => new Map((stats.data?.results ?? []).map((r) => [r.id, r])), [stats.data]);
  const rows = useMemo(() => {
    const q = search.trim().toLowerCase();
    return (structure.data?.markets ?? [])
      .filter((m) => !filters.market || String(m.id) === filters.market)
      .flatMap((m) => m.sectors.map((s) => ({ market: m, sector: s })))
      .filter(({ sector }) => !q || sector.code.toLowerCase().includes(q) || sector.name.toLowerCase().includes(q));
  }, [structure.data, filters.market, search]);

  const manageableMarkets = (structure.data?.markets ?? []).filter((m) => m.full_access);

  function done() {
    setEditing(null);
    structure.reload();
    stats.reload();
    reloadLookups();
  }

  return (
    <>
      <PageHeader
        title="Sektorlar"
        description={`Bozor bo'linmalari, bandlik va undirish — ${rangeLabel(filters).toLowerCase()}`}
        actions={
          manageableMarkets.length ? (
            <PermissionGate permission="structure.manage">
              <Button icon="plus" onClick={() => setEditing({ sector: null, marketId: Number(filters.market) || manageableMarkets[0].id })}>Sektor qo'shish</Button>
            </PermissionGate>
          ) : null
        }
      />

      <StatGrid
        loading={structure.initialLoading}
        columns={4}
        className="mb-4"
        items={[
          { label: "Sektorlar", value: rows.length },
          { label: "Savdo joylari", value: rows.reduce((n, r) => n + r.sector.places, 0) },
          { label: "Band", value: rows.reduce((n, r) => n + r.sector.occupied, 0) },
          { label: "Pattachisiz sektor", value: rows.filter((r) => r.sector.is_active && !r.sector.collectors).length, tone: rows.some((r) => r.sector.is_active && !r.sector.collectors) ? "warning" : "muted" },
        ]}
      />

      <Card padded={false}>
        <Toolbar>
          <SearchInput className="min-w-[13rem] flex-1" placeholder="Kod yoki nom" aria-label="Qidirish" value={search} onChange={(e) => setSearch(e.target.value)} />
          <MarketSelect className="w-48" value={filters.market} onChange={(value) => update({ market: value })} />
        </Toolbar>
        {structure.error ? (
          <ApiErrorState error={structure.error} title="Sektorlar yuklanmadi" onRetry={structure.reload} />
        ) : structure.initialLoading ? (
          <TableSkeleton />
        ) : !rows.length ? (
          <EmptyState title="Sektor topilmadi" />
        ) : (
          <Table sticky>
            <thead>
              <tr>
                <Th>Sektor</Th>
                <Th>Bozor</Th>
                <Th>Bandlik</Th>
                <Th align="right">Pattachilar</Th>
                <Th align="right">Hisoblandi</Th>
                <Th>Undirish</Th>
                <Th align="right">Qarz</Th>
                <Th align="right" />
              </tr>
            </thead>
            <tbody>
              {rows.map(({ market, sector }) => {
                const row = byId.get(sector.id);
                return (
                  <Tr key={sector.id} onClick={() => navigate(`/places?market=${market.id}&sector=${sector.id}`)}>
                    <Td>
                      <span className="font-medium">{sector.code}</span>
                      <span className="ml-2 text-xs text-[var(--color-ink-muted)]">{sector.name}</span>
                      {!sector.is_active ? <span className="ml-2"><StatusBadge value="CLOSED" label="Faol emas" /></span> : null}
                    </Td>
                    <Td className="text-xs">{market.name}</Td>
                    <Td className="w-[13%]">
                      <span className="num text-xs">{sector.occupied} / {sector.places}{sector.closed ? ` · ${sector.closed} yopiq` : ""}</span>
                      <ProgressBar value={sector.places ? Math.round((sector.occupied / sector.places) * 100) : null} tone="brand" />
                    </Td>
                    <Td align="right" className={`num ${sector.is_active && !sector.collectors ? "text-[var(--color-warning)]" : ""}`}>{sector.collectors}</Td>
                    <Td align="right"><MoneyCell tiyin={row?.charged_tiyin} short /></Td>
                    <Td className="w-[14%]"><RateCell row={row} /></Td>
                    <Td align="right"><MoneyCell tiyin={row?.debt_tiyin} short tone={row?.debt_tiyin ? "negative" : "muted"} /></Td>
                    <Td align="right">
                      {market.full_access ? (
                        <PermissionGate permission="structure.manage">
                          <Button size="xs" variant="ghost" onClick={(e) => { e.stopPropagation(); setEditing({ sector, marketId: market.id }); }}>Tahrirlash</Button>
                        </PermissionGate>
                      ) : null}
                    </Td>
                  </Tr>
                );
              })}
            </tbody>
          </Table>
        )}
      </Card>

      {editing ? (
        <SectorForm
          sector={editing.sector}
          initialMarket={editing.marketId}
          markets={manageableMarkets}
          onClose={() => setEditing(null)}
          onSaved={done}
        />
      ) : null}
    </>
  );
}

function SectorForm({
  sector,
  initialMarket,
  markets,
  onClose,
  onSaved,
}: {
  sector: StructureOverviewSector | null;
  initialMarket: number;
  markets: StructureOverviewMarket[];
  onClose: () => void;
  onSaved: () => void;
}) {
  const toast = useToast();
  const [marketId, setMarketId] = useState(String(initialMarket));
  const [name, setName] = useState(sector?.name ?? "");
  const [code, setCode] = useState(sector?.code ?? "");
  const [active, setActive] = useState(sector?.is_active ?? true);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function submit(event: FormEvent) {
    event.preventDefault();
    setBusy(true);
    setError(null);
    try {
      if (sector) {
        await api.patch(`/admin/structure/sectors/${sector.public_id}/`, { name, is_active: active });
      } else {
        await api.post("/admin/structure/sectors/", { market_id: Number(marketId), name, code });
      }
      toast.success(sector ? "Sektor yangilandi" : "Sektor yaratildi");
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
      title={sector ? `${sector.code} — tahrirlash` : "Yangi sektor"}
      footer={
        <>
          <Button variant="secondary" onClick={onClose}>Bekor qilish</Button>
          <Button type="submit" form="sector-form" loading={busy}>Saqlash</Button>
        </>
      }
    >
      <form id="sector-form" onSubmit={submit} className="space-y-4">
        {sector ? null : (
          <Field label="Bozor" required>
            <select className="h-9 w-full rounded-[var(--radius-control)] border border-[var(--color-line)] px-3 text-[13.5px]" value={marketId} onChange={(e) => setMarketId(e.target.value)}>
              {markets.map((m) => <option key={m.id} value={m.id}>{m.name}</option>)}
            </select>
          </Field>
        )}
        {sector ? null : <Field label="Kod" required hint="Masalan: A. Keyin o'zgartirilmaydi"><Input value={code} onChange={(e) => setCode(e.target.value)} maxLength={16} required autoFocus /></Field>}
        <Field label="Nomi" required><Input value={name} onChange={(e) => setName(e.target.value)} required /></Field>
        {sector ? <Switch checked={active} onChange={setActive} label="Faol" hint="Faol shartnomasi bor sektorni faolsizlantirib bo'lmaydi" /> : null}
        {error ? <InlineAlert tone="danger">{error}</InlineAlert> : null}
      </form>
    </Modal>
  );
}
