/**
 * Sotuvchi profili (38-bo'lim).
 *
 * Telefon raqami NIQOBLANGAN holda ko'rsatiladi: Mini App bozorda, boshqa
 * odamlar yonida ochiladi va to'liq raqam ekranda turishi shart emas.
 * To'liq raqam bosilganda ko'rinadi.
 *
 * Yuqori darajadagi zamonaviy, nafis va qulay shaxsiy kabinet dizayni.
 */

import { useState } from "react";
import { Link } from "react-router-dom";

import { useAuthActions } from "@/features/auth/AuthProvider";
import { SellerBrandHeader } from "@/features/seller/components/SellerBrandHeader";
import { Page } from "@/features/seller/components/SellerShell";
import { useSeller } from "@/features/seller/SellerContext";
import "@/features/seller/profile/profile.css";
import { formatUzs } from "@/shared/lib/money";
import { useScript, type Script } from "@/shared/lib/script";
import { haptic } from "@/shared/telegram/webapp";
import { Icon, type IconName } from "@/shared/ui/icons";
import { Sheet } from "@/shared/ui/sheet";

/** «+998 90 *** ** 67» — oxirgi ikki raqam tanish uchun qoldiriladi. */
function maskPhone(phone: string | undefined): string {
  if (!phone || phone.length < 8) return phone ?? "";
  return `${phone.slice(0, 7)} *** ** ${phone.slice(-2)}`;
}

function initials(name?: string) {
  const parts = name?.trim().split(/\s+/).filter(Boolean) ?? [];
  if (parts.length === 0) return "BT";
  return parts
    .slice(0, 2)
    .map((part) => part[0])
    .join("")
    .toUpperCase();
}

/** Yozuv nomlari o'z yozuvida ko'rsatiladi — tanish oson bo'lishi uchun. */
const SCRIPT_OPTIONS: { value: Script; label: string; hint: string }[] = [
  { value: "latn", label: "O'zbek tili (Lotin)", hint: "Lotin yozuvi" },
  { value: "cyrl", label: "Ўзбек тили (Кирилл)", hint: "Кирилл ёзуви" },
];

