/**
 * Profil (42, 43-bo'limlar).
 *
 * Pattachi shaxsiy kabineti: shaxsiy ma'lumotlar, biriktirilgan sektorlar,
 * kunlik natijalar, hisobotlar va tizim sozlamalari.
 *
 * Sotuvchi profili bilan bir xil naqsh: hero, keyin 17px sarlavhali
 * ro'yxat bloklari (Ish bo'limlari / Sektorlar / Sozlamalar).
 */

import { useState } from "react";
import { Link } from "react-router-dom";

import { useAuthActions } from "@/features/auth/AuthProvider";
import { useCollector } from "@/features/collector/CollectorContext";
import { Page, Stack } from "@/features/collector/components/Page";
import { DetailRow, SectionHeader } from "@/features/collector/components/ui";
import { SectorSwitcher } from "@/features/collector/components/SectorSwitcher";
import "@/features/collector/collector.css";
import { formatUzs } from "@/shared/lib/money";
import { useScript, type Script } from "@/shared/lib/script";
import { haptic } from "@/shared/telegram/webapp";
import { Icon, type IconName } from "@/shared/ui/icons";
import { Sheet } from "@/shared/ui/sheet";
import { initialsOf } from "@/shared/ui/shell";

/** Yozuv nomlari o'z yozuvida ko'rsatiladi — tanish oson bo'lishi uchun. */
const SCRIPT_OPTIONS: { value: Script; label: string }[] = [
  { value: "latn", label: "O'zbekcha (Lotin)" },
  { value: "cyrl", label: "Ўзбекча (Кирилл)" },
];

const WORK_LINKS: { to: string; label: string; hint: string; icon: IconName; tone: string }[] = [
  { to: "/collector/profile/performance", label: "Mening natijam", hint: "Bugun · hafta · oy ko'rsatkichlari", icon: "trending-up", tone: "blue" },
  { to: "/collector/day-close", label: "Kunni yakunlash", hint: "Kun yakuni va ogohlantirishlar", icon: "flag", tone: "mint" },
  { to: "/collector/issues", label: "Murojaatlarim", hint: "Ma'muriyatga bildirilgan masalalar", icon: "alert-triangle", tone: "amber" },
  { to: "/collector/notifications", label: "Bildirishnomalar", hint: "Xabarnomalar va eslatmalar", icon: "bell", tone: "gray" },
];

