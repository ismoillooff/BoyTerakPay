/**
 * Bildirishnomalar (38, 39-bo'limlar).
 *
 * Har bir bildirishnoma CHUQUR HAVOLAGA ega: bosilganda tegishli ekran
 * ochiladi. Bildirishnoma o'qish uchun emas, ISH QILISH uchun.
 */

import { useEffect, useMemo, useState } from "react";
import { useNavigate } from "react-router-dom";

import { collectorApi, paths } from "@/features/collector/api";
import { useCollector } from "@/features/collector/CollectorContext";
import { Page, Stack } from "@/features/collector/components/Page";
import { SectionHeader } from "@/features/collector/components/ui";
import type {
  NotificationRow,
  NotificationsResponse,
} from "@/features/collector/types";
import { usePagedList } from "@/features/collector/usePagedList";
import { formatDateTime } from "@/shared/lib/format";
import { ChipRow } from "@/shared/ui/primitives";
import { EmptyState, ListSkeleton, RetryState } from "@/shared/ui/states";
import { Icon, type IconName } from "@/shared/ui/icons";

/** Bildirishnoma turi → ikon va ohang. Emoji ishlatilmaydi (§15). */
const KIND_ICONS: Record<string, { icon: IconName; tone: string }> = {
  PAYMENT: { icon: "card", tone: "blue" },
  CASH: { icon: "cash", tone: "mint" },
  DEBT: { icon: "alert-circle", tone: "red" },
  CHARGE: { icon: "receipt", tone: "gray" },
  SUPPORT: { icon: "mail", tone: "amber" },
  CONTRACT: { icon: "receipt", tone: "gray" },
  ACCOUNT: { icon: "user", tone: "gray" },
  SYSTEM: { icon: "bell", tone: "gray" },
};

const DEFAULT_KIND = KIND_ICONS.SYSTEM;

/**
 * Chuqur havolani ekranga aylantiradi.
 *
 * Noma'lum ekran nomi kelsa foydalanuvchi hech qayerga ketmaydi —
 * xato sahifaga tashlashdan ko'ra joyida qolgan yaxshi.
 */
function targetFor(link: NotificationRow["link"]): string | null {
  const id = link.public_id;
  switch (link.screen) {
    case "cash_confirmation":
      return "/collector/cash-confirmations";
    case "handover":
      return id ? `/collector/cashbox/${id}` : "/collector/cashbox";
    case "collection":
    case "payment":
      return id ? `/collector/collection/${id}` : "/collector/collection/history";
    case "debt":
      return "/collector/debtors";
    case "issue":
      return "/collector/issues";
    default:
      return null;
  }
}

export function NotificationsPage() {
  const navigate = useNavigate();
  const { setUnread } = useCollector();
  const [filter, setFilter] = useState("");

  const path = useMemo(
    () => paths.notifications({ unread: filter === "unread" ? "1" : undefined }),
    [filter],
  );
  const list = usePagedList<NotificationRow, NotificationsResponse>(path);
  const unreadCount = (list.meta as NotificationsResponse | null)?.unread_count;

  useEffect(() => {
    if (unreadCount !== undefined) setUnread(unreadCount);
  }, [unreadCount, setUnread]);

  const open = async (notification: NotificationRow) => {
    if (!notification.is_read) {
      const result = await collectorApi
        .markNotificationRead(notification.public_id)
        .catch(() => null);
      if (result) setUnread(result.unread_count);
    }
    const target = targetFor(notification.link);
    if (target) navigate(target);
    else list.reload();
  };

  const markAll = async () => {
    const result = await collectorApi.markAllNotificationsRead().catch(() => null);
    if (result) setUnread(result.unread_count);
    list.reload();
  };

  const [marking, setMarking] = useState(false);
  const markAllWithState = async () => {
    setMarking(true);
    await markAll();
    setMarking(false);
  };

  return (
    <Page title="Bildirishnomalar" subtitle="Bosing — tegishli ekran ochiladi" back>
      <Stack>
        <ChipRow
          options={[
            { value: "", label: "Barchasi" },
            { value: "unread", label: "O'qilmagan", badge: unreadCount },
          ]}
          value={filter}
          onChange={setFilter}
        />

        <section aria-labelledby="notifications-list-title">
          <SectionHeader
            id="notifications-list-title"
            title={filter === "unread" ? "O'qilmaganlar" : "Barcha xabarlar"}
            hint={unreadCount ? `${unreadCount} ta o'qilmagan` : "Hammasi o'qilgan"}
            action={
              unreadCount ? (
                <button
                  type="button"
                  className="col-link-btn"
                  disabled={marking}
                  onClick={() => void markAllWithState()}
                  aria-label="Hammasini o'qilgan deb belgilash"
                >
                  <Icon name="check" size={14} />
                  Hammasini o'qish
                </button>
              ) : null
            }
          />

          {list.loading ? (
            <ListSkeleton rows={4} />
          ) : list.error ? (
            <RetryState
              description={list.error.message}
              requestId={list.error.requestId}
              code={list.error.code}
              status={list.error.status}
              onRetry={list.reload}
            />
          ) : list.items.length === 0 ? (
            <div className="col-card col-state">
              <EmptyState
                title={filter === "unread" ? "O'qilmagan xabar yo'q" : "Bildirishnoma yo'q"}
                description="Yangi hodisalar shu yerda ko'rinadi."
                icon="bell"
              />
            </div>
          ) : (
            <>
              <ul className="col-list">
                {list.items.map((notification) => {
                  const kind = KIND_ICONS[notification.kind] ?? DEFAULT_KIND;
                  return (
                    <li key={notification.public_id}>
                      <button
                        type="button"
                        onClick={() => void open(notification)}
                        className={`col-list-row is-top ${notification.is_read ? "" : "is-unread"}`}
                        aria-label={`${notification.is_read ? "" : "O'qilmagan: "}${notification.title}`}
                      >
                        <span className={`col-list-icon ${kind.tone}`} aria-hidden="true">
                          <Icon name={kind.icon} size={18} />
                        </span>
                        <span className="col-list-main">
                          <span className="col-list-title is-wrap">{notification.title}</span>
                          {notification.body ? (
                            <span className="col-list-body">{notification.body}</span>
                          ) : null}
                          <span className="col-list-time">{formatDateTime(notification.created_at)}</span>
                        </span>
                        {!notification.is_read ? (
                          <span className="col-unread-dot" aria-hidden="true" />
                        ) : null}
                      </button>
                    </li>
                  );
                })}
              </ul>
              {list.hasMore ? (
                <button
                  type="button"
                  className="col-btn secondary mt-2.5"
                  disabled={list.loadingMore}
                  onClick={() => void list.loadMore()}
                >
                  {list.loadingMore ? <span className="col-btn-spinner" aria-hidden="true" /> : null}
                  Yana yuklash
                </button>
              ) : null}
            </>
          )}
        </section>
      </Stack>
    </Page>
  );
}
