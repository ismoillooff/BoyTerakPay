/**
 * Pattachi sarlavhasi va pastki navigatsiyasi.
 *
 * Sotuvchi paneli bilan bitta dizayn tili: oq sarlavha paneli (safe-area
 * ichida), 42px dumaloq amallar, suzuvchi pastki «dock».
 */

import type { ReactNode } from "react";
import { Link, useLocation, useNavigate } from "react-router-dom";

import { useCollector } from "@/features/collector/CollectorContext";
import "@/features/collector/collector.css";
import { initialsOf, useDockNav } from "@/shared/ui/shell";
import { Icon, tabIcon, type IconName } from "@/shared/ui/icons";
import { haptic } from "@/shared/telegram/webapp";

/**
 * Ichki sahifa sarlavhasi — yopishqoq oq panel (sotuvchi brend sarlavhasi
 * bilan bir xil fon/chiziq): [←] Sarlavha / izoh [amal] [🔔].
 * Balandligi `--col-header-h` + safe-area — yopishqoq filtr qatorlari
 * (Sotuvchilar) aynan shu qiymatdan offset oladi.
 */
export function CollectorHeader({
  title,
  subtitle,
  back,
  backTo,
  action,
}: {
  title: string;
  subtitle?: string;
  back?: boolean;
  backTo?: string;
  action?: ReactNode;
}) {
  const { unread } = useCollector();
  const navigate = useNavigate();
  return (
    <header className="col-header col-header--inner">
      <div className="col-header-left">
        {back ? (
          <button
            type="button"
            className="col-header-btn col-header-btn--back"
            aria-label="Orqaga"
            onClick={() => {
              haptic("light");
              // To'g'ridan-to'g'ri havola bilan ochilganda tarix bo'sh —
              // `navigate(-1)` hech narsa qilmasdi, bosh sahifaga qaytamiz.
              const canGoBack = ((window.history.state as { idx?: number } | null)?.idx ?? 0) > 0;
              if (backTo) navigate(backTo);
              else if (canGoBack) navigate(-1);
              else navigate("/collector");
            }}
          >
            <Icon name="chevron-left" size={20} />
          </button>
        ) : null}
        <div className="col-header-title">
          <h1>{title}</h1>
          {subtitle ? <p>{subtitle}</p> : null}
        </div>
      </div>

      <div className="col-header-actions">
        {action}
        <Link
          to="/collector/notifications"
          className="col-header-btn"
          aria-label={unread ? `Bildirishnomalar, ${unread} ta o'qilmagan` : "Bildirishnomalar"}
          onClick={() => haptic("light")}
        >
          <Icon name="bell" size={18} />
          {unread > 0 ? (
            <span className="col-header-badge" aria-hidden="true">{unread > 99 ? "99+" : unread}</span>
          ) : null}
        </Link>
      </div>
    </header>
  );
}

/**
 * Bosh sahifa sarlavhasi — Pattachi Home Header.
 */
export function CollectorHomeHeader() {
  const { unread, me, sectors, sector } = useCollector();
  const active = sectors.find((item) => item.sector_public_id === sector);
  const shown = active ?? sectors[0];
  const context = shown
    ? sectors.length > 1 && !active
      ? "Barcha sektorlar"
      : `${shown.sector_name} · ${shown.market_name}`
    : undefined;

  return (
    <header className="col-header col-header--home">
      <div className="col-header-left">
        <Link
          to="/collector/profile"
          className="col-header-avatar-btn"
          aria-label="Profilga o'tish"
          onClick={() => haptic("light")}
        >
          {initialsOf(me?.user.full_name)}
          <span className="col-header-avatar-dot" aria-hidden="true" />
        </Link>

        <div className="col-header-user-info">
          <span className="col-header-greeting">Assalomu alaykum,</span>
          <strong className="col-header-name">{me?.user.full_name ?? "Pattachi"}</strong>
          {context ? (
            <span className="col-header-context-pill">
              <Icon name="store" size={11} />
              <span className="col-header-context-text">{context}</span>
              {sectors.length > 1 ? (
                <b className="col-header-context-count">{sectors.length} ta sektor</b>
              ) : null}
            </span>
          ) : null}
        </div>
      </div>

      <div className="col-header-actions">
        <Link
          to="/collector/notifications"
          className="col-header-btn"
          aria-label={unread ? `Bildirishnomalar, ${unread} ta o'qilmagan` : "Bildirishnomalar"}
          onClick={() => haptic("light")}
        >
          <Icon name="bell" size={18} />
          {unread > 0 ? (
            <span className="col-header-badge" aria-hidden="true">{unread > 99 ? "99+" : unread}</span>
          ) : null}
        </Link>
      </div>
    </header>
  );
}

interface NavItem {
  to: string;
  label: string;
  icon: IconName;
  badge?: number;
  end?: boolean;
}

/**
 * Pastki menyu — sotuvchi panelidagi suzuvchi «dock» bilan bir xil shakl:
 * 68px kapsula safe-area USTIDA turadi, faol bo'lim mint fon + to'ldirilgan
 * ikon bilan ajraladi (quyoshda rang yagona farqlovchi bo'lib qolmasin).
 */
export function CollectorBottomNav() {
  useDockNav();
  const location = useLocation();
  const { pendingCash } = useCollector();

  const items: NavItem[] = [
    { to: "/collector", label: "Bosh", icon: "home", end: true },
    { to: "/collector/shops", label: "Sotuvchilar", icon: "users" },
    { to: "/collector/collection", label: "Yig'im", icon: "wallet", badge: pendingCash },
    { to: "/collector/cashbox", label: "Kassa", icon: "bank" },
    { to: "/collector/profile", label: "Profil", icon: "user" },
  ];

  return (
    <nav className="col-bottom-nav" aria-label="Asosiy navigatsiya">
      <ul className="col-nav-dock">
        {items.map((item) => {
          const isActive = item.end
            ? location.pathname === item.to
            : location.pathname.startsWith(item.to);
          const badge = item.badge && item.badge > 0 ? item.badge : 0;

          return (
            <li key={item.to} className="min-w-0">
              <Link
                to={item.to}
                className={`col-nav-item ${isActive ? "active" : ""}`}
                aria-current={isActive ? "page" : undefined}
                aria-label={badge ? `${item.label}, ${badge} ta kutilmoqda` : undefined}
                onClick={() => haptic("light")}
              >
                <span className="col-nav-icon-wrap">
                  <Icon name={tabIcon(item.icon, isActive)} size={22} />
                  {badge ? (
                    <span className="col-nav-badge" aria-hidden="true">
                      {badge > 99 ? "99+" : badge}
                    </span>
                  ) : null}
                </span>
                <span className="col-nav-label">{item.label}</span>
              </Link>
            </li>
          );
        })}
      </ul>
    </nav>
  );
}
