/**
 * Operatsion markaz: ish navbati, risk monitoringi va faollik lentasi.
 *
 * Ish navbati va risklar backendda HISOBLANADI (saqlanmaydi) — manba
 * yozuvlar o'zgarsa, element o'zi yo'qoladi. Risk qarori (tan olindi /
 * hal qilindi) barmoq izi bilan saqlanadi: holat o'zgarsa risk qayta ochiladi.
 */

import { useState, type FormEvent } from "react";
import { Link, useNavigate } from "react-router-dom";

import { ApiErrorState } from "@/components/ApiErrorState";
import { DateRangeFilter } from "@/components/DateRangeFilter";
import { MoneyCell } from "@/components/MoneyCell";
import { StatGrid } from "@/components/StatGrid";
import { StatusBadge } from "@/components/StatusBadge";
import { useToast } from "@/components/Toast";
import {
  Badge,
  Button,
  Card,
  EmptyState,
  Field,
  FilterBar,
  InlineAlert,
  Modal,
  NoResults,
  PageHeader,
  Pagination,
  SearchInput,
  Segmented,
  Select,
  Table,
  TableSkeleton,
  Td,
  Textarea,
  Th,
  Tr,
  type Tone,
} from "@/components/ui";
import { AuditDiff } from "@/components/AuditDiff";
import { useAuth } from "@/features/auth/AuthProvider";
import { ApiError, api, qs } from "@/lib/api";
import { useUrlParam } from "@/lib/filters";
import { formatAge, formatAgo, formatDateTime } from "@/lib/format";
import { formatMoney } from "@/lib/money";
import type { ActivityRow, Paginated, RiskEvent, RiskOverview, WorkQueue } from "@/lib/types";
import { useApi } from "@/lib/useApi";

const PRIORITY: Record<string, { label: string; tone: Tone }> = {
  high: { label: "Yuqori", tone: "danger" },
  medium: { label: "O'rta", tone: "warning" },
  low: { label: "Past", tone: "neutral" },
};

function PriorityBadge({ value }: { value: string }) {
  const p = PRIORITY[value] ?? { label: value, tone: "neutral" as Tone };
  return <Badge value={value} label={p.label} tone={p.tone} />;
}

const ROLE_LABEL: Record<string, string> = {
  COLLECTOR: "Pattachi",
  CASHIER: "Kassir",
  MARKET_ADMIN: "Bozor admini",
  SECTOR_MANAGER: "Sektor boshlig'i",
  SUPPORT_OPERATOR: "Operator",
  FINANCE: "Moliya",
  SUPER_ADMIN: "Bosh admin",
  OWNER: "Egasi",
};

