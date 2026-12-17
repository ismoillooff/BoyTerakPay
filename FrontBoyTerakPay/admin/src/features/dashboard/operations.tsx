/**
 * Dashboard'ning operatsion vidjetlari: «bugun nima qilish kerak»,
 * tezkor amallar, pattachilar reytingi, so'nggi to'lovlar, tizim holati.
 *
 * Hammasi mavjud endpointlardan: `operations/summary/`, `payments/`,
 * `analytics/collectors/`, `operations/system-health/`. Ma'lumot bo'lmasa —
 * bo'sh holat; hech qayerda soxta (mock) raqam yo'q.
 */

import { useState } from "react";
import { Link, useNavigate } from "react-router-dom";

import { ApiErrorState } from "@/components/ApiErrorState";
import { Icon, type IconName } from "@/components/Icon";
import { MoneyCell } from "@/components/MoneyCell";
import {
  Badge,
  ButtonLink,
  EmptyState,
  ProgressBar,
  Section,
  Segmented,
  Skeleton,
  Table,
  Td,
  Th,
  Tr,
} from "@/components/ui";
import { useAuth } from "@/features/auth/AuthProvider";
import type { CollectorRow, PageResponse } from "@/lib/analytics";
import { useGlobalFilters } from "@/lib/filters";
import { formatAgo, formatDateTime } from "@/lib/format";
import { formatPercent } from "@/lib/money";
import type { ActivityRow, CashChainBoard, Paginated, WorkQueue } from "@/lib/types";
import { useApi } from "@/lib/useApi";

const REFRESH_MS = 5 * 60 * 1000;

// ---------------------------------------------------------------- bugungi navbat
export interface OpsSummary {
  stale_payments: number;
  pending_handovers: number;
  open_disputes: number;
  open_support: number;
  open_issues: number;
}

interface QueueItem {
  key: keyof OpsSummary;
  label: string;
  hint: string;
  href: string;
  icon: IconName;
  permission: string;
  severity: "danger" | "warning";
}

const QUEUE: QueueItem[] = [
  { key: "stale_payments", label: "Osilib qolgan to'lovlar", hint: "30 daqiqadan ortiq PENDING", href: "/reconciliation", icon: "reconcile", permission: "payment.view", severity: "danger" },
  { key: "open_disputes", label: "Ochiq nizolar", hint: "Naqd e'loni yoki topshiriq bo'yicha", href: "/disputes", icon: "dispute", permission: "report.view", severity: "danger" },
  { key: "pending_handovers", label: "Kassir tasdig'ini kutmoqda", hint: "Pattachi → kassa topshiriqlari", href: "/handovers?status=PENDING", icon: "handover", permission: "cashbox.view", severity: "warning" },
  { key: "open_support", label: "Javobsiz murojaatlar", hint: "Sotuvchilardan", href: "/support", icon: "support", permission: "report.view", severity: "warning" },
  { key: "open_issues", label: "Maydon muammolari", hint: "Pattachilardan", href: "/issues", icon: "issue", permission: "report.view", severity: "warning" },
];

/**
 * «Bugun admin nima qilishi kerak?» — ochiq ishlar navbati. Har bir katak
 * tegishli ro'yxatga olib boradi. Nol bo'lsa kulrang va «✓» — ko'z ilg'amaydi.
 */
