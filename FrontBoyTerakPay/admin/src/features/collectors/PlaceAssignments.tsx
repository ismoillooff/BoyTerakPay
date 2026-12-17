/**
 * Pattachini savdo joyiga biriktirish (joy sektordan ustun).
 *
 * Qoida backendda (`collectors/scoping.py`): joyga aniq biriktirilgan
 * pattachi uni ko'radi, naqd qabul qiladi va sotuvchining naqd e'loni
 * unga yo'naltiriladi — joy boshqa sektorda bo'lsa ham. Biriktirilmagan
 * joy sektor pattachisida qoladi.
 *
 * Backend: `GET /admin/place-assignments/`, `GET|POST /admin/collectors/{uuid}/places/`,
 * `POST /admin/collectors/{uuid}/places/revoke/`.
 */

import { useState } from "react";

import { ApiErrorState } from "@/components/ApiErrorState";
import { ConfirmModal, useConfirm } from "@/components/ConfirmModal";
import { SectorSelect } from "@/components/LookupSelect";
import { MoneyCell } from "@/components/MoneyCell";
import { useToast } from "@/components/Toast";
import {
  Badge,
  Button,
  Drawer,
  EmptyState,
  Field,
  FilterBar,
  InlineAlert,
  Input,
  NoResults,
  Pagination,
  SearchInput,
  Section,
  Segmented,
  Table,
  TableSkeleton,
  Td,
  Th,
  Tr,
  Truncate,
} from "@/components/ui";
import { useAuth } from "@/features/auth/AuthProvider";
import { ApiError, api, qs } from "@/lib/api";
import { formatDateTime } from "@/lib/format";
import { useApi } from "@/lib/useApi";

const PAGE_SIZE = 50;

interface PlaceRow {
  public_id: string;
  code: string;
  status: string;
  sector: { id: number; code: string; name: string };
  market_name: string;
  seller_name: string | null;
  daily_rate_tiyin: number | null;
  collector: { public_id: string; full_name: string } | null;
  source: "PLACE" | "SECTOR" | "NONE";
  assigned_at: string | null;
}

interface AssignedRow {
  id: number;
  place_public_id: string;
  code: string;
  sector_code: string;
  status: string;
  valid_from: string;
  valid_to: string | null;
  assigned_by: string | null;
  revoked_by: string | null;
  reason: string | null;
}

type Relation = "all" | "unassigned" | "other" | "this";

