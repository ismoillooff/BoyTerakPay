/**
 * Sotuvchi qobig'i: sarlavha, pastki navigatsiya va sahifa asosi.
 *
 * Umumiy `shared/ui/shell` komponentlarining rolga xos sozlamasi —
 * pattachi paneli bilan bir xil xatti-harakat, boshqa bo'limlar.
 */

import { useEffect, type ReactNode } from "react";
import { NavLink, useNavigate } from "react-router-dom";

import { useSeller } from "@/features/seller/SellerContext";
import { bindBackButton, haptic } from "@/shared/telegram/webapp";
import { Icon, tabIcon } from "@/shared/ui/icons";
import { SellerBrandHeader } from "@/features/seller/components/SellerBrandHeader";
import {
  HomeHeader,
  initialsOf,
  useDockNav,
  type NavItem,
} from "@/shared/ui/shell";

export function SellerBottomNav() {
  useDockNav();
  const items: NavItem[] = [
    { to: "/seller", label: "Bosh", icon: "home", end: true },
    { to: "/seller/payments", label: "To'lov", icon: "card" },
    { to: "/seller/shop", label: "Joyim", icon: "store" },
    { to: "/seller/support", label: "Murojaat", icon: "mail" },
    { to: "/seller/profile", label: "Profil", icon: "user" },
  ];

  return (
    <nav
      aria-label="Sotuvchi bo'limlari"
      className="seller-bottom-nav fixed inset-x-0 bottom-0 z-[var(--z-nav)]"
    >
      <div
        className="mx-auto max-w-[520px] px-3"
        style={{ paddingBottom: "max(8px, var(--safe-bottom))" }}
      >
        <ul className="grid h-[68px] grid-cols-5 gap-1 rounded-[22px] border border-white/80 bg-[var(--color-card)]/95 p-1.5 shadow-[0_10px_32px_rgb(13_18_32/0.16),0_0_0_1px_rgb(13_18_32/0.04)] backdrop-blur-xl">
          {items.map((item) => (
            <li key={item.to} className="min-w-0">
              <NavLink
                to={item.to}
                end={item.end}
                onClick={() => haptic("light")}
                className={({ isActive }) =>
                  `flex h-full min-w-0 flex-col items-center justify-center gap-1 rounded-[16px] transition-[color,background-color,transform] duration-150 active:scale-[0.96] ${
                    isActive
                      ? "bg-[#e8f5ef] text-[#087a5b]"
                      : "text-[var(--color-text-3)] active:bg-[var(--color-surface-2)]"
                  }`
                }
              >
                {({ isActive }) => (
                  <>
                    <span className="relative flex h-6 w-8 items-center justify-center">
                      <Icon name={tabIcon(item.icon, isActive)} size={22} />
                      {item.badge ? (
                        <span className="absolute -right-1.5 -top-1 min-w-[16px] rounded-full bg-[var(--color-unpaid)] px-[3px] text-center text-[10px] font-bold leading-4 text-white ring-2 ring-[var(--color-card)]">
                          {item.badge > 9 ? "9+" : item.badge}
                        </span>
                      ) : null}
                    </span>
                    <span
                      className={`block max-w-full truncate px-0.5 text-[9px] leading-[11px] ${
                        isActive ? "font-bold" : "font-semibold"
                      }`}
                    >
                      {item.label}
                    </span>
                  </>
                )}
              </NavLink>
            </li>
          ))}
        </ul>
      </div>
    </nav>
  );
}

export function Page({
  title,
  subtitle,
  back = false,
  backTo,
  action,
  header,
  children,
}: {
  title: string;
  /** Sarlavha ostidagi qisqa izoh. */
  subtitle?: string;
  back?: boolean;
  backTo?: string;
  /** Sarlavha o'ng tomonidagi qo'shimcha amal (qo'ng'iroqdan oldin). */
  action?: ReactNode;
  /** Sarlavha o'rniga boshqa blok (bosh ekrandagi salomlashish). */
  header?: ReactNode;
  children: ReactNode;
}) {
  const navigate = useNavigate();

  useEffect(() => {
    if (!back) return;
    return bindBackButton(() => {
      if (backTo) navigate(backTo);
      else navigate(-1);
    });
  }, [back, backTo, navigate]);

  // Barcha sotuvchi sahifalari BITTA brend sarlavhasi bilan (bosh sahifa
  // kabi) — bo'limlar orasida tepa qism "sakramaydi". Ichki sahifada uning
  // ostida sarlavha qatori: [←] Nomi / izoh [amal].
  return (
    <>
      {header ?? <SellerBrandHeader />}
      <main className="page-in pb-seller-nav mx-auto max-w-[520px] px-4 pt-3">
        {header ? null : (
          <PageTitleBar
            title={title}
            subtitle={subtitle}
            action={action}
            onBack={back ? () => (backTo ? navigate(backTo) : navigate(-1)) : undefined}
          />
        )}
        {children}
      </main>
    </>
  );
}

/** Ichki sahifa sarlavha qatori (brend sarlavhasi ostida). */
export function PageTitleBar({
  title,
  subtitle,
  action,
  onBack,
}: {
  title: string;
  subtitle?: string;
  action?: ReactNode;
  onBack?: () => void;
}) {
  return (
    <div className="seller-page-titlebar">
      {onBack ? (
        <button
          type="button"
          aria-label="Orqaga"
          className="seller-page-back"
          onClick={() => {
            haptic("light");
            onBack();
          }}
        >
          <Icon name="chevron-left" size={20} />
        </button>
      ) : null}
      <div className="seller-page-heading">
        <h1>{title}</h1>
        {subtitle ? <p>{subtitle}</p> : null}
      </div>
      {action ? <div className="seller-page-action">{action}</div> : null}
    </div>
  );
}

export function Stack({
  children,
  gap = "md",
}: {
  children: ReactNode;
  gap?: "sm" | "md" | "lg";
}) {
  const spacing = gap === "sm" ? "space-y-2" : gap === "lg" ? "space-y-5" : "space-y-3";
  return <div className={spacing}>{children}</div>;
}


/**
 * Sotuvchi bosh ekrani sarlavhasi.
 *
 * Brend nomi ko'rsatilmaydi — uning o'rniga savdo joyi konteksti, chunki
 * sotuvchi uchun «qaysi joy» eng muhim kontekst.
 */
export function SellerHomeHeader({ onShop }: { onShop?: () => void }) {
  const { unread, me, shops, contract } = useSeller();
  const active = shops.find((s) => s.contract_public_id === contract) ?? shops[0];
  const context = active
    ? `${active.market_place_code} · ${active.market_name}`
    : undefined;

  return (
    <HomeHeader
      greeting="Assalomu alaykum,"
      name={me?.user.full_name ?? "…"}
      context={context}
      onContextTap={shops.length > 1 ? onShop : undefined}
      unread={unread}
      notificationsTo="/seller/notifications"
      profileTo="/seller/profile"
      initials={initialsOf(me?.user.full_name)}
    />
  );
}
