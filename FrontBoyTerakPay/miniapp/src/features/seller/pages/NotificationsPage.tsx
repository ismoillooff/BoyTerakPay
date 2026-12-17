/**
 * Bildirishnomalar (39-bo'lim).
 *
 * Har bir bildirishnoma CHUQUR HAVOLAGA ega: bosilganda tegishli ekran
 * ochiladi. Noma'lum ekran nomi kelsa foydalanuvchi joyida qoladi —
 * xato sahifaga tashlashdan ko'ra shu yaxshiroq.
 *
 * Zamonaviy, toza va yuqori darajadagi fintech dizayn.
 */

import { useEffect, useMemo, useState } from "react";
import { useNavigate } from "react-router-dom";

import { paths, sellerApi } from "@/features/seller/api";
import { Page } from "@/features/seller/components/SellerShell";
import { useSeller } from "@/features/seller/SellerContext";
import type {
  NotificationRow,
  NotificationsResponse,
} from "@/features/seller/types";
import { usePagedList } from "@/features/collector/usePagedList";
import "@/features/seller/notifications/notifications.css";
import { formatDateTime } from "@/shared/lib/format";
import { haptic } from "@/shared/telegram/webapp";
import { Icon, type IconName } from "@/shared/ui/icons";
import { RetryState } from "@/shared/ui/states";

/** Bildirishnoma turi → ikonka, stil sinfi va toifa nomi. */
const KIND_META: Record<
  string,
  { icon: IconName; className: string; categoryLabel: string }
> = {
  PAYMENT: { icon: "card", className: "payment", categoryLabel: "To'lov" },
  CASH: { icon: "cash", className: "cash", categoryLabel: "Naqd to'lov" },
  DEBT: { icon: "alert-circle", className: "debt", categoryLabel: "Qarzdorlik" },
  CHARGE: { icon: "receipt", className: "charge", categoryLabel: "Ijara to'lovi" },
  SUPPORT: { icon: "mail", className: "support", categoryLabel: "Murojaat" },
  CONTRACT: { icon: "store", className: "contract", categoryLabel: "Shartnoma" },
  ACCOUNT: { icon: "user", className: "account", categoryLabel: "Hisob" },
  SYSTEM: { icon: "bell", className: "system", categoryLabel: "Tizim" },
};

const DEFAULT_KIND_META = KIND_META.SYSTEM;

function targetFor(link: NotificationRow["link"]): string | null {
  const id = link.public_id;
  switch (link.screen) {
    case "payment":
      return id ? `/seller/payments/history/${id}` : "/seller/payments/history";
    case "cash_declaration":
      return "/seller/payments/cash-declarations";
    case "debt":
      return "/seller/payments/debt";
    case "charge":
      return "/seller/payments/calendar";
    case "ticket":
      return id ? `/seller/support/${id}` : "/seller/support";
    case "contract":
      return "/seller/shop";
    default:
      return null;
  }
}

