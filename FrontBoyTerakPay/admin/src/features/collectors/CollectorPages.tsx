/**
 * Pattachilar ro'yxati va sektor biriktirish (360° — Collector360.tsx).
 *
 * Ro'yxat `GET /admin/analytics/collectors/` dan keladi — bu oddiy
 * foydalanuvchi jadvali emas: har qatorda portfel, undirish darajasi va
 * QO'LDAGI NAQD bor. Naqd raqamlari `cashbox.view` ruxsatisiz backendda
 * `null` qilinadi, shuning uchun UI ularni «—» sifatida ko'rsatadi
 * (nol EMAS — bu soxta ma'lumot bo'lardi).
 */

import { useMemo, useState } from "react";
import { Link, useNavigate } from "react-router-dom";

import { ApiErrorState } from "@/components/ApiErrorState";
import { ConfirmModal, useConfirm } from "@/components/ConfirmModal";
import { MarketSelect, SectorSelect } from "@/components/LookupSelect";
import { Icon } from "@/components/Icon";
import { MoneyCell } from "@/components/MoneyCell";
import { StatGrid } from "@/components/StatGrid";
import { StatusBadge } from "@/components/StatusBadge";
import { useToast } from "@/components/Toast";
import {
  Badge,
  Button,
  Card,
  EmptyState,
  FilterBar,
  NoResults,
  PageHeader,
  Pagination,
  ProgressBar,
  SearchInput,
  Segmented,
  Select,
  Table,
  TableSkeleton,
  Td,
  Th,
  Tr,
} from "@/components/ui";
import { useAuth } from "@/features/auth/AuthProvider";
import { ApiError, api } from "@/lib/api";
import type { CollectorRow, PageResponse } from "@/lib/analytics";
import { useGlobalFilters, useUrlParam } from "@/lib/filters";
import { formatAgo, formatPhone } from "@/lib/format";
import { formatPercent, formatUzsShort } from "@/lib/money";
import { useLookups } from "@/lib/lookups";
import { useApi } from "@/lib/useApi";

const PAGE_SIZE = 25;

const SORTS: Array<{ value: string; label: string }> = [
  { value: "collection_rate", label: "Undirish (pastdan)" },
  { value: "-collected_tiyin", label: "Undirildi (ko'pdan)" },
  { value: "-cash_in_hand_tiyin", label: "Qo'lidagi naqd" },
  { value: "-portfolio_debt_tiyin", label: "Portfel qarzi" },
  { value: "-pending_handover_tiyin", label: "Yo'ldagi topshiriq" },
  { value: "full_name", label: "Ism (A–Z)" },
];

// ---------------------------------------------------------------- ro'yxat
/**
 * Ro'yxat bitta so'rov bilan (≤200 pattachi) olinadi: yuqoridagi jami
 * ko'rsatkichlar joriy filtrdagi BARCHA pattachilar bo'yicha hisoblanadi,
 * jadval esa brauzerda sahifalanadi. Filtr va saralash backendda.
 */
const FETCH_LIMIT = 200;