export function ProfilePage() {
  const { me, unread, sectors, sector } = useCollector();
  const [sheet, setSheet] = useState<"language" | "help" | "about" | null>(null);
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
    <Page title="Profil" subtitle="Shaxsiy ma'lumot va sozlamalar">
      <Stack gap="lg">
        {/* 1. Hero Profile Card */}
        <section className="col-profile-hero" aria-label="Pattachi ma'lumotlari">
          <div className="col-profile-id-row">
            <div className="col-profile-avatar">
              {initialsOf(me?.user.full_name) || <Icon name="user" size={24} />}
            </div>

            <div className="col-profile-info">
              <strong className="col-profile-name">{me?.user.full_name ?? "Pattachi"}</strong>
              <span className="col-profile-role-pill">
                <Icon name="shield" size={12} />
                <span>Bozor nazoratchisi (Pattachi)</span>
              </span>
              <a
                href={`tel:${me?.user.phone_normalized}`}
                className="col-profile-phone"
                onClick={() => haptic("light")}
              >
                {me?.user.phone_normalized}
              </a>
            </div>
          </div>

          {/* Quick Stats Strip */}
          <div className="col-profile-stats-strip">
            <div className="col-profile-stat-item">
              <span className="col-profile-stat-lbl">Bugun yig'ildi</span>
              <strong className="col-profile-stat-val">
                {formatUzs(me?.today.collected_tiyin ?? 0, { withCurrency: false })}
              </strong>
            </div>

            <div className="col-profile-stat-item">
              <span className="col-profile-stat-lbl">Bajarilish</span>
              <strong className="col-profile-stat-val">
                {me?.today.collection_rate === null ||
                me?.today.collection_rate === undefined
                  ? "0%"
                  : `${me.today.collection_rate}%`}
              </strong>
            </div>

            <div className="col-profile-stat-item">
              <span className="col-profile-stat-lbl">Savdo joylari</span>
              <strong className="col-profile-stat-val">
                {me?.shops_count ?? 0} ta
              </strong>
            </div>
          </div>
        </section>

        {/* 2. Ish bo'limlari */}
        <section aria-labelledby="profile-work-title">
          <SectionHeader id="profile-work-title" title="Ish bo'limlari" />
          <ul className="col-list">
            {WORK_LINKS.map((item) => (
              <li key={item.to}>
                <Link
                  to={item.to}
                  className="col-list-row"
                  onClick={() => haptic("light")}
                  aria-label={item.to === "/collector/notifications" && unread ? `${item.label}, ${unread} ta o'qilmagan` : undefined}
                >
                  <span className={`col-list-icon ${item.tone}`} aria-hidden="true">
                    <Icon name={item.icon} size={18} />
                  </span>
                  <span className="col-list-main">
                    <span className="col-list-title">{item.label}</span>
                    <span className="col-list-sub">{item.hint}</span>
                  </span>
                  {item.to === "/collector/notifications" && unread > 0 ? (
                    <span className="col-list-badge" aria-hidden="true">{unread > 99 ? "99+" : unread}</span>
                  ) : null}
                  <Icon name="chevron-right" size={18} className="col-row-arrow" />
                </Link>
              </li>
            ))}
          </ul>
        </section>

        {/* 3. Sektorlar */}
        <section id="my-sectors" className="scroll-mt-20" aria-labelledby="my-sectors-title">
          <SectionHeader
            id="my-sectors-title"
            title="Mening sektorlarim"
            hint={`${sectors.length} ta sektor biriktirilgan`}
            action={sectors.length > 1 ? <SectorSwitcher /> : null}
          />
          <ul className="col-list">
            {sectors.map((sec) => {
              const active = sec.sector_public_id === sector || sectors.length === 1;
              return (
                <li key={sec.sector_public_id} className="col-list-row">
                  <span className={`col-list-icon ${active ? "mint" : "gray"}`} aria-hidden="true">
                    <Icon name="store" size={18} />
                  </span>
                  <span className="col-list-main">
                    <span className="col-list-title" style={{ whiteSpace: "normal" }}>
                      {sec.sector_name}
                    </span>
                    <span className="col-list-sub">{sec.market_name}</span>
                  </span>
                  <span className="col-list-side">
                    <span className="col-sector-code" aria-label={`Sektor kodi ${sec.sector_code}`}>
                      {sec.sector_code}
                    </span>
                    {active && sectors.length > 1 ? <span className="col-sector-active">Tanlangan</span> : null}
                  </span>
                </li>
              );
            })}
          </ul>
        </section>

        {/* 4. Sozlamalar */}
        <section aria-labelledby="profile-settings-title">
          <SectionHeader id="profile-settings-title" title="Sozlamalar" />
          <ul className="col-list">
            <li>
              <button
                type="button"
                className="col-list-row"
                onClick={() => {
                  haptic("light");
                  setSheet("language");
                }}
              >
                <span className="col-list-icon blue" aria-hidden="true">
                  <Icon name="globe" size={18} />
                </span>
                <span className="col-list-main">
                  <span className="col-list-title">Til</span>
                  <span className="col-list-sub" data-no-translit>
                    {script === "cyrl" ? "Ўзбекча (Кирилл)" : "O'zbekcha (Lotin)"}
                  </span>
                </span>
                <Icon name="chevron-right" size={18} className="col-row-arrow" />
              </button>
            </li>
            <li>
              <button
                type="button"
                className="col-list-row"
                onClick={() => {
                  haptic("light");
                  setSheet("help");
                }}
              >
                <span className="col-list-icon mint" aria-hidden="true">
                  <Icon name="help" size={18} />
                </span>
                <span className="col-list-main">
                  <span className="col-list-title">Yordam</span>
                  <span className="col-list-sub">Qo'llanma va qoidalar</span>
                </span>
                <Icon name="chevron-right" size={18} className="col-row-arrow" />
              </button>
            </li>
            <li>
              <button
                type="button"
                className="col-list-row"
                onClick={() => {
                  haptic("light");
                  setSheet("about");
                }}
              >
                <span className="col-list-icon gray" aria-hidden="true">
                  <Icon name="info" size={18} />
                </span>
                <span className="col-list-main">
                  <span className="col-list-title">Ilova haqida</span>
                  <span className="col-list-sub">Boyterak Pay · Pattachi paneli</span>
                </span>
                <Icon name="chevron-right" size={18} className="col-row-arrow" />
              </button>
            </li>
          </ul>
        </section>

        {/* 5. Ilovani yopish */}
        <button type="button" className="col-card col-list-row col-exit-btn" onClick={closeApp}>
          <span className="col-list-icon red" aria-hidden="true">
            <Icon name="logout" size={18} />
          </span>
          <span className="col-list-main">
            <span className="col-list-title" style={{ color: "#b42318" }}>{exitLabel}</span>
          </span>
        </button>
      </Stack>

      {/* Sheets */}
      <Sheet open={sheet === "language"} onClose={() => setSheet(null)} title="Til">
        <div className="space-y-2 pb-2">
          {SCRIPT_OPTIONS.map((option) => {
            const active = script === option.value;
            return (
              <button
                key={option.value}
                type="button"
                aria-pressed={active}
                onClick={() => chooseScript(option.value)}
                className="col-option"
              >
                <span className="font-semibold" data-no-translit>
                  {option.label}
                </span>
                <span className="col-option-mark" aria-hidden="true">
                  {active ? <Icon name="check" size={13} /> : null}
                </span>
              </button>
            );
          })}
        </div>
      </Sheet>

      <Sheet open={sheet === "help"} onClose={() => setSheet(null)} title="Yordam">
        <div className="space-y-3 pb-2 text-[13.5px] leading-5 text-[#344054]">
          <p>
            <b>1. Yig'im:</b> Savdo joylaridan to'lovni QR orqali yoki naqd qabul qiling.
          </p>
          <p>
            <b>2. Naqd tasdiqlash:</b> Sotuvchi yuborgan naqd e'lonlarini darhol tekshirib tasdiqlang.
          </p>
          <p>
            <b>3. Kassaga topshirish:</b> Kun davomida to'plangan naqd pulni kassirga topshiring.
          </p>
        </div>
      </Sheet>

      <Sheet open={sheet === "about"} onClose={() => setSheet(null)} title="Ilova haqida">
        <dl className="col-kv pb-3">
          <DetailRow label="Versiya" value="1.0.0 Release" />
          <DetailRow label="Tizim" value="Boyterak Pay" />
          <DetailRow label="Rol" value={<span style={{ color: "var(--col-green)" }}>Pattachi</span>} />
        </dl>
      </Sheet>
    </Page>
  );
}