// ---------------------------------------------------------------- joriy biriktirmalar
export function AssignedPlacesSection({
  collectorId,
  collectorName,
  onChanged,
}: {
  collectorId: string;
  collectorName: string;
  onChanged: () => void;
}) {
  const { can } = useAuth();
  const toast = useToast();
  const confirm = useConfirm();
  const [open, setOpen] = useState(false);
  const [history, setHistory] = useState(false);
  const list = useApi<{ count: number; results: AssignedRow[] }>(
    `/admin/collectors/${collectorId}/places/${history ? "?history=1" : ""}`,
  );
  const canAssign = can("role.assign");

  function changed() {
    list.reload();
    onChanged();
  }

  function revoke(row: AssignedRow) {
    confirm.confirm({
      title: `${row.code} joyini pattachidan olish`,
      description: "Joy yana sektor pattachisiga qaytadi. Pattachi qo'lidagi naqd o'zgarmaydi — u topshirish orqali yopiladi.",
      confirmLabel: "Olib tashlash",
      tone: "danger",
      requireReason: true,
      onConfirm: async (reason) => {
        try {
          await api.post(`/admin/collectors/${collectorId}/places/revoke/`, { place_id: row.place_public_id, reason });
          toast.success(`${row.code} pattachidan olindi.`);
          changed();
        } catch (caught) {
          toast.error(caught instanceof ApiError ? caught.friendlyMessage : "Xatolik yuz berdi.");
          throw caught;
        }
      },
    });
  }

  const rows = list.data?.results ?? [];
  return (
    <>
      <Section
        title="Biriktirilgan joylar"
        description="Aniq biriktirilgan joylar sektordan ustun: faqat shu pattachi ularni ko'radi va naqd qabul qiladi."
        bodyClassName="p-0"
        actions={
          <>
            <Segmented
              label="Ko'rinish"
              value={history ? "history" : "active"}
              onChange={(v) => setHistory(v === "history")}
              options={[
                { value: "active", label: "Faol" },
                { value: "history", label: "Tarix" },
              ]}
            />
            {canAssign ? (
              <Button size="sm" icon="plus" onClick={() => setOpen(true)}>
                Joy biriktirish
              </Button>
            ) : null}
          </>
        }
      >
        {list.error ? (
          <ApiErrorState compact error={list.error} onRetry={list.reload} />
        ) : list.initialLoading ? (
          <TableSkeleton rows={3} />
        ) : !rows.length ? (
          <EmptyState
            compact
            icon="place"
            title={history ? "Joy biriktirish tarixi yo'q" : "Aniq biriktirilgan joy yo'q"}
            description="Pattachi hozircha faqat sektorlari orqali ishlaydi."
            action={canAssign && !history ? <Button size="sm" variant="secondary" icon="plus" onClick={() => setOpen(true)}>Joy biriktirish</Button> : undefined}
          />
        ) : (
          <Table>
            <thead>
              <tr>
                <Th>Joy</Th>
                <Th>Holat</Th>
                <Th>Biriktirilgan</Th>
                {history ? <Th>Tugagan</Th> : null}
                <Th>Kim biriktirdi</Th>
                <Th>Sabab</Th>
                {canAssign && !history ? <Th align="right" /> : null}
              </tr>
            </thead>
            <tbody>
              {rows.map((row) => (
                <Tr key={row.id}>
                  <Td>
                    <span className="num font-medium">{row.code}</span>{" "}
                    <span className="text-caption text-[var(--color-ink-muted)]">{row.sector_code}</span>
                  </Td>
                  <Td><Badge value={row.status} /></Td>
                  <Td className="num text-caption">{formatDateTime(row.valid_from)}</Td>
                  {history ? <Td className="num text-caption">{row.valid_to ? formatDateTime(row.valid_to) : "—"}</Td> : null}
                  <Td className="text-caption">{row.assigned_by ?? "—"}</Td>
                  <Td className="text-caption"><Truncate max="16rem">{row.reason}</Truncate></Td>
                  {canAssign && !history ? (
                    <Td align="right">
                      <Button size="xs" variant="ghost" onClick={() => revoke(row)} aria-label={`${row.code} joyini olib tashlash`}>
                        Olib tashlash
                      </Button>
                    </Td>
                  ) : null}
                </Tr>
              ))}
            </tbody>
          </Table>
        )}
      </Section>

      {open ? (
        <PlaceAssignDrawer
          collectorId={collectorId}
          collectorName={collectorName}
          onClose={() => setOpen(false)}
          onDone={() => {
            setOpen(false);
            changed();
          }}
        />
      ) : null}
      <ConfirmModal request={confirm.request} onClose={confirm.close} />
    </>
  );
}

// ---------------------------------------------------------------- biriktirish drawer
function CurrentCollector({ row, collectorId }: { row: PlaceRow; collectorId: string }) {
  if (!row.collector) return <Badge value="NONE" tone="warning" label="Pattachi yo'q" />;
  const isThis = row.collector.public_id === collectorId;
  if (row.source === "PLACE") {
    return isThis ? (
      <Badge value="THIS" tone="brand" label="Shu pattachi" />
    ) : (
      <span className="min-w-0">
        <span className="block truncate text-body font-medium">{row.collector.full_name}</span>
        <span className="block text-caption text-[var(--color-ink-muted)]">joyga biriktirilgan</span>
      </span>
    );
  }
  return (
    <span className="min-w-0">
      <span className={`block truncate text-body ${isThis ? "font-medium" : "text-[var(--color-ink-soft)]"}`}>
        {isThis ? "Shu pattachi" : row.collector.full_name}
      </span>
      <span className="block text-caption text-[var(--color-ink-muted)]">sektor orqali</span>
    </span>
  );
}

