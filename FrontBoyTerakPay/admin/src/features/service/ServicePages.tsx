/**
 * Bildirishnomalar: o'z xabarlarim va Telegram yetkazish navbati.
 *
 * Navbat — operatsion nazorat: worker to'xtasa yoki foydalanuvchi botni
 * bloklasa, xabar «osilib» qoladi. Admin buni shu yerdan ko'radi va
 * qayta yuborishga qo'yadi (o'zi yubormaydi — yuborish alohida worker'da).
 *
 * MAXFIYLIK: navbatda xabar matni ko'rsatilmaydi — backend uni qaytarmaydi.
 */

import { useNavigate } from "react-router-dom";

import { ApiErrorState } from "@/components/ApiErrorState";
import { PermissionGate } from "@/components/PermissionGate";
import { notificationHref } from "@/components/shell/NotificationCenter";
import { StatGrid } from "@/components/StatGrid";
import { StatusBadge } from "@/components/StatusBadge";
import { useToast } from "@/components/Toast";
import {
  Button,
  Card,
  EmptyState,
  FilterBar,
  InlineAlert,
  PageHeader,
  Pagination,
  SearchInput,
  Select,
  Table,
  TableSkeleton,
  Tabs,
  Td,
  Th,
  Tr,
  statusLabel,
} from "@/components/ui";
import { useAuth } from "@/features/auth/AuthProvider";
import { ApiError, api, qs } from "@/lib/api";
import type { AdminNotification } from "@/lib/analytics";
import { useUrlParam } from "@/lib/filters";
import { formatAge, formatAgo, formatDateTime } from "@/lib/format";
import type { NotificationHealth, NotificationQueueRow, Paginated } from "@/lib/types";
import { useApi } from "@/lib/useApi";

const KIND_LABEL: Record<string, string> = {
  PAYMENT: "To'lov",
  CASH: "Naqd",
  DEBT: "Qarz",
  CHARGE: "Hisoblanma",
  SUPPORT: "Murojaat",
  CONTRACT: "Shartnoma",
  ACCOUNT: "Hisob",
  SYSTEM: "Tizim",
};

export function NotificationsPage() {
  const { can } = useAuth();
  const [tab, setTab] = useUrlParam("tab", "mine");
  const canQueue = can("billing.health_view");
  return (
    <>
      <PageHeader title="Bildirishnomalar" description="Sizga kelgan xabarlar va (ruxsat bo'lsa) Telegram yetkazish navbati" />
      {canQueue ? (
        <div className="mb-4">
          <Tabs label="Bo'lim" value={tab} onChange={setTab} tabs={[{ value: "mine", label: "Mening xabarlarim" }, { value: "queue", label: "Yetkazish navbati" }]} />
        </div>
      ) : null}
      {tab === "queue" && canQueue ? <QueueTab /> : <MineTab />}
    </>
  );
}