// ================================================================ ish navbati
export function WorkQueuePage() {
  const navigate = useNavigate();
  const [category, setCategory] = useUrlParam("category");
  const [priority, setPriority] = useUrlParam("priority");
  const [page, setPage] = useUrlParam("page", "1");
  const { data, initialLoading, error, reload } = useApi<WorkQueue>(
    `/admin/work-queue/${qs({ category, priority, page, page_size: 50 })}`,
    { refreshMs: 60_000 },
  );
  const summary = data?.summary ?? {};
  const totalHigh = Object.values(summary).reduce((sum, s) => sum + s.high, 0);
  const totalCount = Object.values(summary).reduce((sum, s) => sum + s.count, 0);
  const reset = () => { setCategory(""); setPriority(""); };

  return (
    <>
      <PageHeader
        title="Ish navbati"
        description="Hozir kimdir harakat qilishi kerak bo'lgan barcha narsalar — bitta ro'yxatda, muhimligi bo'yicha. Har 60 soniyada yangilanadi."
      />
      <StatGrid
        loading={initialLoading}
        columns={3}
        className="mb-4"
        items={[
          { label: "Jami vazifa", value: totalCount },
          { label: "Yuqori muhim", value: totalHigh, tone: totalHigh ? "negative" : "muted" },
          { label: "Turlar", value: Object.keys(summary).length },
        ]}
      />
      {data && Object.keys(summary).length ? (
        <div className="mb-4 flex flex-wrap gap-2">
          {Object.entries(summary).map(([key, s]) => (
            <button
              key={key}
              type="button"
              onClick={() => { setCategory(category === key ? "" : key); setPage("1"); }}
              className={`rounded-[var(--radius-control)] border px-3 py-1.5 text-left text-[13px] ${category === key ? "border-[var(--color-brand)] bg-[var(--color-brand-soft)]" : "border-[var(--color-line)] bg-[var(--color-surface)] hover:border-[var(--color-line-strong)]"}`}
            >
              <span className="font-medium">{data.categories[key] ?? key}</span>
              <span className="num ml-2 text-[var(--color-ink-muted)]">{s.count}</span>
              {s.high ? <span className="num ml-1 text-[var(--color-danger)]">({s.high} yuqori)</span> : null}
            </button>
          ))}
        </div>
      ) : null}
      <Card padded={false}>
        <FilterBar activeCount={[category, priority].filter(Boolean).length} onReset={reset} resultCount={data?.count ?? null}>
          <Select className="w-52" aria-label="Tur" value={category} onChange={(e) => { setCategory(e.target.value); setPage("1"); }}>
            <option value="">Barcha turlar</option>
            {Object.entries(data?.categories ?? {}).map(([key, label]) => <option key={key} value={key}>{label}</option>)}
          </Select>
          <Segmented
            label="Muhimlik"
            value={priority || "all"}
            onChange={(value) => { setPriority(value === "all" ? "" : value); setPage("1"); }}
            options={[{ value: "all", label: "Barchasi" }, { value: "high", label: "Yuqori" }, { value: "medium", label: "O'rta" }, { value: "low", label: "Past" }]}
          />
        </FilterBar>
        {error ? (
          <ApiErrorState error={error} title="Ish navbati yuklanmadi" onRetry={reload} />
        ) : initialLoading ? (
          <TableSkeleton />
        ) : !data?.results.length ? (
          category || priority ? <NoResults onReset={reset} /> : <EmptyState title="Navbat bo'sh" description="Hozir hech qanday vazifa kutmayapti." />
        ) : (
          <>
            <Table sticky>
              <thead>
                <tr><Th>Muhimlik</Th><Th>Vazifa</Th><Th>Obyekt</Th><Th align="right">Summa</Th><Th align="right">Kutmoqda</Th><Th>Mas'ul</Th><Th>Amal</Th></tr>
              </thead>
              <tbody>
                {data.results.map((item, index) => (
                  <Tr key={`${item.link}-${index}`} onClick={() => navigate(item.link)}>
                    <Td><PriorityBadge value={item.priority} /></Td>
                    <Td>
                      <span className="block font-medium">{item.title}</span>
                      <span className="block text-xs text-[var(--color-ink-muted)]">{data.categories[item.category] ?? item.category} · {item.detail}</span>
                    </Td>
                    <Td className="text-xs">{item.object}</Td>
                    <Td align="right">{item.amount_tiyin === null ? "—" : <MoneyCell tiyin={item.amount_tiyin} />}</Td>
                    <Td align="right" className="num text-xs">{item.age_seconds === null ? "—" : formatAge(item.age_seconds)}</Td>
                    <Td className="text-xs">{ROLE_LABEL[item.responsible_role] ?? item.responsible_role}</Td>
                    <Td><Link to={item.link} onClick={(e) => e.stopPropagation()} className="text-xs font-medium text-[var(--color-brand)] hover:underline">{item.action} →</Link></Td>
                  </Tr>
                ))}
              </tbody>
            </Table>
            <Pagination count={data.count} page={Number(page) || 1} pageSize={50} onChange={(next) => setPage(String(next))} />
          </>
        )}
      </Card>
    </>
  );
}

// ================================================================ risk
const RISK_STATUS: Record<string, { label: string; tone: Tone }> = {
  OPEN: { label: "Ochiq", tone: "danger" },
  ACKNOWLEDGED: { label: "Ko'rib chiqilmoqda", tone: "warning" },
  RESOLVED: { label: "Hal qilingan", tone: "success" },
};