export function SellerProfilePage() {
  const { me, shops, unread } = useSeller();
  const [sheet, setSheet] = useState<"language" | "help" | "about" | "security" | null>(
    null,
  );
  const [showPhone, setShowPhone] = useState(false);
  const [script, setScript] = useScript();

  const chooseScript = (next: Script) => {
    haptic("light");
    setScript(next);
    setSheet(null);
  };

  // Telegram'da ilovani yopadi, brauzerda hisobdan chiqaradi.
  const { mode: authMode, exit } = useAuthActions();
  const exitLabel = authMode === "browser" ? "Hisobdan chiqish" : "Ilovani yopish";
  const closeApp = () => {
    haptic("light");
    exit();
  };

  return (
    <Page
      title="Profil"
      header={<SellerBrandHeader />}
    >
      <div className="seller-profile-theme">
        {/* 1. Hero Profile Identity Card */}
        <section className="profile-hero-card" aria-label="Foydalanuvchi ma'lumotlari">
          <svg className="profile-hero-leaf profile-hero-leaf--1" viewBox="0 0 32 32" fill="none" aria-hidden="true">
            <ellipse cx="12" cy="16" rx="10" ry="14" fill="rgba(255,255,255,.08)" transform="rotate(-22 12 16)" />
          </svg>
          <svg className="profile-hero-leaf profile-hero-leaf--2" viewBox="0 0 24 24" fill="none" aria-hidden="true">
            <ellipse cx="12" cy="12" rx="8" ry="10" fill="rgba(255,255,255,.06)" transform="rotate(18 12 12)" />
          </svg>
          <div className="profile-hero-glow" aria-hidden="true" />

          <div className="profile-identity-row">
            <div className="profile-avatar-wrap">
              <div className="profile-avatar" aria-hidden="true">
                {initials(me?.user.full_name)}
              </div>
              <span className="profile-avatar-status" aria-label="Hisob faol" />
            </div>

            <div className="profile-user-info">
              <h1 className="profile-user-name">
                {me?.user.full_name || "Sotuvchi"}
              </h1>

              <span className="profile-user-role">
                <Icon name="store" size={11} />
                <span>Rasmiy sotuvchi</span>
              </span>

              <button
                type="button"
                onClick={() => {
                  haptic("light");
                  setShowPhone((prev) => !prev);
                }}
                className="profile-phone-pill"
                title="Raqamni ko'rish yoki yashirish"
              >
                <Icon name="phone" size={12} />
                <span>
                  {showPhone
                    ? me?.user.phone_normalized
                    : maskPhone(me?.user.phone_normalized)}
                </span>
                <Icon name={showPhone ? "eye-off" as IconName : "eye" as IconName} size={12} />
              </button>
            </div>
          </div>

          {/* Quick Stats Grid */}
          <div className="profile-stats-strip">
            <div className="profile-stat-item">
              <span className="profile-stat-label">Savdo joyi</span>
              <strong className="profile-stat-val">
                {shops.length > 0 ? `${shops.length} ta do'kon` : "Biriktirilmagan"}
              </strong>
            </div>

            <div className="profile-stat-item">
              <span className="profile-stat-label">Telegram</span>
              <strong className="profile-stat-val">
                {me?.telegram.linked
                  ? me.telegram.username
                    ? `@${me.telegram.username}`
                    : "Ulangan"
                  : "Ulanmagan"}
              </strong>
            </div>

            <div className="profile-stat-item">
              <span className="profile-stat-label">Hisob holati</span>
              <strong className="profile-stat-val">
                {me?.user.status === "ACTIVE" ? "Faol" : me?.user.status || "Faol"}
              </strong>
            </div>
          </div>
        </section>

        {/* 2. My Shops Section */}
        {shops.length > 0 ? (
          <section aria-labelledby="profile-shops-title">
            <div className="profile-section-heading">
              <h2 id="profile-shops-title" className="profile-section-title">
                Mening savdo joylarim
              </h2>
              <span className="profile-section-badge">{shops.length} ta faol</span>
            </div>

            <div className="profile-shops-list">
              {shops.map((shop) => (
                <Link
                  key={shop.contract_public_id}
                  to="/seller/shop"
                  className="profile-shop-card"
                  onClick={() => haptic("light")}
                >
                  <div className="profile-shop-left">
                    <div className="profile-shop-icon">
                      <Icon name="store" size={18} />
                    </div>
                    <div className="profile-shop-info">
                      <strong className="profile-shop-code">{shop.market_place_code} do'kon</strong>
                      <span className="profile-shop-sector">
                        {shop.sector_name} · {shop.market_name}
                      </span>
                    </div>
                  </div>

                  <div className="profile-shop-right">
                    <span className="profile-shop-rate">
                      {formatUzs(shop.daily_rate_tiyin, { withCurrency: false })}
                      <small> so'm/kun</small>
                    </span>
                    <Icon name="chevron-right" size={16} className="profile-menu-arrow" />
                  </div>
                </Link>
              ))}
            </div>
          </section>
        ) : null}

        {/* 3. Services & Communication Group */}
        <section aria-labelledby="profile-services-title">
          <div className="profile-section-heading">
            <h2 id="profile-services-title" className="profile-section-title">
              Xizmatlar va aloqa
            </h2>
          </div>

          <div className="profile-menu-card">
            <Link
              to="/seller/notifications"
              className="profile-menu-row"
              onClick={() => haptic("light")}
            >
              <div className="profile-menu-left">
                <span className="profile-menu-icon blue">
                  <Icon name="bell" size={16} />
                </span>
                <div className="profile-menu-copy">
                  <span className="profile-menu-label">Bildirishnomalar</span>
                  <span className="profile-menu-hint">Yangi to'lov va eslatmalar</span>
                </div>
              </div>
              <div className="profile-menu-right">
                {unread > 0 ? (
                  <span className="profile-menu-badge">{unread}</span>
                ) : null}
                <Icon name="chevron-right" size={16} className="profile-menu-arrow" />
              </div>
            </Link>

            <Link
              to="/seller/support"
              className="profile-menu-row"
              onClick={() => haptic("light")}
            >
              <div className="profile-menu-left">
                <span className="profile-menu-icon green">
                  <Icon name="mail" size={16} />
                </span>
                <div className="profile-menu-copy">
                  <span className="profile-menu-label">Murojaatlarim</span>
                  <span className="profile-menu-hint">Ma'muriyat bilan rasmiy yozishma</span>
                </div>
              </div>
              <div className="profile-menu-right">
                <Icon name="chevron-right" size={16} className="profile-menu-arrow" />
              </div>
            </Link>

            <Link
              to="/seller/shop"
              className="profile-menu-row"
              onClick={() => haptic("light")}
            >
              <div className="profile-menu-left">
                <span className="profile-menu-icon orange">
                  <Icon name="store" size={16} />
                </span>
                <div className="profile-menu-copy">
                  <span className="profile-menu-label">Savdo joyim ma'lumotlari</span>
                  <span className="profile-menu-hint">Shartnoma va ijara tariflari</span>
                </div>
              </div>
              <div className="profile-menu-right">
                <Icon name="chevron-right" size={16} className="profile-menu-arrow" />
              </div>
            </Link>
          </div>
        </section>

        {/* 4. Settings & Security Group */}
        <section aria-labelledby="profile-settings-title">
          <div className="profile-section-heading">
            <h2 id="profile-settings-title" className="profile-section-title">
              Sozlamalar va xavfsizlik
            </h2>
          </div>

          <div className="profile-menu-card">
            <button
              type="button"
              className="profile-menu-row"
              onClick={() => {
                haptic("light");
                setSheet("language");
              }}
            >
              <div className="profile-menu-left">
                <span className="profile-menu-icon green">
                  <Icon name="globe" size={16} />
                </span>
                <div className="profile-menu-copy">
                  <span className="profile-menu-label">Til</span>
                  <span className="profile-menu-hint">Ilova tili</span>
                </div>
              </div>
              <div className="profile-menu-right">
                <span className="profile-menu-val" data-no-translit>
                  {script === "cyrl" ? "Ўзбекча (Кирилл)" : "O'zbekcha (Lotin)"}
                </span>
                <Icon name="chevron-right" size={16} className="profile-menu-arrow" />
              </div>
            </button>

            <button
              type="button"
              className="profile-menu-row"
              onClick={() => {
                haptic("light");
                setSheet("security");
              }}
            >
              <div className="profile-menu-left">
                <span className="profile-menu-icon coral">
                  <Icon name="lock" size={16} />
                </span>
                <div className="profile-menu-copy">
                  <span className="profile-menu-label">Xavfsizlik va maxfiylik</span>
                  <span className="profile-menu-hint">Karta va hisob xavfsizligi</span>
                </div>
              </div>
              <div className="profile-menu-right">
                <Icon name="chevron-right" size={16} className="profile-menu-arrow" />
              </div>
            </button>

            <button
              type="button"
              className="profile-menu-row"
              onClick={() => {
                haptic("light");
                setSheet("help");
              }}
            >
              <div className="profile-menu-left">
                <span className="profile-menu-icon violet">
                  <Icon name="help" size={16} />
                </span>
                <div className="profile-menu-copy">
                  <span className="profile-menu-label">Yordam va qo'llanma</span>
                  <span className="profile-menu-hint">To'lov va ilovadan foydalanish</span>
                </div>
              </div>
              <div className="profile-menu-right">
                <Icon name="chevron-right" size={16} className="profile-menu-arrow" />
              </div>
            </button>

            <button
              type="button"
              className="profile-menu-row"
              onClick={() => {
                haptic("light");
                setSheet("about");
              }}
            >
              <div className="profile-menu-left">
                <span className="profile-menu-icon gray">
                  <Icon name="info" size={16} />
                </span>
                <div className="profile-menu-copy">
                  <span className="profile-menu-label">Ilova haqida</span>
                  <span className="profile-menu-hint">Boyterak Pay tizimi</span>
                </div>
              </div>
              <div className="profile-menu-right">
                <Icon name="chevron-right" size={16} className="profile-menu-arrow" />
              </div>
            </button>
          </div>
        </section>

        {/* 5. Close App Action */}
        <button
          type="button"
          className="profile-close-app-btn"
          onClick={closeApp}
        >
          <Icon name="logout" size={16} />
          <span>{exitLabel}</span>
        </button>

        {/* 6. Footer Brand Note */}
        <footer className="profile-footer-note">
          <span className="profile-footer-brand">Boyterak Pay · Sotuvchi shaxsiy kabineti</span>
          <span className="profile-footer-sub">Bozor to'lovlarini avtomatlashtirish tizimi · v1.0.0</span>
        </footer>
      </div>

      {/* — Language Sheet — */}
      <Sheet
        open={sheet === "language"}
        onClose={() => setSheet(null)}
        title="Ilova tili"
        subtitle="Ilova matnlari qaysi yozuvda ko'rinishini tanlang."
      >
        <div className="profile-sheet-content" style={{ display: "grid", gap: 10 }}>
          {SCRIPT_OPTIONS.map((option) => {
            const active = script === option.value;
            return (
              <button
                key={option.value}
                type="button"
                className="profile-menu-row"
                aria-pressed={active}
                onClick={() => chooseScript(option.value)}
                style={{
                  borderRadius: 14,
                  background: active ? "#f0fdf4" : "#fff",
                  border: active ? "1.5px solid #087a5b" : "1.5px solid #e2e8f0",
                }}
              >
                <div className="profile-menu-left">
                  <span className="profile-menu-icon green">
                    <Icon name="globe" size={16} />
                  </span>
                  <div className="profile-menu-copy" data-no-translit>
                    <span className="profile-menu-label">{option.label}</span>
                    <span className="profile-menu-hint">{option.hint}</span>
                  </div>
                </div>
                {active ? (
                  <div className="profile-menu-right">
                    <Icon name="check" size={18} style={{ color: "#087a5b" }} />
                  </div>
                ) : null}
              </button>
            );
          })}
        </div>
      </Sheet>

      {/* — Security Sheet — */}
      <Sheet
        open={sheet === "security"}
        onClose={() => setSheet(null)}
        title="Xavfsizlik va maxfiylik"
      >
        <div className="profile-sheet-content">
          <div className="profile-trust-item">
            <div className="profile-trust-icon">
              <Icon name="shield" size={16} />
            </div>
            <div className="profile-trust-copy">
              <span className="profile-trust-title">Telegram orqali xavfsiz kirish</span>
              <p className="profile-trust-desc">
                Ilovaga kirish Telegram hisobingiz orqali himoyalangan. Parol kiritish talab qilinmaydi.
              </p>
            </div>
          </div>

          <div className="profile-trust-item">
            <div className="profile-trust-icon">
              <Icon name="card" size={16} />
            </div>
            <div className="profile-trust-copy">
              <span className="profile-trust-title">Karta ma'lumotlari saqlanmaydi</span>
              <p className="profile-trust-desc">
                To'lov to'liq Payme va Click rasmiy himoyalangan xizmatlarida amalga oshiriladi.
              </p>
            </div>
          </div>

          <div className="profile-trust-item">
            <div className="profile-trust-icon">
              <Icon name="receipt" size={16} />
            </div>
            <div className="profile-trust-copy">
              <span className="profile-trust-title">Serverdagi shaffof hisob-kitob</span>
              <p className="profile-trust-desc">
                Barcha ijara va to'lov hisoblari markaziy serverda yuritilib, har bir tranzaksiya jurnalga qayd etiladi.
              </p>
            </div>
          </div>
        </div>
      </Sheet>

      {/* — Help & Guidelines Sheet — */}
      <Sheet open={sheet === "help"} onClose={() => setSheet(null)} title="Yordam va qo'llanma">
        <div className="profile-sheet-content">
          <div className="profile-faq-item">
            <span className="profile-faq-title">
              <Icon name="card" size={15} style={{ color: "#087a5b" }} />
              <span>Onlayn to'lov qanday amalga oshiriladi?</span>
            </span>
            <p className="profile-faq-text">
              Bosh sahifadagi <b>Payme</b> yoki <b>Click</b> tugmalarini bosing. Kerakli summani tanlab, rasmiy to'lov ilovasida tasdiqlang. To'lov darhol hisobga olinadi.
            </p>
          </div>

          <div className="profile-faq-item">
            <span className="profile-faq-title">
              <Icon name="cash" size={15} style={{ color: "#ea580c" }} />
              <span>Naqd to'lov tartibi</span>
            </span>
            <p className="profile-faq-text">
              Pattachiga naqd pul berilganda, bosh sahifadagi <b>Naqd</b> tugmasi orqali e'lon qoldiring. Pattachi tasdiqlagach, to'lov hisoblanadi.
            </p>
          </div>

          <div className="profile-faq-item">
            <span className="profile-faq-title">
              <Icon name="mail" size={15} style={{ color: "#2563eb" }} />
              <span>Savol yoki e'tiroz bo'lsa</span>
            </span>
            <p className="profile-faq-text">
              <b>«Murojaat»</b> bo'limidan yangi murojaat yo'llang. Bozor ma'muriyati yozishmangizni ko'rib chiqadi va javob beradi.
            </p>
          </div>
        </div>
      </Sheet>

      {/* — About the App Sheet — */}
      <Sheet open={sheet === "about"} onClose={() => setSheet(null)} title="Ilova haqida">
        <div className="profile-sheet-content">
          <div className="profile-about-row">
            <span className="profile-about-label">Ilova nomi</span>
            <span className="profile-about-val">Boyterak Pay</span>
          </div>

          <div className="profile-about-row">
            <span className="profile-about-label">Versiya</span>
            <span className="profile-about-val">1.0.0 Release</span>
          </div>

          <div className="profile-about-row">
            <span className="profile-about-label">Biriktirilgan bozor</span>
            <span className="profile-about-val">
              {me?.markets.map((m) => m.market_name).join(", ") || "Boyterak Bozori"}
            </span>
          </div>

          <div className="profile-about-row">
            <span className="profile-about-label">Tashkilot</span>
            <span className="profile-about-val">Boyterak Bozor Ma'muriyati</span>
          </div>
        </div>
      </Sheet>
    </Page>
  );
}

