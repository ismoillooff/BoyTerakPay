/**
 * Bildirishnomalar markazi.
 *
 * Ikki manba, ikkalasi ham HAQIQIY:
 *   • «Ogohlantirishlar» — `analytics/attention/` (bazadagi dalil bilan);
 *   • «Menga» — joriy adminning o'z `Notification` yozuvlari (o'qildi belgisi).
 * Kategoriya ogohlantirish kalitidan aniqlanadi (Moliya, To'lov, Naqd, …).
 */

import { useState } from "react";
import { Link, useNavigate } from "react-router-dom";

import { Icon } from "@/components/Icon";
import { Popover } from "@/components/Popover";
import { Badge, Button, Tabs } from "@/components/ui";
import { useAuth } from "@/features/auth/AuthProvider";
import type { AdminNotification, Alert, AttentionResponse } from "@/lib/analytics";
import { api } from "@/lib/api";
import { formatAge, formatDateTime } from "@/lib/format";
import { formatMoney } from "@/lib/money";
import { useApi } from "@/lib/useApi";

export const ALERT_CATEGORY: Record<string, string> = {
  stale_pending_payments: "To'lov",
  allocation_mismatch: "Moliya",
  old_pending_handovers: "Topshiriq",
  disputed_handovers: "Nizo",
  disputed_cash: "Nizo",
  waiting_cash: "Naqd",
  collector_cash_high: "Naqd",
  low_collection_rate: "Moliya",
  support_waiting: "Murojaat",
  open_issues: "Murojaat",
  dead_notifications: "Tizim",
};

/** Bildirishnoma havolasi (Mini App ekran nomi) → admin marshruti. */
export function notificationHref(link: Record<string, unknown>): string | null {
  const screen = String(link.screen ?? "");
  const id = link.public_id ? String(link.public_id) : "";
  const map: Record<string, string> = {
    payment: "/payments/",
    collection: "/payments/",
    handover: "/handovers/",
    cashier_handover: "/handovers/",
    cash_declaration: "/cash/",
    cash_confirmation: "/cash/",
    ticket: "/support/",
    issue: "/issues/",
  };
  if (map[screen] && id) return `${map[screen]}${id}`;
  // Ro'yxat ekranlari (ID'siz)
  const lists: Record<string, string> = {
    cashier_handovers: "/handovers?status=PENDING",
    reconciliation: "/reconciliation",
    debt: "/debtors",
    charge: "/charges",
  };
  return lists[screen] ?? null;
}