export function RiskPage() {
  const { can } = useAuth();
  const navigate = useNavigate();
  const [type, setType] = useUrlParam("type");
  const [severity, setSeverity] = useUrlParam("severity");
  const [status, setStatus] = useUrlParam("status", "OPEN");
  const [page, setPage] = useUrlParam("page", "1");
  const [review, setReview] = useState<RiskEvent | null>(null);
  const { data, initialLoading, error, reload } = useApi<RiskOverview>(
    `/admin/risk/overview/${qs({ type, severity, status: status === "all" ? "" : status, page })}`,
    { refreshMs: 120_000 },
  );
  const reset = () => { setType(""); setSeverity(""); setStatus("OPEN"); };
  const canReview = can("cash.dispute_resolve");

  return (
    <>
      <PageHeader
        title="Risk monitoringi"
        description="Firibgarlik va xatolik belgilari avtomatik aniqlanadi. Qaror izoh bilan saqlanadi; holat o'zgarsa risk qayta ochiladi."
      />
      <StatGrid
        loading={initialLoading}
        columns={4}
        className="mb-4"
        items={[
          { label: "Ochiq", value: data?.summary.open ?? 0, tone: data?.summary.open ? "negative" : "muted" },
          { label: "Yuqori (ochiq)", value: data?.summary.high_open ?? 0, tone: data?.summary.high_open ? "negative" : "muted" },
          { label: "Ko'rib chiqilmoqda", value: data?.summary.acknowledged ?? 0, tone: "warning" },
          { label: "Hal qilingan", value: data?.summary.resolved ?? 0, tone: "positive" },
        ]}
      />
      <Card padded={false}>
        <FilterBar activeCount={[type, severity, status !== "OPEN" ? status : ""].filter(Boolean).length} onReset={reset} resultCount={data?.count ?? null}>
          <Select className="w-64" aria-label="Risk turi" value={type} onChange={(e) => { setType(e.target.value); setPage("1"); }}>
            <option value="">Barcha turlar</option>
            {Object.entries(data?.types ?? {}).map(([key, label]) => (
              <option key={key} value={key}>{label}{data?.summary.by_type[key] ? ` (${data.summary.by_type[key]})` : ""}</option>
            ))}
          </Select>
          <Select className="w-36" aria-label="Darajasi" value={severity} onChange={(e) => { setSeverity(e.target.value); setPage("1"); }}>
            <option value="">Har qanday daraja</option>
            <option value="high">Yuqori</option>
            <option value="medium">O'rta</option>
            <option value="low">Past</option>
          </Select>
          <Segmented
            label="Holat"
            value={status || "OPEN"}
            onChange={(value) => { setStatus(value); setPage("1"); }}
            options={[{ value: "OPEN", label: "Ochiq" }, { value: "ACKNOWLEDGED", label: "Ko'rilmoqda" }, { value: "RESOLVED", label: "Hal qilingan" }, { value: "all", label: "Barchasi" }]}
          />
        </FilterBar>
        {error ? (
          <ApiErrorState error={error} title="Risklar yuklanmadi" onRetry={reload} />
        ) : initialLoading ? (
          <TableSkeleton />
        ) : !data?.results.length ? (
          <EmptyState title={status === "OPEN" ? "Ochiq risk yo'q" : "Risk topilmadi"} description="Tizim hozircha shubhali holatni aniqlamadi." />
        ) : (
          <>
            <Table sticky>
              <thead>
                <tr><Th>Daraja</Th><Th>Risk</Th><Th>Obyekt</Th><Th align="right">Summa</Th><Th>Oxirgi belgi</Th><Th>Holat</Th><Th align="right">Amal</Th></tr>
              </thead>
              <tbody>
                {data.results.map((event) => (
                  <Tr key={event.key} onClick={() => navigate(event.link)}>
                    <Td><PriorityBadge value={event.severity} /></Td>
                    <Td>
                      <span className="block font-medium">{event.title}</span>
                      <span className="block max-w-[26rem] text-xs text-[var(--color-ink-muted)]">{event.reason}</span>
                    </Td>
                    <Td className="text-xs">{event.entity}</Td>
                    <Td align="right">{event.amount_tiyin === null ? "—" : <MoneyCell tiyin={event.amount_tiyin} />}</Td>
                    <Td className="text-xs">{formatAgo(event.last_seen)}</Td>
                    <Td>
                      <Badge value={event.status} label={RISK_STATUS[event.status]?.label ?? event.status} tone={RISK_STATUS[event.status]?.tone ?? "neutral"} />
                      {event.review ? <span className="block text-[11px] text-[var(--color-ink-muted)]" title={event.review.note}>{event.review.by} · {formatDateTime(event.review.at)}</span> : null}
                    </Td>
                    <Td align="right">
                      {canReview && event.status !== "RESOLVED" ? (
                        <Button size="sm" variant="secondary" onClick={(e) => { e.stopPropagation(); setReview(event); }}>Qaror</Button>
                      ) : null}
                    </Td>
                  </Tr>
                ))}
              </tbody>
            </Table>
            <Pagination count={data.count} page={Number(page) || 1} pageSize={25} onChange={(next) => setPage(String(next))} />
          </>
        )}
      </Card>
      {review ? <RiskReviewModal event={review} onClose={() => setReview(null)} onDone={() => { setReview(null); reload(); }} /> : null}
    </>
  );
}