function MineTab() {
  const navigate = useNavigate();
  const toast = useToast();
  const { data, initialLoading, error, reload } = useApi<{ results: AdminNotification[]; unread_count?: number }>("/admin/notifications/");
  const rows = data?.results ?? [];

  async function markAll() {
    try {
      await api.post("/admin/notifications/read/", { all: true });
      reload();
    } catch (caught) {
      toast.error(caught instanceof ApiError ? caught.friendlyMessage : "Belgilanmadi.");
    }
  }

  return (
    <Card padded={false}>
      <FilterBar actions={rows.some((r) => !r.read_at) ? <Button size="sm" variant="secondary" onClick={() => void markAll()}>Hammasini o'qilgan qilish</Button> : null}>
        <span className="text-[13px] text-[var(--color-ink-soft)]">{rows.filter((r) => !r.read_at).length} ta o'qilmagan</span>
      </FilterBar>
      {error ? (
        <ApiErrorState error={error} onRetry={reload} />
      ) : initialLoading ? (
        <TableSkeleton rows={5} />
      ) : !rows.length ? (
        <EmptyState title="Xabar yo'q" />
      ) : (
        <ul className="divide-y divide-[var(--color-line-soft)]">
          {rows.map((item) => {
            const link = notificationHref(item.link ?? {});
            return (
              <li key={item.public_id}>
                <button
                  type="button"
                  disabled={!link}
                  onClick={() => link && navigate(link)}
                  className={`flex w-full items-start gap-3 px-4 py-3 text-left ${link ? "hover:bg-[var(--color-surface-muted)]" : ""}`}
                >
                  <span className={`mt-1.5 h-2 w-2 shrink-0 rounded-full ${item.read_at ? "bg-transparent" : "bg-[var(--color-brand)]"}`} aria-hidden="true" />
                  <span className="min-w-0 flex-1">
                    <span className="flex items-center gap-2">
                      <span className={`text-[13.5px] ${item.read_at ? "" : "font-semibold"}`}>{item.title}</span>
                      <span className="text-[11px] text-[var(--color-ink-muted)]">{KIND_LABEL[item.kind] ?? item.kind}</span>
                    </span>
                    {item.body ? <span className="mt-0.5 block text-[13px] text-[var(--color-ink-soft)]">{item.body}</span> : null}
                  </span>
                  <span className="num shrink-0 text-xs text-[var(--color-ink-muted)]">{formatAgo(item.created_at)}</span>
                </button>
              </li>
            );
          })}
        </ul>
      )}
    </Card>
  );
}

function QueueTab() {
  const toast = useToast();
  const [status, setStatus] = useUrlParam("status", "QUEUE");
  const [kind, setKind] = useUrlParam("kind");
  const [search, setSearch] = useUrlParam("q");
  const [page, setPage] = useUrlParam("page", "1");
  const { data, initialLoading, error, reload } = useApi<Paginated<NotificationQueueRow> & { health: NotificationHealth; breakdown: Record<string, number> }>(
    `/admin/notifications/queue/${qs({ status, kind, q: search, page })}`,
    { refreshMs: 60_000 },
  );
  const health = data?.health;

  async function retry(row: NotificationQueueRow) {
    try {
      await api.post(`/admin/notifications/${row.public_id}/retry/`, {});
      toast.success("Qayta yuborish navbatiga qo'yildi");
      reload();
    } catch (caught) {
      toast.error(caught instanceof ApiError ? caught.friendlyMessage : "Bajarilmadi.");
    }
  }

  return (
    <>
      {health && !health.configured ? (
        <InlineAlert tone="warning" className="mb-4" title="Telegram yetkazish o'chirilgan">
          Serverda <code>NOTIFICATIONS_TELEGRAM_ENABLED</code> yoqilmagan yoki bot tokeni yo'q — xabarlar faqat Mini App ichida ko'rinadi, Telegram'ga yuborilmaydi.
        </InlineAlert>
      ) : null}
      <StatGrid
        loading={initialLoading}
        columns={6}
        className="mb-4"
        items={[
          { label: "Holat", value: health ? (health.healthy ? "Sog'lom" : "Muammo") : "—", tone: health?.healthy ? "positive" : "negative" },
          { label: "Navbatda", value: health?.pending ?? 0, tone: health?.pending ? "warning" : "muted" },
          { label: "Yuborilmoqda", value: health?.processing ?? 0, hint: health?.stuck_processing ? `${health.stuck_processing} ta osilib qolgan` : undefined, tone: health?.stuck_processing ? "negative" : "default" },
          { label: "Urinishlar tugagan", value: health?.dead ?? 0, tone: health?.dead ? "negative" : "muted" },
          { label: "Bugun yuborilgan", value: health?.sent_today ?? 0, tone: "positive" },
          { label: "Eng eski navbat", value: health?.oldest_pending_age_seconds ? formatAge(health.oldest_pending_age_seconds) : "—" },
        ]}
      />
      <Card padded={false}>
        <FilterBar resultCount={data?.count ?? null}>
          <SearchInput className="min-w-[12rem] flex-1" placeholder="Qabul qiluvchi yoki dedupe kalit" aria-label="Qidirish" value={search} onChange={(e) => setSearch(e.target.value)} />
          <Select className="w-52" aria-label="Holat" value={status} onChange={(e) => setStatus(e.target.value)}>
            <option value="QUEUE">E'tibor talab qiladi</option>
            <option value="">Barchasi</option>
            {["PENDING", "PROCESSING", "RETRYING", "FAILED", "DEAD", "SENT", "SKIPPED"].map((s) => (
              <option key={s} value={s}>{statusLabel(s)}{data?.breakdown?.[s] ? ` (${data.breakdown[s]})` : ""}</option>
            ))}
          </Select>
          <Select className="w-40" aria-label="Tur" value={kind} onChange={(e) => setKind(e.target.value)}>
            <option value="">Barcha turlar</option>
            {Object.entries(KIND_LABEL).map(([value, label]) => <option key={value} value={value}>{label}</option>)}
          </Select>
        </FilterBar>
        {error ? (
          <ApiErrorState error={error} onRetry={reload} />
        ) : initialLoading ? (
          <TableSkeleton />
        ) : !data?.results.length ? (
          <EmptyState title="Navbat bo'sh" description="E'tibor talab qiladigan xabar yo'q." />
        ) : (
          <>
            <Table sticky>
              <thead><tr><Th>Yaratildi</Th><Th>Tur</Th><Th>Qabul qiluvchi</Th><Th>Holat</Th><Th align="right">Urinish</Th><Th>Oxirgi urinish</Th><Th>Xato</Th><Th align="right" /></tr></thead>
              <tbody>
                {data.results.map((row) => (
                  <Tr key={row.public_id}>
                    <Td className="num whitespace-nowrap text-xs">{formatDateTime(row.created_at)}</Td>
                    <Td className="text-xs">{KIND_LABEL[row.kind] ?? row.kind}</Td>
                    <Td>{row.recipient}</Td>
                    <Td><StatusBadge value={row.telegram_status} /></Td>
                    <Td align="right" className="num">{row.attempt_count}</Td>
                    <Td className="text-xs">{formatAgo(row.last_attempt_at)}</Td>
                    <Td className="max-w-[16rem] truncate text-xs text-[var(--color-danger)]">{row.error ?? ""}</Td>
                    <Td align="right">
                      {row.retryable ? (
                        <PermissionGate permission="billing.health_view">
                          <Button size="xs" variant="ghost" onClick={() => void retry(row)}>Qayta yuborish</Button>
                        </PermissionGate>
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
    </>
  );
}