export function TodayQueue({ state }: { state: ReturnType<typeof useApi<OpsSummary>> }) {
  const { can } = useAuth();
  const items = QUEUE.filter((item) => can(item.permission));
  const data = state.data;
  const open = data ? items.reduce((sum, item) => sum + (data[item.key] ?? 0), 0) : null;

  return (
    <Section
      title="Bugungi navbat"
      description="Aralashuv kutayotgan ochiq ishlar — joriy holat"
      bodyClassName="p-0"
      actions={
        open === null ? null : open ? (
          <Badge value="PENDING" tone="warning" label={`${open} ta ochiq`} />
        ) : (
          <Badge value="SUCCESS" tone="success" label="Navbat bo'sh" />
        )
      }
    >
      {state.error ? (
        <ApiErrorState compact error={state.error} title="Navbat yuklanmadi" onRetry={state.reload} />
      ) : (
        <ul className="grid divide-y divide-[var(--color-line-soft)] sm:grid-cols-2 sm:divide-y-0 lg:grid-cols-5">
          {items.map((item, index) => {
            const count = data?.[item.key] ?? 0;
            const active = count > 0;
            const tone = active
              ? item.severity === "danger"
                ? "bg-[var(--color-danger-soft)] text-[var(--color-danger)]"
                : "bg-[var(--color-warning-soft)] text-[var(--color-warning)]"
              : "bg-[var(--color-surface-sunken)] text-[var(--color-ink-muted)]";
            return (
              <li
                key={item.key}
                className={`min-w-0 ${index ? "sm:border-l sm:border-[var(--color-line-soft)]" : ""} ${index >= 2 ? "sm:border-t lg:border-t-0" : ""}`}
              >
                <Link to={item.href} className="group flex h-full items-start gap-3 px-4 py-3 hover:bg-[var(--color-surface-muted)]">
                  <span className={`flex h-8 w-8 shrink-0 items-center justify-center rounded-[var(--radius-control)] ${tone}`} aria-hidden="true">
                    <Icon name={active ? item.icon : "check"} size={16} />
                  </span>
                  <span className="min-w-0 flex-1">
                    {state.initialLoading ? (
                      <Skeleton className="h-6 w-10" />
                    ) : (
                      <span className={`num block text-[20px] font-semibold leading-6 ${active ? "" : "text-[var(--color-ink-muted)]"}`}>{count}</span>
                    )}
                    <span className="block truncate text-label font-medium">{item.label}</span>
                    <span className="block truncate text-caption text-[var(--color-ink-muted)]">{active ? item.hint : "Ochiq ish yo'q"}</span>
                  </span>
                </Link>
              </li>
            );
          })}
        </ul>
      )}
    </Section>
  );
}

// ---------------------------------------------------------------- tezkor amallar
const ACTIONS: Array<{ label: string; to: string; icon: IconName; permission: string }> = [
  { label: "Sotuvchi qo'shish", to: "/sellers/new", icon: "plus", permission: "user.create" },
  { label: "Pattachi qo'shish", to: "/collectors/new", icon: "plus", permission: "user.create" },
  { label: "Qarzdorlar", to: "/debtors", icon: "debt", permission: "billing.view" },
  { label: "Xato to'lovlar", to: "/payments?status=FAILED", icon: "payment", permission: "payment.view" },
  { label: "Kassa jurnali", to: "/cashbox", icon: "cashbox", permission: "cashbox.view" },
  { label: "Hisobotlar", to: "/reports", icon: "report", permission: "report.view" },
];

export function QuickActions() {
  const { can } = useAuth();
  const allowed = ACTIONS.filter((a) => can(a.permission));
  if (!allowed.length) return null;
  return (
    <nav aria-label="Tezkor amallar" className="flex flex-wrap gap-2">
      {allowed.map((action) => (
        <ButtonLink key={action.to} to={action.to} icon={action.icon} variant="secondary" size="sm">
          {action.label}
        </ButtonLink>
      ))}
    </nav>
  );
}

// ---------------------------------------------------------------- pattachilar
type CollectorSort = "collection_rate" | "-cash_in_hand_tiyin";