function RiskReviewModal({ event, onClose, onDone }: { event: RiskEvent; onClose: () => void; onDone: () => void }) {
  const toast = useToast();
  const [status, setStatus] = useState<"ACKNOWLEDGED" | "RESOLVED">(event.status === "ACKNOWLEDGED" ? "RESOLVED" : "ACKNOWLEDGED");
  const [note, setNote] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  async function submit(e: FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      await api.post(`/admin/risk/events/${encodeURIComponent(event.key)}/review/`, { status, note: note.trim() });
      toast.success(status === "RESOLVED" ? "Risk hal qilindi deb belgilandi" : "Risk ko'rib chiqilmoqda");
      onDone();
    } catch (caught) {
      setError(caught instanceof ApiError ? (caught.kind === "validation" ? caught.message : caught.friendlyMessage) : "Saqlanmadi.");
    } finally {
      setBusy(false);
    }
  }
  return (
    <Modal
      open
      onClose={onClose}
      title={event.title}
      description="Qaror auditga yoziladi. Risk sababi keyin o'zgarsa (summa oshsa va h.k.), u avtomatik qayta ochiladi."
      footer={
        <>
          <Button variant="secondary" onClick={onClose}>Yopish</Button>
          <Button type="submit" form="risk-review" loading={busy} disabled={note.trim().length < 3}>Saqlash</Button>
        </>
      }
    >
      <form id="risk-review" onSubmit={submit} className="space-y-4">
        <p className="text-[13px] text-[var(--color-ink-soft)]">{event.reason}{event.amount_tiyin !== null ? ` · ${formatMoney(event.amount_tiyin)}` : ""}</p>
        <Field label="Qaror">
          <Select value={status} onChange={(e) => setStatus(e.target.value as "ACKNOWLEDGED" | "RESOLVED")}>
            <option value="ACKNOWLEDGED">Tan olindi — ko'rib chiqilmoqda</option>
            <option value="RESOLVED">Hal qilindi</option>
          </Select>
        </Field>
        <Field label="Izoh" required hint="Nima tekshirildi va qanday chora ko'rildi (kamida 3 belgi)">
          <Textarea rows={3} value={note} onChange={(e) => setNote(e.target.value)} maxLength={500} />
        </Field>
        {error ? <InlineAlert tone="danger">{error}</InlineAlert> : null}
      </form>
    </Modal>
  );
}

// ================================================================ faollik
const ACTIVITY_LABEL: Record<string, string> = {
  payments: "To'lovlar",
  cash: "Naqd",
  handovers: "Kassa",
  admin: "Admin amallari",
  security: "Xavfsizlik",
  support: "Murojaatlar",
};