export function SellerNotificationsPage() {
  const navigate = useNavigate();
  const { setUnread } = useSeller();
  const [filter, setFilter] = useState<"" | "unread">("");
  const [markingAll, setMarkingAll] = useState(false);

  const path = useMemo(
    () => paths.notifications({ unread: filter === "unread" ? "1" : undefined }),
    [filter],
  );
  const list = usePagedList<NotificationRow, NotificationsResponse>(path);
  const unreadCount = (list.meta as NotificationsResponse | null)?.unread_count ?? 0;

  useEffect(() => {
    if (unreadCount !== undefined) setUnread(unreadCount);
  }, [unreadCount, setUnread]);

  const open = async (notification: NotificationRow) => {
    haptic("light");
    if (!notification.is_read) {
      const result = await sellerApi
        .markNotificationRead(notification.public_id)
        .catch(() => null);
      if (result) setUnread(result.unread_count);
    }
    const target = targetFor(notification.link);
    if (target) navigate(target);
    else list.reload();
  };

  const markAll = async () => {
    if (markingAll || unreadCount === 0) return;
    haptic("medium");
    setMarkingAll(true);
    try {
      const result = await sellerApi.markAllNotificationsRead().catch(() => null);
      if (result) setUnread(result.unread_count);
      list.reload();
    } finally {
      setMarkingAll(false);
    }
  };

  return (
    <Page
      title="Bildirishnomalar"
      subtitle={unreadCount > 0 ? `${unreadCount} ta o'qilmagan xabar` : "Barcha xabarlar o'qilgan"}
      back
      backTo="/seller"
      action={
        unreadCount > 0 ? (
          <button
            type="button"
            onClick={markAll}
            disabled={markingAll}
            className="notif-header-action-btn"
            aria-label="Barcha xabarlarni o'qilgan qilish"
          >
            <Icon name="check" size={14} />
            <span>{markingAll ? "..." : "O'qilgan"}</span>
          </button>
        ) : null
      }
    >
      <div className="seller-notifications-theme">
        {/* Hero Card */}
        <section className="notif-hero-card" aria-label="Xabarlar statistikasi">
          <svg className="notif-hero-leaf notif-hero-leaf--1" viewBox="0 0 32 32" fill="none" aria-hidden="true">
            <ellipse cx="12" cy="16" rx="10" ry="14" fill="rgba(255,255,255,.08)" transform="rotate(-22 12 16)" />
          </svg>
          <svg className="notif-hero-leaf notif-hero-leaf--2" viewBox="0 0 24 24" fill="none" aria-hidden="true">
            <ellipse cx="12" cy="12" rx="8" ry="10" fill="rgba(255,255,255,.06)" transform="rotate(18 12 12)" />
          </svg>

          <div className="notif-hero-left">
            <span className="notif-hero-badge">
              <Icon name="bell" size={11} />
              <span>Boyterak Pay</span>
            </span>
            <h2 className="notif-hero-title">Xabarlar markazi</h2>
            <p className="notif-hero-desc">
              To'lovlar, hisob-kitoblar va bozor ma'muriyati xabarnomalari
            </p>
          </div>

          <div className="notif-hero-stat-pill">
            <span className="notif-hero-stat-num">{unreadCount}</span>
            <span className="notif-hero-stat-lbl">Yangi</span>
          </div>
        </section>

        {/* Filter Strip */}
        <div className="notif-filter-strip" role="tablist" aria-label="Bildirishnomalarni saralash">
          <button
            type="button"
            role="tab"
            aria-selected={filter === ""}
            onClick={() => {
              haptic("light");
              setFilter("");
            }}
            className={`notif-filter-btn ${filter === "" ? "active" : ""}`}
          >
            <span>Barchasi</span>
            {list.items.length > 0 && filter === "" ? (
              <span className="notif-filter-badge">{list.items.length}</span>
            ) : null}
          </button>

          <button
            type="button"
            role="tab"
            aria-selected={filter === "unread"}
            onClick={() => {
              haptic("light");
              setFilter("unread");
            }}
            className={`notif-filter-btn ${filter === "unread" ? "active" : ""}`}
          >
            <span>O'qilmagan</span>
            {unreadCount > 0 ? (
              <span className="notif-filter-badge">{unreadCount}</span>
            ) : null}
          </button>
        </div>

        {/* List Content */}
        {list.loading && list.items.length === 0 ? (
          <div className="notif-skeleton-list" aria-label="Yuklanmoqda...">
            {[1, 2, 3, 4].map((i) => (
              <div key={i} className="notif-skeleton-card">
                <div className="notif-skeleton-icon" />
                <div className="notif-skeleton-body">
                  <div className="notif-skeleton-line w-40" />
                  <div className="notif-skeleton-line w-80" />
                  <div className="notif-skeleton-line w-60" />
                </div>
              </div>
            ))}
          </div>
        ) : list.error ? (
          <RetryState
            description={list.error.message}
            requestId={list.error.requestId}
            code={list.error.code}
            status={list.error.status}
            onRetry={list.reload}
          />
        ) : list.items.length === 0 ? (
          <div className="notif-empty-box">
            <div className="notif-empty-icon">
              <Icon name="bell" size={28} />
            </div>
            <strong className="notif-empty-title">
              {filter === "unread"
                ? "O'qilmagan bildirishnoma yo'q"
                : "Bildirishnomalar mavjud emas"}
            </strong>
            <p className="notif-empty-desc">
              {filter === "unread"
                ? "Barcha yangi xabarlarni o'qib bo'lgansiz. Barcha bildirishnomalarni ko'rish uchun «Barchasi» tabiga o'ting."
                : "Yangi to'lovlar, eslatmalar va ma'muriyat xabarlari shu yerda ko'rinadi."}
            </p>
          </div>
        ) : (
          <div className="notif-list" role="feed" aria-label="Bildirishnomalar ro'yxati">
            {list.items.map((notification) => {
              const meta = KIND_META[notification.kind] ?? DEFAULT_KIND_META;
              return (
                <button
                  key={notification.public_id}
                  type="button"
                  onClick={() => void open(notification)}
                  className={`notif-card ${notification.is_read ? "" : "is-unread"}`}
                >
                  <div className={`notif-icon-box ${meta.className}`} aria-hidden="true">
                    <Icon name={meta.icon} size={19} />
                  </div>

                  <div className="notif-content">
                    <div className="notif-meta-row">
                      <span className="notif-category-tag">{meta.categoryLabel}</span>
                      <time className="notif-time">
                        {formatDateTime(notification.created_at)}
                      </time>
                    </div>

                    <h2 className="notif-title">{notification.title}</h2>

                    {notification.body ? (
                      <p className="notif-body">{notification.body}</p>
                    ) : null}
                  </div>

                  <div className="notif-card-right">
                    {!notification.is_read ? (
                      <span className="notif-unread-dot" aria-label="O'qilmagan" />
                    ) : null}
                    <Icon name="chevron-right" size={16} className="notif-arrow" />
                  </div>
                </button>
              );
            })}
          </div>
        )}
      </div>
    </Page>
  );
}
