import { Link } from "react-router-dom";
import { useSeller } from "@/features/seller/SellerContext";
import type { SellerShop } from "@/features/seller/types";
import { haptic } from "@/shared/telegram/webapp";
import { Icon } from "@/shared/ui/icons";
import { initialsOf } from "@/shared/ui/shell";

export function SellerHomeHeader() {
  const { me, unread } = useSeller();
  return (
    <header className="home-header">
      <span className="home-brand">
        <svg viewBox="0 0 28 32" width="26" height="30" fill="none" aria-hidden="true">
          <path d="M14 29V13M14 23 7 17M14 19l7-6M9 29h10" stroke="currentColor" strokeWidth="2.4" strokeLinecap="round" />
          <ellipse cx="8" cy="10" rx="5" ry="7" fill="currentColor" transform="rotate(-30 8 10)" />
          <ellipse cx="20" cy="7" rx="5" ry="7" fill="currentColor" transform="rotate(30 20 7)" />
          <ellipse cx="22" cy="18" rx="3" ry="4" fill="currentColor" transform="rotate(40 22 18)" />
        </svg>
        <span>Boyterak <span>Pay</span></span>
      </span>
      <div className="home-header-actions">
        <Link to="/seller/notifications" className="home-icon-button" aria-label={unread ? `Bildirishnomalar, ${unread} ta o'qilmagan` : "Bildirishnomalar"} onClick={() => haptic("light")}>
          <Icon name="bell" size={23} />
          {unread > 0 ? <span className="home-notification-dot" /> : null}
        </Link>
        <Link to="/seller/profile" className="home-avatar" aria-label="Profilni ochish">{initialsOf(me?.user.full_name)}</Link>
      </div>
    </header>
  );
}

export function ShopContextSwitcher({ shop, multiple, onSwitch }: { shop?: SellerShop; multiple: boolean; onSwitch: () => void }) {
  const content = <><Icon name="store" size={20} /><span><strong>{shop?.market_place_code ?? "Savdo joyi"}</strong><span>{shop ? `${shop.market_name} · ${shop.sector_name}` : "Faol joy topilmadi"}</span></span><Icon name={multiple ? "chevron-down" : "chevron-right"} size={18} /></>;
  return multiple ? (
    <button type="button" className="home-shop-context" onClick={() => { haptic("light"); onSwitch(); }} aria-label="Savdo joyini almashtirish">{content}</button>
  ) : <Link className="home-shop-context" to="/seller/shop">{content}</Link>;
}

export function HomeSkeleton() {
  return <div className="home-skeleton" role="status" aria-label="Bosh sahifa yuklanmoqda"><span className="sr-only">Yuklanmoqda…</span><div className="home-skeleton-context" /><div className="home-skeleton-hero" /><div className="home-skeleton-summary" /><div className="home-skeleton-reminder" /><div className="home-skeleton-actions" /><div className="home-skeleton-shop" /><div className="home-skeleton-list" /></div>;
}
