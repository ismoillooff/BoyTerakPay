/**
 * Mobil qobiq — sarlavha, pastki navigatsiya, ekran va ro'yxat naqshlari.
 *
 * Ikkala panel (pattachi va sotuvchi) SHU komponentlardan foydalanadi:
 * bir xil BoyTerakPay tili, bir xil xatti-harakat, bitta joyda
 * tuzatiladigan xavfsiz zona mantiqi. Rolga xos farq faqat MAZMUNda.
 *
 * Dizayn shartnomasi: DocsBoyTerakPay/mobile-design-system.md
 */

import { useEffect, type ReactNode } from "react";
import { Link, NavLink, useNavigate } from "react-router-dom";

import { Icon, tabIcon, type IconName } from "@/shared/ui/icons";
import { haptic } from "@/shared/telegram/webapp";

export interface NavItem {
  to: string;
  label: string;
  icon: IconName;
  end?: boolean;
  badge?: number;
}

/* ============================================================ navigatsiya */

/**
 * Suzuvchi 68px dock ko'rsatilgan paytda `html.has-dock-nav` — toast va
 * boshqa pastki qatlamlar offsetini dock balandligidan oladi
 * (index.css → `--toast-offset`). Dock yopilsa sinf olib tashlanadi.
 */
export function useDockNav() {
  useEffect(() => {
    const root = document.documentElement;
    root.classList.add("has-dock-nav");
    return () => root.classList.remove("has-dock-nav");
  }, []);
}

/**
 * Pastki navigatsiya — HAR DOIM 5 ta bo'lim.
 *
 * Beshtadan ortiq element har bir tugmani toraytiradi va yurgan holda
 * bosishni qiyinlashtiradi. Faol holat rangdan TASHQARI to'ldirilgan
 * ikon bilan ham ko'rsatiladi — quyoshda so'ngan ekranda rang yagona
 * farqlovchi bo'lib qololmaydi.
 */
