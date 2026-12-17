/**
 * Sotuvchi bo'limlarining yagona brend sarlavhasi.
 *
 * Bosh, To'lov, Joyim, Murojaat va Profil sahifalari bir xil sarlavha
 * ishlatadi — bo'limlar orasida o'tganda tepa qism "sakramaydi".
 */

import { Link } from "react-router-dom";

import "@/features/seller/home/tokens.css";
import { useSeller } from "@/features/seller/SellerContext";
import { haptic } from "@/shared/telegram/webapp";
import { Icon } from "@/shared/ui/icons";
import { initialsOf } from "@/shared/ui/shell";

export function SellerBrandHeader() {
  const { me, unread } = useSeller();

  return (
    <header className="seller-home-header">
      <Link to="/seller" className="home-brand" aria-label="Boyterak Pay bosh sahifasi">
        <span className="home-brand-mark" aria-hidden="true">
          <svg viewBox="0 0 28 28" width="22" height="22" fill="none">
            <path
              d="M14 24V12m0 8-5-4m5 1 5-4M9 24h10"
              stroke="currentColor"
              strokeWidth="1.8"
              strokeLinecap="round"
            />
            <ellipse cx="9" cy="8" rx="4" ry="5.5" fill="currentColor" transform="rotate(-28 9 8)" />
            <ellipse cx="19" cy="7" rx="4" ry="5.5" fill="currentColor" transform="rotate(28 19 7)" />
            <ellipse cx="21" cy="14" rx="2.5" ry="3.5" fill="currentColor" transform="rotate(35 21 14)" />
          </svg>
        </span>
        <span className="home-brand-copy">
          <strong>Boyterak <b>Pay</b></strong>
          <span>Sotuvchilar uchun</span>
        </span>
      </Link>
      <div className="home-header-actions">
        <Link
          to="/seller/notifications"
          className="home-icon-button"
          aria-label={unread ? `Bildirishnomalar, ${unread} ta o'qilmagan` : "Bildirishnomalar"}
          onClick={() => haptic("light")}
        >
          <Icon name="bell" size={21} />
          {unread > 0 ? <span className="home-notification-badge">{unread > 9 ? "9+" : unread}</span> : null}
        </Link>
        <Link to="/seller/profile" className="home-avatar" aria-label="Profil">
          {initialsOf(me?.user.full_name) || "BT"}
        </Link>
      </div>
    </header>
  );
}