export function ActivityPage() {
  const [type, setType] = useUrlParam("type");
  const [search, setSearch] = useUrlParam("search");
  const [from, setFrom] = useUrlParam("date_from");
  const [to, setTo] = useUrlParam("date_to");
  const [page, setPage] = useUrlParam("page", "1");
  const [open, setOpen] = useState<number | null>(null);
  const { data, initialLoading, error, reload } = useApi<Paginated<ActivityRow> & { types: string[] }>(
    `/admin/activity/${qs({ type, search, date_from: from, date_to: to, page })}`,
    { refreshMs: 30_000 },
  );
  const activeCount = [type, search, from, to].filter(Boolean).length;
  const reset = () => { setType(""); setSearch(""); setFrom(""); setTo(""); };
  return (
    <>
      <PageHeader title="Faollik markazi" description="Tizimda kim nima qildi — real vaqtga yaqin lenta (30 soniyada yangilanadi), sizning qamrovingiz bilan cheklangan." />
      <Card padded={false}>
        <FilterBar activeCount={activeCount} onReset={reset} resultCount={data?.count ?? null}>
          <SearchInput className="min-w-[12rem] flex-1" placeholder="Kim bajargan" aria-label="Qidirish" value={search} onChange={(e) => { setSearch(e.target.value); setPage("1"); }} />
          <Segmented
            label="Turi"
            value={type || "all"}
            onChange={(value) => { setType(value === "all" ? "" : value); setPage("1"); }}
            options={[{ value: "all", label: "Barchasi" }, ...(data?.types ?? Object.keys(ACTIVITY_LABEL)).map((t) => ({ value: t, label: ACTIVITY_LABEL[t] ?? t }))]}
          />
          <DateRangeFilter from={from} to={to} onChange={(next) => { setFrom(next.from); setTo(next.to); setPage("1"); }} />
        </FilterBar>
        {error ? (
          <ApiErrorState error={error} title="Faollik yuklanmadi" onRetry={reload} />
        ) : initialLoading ? (
          <TableSkeleton />
        ) : !data?.results.length ? (
          activeCount ? <NoResults onReset={reset} /> : <EmptyState title="Faollik yo'q" />
        ) : (
          <>
            <ul className="divide-y divide-[var(--color-line-soft)]">
              {data.results.map((row) => {
                const expandable = Boolean(row.before || row.after);
                return (
                  <li key={row.id} className="px-4 py-2.5">
                    <div className="flex flex-wrap items-start justify-between gap-2">
                      <div className="min-w-0">
                        <p className="text-[13px]">
                          <span className="font-medium">{row.actor_label || "Tizim"}</span>
                          <span className="text-[var(--color-ink-soft)]"> — {row.label}</span>
                          {row.outcome === "FAILURE" ? <span className="ml-2"><StatusBadge value="FAILURE" /></span> : null}
                        </p>
                        <p className="text-xs text-[var(--color-ink-muted)]">
                          {ACTIVITY_LABEL[row.category ?? ""] ?? row.category ?? "—"}
                          {row.entity_link ? <> · <Link className="text-[var(--color-brand)] hover:underline" to={row.entity_link}>{row.entity_type} →</Link></> : row.entity_type ? ` · ${row.entity_type}` : ""}
                          {expandable ? (
                            <button type="button" className="ml-2 text-[var(--color-brand)] hover:underline" onClick={() => setOpen(open === row.id ? null : row.id)}>
                              {open === row.id ? "yopish" : "o'zgarish"}
                            </button>
                          ) : null}
                        </p>
                      </div>
                      <span className="num shrink-0 text-xs text-[var(--color-ink-muted)]" title={formatDateTime(row.created_at)}>{formatAgo(row.created_at)}</span>
                    </div>
                    {open === row.id ? <div className="mt-2 rounded-[var(--radius-control)] border border-[var(--color-line)] px-3"><AuditDiff before={row.before} after={row.after} /></div> : null}
                  </li>
                );
              })}
            </ul>
            <Pagination count={data.count} page={Number(page) || 1} pageSize={25} onChange={(next) => setPage(String(next))} />
          </>
        )}
      </Card>
    </>
  );
}