export function BottomNavigation({ items }: { items: NavItem[] }) {
  return (
    <nav
      aria-label="Asosiy bo'limlar"
      className="fixed inset-x-0 bottom-0 z-[var(--z-nav)] bg-[var(--color-card)] shadow-[var(--shadow-nav)]"
      style={{ paddingBottom: "var(--safe-bottom)" }}
    >
      <ul className="mx-auto flex max-w-[520px]">
        {items.map((item) => (
          <li key={item.to} className="flex-1">
            <NavLink
              to={item.to}
              end={item.end}
              onClick={() => haptic("light")}
              className={({ isActive }) =>
                `relative flex h-[var(--bottom-nav-height)] flex-col items-center justify-center gap-[3px] transition-colors ${
                  isActive
                    ? "text-[var(--color-accent)]"
                    : "text-[var(--color-text-3)]"
                }`
              }
            >
              {({ isActive }) => (
                <>
                  <span className="relative flex h-6 w-6 items-center justify-center">
                    <Icon name={tabIcon(item.icon, isActive)} size={23} />
                    {item.badge ? (
                      <span className="absolute -right-2 -top-1 min-w-[16px] rounded-full bg-[var(--color-unpaid)] px-[3px] text-center text-[10px] font-bold leading-4 text-white">
                        {item.badge > 9 ? "9+" : item.badge}
                      </span>
                    ) : null}
                  </span>
                  <span
                    className={`max-w-full truncate px-0.5 text-[10px] leading-3 ${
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
    </nav>
  );
}

/* ================================================================ sarlavha */

/** Dumaloq ikon tugmasi — sarlavhadagi amallar uchun. */
function HeaderAction({
  to,
  label,
  icon,
  badge,
}: {
  to: string;
  label: string;
  icon: IconName;
  badge?: number;
}) {
  return (
    <Link
      to={to}
      aria-label={label}
      className="relative flex h-9 w-9 items-center justify-center rounded-full bg-[var(--color-surface-2)] text-[var(--color-text-2)] transition active:scale-95"
    >
      <Icon name={icon} size={19} />
      {badge ? (
        <span className="absolute -right-1 -top-1 min-w-[17px] rounded-full bg-[var(--color-unpaid)] px-1 text-center text-[10px] font-bold leading-[17px] text-white ring-2 ring-[var(--color-card)]">
          {badge > 99 ? "99+" : badge}
        </span>
      ) : null}
    </Link>
  );
}

/**
 * Bosh ekran sarlavhasi.
 *
 * Brend nomi ATAYLAB yozilmaydi: foydalanuvchi qaysi ilovani ochganini
 * biladi, sarlavhadagi logotip esa birinchi ekrandan 56px o'g'irlaydi.
 * O'rniga — salomlashish va kontekst (sektor / savdo joyi).
 */
export function HomeHeader({
  greeting,
  name,
  context,
  onContextTap,
  unread,
  notificationsTo,
  profileTo,
  initials,
}: {
  greeting: string;
  name: string;
  context?: string;
  onContextTap?: () => void;
  unread: number;
  notificationsTo: string;
  profileTo: string;
  initials: string;
}) {
  return (
    <header className="sticky top-0 z-[var(--z-sticky)] bg-[var(--color-card)] px-4 pb-3 pt-3 shadow-[0_1px_0_var(--color-border)]" style={{ paddingTop: "max(12px, env(safe-area-inset-top))" }}>
      <div className="mx-auto flex max-w-[520px] items-center gap-3">
        <div className="min-w-0 flex-1">
          <p className="truncate text-[12px] leading-4 text-[var(--color-text-3)]">
            {greeting}
          </p>
          <p className="truncate text-[17px] font-bold leading-[22px]">{name}</p>
        </div>

        <div className="flex shrink-0 items-center gap-2">
          <HeaderAction
            to={notificationsTo}
            label={`Bildirishnomalar${unread ? `, ${unread} ta o'qilmagan` : ""}`}
            icon="bell"
            badge={unread}
          />
          <Link
            to={profileTo}
            aria-label="Profil"
            className="flex h-9 w-9 items-center justify-center rounded-full bg-[var(--color-accent)] text-[12px] font-bold text-[var(--color-accent-text)] transition active:scale-95"
          >
            {initials || <Icon name="user" size={18} />}
          </Link>
        </div>
      </div>

      {context ? (
        <div className="mx-auto mt-2 max-w-[520px]">
          {onContextTap ? (
            <button
              type="button"
              onClick={onContextTap}
              className="flex max-w-full items-center gap-1 rounded-full bg-[var(--color-surface-2)] py-1 pl-3 pr-2 text-[13px] font-semibold text-[var(--color-text-2)] transition active:scale-[0.98]"
            >
              <span className="truncate">{context}</span>
              <Icon name="chevron-down" size={15} className="shrink-0" />
            </button>
          ) : (
            <span className="inline-block max-w-full truncate rounded-full bg-[var(--color-surface-2)] px-3 py-1 text-[13px] font-semibold text-[var(--color-text-2)]">
              {context}
            </span>
          )}
        </div>
      ) : null}
    </header>
  );
}

/**
 * Ichki ekran sarlavhasi: `[←] Sarlavha [amal]`.
 *
 * Telegram o'z BackButton'ini ham ko'rsatadi; bu yerdagi tugma
 * brauzerda va Telegram'ning eski versiyalarida ishlaydi.
 */
export function MobileHeader({
  title,
  subtitle,
  back,
  backTo,
  action,
  unread,
  notificationsTo,
  profileTo,
  initials,
}: {
  title: string;
  /** Sarlavha ostidagi qisqa izoh (bir qator, qirqiladi). */
  subtitle?: string;
  back?: boolean;
  backTo?: string;
  action?: ReactNode;
  /** Bosh ekranga o'xshash o'ng tomon (eski chaqiruvlar uchun). */
  unread?: number;
  notificationsTo?: string;
  profileTo?: string;
  initials?: string;
}) {
  const navigate = useNavigate();

  // Ichki sahifa sarlavhasi — barcha rollarda BIR XIL: chapda orqaga (36px
  // doira), o'rtada sarlavha (+ izoh), o'ngda amal · qo'ng'iroq · profil.
  // Hamma doiralar 36px — qator ritmi buzilmaydi.
  return (
    <header
      className="sticky top-0 z-[var(--z-sticky)] bg-[var(--color-card)]/90 shadow-[0_1px_0_var(--color-border)] backdrop-blur-xl backdrop-saturate-150"
      style={{ paddingTop: "env(safe-area-inset-top)" }}
    >
      <div className="mx-auto flex h-14 max-w-[520px] items-center gap-2.5 px-3">
        {back ? (
          <button
            type="button"
            aria-label="Orqaga"
            onClick={() => {
              haptic("light");
              if (backTo) navigate(backTo);
              else navigate(-1);
            }}
            className="flex h-9 w-9 shrink-0 items-center justify-center rounded-full bg-[var(--color-surface-2)] text-[var(--color-text)] transition active:scale-90"
          >
            <Icon name="chevron-left" size={20} />
          </button>
        ) : (
          <span className="w-1" aria-hidden="true" />
        )}

        <div className="min-w-0 flex-1">
          <h1 className="truncate text-[17px] font-bold leading-[22px] tracking-[-0.01em]">
            {title}
          </h1>
          {subtitle ? (
            <p className="truncate text-[12px] leading-4 text-[var(--color-muted)]">
              {subtitle}
            </p>
          ) : null}
        </div>

        <div className="flex shrink-0 items-center gap-2">
          {action}
          {notificationsTo ? (
            <HeaderAction
              to={notificationsTo}
              label="Bildirishnomalar"
              icon="bell"
              badge={unread}
            />
          ) : null}
          {profileTo ? (
            <Link
              to={profileTo}
              aria-label="Profil"
              className="flex h-9 w-9 items-center justify-center rounded-full bg-[var(--color-accent)] text-[12px] font-bold text-[var(--color-accent-text)] transition active:scale-95"
            >
              {initials}
            </Link>
          ) : null}
        </div>
      </div>
    </header>
  );
}

/* ================================================================== ekran */

/**
 * Ekran konteyneri.
 *
 * Desktopda mobil kontent 1400px ga cho'zilmaydi — 520px da markazlanadi
 * (§72). Telefonda esa chetdan-chetga.
 */
export function Screen({
  children,
  className = "",
  action = false,
}: {
  children: ReactNode;
  className?: string;
  /** Yopishqoq amal paneli bo'lsa — pastda ko'proq joy qoldiriladi. */
  action?: boolean;
}) {
  return (
    <main
      className={`page-in mx-auto min-h-[100dvh] max-w-[520px] ${
        action ? "pb-nav-action" : "pb-nav"
      } ${className}`}
    >
      {children}
    </main>
  );
}

/** Bo'lim sarlavhasi — CAPS, kichik, sokin. */
export function Section({
  title,
  action,
  children,
  className = "",
}: {
  title?: string;
  action?: ReactNode;
  children: ReactNode;
  className?: string;
}) {
  return (
    <section className={`mt-6 ${className}`}>
      {title ? (
        <div className="mb-2 flex items-end justify-between gap-3 px-4">
          <h2 className="text-[12px] font-bold uppercase tracking-[0.05em] text-[var(--color-text-3)]">
            {title}
          </h2>
          {action}
        </div>
      ) : null}
      {children}
    </section>
  );
}

/* ================================================================ ro'yxat */

/**
 * Native ro'yxat bloki.
 *
 * Har elementga alohida karta berish o'rniga bitta blok + ichki
 * ajratgichlar — bu iOS/Android sozlamalar naqshi va ekranni
 * sezilarli qisqartiradi.
 */
export function NativeList({
  children,
  className = "",
}: {
  children: ReactNode;
  className?: string;
}) {
  return (
    <div
      className={`divide-row overflow-hidden rounded-[var(--radius-card)] border border-[var(--color-border)] bg-[var(--color-card)] ${className}`}
    >
      {children}
    </div>
  );
}

/** Eski nom — mavjud chaqiruvlar buzilmasin. */
export const MenuList = NativeList;

/**
 * Ro'yxat qatori.
 *
 * Butun qator bosiladi — faqat ikon emas. Tegish balandligi 54px,
 * ya'ni 44px minimumdan yuqori.
 */
export function NativeListRow({
  to,
  onClick,
  icon,
  iconTone = "neutral",
  label,
  hint,
  badge,
  value,
  trailing,
  disabled,
}: {
  to?: string;
  onClick?: () => void;
  icon?: IconName;
  iconTone?: "neutral" | "accent" | "success" | "warning" | "danger" | "pending";
  label: string;
  hint?: string;
  badge?: number;
  /** O'ng tomondagi qiymat (kalit-qiymat qatori uchun). */
  value?: ReactNode;
  trailing?: ReactNode;
  disabled?: boolean;
}) {
  const tones: Record<string, string> = {
    neutral: "bg-[var(--color-surface-2)] text-[var(--color-text-2)]",
    accent: "bg-[var(--color-accent-soft)] text-[var(--color-accent)]",
    success: "bg-[var(--color-paid-soft)] text-[var(--color-paid)]",
    warning: "bg-[var(--color-partial-soft)] text-[var(--color-partial)]",
    danger: "bg-[var(--color-unpaid-soft)] text-[var(--color-unpaid)]",
    pending: "bg-[var(--color-pending-soft)] text-[var(--color-pending)]",
  };
  const interactive = Boolean(to || onClick);

  const body = (
    <>
      {icon ? (
        <span
          className={`flex h-8 w-8 shrink-0 items-center justify-center rounded-[10px] ${tones[iconTone]}`}
        >
          <Icon name={icon} size={18} />
        </span>
      ) : null}

      <span className="min-w-0 flex-1">
        <span className="block truncate text-[15px] font-medium leading-5">
          {label}
        </span>
        {hint ? (
          <span className="mt-0.5 block truncate text-[12px] leading-4 text-[var(--color-text-3)]">
            {hint}
          </span>
        ) : null}
      </span>

      {value ? (
        <span className="tnum shrink-0 text-[15px] font-semibold text-[var(--color-text-2)]">
          {value}
        </span>
      ) : null}

      {badge ? (
        <span className="min-w-[20px] shrink-0 rounded-full bg-[var(--color-unpaid)] px-1.5 text-center text-[11px] font-bold leading-5 text-white">
          {badge > 99 ? "99+" : badge}
        </span>
      ) : null}

      {trailing ??
        (interactive ? (
          <Icon
            name="chevron-right"
            size={18}
            className="shrink-0 text-[var(--color-text-3)]"
          />
        ) : null)}
    </>
  );

  const className = `flex min-h-[54px] w-full items-center gap-3 px-4 py-2.5 text-left transition ${
    interactive && !disabled ? "active:bg-[var(--color-surface-2)]" : ""
  } ${disabled ? "opacity-45" : ""}`;

  if (to && !disabled) {
    return (
      <Link to={to} className={className}>
        {body}
      </Link>
    );
  }
  if (onClick || disabled) {
    return (
      <button
        type="button"
        onClick={onClick}
        disabled={disabled}
        className={className}
      >
        {body}
      </button>
    );
  }
  return <div className={className}>{body}</div>;
}

/** Eski nom — mavjud chaqiruvlar buzilmasin. */
export const ListMenuItem = NativeListRow;

/* ========================================================= sticky amal */

/**
 * Ekranning asosiy amali — pastda, barmoq ostida.
 *
 * Pastki navigatsiya ustida turadi va uning balandligini hisobga oladi.
 */
export function StickyActionBar({ children }: { children: ReactNode }) {
  return (
    <div
      className="fixed inset-x-0 z-[var(--z-sticky)] border-t border-[var(--color-border)] bg-[var(--color-card)]/95 px-4 py-3 backdrop-blur"
      style={{ bottom: "calc(var(--bottom-nav-height) + var(--safe-bottom))" }}
    >
      <div className="mx-auto max-w-[520px]">{children}</div>
    </div>
  );
}

/** Ism-familiyadan bosh harflar — avatar o'rnida. */
export function initialsOf(fullName: string | undefined): string {
  return (fullName ?? "")
    .split(" ")
    .filter(Boolean)
    .slice(0, 2)
    .map((part) => part.charAt(0))
    .join("")
    .toUpperCase();
}