export function NotificationCenter() {
  const { can } = useAuth();
  const [tab, setTab] = useState<"alerts" | "mine">("alerts");
  const alerts = useApi<AttentionResponse>(can("report.view") ? "/admin/analytics/attention/" : null, { refreshMs: 120_000 });
  const mine = useApi<{ results: AdminNotification[]; unread_count: number }>("/admin/notifications/", { refreshMs: 120_000 });
  const navigate = useNavigate();
  const alertCount = alerts.data?.count ?? 0;
  const unread = mine.data?.unread_count ?? 0;
  const total = alertCount + unread;

  async function markAll() {
    await api.post("/admin/notifications/read/", { all: true });
    mine.reload();
  }

  async function open(item: AdminNotification, close: () => void) {
    if (!item.read_at) {
      await api.post("/admin/notifications/read/", { public_ids: [item.public_id] });
      mine.reload();
    }
    const href = notificationHref(item.link);
    if (href) {
      close();
      navigate(href);
    }
  }

  return (
    <Popover
      label="Bildirishnomalar"
      width="w-[22rem]"
      trigger={({ open: isOpen, toggle, id }) => (
        <button
          type="button"
          onClick={toggle}
          aria-expanded={isOpen}
          aria-controls={id}
          aria-label={total ? `Bildirishnomalar: ${total} ta yangi` : "Bildirishnomalar"}
          className="relative inline-flex h-8 w-8 items-center justify-center rounded-[var(--radius-control)] text-[var(--color-ink-soft)] hover:bg-[var(--color-surface-sunken)]"
        >
          <Icon name="bell" size={17} />
          {total ? (
            <span className="num absolute -right-0.5 -top-0.5 min-w-4 rounded-full bg-[var(--color-danger)] px-1 text-center text-[10px] font-semibold leading-4 text-white">
              {total > 99 ? "99+" : total}
            </span>
          ) : null}
        </button>
      )}
    >
      {(close) => (
        <div>
          <div className="px-3 pt-1">
            <Tabs
              label="Bildirishnoma turi"
              size="sm"
              value={tab}
              onChange={setTab}
              tabs={[
                { value: "alerts", label: "Ogohlantirishlar", count: alertCount },
                { value: "mine", label: "Menga", count: unread },
              ]}
            />
          </div>
          <div className="scrollbar-thin max-h-[26rem] overflow-y-auto p-1.5">
            {tab === "alerts" ? (
              alerts.data?.results.length ? (
                alerts.data.results.map((alert: Alert) => (
                  <Link
                    key={alert.key}
                    to={alert.link ?? "/"}
                    onClick={close}
                    className="block rounded-md px-2.5 py-2 hover:bg-[var(--color-surface-muted)]"
                  >
                    <div className="flex items-center gap-2">
                      <Badge value={alert.severity} />
                      <span className="text-[11px] text-[var(--color-ink-muted)]">{ALERT_CATEGORY[alert.key] ?? "Tizim"}</span>
                      {alert.age_seconds !== null ? (
                        <span className="ml-auto text-[11px] text-[var(--color-ink-muted)]">{formatAge(alert.age_seconds)}</span>
                      ) : null}
                    </div>
                    <p className="mt-1 text-[13px] font-medium">{alert.title}</p>
                    {alert.amount_tiyin ? (
                      <p className="num text-xs text-[var(--color-ink-soft)]">{formatMoney(alert.amount_tiyin)}</p>
                    ) : null}
                  </Link>
                ))
              ) : (
                <p className="px-3 py-8 text-center text-[13px] text-[var(--color-ink-muted)]">
                  {alerts.loading ? "Yuklanmoqda…" : "E'tibor talab qiladigan holat yo'q"}
                </p>
              )
            ) : mine.data?.results.length ? (
              <>
                {mine.data.results.map((item) => (
                  <button
                    key={item.public_id}
                    type="button"
                    onClick={() => open(item, close)}
                    className="block w-full rounded-md px-2.5 py-2 text-left hover:bg-[var(--color-surface-muted)]"
                  >
                    <div className="flex items-center gap-2">
                      {!item.read_at ? <span className="h-1.5 w-1.5 rounded-full bg-[var(--color-brand)]" aria-label="O'qilmagan" /> : null}
                      <p className={`text-[13px] ${item.read_at ? "" : "font-semibold"}`}>{item.title}</p>
                    </div>
                    {item.body ? <p className="mt-0.5 text-xs text-[var(--color-ink-soft)]">{item.body}</p> : null}
                    <p className="num mt-0.5 text-[11px] text-[var(--color-ink-muted)]">{formatDateTime(item.created_at)}</p>
                  </button>
                ))}
              </>
            ) : (
              <p className="px-3 py-8 text-center text-[13px] text-[var(--color-ink-muted)]">Sizga bildirishnoma yo'q</p>
            )}
          </div>
          <div className="flex items-center justify-between border-t border-[var(--color-line)] px-3 py-2">
            <Link to="/notifications" onClick={close} className="text-xs font-medium text-[var(--color-brand)] hover:underline">
              Barchasini ko'rish
            </Link>
            {tab === "mine" && unread ? (
              <Button size="xs" variant="ghost" onClick={markAll}>
                Hammasini o'qildi deb belgilash
              </Button>
            ) : null}
          </div>
        </div>
      )}
    </Popover>
  );
}