function PlaceAssignDrawer({
  collectorId,
  collectorName,
  onClose,
  onDone,
}: {
  collectorId: string;
  collectorName: string;
  onClose: () => void;
  onDone: () => void;
}) {
  const toast = useToast();
  const [search, setSearch] = useState("");
  const [sector, setSector] = useState("");
  const [relation, setRelation] = useState<Relation>("all");
  const [page, setPage] = useState(1);
  // Tanlov sahifalar/filtrlar almashganda saqlanadi — kod bo'yicha ko'rsatish uchun qatorni ham eslaymiz.
  const [selected, setSelected] = useState<Map<string, PlaceRow>>(new Map());
  const [reason, setReason] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const path = `/admin/place-assignments/${qs({
    q: search.trim(),
    sector,
    relation: relation === "all" ? "" : relation,
    collector: collectorId,
    page,
    page_size: PAGE_SIZE,
  })}`;
  const list = useApi<{ count: number; results: PlaceRow[] }>(path);
  const rows = list.data?.results ?? [];
  const filtersActive = Boolean(search.trim() || sector || relation !== "all");

  const picked = [...selected.values()];
  const moving = picked.filter((r) => r.source === "PLACE" && r.collector && r.collector.public_id !== collectorId);
  const needsReason = moving.length > 0;
  const reasonOk = !needsReason || reason.trim().length >= 3;

  function isLocked(row: PlaceRow) {
    return row.source === "PLACE" && row.collector?.public_id === collectorId;
  }

  function toggle(row: PlaceRow) {
    if (isLocked(row)) return;
    setSelected((current) => {
      const next = new Map(current);
      if (next.has(row.public_id)) next.delete(row.public_id);
      else next.set(row.public_id, row);
      return next;
    });
  }

  const selectable = rows.filter((r) => !isLocked(r));
  const allOnPage = selectable.length > 0 && selectable.every((r) => selected.has(r.public_id));
  function togglePage() {
    setSelected((current) => {
      const next = new Map(current);
      for (const row of selectable) {
        if (allOnPage) next.delete(row.public_id);
        else next.set(row.public_id, row);
      }
      return next;
    });
  }

  function resetFilters() {
    setSearch("");
    setSector("");
    setRelation("all");
    setPage(1);
  }

  async function submit() {
    if (!picked.length || !reasonOk) return;
    setBusy(true);
    setError(null);
    try {
      const result = await api.post<{ assigned: string[]; moved: string[]; unchanged: string[] }>(
        `/admin/collectors/${collectorId}/places/`,
        { place_ids: picked.map((r) => r.public_id), reason: reason.trim() },
      );
      const parts = [
        result.assigned.length ? `${result.assigned.length} ta joy biriktirildi` : null,
        result.moved.length ? `${result.moved.length} tasi boshqa pattachidan ko'chirildi` : null,
      ].filter(Boolean);
      toast.success(parts.length ? `${parts.join(", ")}.` : "O'zgarish yo'q — joylar allaqachon shu pattachida.");
      onDone();
    } catch (caught) {
      const message = caught instanceof ApiError ? (caught.kind === "validation" ? caught.message : caught.friendlyMessage) : "Xatolik yuz berdi.";
      setError(message);
      toast.error(message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <Drawer
      open
      onClose={onClose}
      width="max-w-4xl"
      title="Joy biriktirish"
      subtitle={`${collectorName} — tanlangan joylar sektoridan qat'i nazar shu pattachiga o'tadi`}
      footer={
        <div className="space-y-3">
          {needsReason ? (
            <Field
              label="Ko'chirish sababi"
              required
              hint={`${moving.length} ta joy boshqa pattachidan ko'chiriladi: ${moving.slice(0, 6).map((r) => `${r.code} (${r.collector?.full_name})`).join(", ")}${moving.length > 6 ? "…" : ""}`}
            >
              <Input value={reason} onChange={(e) => setReason(e.target.value)} placeholder="Masalan: hududlar qayta taqsimlandi" maxLength={300} />
            </Field>
          ) : null}
          {error ? <InlineAlert tone="danger">{error}</InlineAlert> : null}
          <div className="flex flex-wrap items-center justify-between gap-3">
            <p className="text-label text-[var(--color-ink-soft)]" aria-live="polite">
              {picked.length ? (
                <>
                  <b className="num">{picked.length}</b> ta joy tanlandi
                  {moving.length ? <span className="text-[var(--color-warning)]"> · {moving.length} tasi ko'chiriladi</span> : null}
                  <button type="button" onClick={() => setSelected(new Map())} className="ml-2 text-caption font-medium text-[var(--color-brand)] hover:underline">
                    Tozalash
                  </button>
                </>
              ) : (
                "Joylarni tanlang"
              )}
            </p>
            <div className="flex gap-2">
              <Button variant="secondary" onClick={onClose} disabled={busy}>Bekor qilish</Button>
              <Button icon="check" onClick={submit} loading={busy} disabled={!picked.length || !reasonOk}>
                {picked.length ? `${picked.length} ta joyni biriktirish` : "Biriktirish"}
              </Button>
            </div>
          </div>
        </div>
      }
    >
      <div className="-mx-5 -mt-4">
        <FilterBar activeCount={[search.trim(), sector, relation !== "all" ? relation : ""].filter(Boolean).length} onReset={resetFilters} resultCount={list.data?.count ?? null}>
          <SearchInput
            className="min-w-[12rem] flex-1"
            placeholder="Joy kodi yoki sotuvchi"
            aria-label="Joy yoki sotuvchini qidirish"
            value={search}
            onChange={(e) => {
              setSearch(e.target.value);
              setPage(1);
            }}
          />
          <SectorSelect
            className="w-44"
            value={sector}
            onChange={(value) => {
              setSector(value);
              setPage(1);
            }}
          />
        </FilterBar>
        <div className="border-b border-[var(--color-line)] px-4 py-2.5">
          <Segmented
            label="Biriktirma holati"
            value={relation}
            onChange={(value) => {
              setRelation(value);
              setPage(1);
            }}
            options={[
              { value: "all", label: "Barchasi" },
              { value: "unassigned", label: "Joyga biriktirilmagan" },
              { value: "other", label: "Boshqa pattachida" },
              { value: "this", label: "Shu pattachida" },
            ]}
          />
        </div>

        {list.error ? (
          <ApiErrorState error={list.error} onRetry={list.reload} />
        ) : list.initialLoading ? (
          <TableSkeleton rows={8} />
        ) : !rows.length ? (
          filtersActive ? (
            <NoResults onReset={resetFilters} />
          ) : (
            <EmptyState title="Ijaradagi joy yo'q" description="Qamrovingizda faol shartnomali (band) savdo joyi topilmadi." />
          )
        ) : (
          <>
            <Table>
              <caption className="sr-only">Ijaradagi savdo joylari va ularning pattachisi</caption>
              <thead>
                <tr>
                  <Th width="2.5rem">
                    <input
                      type="checkbox"
                      checked={allOnPage}
                      onChange={togglePage}
                      disabled={!selectable.length}
                      aria-label="Sahifadagi barcha joylarni tanlash"
                      className="h-4 w-4 cursor-pointer accent-[var(--color-primary)]"
                    />
                  </Th>
                  <Th>Joy</Th>
                  <Th>Sotuvchi</Th>
                  <Th align="right">Kunlik tarif</Th>
                  <Th>Hozirgi pattachi</Th>
                </tr>
              </thead>
              <tbody>
                {rows.map((row) => {
                  const locked = isLocked(row);
                  const checked = selected.has(row.public_id);
                  return (
                    <Tr key={row.public_id} onClick={locked ? undefined : () => toggle(row)} selected={checked}>
                      <Td>
                        <input
                          type="checkbox"
                          checked={locked || checked}
                          disabled={locked}
                          onChange={() => toggle(row)}
                          onClick={(e) => e.stopPropagation()}
                          aria-label={`${row.code} joyini tanlash`}
                          className="h-4 w-4 cursor-pointer accent-[var(--color-primary)] disabled:cursor-not-allowed"
                        />
                      </Td>
                      <Td>
                        <span className="num font-medium">{row.code}</span>{" "}
                        <span className="text-caption text-[var(--color-ink-muted)]">{row.sector.code} · {row.market_name}</span>
                      </Td>
                      <Td><Truncate max="14rem">{row.seller_name}</Truncate></Td>
                      <Td align="right"><MoneyCell tiyin={row.daily_rate_tiyin} /></Td>
                      <Td><CurrentCollector row={row} collectorId={collectorId} /></Td>
                    </Tr>
                  );
                })}
              </tbody>
            </Table>
            <Pagination count={list.data?.count ?? 0} page={page} pageSize={PAGE_SIZE} onChange={setPage} />
          </>
        )}
      </div>
    </Drawer>
  );
}