export function CollectorRankingCard() {
  const navigate = useNavigate();
  const { can } = useAuth();
  const { query, ready } = useGlobalFilters("today");
  const showCash = can("cashbox.view");
  const [sort, setSort] = useState<CollectorSort>("collection_rate");
  const state = useApi<PageResponse<CollectorRow>>(
    ready ? `/admin/analytics/collectors/?${query({ sort, page_size: 6 })}` : null,
    { refreshMs: REFRESH_MS },
  );
  const rows = state.data?.results;

  return (
    <Section
      title="Pattachilar reytingi"
      description={sort === "collection_rate" ? "Eng past undirish darajasidan boshlab" : "Qo'lida eng ko'p naqd qolganlar — kassaga topshirilmagan"}
      bodyClassName="p-0"
      actions={
        <>
          {showCash ? (
            <Segmented
              label="Reyting mezoni"
              value={sort}
              onChange={setSort}
              options={[
                { value: "collection_rate", label: "Undirish" },
                { value: "-cash_in_hand_tiyin", label: "Qo'ldagi naqd" },
              ]}
            />
          ) : null}
          <Link to={`/collectors?sort=${sort}`} className="-my-1 inline-flex min-h-6 items-center text-caption font-medium text-[var(--color-brand)] hover:underline">
            Barchasi
          </Link>
        </>
      }
    >
      {state.error ? (
        <ApiErrorState compact error={state.error} title="Pattachilar yuklanmadi" onRetry={state.reload} />
      ) : !rows ? (
        <div className="space-y-2 p-4">{Array.from({ length: 5 }).map((_, i) => <Skeleton key={i} className="h-10" />)}</div>
      ) : !rows.length ? (
        <EmptyState compact icon="collector" title="Pattachilar yo'q" description="Qamrovingizdagi sektorlarga pattachi biriktirilmagan." />
      ) : (
        <Table>
          <caption className="sr-only">Pattachilar reytingi</caption>
          <thead>
            <tr>
              <Th>Pattachi</Th>
              <Th width="30%">Undirish</Th>
              <Th align="right">Undirildi</Th>
              {showCash ? <Th align="right">Qo'lida</Th> : null}
              <Th align="right">Portfel qarzi</Th>
            </tr>
          </thead>
          <tbody>
            {rows.map((row) => (
              <Tr key={row.public_id} onClick={() => navigate(`/collectors/${row.public_id}`)}>
                <Td>
                  <span className="block max-w-[14rem] truncate font-medium" title={row.full_name}>{row.full_name}</span>
                  <span className="block max-w-[14rem] truncate text-caption text-[var(--color-ink-muted)]">
                    {row.sectors.map((s) => s.code).join(", ") || "sektor yo'q"} · {row.assigned_shops} joy · {formatAgo(row.last_activity_at)}
                  </span>
                </Td>
                <Td>
                  <div className="flex items-center gap-2">
                    <span className="num w-12 shrink-0 text-right font-semibold">{formatPercent(row.collection_rate)}</span>
                    <div className="min-w-12 flex-1"><ProgressBar value={row.collection_rate} label={`${row.full_name} undirish darajasi`} /></div>
                  </div>
                </Td>
                <Td align="right"><MoneyCell tiyin={row.collected_tiyin} short tone="positive" /></Td>
                {showCash ? (
                  <Td align="right">
                    <MoneyCell tiyin={row.cash_in_hand_tiyin} short tone={row.cash_in_hand_tiyin ? "cash" : "muted"} zeroDash />
                    {row.pending_handover_count ? (
                      <span className="ml-1.5 align-middle"><Badge value="PENDING" label={`${row.pending_handover_count} yo'lda`} /></span>
                    ) : null}
                  </Td>
                ) : null}
                <Td align="right"><MoneyCell tiyin={row.portfolio_debt_tiyin} short tone={row.portfolio_debt_tiyin > 0 ? "debt" : "muted"} zeroDash /></Td>
              </Tr>
            ))}
          </tbody>
        </Table>
      )}
    </Section>
  );
}

// ---------------------------------------------------------------- so'nggi to'lovlar
interface RecentPayment {
  public_id: string;
  created_at: string;
  seller_name: string | null;
  market_place_code: string | null;
  method: string;
  provider: string | null;
  amount_tiyin: number;
  status: string;
}

export function RecentPaymentsCard() {
  const [filter, setFilter] = useState<"all" | "FAILED">("all");
  const state = useApi<Paginated<RecentPayment>>(
    `/admin/payments/?page_size=8${filter === "FAILED" ? "&status=FAILED" : ""}`,
    { refreshMs: REFRESH_MS },
  );
  const rows = state.data?.results;
  return (
    <Section
      title="So'nggi to'lovlar"
      bodyClassName="p-0"
      actions={
        <>
          <Segmented
            label="To'lov filtri"
            value={filter}
            onChange={setFilter}
            options={[
              { value: "all", label: "Barchasi" },
              { value: "FAILED", label: "Xato" },
            ]}
          />
          <Link to={filter === "FAILED" ? "/payments?status=FAILED" : "/payments"} className="-my-1 inline-flex min-h-6 items-center text-caption font-medium text-[var(--color-brand)] hover:underline">
            Barchasi
          </Link>
        </>
      }
    >
      {state.error ? (
        <ApiErrorState compact error={state.error} title="To'lovlar yuklanmadi" onRetry={state.reload} />
      ) : !rows ? (
        <div className="space-y-2 p-4">{Array.from({ length: 6 }).map((_, i) => <Skeleton key={i} className="h-10" />)}</div>
      ) : !rows.length ? (
        filter === "FAILED" ? (
          <EmptyState compact icon="check" title="Xato to'lov yo'q" description="Oxirgi to'lovlar orasida muvaffaqiyatsizi topilmadi." />
        ) : (
          <EmptyState compact icon="payment" title="To'lovlar hali yo'q" />
        )
      ) : (
        <ul className="divide-y divide-[var(--color-line-soft)]">
          {rows.map((p) => (
            <li key={p.public_id}>
              <Link to={`/payments/${p.public_id}`} className="flex items-center justify-between gap-3 px-4 py-2.5 hover:bg-[var(--color-surface-muted)]">
                <span className="min-w-0">
                  <span className="block truncate text-body font-medium">{p.seller_name ?? "—"}</span>
                  <span className="block truncate text-caption text-[var(--color-ink-muted)]">
                    {formatDateTime(p.created_at)}
                    {p.market_place_code ? ` · ${p.market_place_code}` : ""}
                  </span>
                </span>
                <span className="flex shrink-0 flex-col items-end gap-1">
                  <MoneyCell tiyin={p.amount_tiyin} className="text-body font-semibold" />
                  <span className="flex gap-1">
                    <Badge value={p.provider ?? p.method} />
                    <Badge value={p.status} />
                  </span>
                </span>
              </Link>
            </li>
          ))}
        </ul>
      )}
    </Section>
  );
}

// ---------------------------------------------------------------- tizim holati
interface SystemHealth {
  healthy: boolean;
  database: { healthy: boolean };
  disk: { healthy: boolean; warning: boolean; used_percent: number };
  backup: { healthy: boolean; configured: boolean; fresh: boolean; age_seconds: number | null };
  billing: { healthy: boolean; missing_charges_count: number; generation_errors: number };
  payments: { stale_pending: number };
  notifications: { healthy: boolean };
  checked_at: string;
}

function HealthTile({ label, ok, warn = false, detail }: { label: string; ok: boolean; warn?: boolean; detail: string }) {
  const state = !ok ? "danger" : warn ? "warning" : "success";
  const style = {
    success: { dot: "bg-[var(--color-success)]", text: "Ishlayapti", icon: "check" as const },
    warning: { dot: "bg-[var(--color-warning)]", text: "Diqqat", icon: "clock" as const },
    danger: { dot: "bg-[var(--color-danger)]", text: "Muammo", icon: "alert" as const },
  }[state];
  return (
    <li className="min-w-0 px-4 py-3">
      <p className="flex items-center gap-1.5 text-label font-medium">
        <span className={`h-2 w-2 shrink-0 rounded-full ${style.dot}`} aria-hidden="true" />
        <span className="truncate">{label}</span>
      </p>
      <p className="mt-0.5 flex items-center gap-1 text-caption text-[var(--color-ink-soft)]">
        <Icon name={style.icon} size={12} className="shrink-0" />
        <span className="font-medium">{style.text}</span>
        <span className="truncate text-[var(--color-ink-muted)]">· {detail}</span>
      </p>
    </li>
  );
}

/** Kichik tizim holati — faqat `billing.health_view` ruxsati bo'lsa. */
export function SystemHealthStrip() {
  const { can } = useAuth();
  const allowed = can("billing.health_view");
  const state = useApi<SystemHealth>(allowed ? "/admin/operations/system-health/" : null, { refreshMs: REFRESH_MS });
  if (!allowed) return null;
  const h = state.data;
  return (
    <Section
      title="Tizim holati"
      description={h ? `Tekshirildi: ${formatAgo(h.checked_at)}` : "Ma'lumotlar bazasi, hisoblash, zaxira va bildirishnomalar"}
      bodyClassName="p-0"
      actions={<Link to="/settings" className="-my-1 inline-flex min-h-6 items-center text-caption font-medium text-[var(--color-brand)] hover:underline">Batafsil</Link>}
    >
      {state.error ? (
        <ApiErrorState compact error={state.error} title="Holat yuklanmadi" onRetry={state.reload} />
      ) : !h ? (
        <div className="grid gap-2 p-4 sm:grid-cols-3 xl:grid-cols-6">{Array.from({ length: 6 }).map((_, i) => <Skeleton key={i} className="h-10" />)}</div>
      ) : (
        <ul className="grid divide-y divide-[var(--color-line-soft)] sm:grid-cols-3 sm:divide-y-0 xl:grid-cols-6">
          <HealthTile label="Ma'lumotlar bazasi" ok={h.database.healthy} detail={h.database.healthy ? "ulanish bor" : "ulanib bo'lmadi"} />
          <HealthTile
            label="Kunlik hisoblash"
            ok={h.billing.healthy}
            detail={h.billing.healthy ? "hisoblanmalar to'liq" : `${h.billing.missing_charges_count} yetishmaydi · ${h.billing.generation_errors} xato`}
          />
          <HealthTile
            label="To'lovlar"
            ok={h.payments.stale_pending === 0}
            detail={h.payments.stale_pending ? `${h.payments.stale_pending} ta osilib qolgan` : "osilib qolgani yo'q"}
          />
          <HealthTile label="Bildirishnomalar" ok={h.notifications.healthy} detail={h.notifications.healthy ? "yetkazilmoqda" : "navbatda muammo"} />
          <HealthTile
            label="Zaxira nusxa"
            ok={h.backup.healthy}
            detail={!h.backup.configured ? "sozlanmagan" : h.backup.age_seconds !== null ? `${Math.round(h.backup.age_seconds / 3600)} soat oldin` : "topilmadi"}
          />
          <HealthTile label="Disk" ok={h.disk.healthy} warn={h.disk.warning} detail={`${h.disk.used_percent}% band`} />
        </ul>
      )}
    </Section>
  );
}

// ---------------------------------------------------------------- ish navbati (qisqa)
/** Ish navbatining eng muhim 6 ta elementi. To'liq ro'yxat — /work-queue. */
export function WorkQueueCard() {
  const navigate = useNavigate();
  const state = useApi<WorkQueue>("/admin/work-queue/?page_size=6", { refreshMs: 60_000 });
  // `summary` yo'q bo'lsa ham kartochka yiqilmasin: bitta vidjetning javob
  // shakli o'zgarishi butun dashboard'ni o'chirib qo'ymasligi kerak.
  const total = state.data
    ? Object.values(state.data.summary ?? {}).reduce((sum, s) => sum + s.count, 0)
    : null;
  return (
    <Section
      title="Ish navbati"
      description="Hozir harakat talab qiladigan vazifalar — muhimligi bo'yicha"
      bodyClassName="p-0"
      actions={<ButtonLink to="/work-queue" variant="ghost" size="sm">{total === null ? "Barchasi" : `Barchasi (${total})`}</ButtonLink>}
    >
      {state.error ? (
        <ApiErrorState compact error={state.error} title="Navbat yuklanmadi" onRetry={state.reload} />
      ) : state.initialLoading ? (
        <div className="space-y-2 p-4">{Array.from({ length: 4 }, (_, i) => <Skeleton key={i} className="h-8" />)}</div>
      ) : !state.data?.results.length ? (
        <EmptyState compact title="Navbat bo'sh" description="Hech qanday vazifa kutmayapti." />
      ) : (
        <Table>
          <tbody>
            {state.data.results.map((item, index) => (
              <Tr key={`${item.link}-${index}`} onClick={() => navigate(item.link)}>
                <Td className="w-20"><Badge value={item.priority} tone={item.priority === "high" ? "danger" : item.priority === "medium" ? "warning" : "neutral"} label={item.priority === "high" ? "Yuqori" : item.priority === "medium" ? "O'rta" : "Past"} /></Td>
                <Td>
                  <span className="block truncate font-medium">{item.title}</span>
                  <span className="block truncate text-caption text-[var(--color-ink-muted)]">{item.object}</span>
                </Td>
                <Td align="right">{item.amount_tiyin === null ? null : <MoneyCell tiyin={item.amount_tiyin} short />}</Td>
                <Td align="right" className="whitespace-nowrap text-caption text-[var(--color-ink-muted)]">{formatAgo(item.created_at)}</Td>
              </Tr>
            ))}
          </tbody>
        </Table>
      )}
    </Section>
  );
}

// ---------------------------------------------------------------- naqd zanjiri (bugun)
/** Bugungi naqd zanjiri bosqichlari — kartalar tegishli ro'yxatga olib boradi. */
export function CashChainStrip() {
  const state = useApi<CashChainBoard>("/admin/cash-chain/board/", { refreshMs: REFRESH_MS });
  return (
    <Section
      title="Naqd zanjiri — bugun"
      description="Sotuvchi e'lonidan bankkacha; «hozir» — joriy holat"
      actions={<ButtonLink to="/cash-chain" variant="ghost" size="sm">Batafsil</ButtonLink>}
    >
      {state.error ? (
        <ApiErrorState compact error={state.error} title="Naqd zanjiri yuklanmadi" onRetry={state.reload} />
      ) : state.initialLoading || !state.data ? (
        <Skeleton className="h-20" />
      ) : !state.data.cash_chain_available ? (
        <EmptyState compact title="Bozor qamrovi yo'q" />
      ) : (
        <ol className="grid grid-cols-2 gap-2 sm:grid-cols-4 xl:grid-cols-8">
          {state.data.stages.map((stage) => (
            <li key={stage.key}>
              <Link to={stage.link} className="block h-full rounded-[var(--radius-control)] border border-[var(--color-line)] px-3 py-2 hover:border-[var(--color-brand)]">
                <span className="block truncate text-caption text-[var(--color-ink-muted)]">{stage.label}</span>
                <span className="num block font-semibold"><MoneyCell tiyin={stage.amount_tiyin} short /></span>
                <span className="block text-[10.5px] text-[var(--color-ink-muted)]">{stage.kind === "now" ? "hozir" : `${stage.count} ta`}</span>
              </Link>
            </li>
          ))}
        </ol>
      )}
    </Section>
  );
}

// ---------------------------------------------------------------- faollik lentasi
/** So'nggi 8 ta hodisa — kim nima qildi. To'liq lenta — /activity. */
export function ActivityFeedCard() {
  const state = useApi<Paginated<ActivityRow>>("/admin/activity/?page_size=8", { refreshMs: 60_000 });
  return (
    <Section
      title="So'nggi faollik"
      bodyClassName="p-0"
      actions={<ButtonLink to="/activity" variant="ghost" size="sm">Barchasi</ButtonLink>}
    >
      {state.error ? (
        <ApiErrorState compact error={state.error} title="Faollik yuklanmadi" onRetry={state.reload} />
      ) : state.initialLoading ? (
        <div className="space-y-2 p-4">{Array.from({ length: 5 }, (_, i) => <Skeleton key={i} className="h-7" />)}</div>
      ) : !state.data?.results.length ? (
        <EmptyState compact title="Faollik yo'q" />
      ) : (
        <ul className="divide-y divide-[var(--color-line-soft)]">
          {state.data.results.map((row) => (
            <li key={row.id} className="flex items-start justify-between gap-2 px-4 py-2 text-label">
              <span className="min-w-0">
                <span className="font-medium">{row.actor_label || "Tizim"}</span>
                <span className="text-[var(--color-ink-soft)]"> — {row.label}</span>
                {row.entity_link ? <Link to={row.entity_link} className="ml-1 text-[var(--color-brand)] hover:underline">→</Link> : null}
              </span>
              <span className="num shrink-0 text-caption text-[var(--color-ink-muted)]">{formatAgo(row.created_at)}</span>
            </li>
          ))}
        </ul>
      )}
    </Section>
  );
}