export function CollectorsPage() {
  const { can } = useAuth();
  const navigate = useNavigate();
  const { filters, update, query, ready } = useGlobalFilters("today");
  const [search, setSearch] = useUrlParam("q");
  const [sort, setSort] = useUrlParam("sort", "collection_rate");
  const [page, setPage] = useUrlParam("page", "1");
  const [flag, setFlag] = useUrlParam("flag");

  const path = ready
    ? `/admin/analytics/collectors/?${query({
        q: search,
        sort,
        page_size: FETCH_LIMIT,
        has_pending: flag === "pending" ? 1 : undefined,
        has_dispute: flag === "dispute" ? 1 : undefined,
      })}`
    : null;

  const { data, initialLoading, error, reload } = useApi<PageResponse<CollectorRow>>(path);
  const all = data?.results ?? [];
  const current = Math.max(1, Number(page) || 1);
  const rows = all.slice((current - 1) * PAGE_SIZE, current * PAGE_SIZE);
  const showCash = can("cashbox.view");
  const filtered = Boolean(search || flag || filters.market || filters.sector);

  const totals = useMemo(() => {
    const sum = (pick: (r: CollectorRow) => number | null) => all.reduce((acc, r) => acc + (pick(r) ?? 0), 0);
    const expected = sum((r) => r.expected_tiyin);
    const collected = sum((r) => r.collected_tiyin);
    return {
      active: all.filter((r) => r.status === "ACTIVE").length,
      expected,
      collected,
      rate: expected ? (collected / expected) * 100 : null,
      inHand: sum((r) => r.cash_in_hand_tiyin),
      pending: sum((r) => r.pending_handover_tiyin),
      pendingCount: sum((r) => r.pending_handover_count),
      debt: sum((r) => r.portfolio_debt_tiyin),
      shops: sum((r) => r.assigned_shops),
    };
  }, [all]);

  function reset() {
    setSearch("");
    setFlag("");
    update({ market: "", sector: "" });
  }

  const addButton = can("user.create") ? (
    <Link to="/collectors/new">
      <Button icon="plus">Pattachi qo'shish</Button>
    </Link>
  ) : null;

  return (
    <>
      <PageHeader
        title="Pattachilar"
        description="Portfel, undirish darajasi va qo'ldagi naqd — tanlangan davr bo'yicha"
        actions={addButton}
      />

      <StatGrid
        loading={initialLoading}
        columns={showCash ? 5 : 4}
        className="mb-4"
        items={[
          { label: "Pattachilar", value: all.length, hint: `${totals.active} faol · ${totals.shops} joy` },
          { label: "Undirildi", value: formatUzsShort(totals.collected), hint: `kutilgan ${formatUzsShort(totals.expected)}`, tone: "positive" },
          {
            label: "Undirish darajasi",
            value: formatPercent(totals.rate),
            tone: totals.rate === null ? "muted" : totals.rate >= 70 ? "positive" : totals.rate >= 50 ? "warning" : "negative",
          },
          ...(showCash
            ? [
                {
                  label: "Qo'llaridagi naqd",
                  value: formatUzsShort(totals.inHand),
                  hint: totals.pendingCount ? `${totals.pendingCount} ta topshiriq kassirda · ${formatUzsShort(totals.pending)}` : "kassir kutayotgan topshiriq yo'q",
                  tone: totals.inHand > 0 ? ("cash" as const) : ("muted" as const),
                  href: "/cash-chain?tab=balances",
                },
              ]
            : []),
          { label: "Portfel qarzi", value: formatUzsShort(totals.debt), tone: totals.debt > 0 ? "debt" : "muted", href: "/debtors" },
        ]}
      />

      <Card padded={false}>
        <FilterBar
          activeCount={[search, flag, filters.market, filters.sector].filter(Boolean).length}
          onReset={reset}
          resultCount={data ? all.length : null}
          actions={
            <Segmented
              label="Tezkor filtr"
              value={flag || "all"}
              onChange={(value) => { setFlag(value === "all" ? "" : value); setPage("1"); }}
              options={[
                { value: "all", label: "Barchasi" },
                { value: "pending", label: "Kassirda topshiriq" },
                { value: "dispute", label: "Nizoli" },
              ]}
            />
          }
        >
          <SearchInput
            className="min-w-[14rem] flex-1"
            placeholder="Ism yoki telefon"
            aria-label="Qidirish"
            value={search}
            onChange={(e) => { setSearch(e.target.value); setPage("1"); }}
          />
          <div className="w-44 shrink-0">
            <MarketSelect value={filters.market} onChange={(value) => update({ market: value, sector: "" })} />
          </div>
          <div className="w-44 shrink-0">
            <SectorSelect marketId={filters.market} value={filters.sector} onChange={(value) => update({ sector: value })} />
          </div>
          <div className="w-52 shrink-0">
            <Select aria-label="Saralash" value={sort} onChange={(e) => setSort(e.target.value)}>
              {SORTS.map((option) => (
                <option key={option.value} value={option.value}>{option.label}</option>
              ))}
            </Select>
          </div>
        </FilterBar>

        {error ? (
          <ApiErrorState error={error} title="Pattachilar yuklanmadi" onRetry={reload} />
        ) : initialLoading ? (
          <TableSkeleton />
        ) : !all.length ? (
          filtered ? (
            <NoResults onReset={reset} />
          ) : (
            <EmptyState
              title="Hali pattachi yo'q"
              description="Pattachi qo'shing va unga sektor biriktiring — portfel shu sektordagi joylardan tuziladi."
              action={addButton ?? undefined}
            />
          )
        ) : (
          <>
            <Table sticky>
              <thead>
                <tr>
                  <Th>Pattachi</Th>
                  <Th>Portfel</Th>
                  <Th>Undirish</Th>
                  {showCash ? <Th align="right">Qo'lidagi naqd</Th> : null}
                  <Th align="right">Portfel qarzi</Th>
                  <Th align="right">Oxirgi faollik</Th>
                  <Th align="right"><span className="sr-only">Ochish</span></Th>
                </tr>
              </thead>
              <tbody>
                {rows.map((row) => (
                  <Tr key={row.public_id} onClick={() => navigate(`/collectors/${row.public_id}`)}>
                    <Td>
                      <div className="flex items-center gap-3">
                        <span
                          aria-hidden="true"
                          className="flex h-9 w-9 shrink-0 items-center justify-center rounded-full bg-[var(--color-brand-soft)] text-[12px] font-semibold text-[var(--color-brand-ink)]"
                        >
                          {initials(row.full_name)}
                        </span>
                        <div className="min-w-0">
                          <span className="block truncate font-medium">{row.full_name}</span>
                          <span className="flex flex-wrap items-center gap-1.5 text-xs text-[var(--color-ink-muted)]">
                            <span className="num">{formatPhone(row.phone)}</span>
                            {row.status !== "ACTIVE" ? <StatusBadge value={row.status} /> : null}
                            {row.telegram_linked ? null : <Badge value="NO_TG" label="Telegram yo'q" tone="warning" />}
                            {row.dispute_count ? <Badge value="DISPUTE" label={`${row.dispute_count} nizo`} tone="danger" /> : null}
                          </span>
                        </div>
                      </div>
                    </Td>
                    <Td>
                      <div className="flex flex-wrap gap-1">
                        {row.sectors.length ? (
                          row.sectors.map((s) => (
                            <span key={s.id} title={s.name} className="rounded border border-[var(--color-line)] px-1.5 text-[11.5px] font-medium">{s.code}</span>
                          ))
                        ) : (
                          <span className="text-xs text-[var(--color-warning)]">sektor yo'q</span>
                        )}
                      </div>
                      <span className="num mt-0.5 block text-xs text-[var(--color-ink-muted)]">{row.assigned_shops} joy</span>
                    </Td>
                    <Td className="w-[22%] min-w-[11rem]">
                      <div className="flex items-baseline justify-between gap-2">
                        <span className="num font-semibold">{formatPercent(row.collection_rate)}</span>
                        <span className="num text-xs text-[var(--color-ink-muted)]">
                          {formatUzsShort(row.collected_tiyin)} / {formatUzsShort(row.expected_tiyin)}
                        </span>
                      </div>
                      <div className="mt-1.5">
                        <ProgressBar value={row.collection_rate} label={`${row.full_name} undirish darajasi`} />
                      </div>
                    </Td>
                    {showCash ? (
                      <Td align="right">
                        <MoneyCell tiyin={row.cash_in_hand_tiyin} short zeroDash tone={(row.cash_in_hand_tiyin ?? 0) > 0 ? "cash" : "muted"} className="font-medium" />
                        {row.pending_handover_count ? (
                          <span className="num block text-[11.5px] text-[var(--color-warning)]">
                            kassirda {formatUzsShort(row.pending_handover_tiyin ?? 0)} ×{row.pending_handover_count}
                          </span>
                        ) : null}
                      </Td>
                    ) : null}
                    <Td align="right">
                      <MoneyCell tiyin={row.portfolio_debt_tiyin} short zeroDash tone={row.portfolio_debt_tiyin > 0 ? "debt" : "muted"} />
                    </Td>
                    <Td align="right" className="whitespace-nowrap text-xs text-[var(--color-ink-muted)]">
                      {row.last_activity_at ? formatAgo(row.last_activity_at) : "faollik yo'q"}
                    </Td>
                    <Td align="right" className="w-8 text-[var(--color-ink-muted)]">
                      <Icon name="chevron-right" size={16} />
                    </Td>
                  </Tr>
                ))}
              </tbody>
            </Table>
            <Pagination count={all.length} page={current} pageSize={PAGE_SIZE} onChange={(next) => setPage(String(next))} />
          </>
        )}
      </Card>

      {data && data.count > FETCH_LIMIT ? (
        <p className="mt-2 text-xs text-[var(--color-warning)]">
          Filtrga {data.count} ta pattachi mos keladi — ko'rsatkichlar birinchi {FETCH_LIMIT} tasi bo'yicha. Qidiruv yoki bozor filtridan foydalaning.
        </p>
      ) : null}
      {!showCash ? (
        <p className="mt-2 text-xs text-[var(--color-ink-muted)]">
          Naqd ustunlari sizga ko'rinmaydi — ular <code>cashbox.view</code> ruxsatini talab qiladi.
        </p>
      ) : null}
    </>
  );
}

function initials(name: string): string {
  const parts = name.trim().split(/\s+/).filter(Boolean);
  return ((parts[0]?.[0] ?? "") + (parts[1]?.[0] ?? "")).toUpperCase() || "?";
}


// ---------------------------------------------------------------- sektor biriktirish
/**
 * Pattachini sektorga biriktirish / bekor qilish.
 *
 * Bekor qilish pattachi qo'lidagi naqdni YO'Q QILMAYDI — u shaxsiy
 * javobgarlik bo'lib qoladi va topshirish orqali yopiladi. Shuning uchun
 * tasdiq oynasida bu aniq yozilgan.
 */
export function SectorAssignments({
  collectorId,
  sectors,
  onChanged,
}: {
  collectorId: string;
  sectors: Array<{ id: number; code: string; name: string }>;
  onChanged: () => void;
}) {
  const toast = useToast();
  const { lookups } = useLookups();
  const { request, confirm, close } = useConfirm();
  const [adding, setAdding] = useState("");
  const [busy, setBusy] = useState(false);

  const assigned = new Set(sectors.map((s) => s.id));
  const available = (lookups?.sectors ?? []).filter((s) => s.is_active && !assigned.has(s.id));

  async function add() {
    if (!adding) return;
    setBusy(true);
    try {
      await api.post(`/admin/collectors/${collectorId}/assignments/`, { sector_id: Number(adding) });
      toast.success("Sektor biriktirildi");
      setAdding("");
      onChanged();
    } catch (caught) {
      toast.error(caught instanceof ApiError ? caught.friendlyMessage : "Biriktirib bo'lmadi.");
    } finally {
      setBusy(false);
    }
  }

  function revoke(sector: { id: number; code: string }) {
    confirm({
      title: `${sector.code} sektoridan olish`,
      description:
        "Pattachi bu sektordagi joylarni ko'rmay qoladi. Qo'lidagi naqd o'zgarmaydi — u topshirish orqali yopiladi.",
      confirmLabel: "Olib tashlash",
      tone: "danger",
      requireReason: true,
      onConfirm: async (reason) => {
        try {
          await api.post(`/admin/collectors/${collectorId}/assignments/revoke/`, { sector_id: sector.id, reason });
          toast.success(`${sector.code} sektoridan olindi`);
          onChanged();
        } catch (caught) {
          toast.error(caught instanceof ApiError ? caught.friendlyMessage : "Amal bajarilmadi.");
        }
      },
    });
  }

  return (
    <div className="flex flex-wrap items-center gap-1.5">
      {sectors.map((sector) => (
        <button
          key={sector.id}
          type="button"
          onClick={() => revoke(sector)}
          className="inline-flex h-8 items-center gap-1 rounded-[var(--radius-control)] border border-[var(--color-line)] px-2 text-[12.5px] font-medium hover:border-[var(--color-danger)] hover:text-[var(--color-danger)]"
          aria-label={`${sector.code} sektoridan olish`}
          title="Sektordan olish"
        >
          {sector.code}
          <span aria-hidden="true">×</span>
        </button>
      ))}
      {available.length ? (
        <>
          <Select className="h-8 w-40 text-[13px]" aria-label="Qo'shiladigan sektor" value={adding} onChange={(e) => setAdding(e.target.value)}>
            <option value="">+ Sektor</option>
            {available.map((sector) => (
              <option key={sector.id} value={sector.id}>{sector.code} — {sector.name}</option>
            ))}
          </Select>
          <Button size="sm" loading={busy} disabled={!adding} onClick={add}>Biriktirish</Button>
        </>
      ) : null}
      <ConfirmModal request={request} onClose={close} />
    </div>
  );
}
