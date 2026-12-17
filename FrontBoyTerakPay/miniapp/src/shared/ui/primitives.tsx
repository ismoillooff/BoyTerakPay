/**
 * Asosiy UI elementlari.
 *
 * Mobil qoidalar (DocsBoyTerakPay/mobile-design-system.md):
 *   * bosiladigan element balandligi ≥ 44px — pattachi bozorda, yurgan
 *     holda, bir qo'l bilan ishlaydi;
 *   * radius va rang bitta joyda belgilanadi (CSS o'zgaruvchilari);
 *   * karta ichida karta YO'Q — ierarxiya masofa va chegara bilan;
 *   * soya faqat suzuvchi qatlamlarda, kartada — 1px chegara.
 */

import type { ButtonHTMLAttributes, ReactNode } from "react";
import { Link } from "react-router-dom";

import { Icon, type IconName } from "@/shared/ui/icons";

/**
 * Karta ohanglari.
 *
 * Nima uchun `tone` propi, `className` emas: Tailwind'da `bg-…` sinfini
 * `className` orqali bekor qilish CSS'dagi TARTIBGA bog'liq bo'ladi va
 * jimgina ishlamay qolishi mumkin — masalan oq fonda oq matn.
 */
const CARD_TONES = {
  default:
    "bg-[var(--color-card)] text-[var(--color-text)] ring-1 ring-inset ring-[var(--color-border)]",
  accent: "bg-[var(--color-accent)] text-[var(--color-accent-text)]",
  paid: "bg-[var(--color-paid-soft)] text-[var(--color-text)]",
  unpaid: "bg-[var(--color-unpaid-soft)] text-[var(--color-text)]",
  alert: "bg-[var(--color-partial-soft)] text-[var(--color-text)]",
  pending: "bg-[var(--color-pending-soft)] text-[var(--color-text)]",
  plain: "bg-[var(--color-card)] text-[var(--color-text)]",
} as const;

export type CardTone = keyof typeof CARD_TONES;

export function Card({
  children,
  className = "",
  padded = true,
  tone = "default",
  onClick,
}: {
  children: ReactNode;
  className?: string;
  padded?: boolean;
  tone?: CardTone;
  onClick?: () => void;
}) {
  const base = `rounded-[var(--radius-card)] ${CARD_TONES[tone]}`;
  const spacing = padded ? "p-4" : "";

  if (onClick) {
    return (
      <button
        type="button"
        onClick={onClick}
        className={`${base} ${spacing} w-full text-left transition active:scale-[0.99] ${className}`}
      >
        {children}
      </button>
    );
  }
  return <div className={`${base} ${spacing} ${className}`}>{children}</div>;
}

export function SectionTitle({
  children,
  action,
}: {
  children: ReactNode;
  action?: ReactNode;
}) {
  return (
    <div className="mb-2 flex items-end justify-between gap-3">
      <h2 className="text-[12px] font-bold uppercase tracking-[0.05em] text-[var(--color-text-3)]">
        {children}
      </h2>
      {action}
    </div>
  );
}

/* ================================================================ tugmalar */

type ButtonProps = ButtonHTMLAttributes<HTMLButtonElement> & {
  variant?: "primary" | "secondary" | "ghost" | "danger" | "success";
  size?: "md" | "sm";
  loading?: boolean;
  icon?: IconName;
};

/**
 * To'rt variant, ortiq emas.
 *
 * `success` faqat «qabul qildim» kabi tasdiqlovchi moliyaviy amal uchun
 * qoldirilgan — u ham semantik, bezak emas.
 */
const VARIANTS: Record<string, string> = {
  primary:
    "bg-[var(--color-accent)] text-[var(--color-accent-text)] active:bg-[var(--color-accent-press)]",
  secondary:
    "bg-[var(--color-surface-2)] text-[var(--color-text)] active:bg-[var(--color-border)]",
  ghost: "bg-transparent text-[var(--color-accent)] active:bg-[var(--color-accent-soft)]",
  danger: "bg-[var(--color-unpaid-soft)] text-[var(--color-unpaid)]",
  success: "bg-[var(--color-paid)] text-white",
};

export function Button({
  variant = "primary",
  size = "md",
  loading = false,
  icon,
  children,
  className = "",
  disabled,
  ...rest
}: ButtonProps) {
  const base =
    "inline-flex items-center justify-center gap-2 rounded-[var(--radius-card)] font-semibold " +
    "transition duration-[120ms] active:scale-[0.98] disabled:opacity-45 disabled:active:scale-100";
  const sizing =
    size === "sm"
      ? "min-h-[40px] px-3.5 text-[13px]"
      : "min-h-[52px] w-full px-5 text-[15px]";

  return (
    <button
      className={`${base} ${sizing} ${VARIANTS[variant]} ${className}`}
      disabled={disabled || loading}
      {...rest}
    >
      {loading ? (
        <span className="h-4 w-4 animate-spin rounded-full border-2 border-current border-t-transparent" />
      ) : icon ? (
        <Icon name={icon} size={18} />
      ) : null}
      {children}
    </button>
  );
}

/* ============================================================ filtr / chip */

/**
 * Gorizontal filtr qatori.
 *
 * Filtrlar 6–8 ta bo'lishi mumkin — ular ekranga sig'masa siljiydi,
 * lekin HECH QACHON ikkinchi qatorga o'tmaydi: qator balandligi
 * o'zgarsa, ro'yxat sakrab ketardi.
 */
export function ChipRow<T extends string>({
  options,
  value,
  onChange,
  className = "",
  bleed = true,
}: {
  options: { value: T; label: string; badge?: number }[];
  value: T;
  onChange: (value: T) => void;
  className?: string;
  /**
   * Ekran chetigacha siljish.
   *
   * Yonida boshqa element bo'lsa (masalan saralash tugmasi) `false`
   * qilinadi — aks holda salbiy margin chiplarni tugma ostiga suradi
   * va oxirgisi bekilib qoladi.
   */
  bleed?: boolean;
}) {
  return (
    <div
      className={`no-scrollbar flex gap-2 overflow-x-auto overscroll-x-none ${
        bleed ? "-mx-4 px-4" : ""
      } ${className}`}
    >
      {options.map((option) => {
        const active = option.value === value;
        return (
          <button
            key={option.value}
            type="button"
            onClick={() => onChange(option.value)}
            aria-pressed={active}
            className={`flex min-h-[36px] shrink-0 items-center gap-1.5 rounded-full px-3.5 text-[13px] font-semibold transition ${
              active
                ? "bg-[var(--color-text)] text-white"
                : "bg-[var(--color-surface-2)] text-[var(--color-text-2)]"
            }`}
          >
            {option.label}
            {option.badge !== undefined && option.badge > 0 ? (
              <span
                className={`tnum rounded-full px-1.5 text-[11px] ${
                  active ? "bg-white/20" : "bg-[var(--color-card)]"
                }`}
              >
                {option.badge}
              </span>
            ) : null}
          </button>
        );
      })}
    </div>
  );
}

/**
 * Segmented control — iOS uslubidagi 2–4 variantli almashtirgich.
 *
 * `ChipRow` dan farqi: variantlar TENG kenglikda va siljimaydi. Vaqt
 * oralig'i yoki qarzdorlik yoshi kabi o'zaro inkor qiluvchi tanlovlar
 * uchun.
 */
export function SegmentedControl<T extends string>({
  options,
  value,
  onChange,
  className = "",
}: {
  options: { value: T; label: string }[];
  value: T;
  onChange: (value: T) => void;
  className?: string;
}) {
  return (
    <div
      role="tablist"
      className={`flex gap-1 rounded-[var(--radius-md)] bg-[var(--color-surface-2)] p-1 ${className}`}
    >
      {options.map((option) => {
        const active = option.value === value;
        return (
          <button
            key={option.value}
            role="tab"
            aria-selected={active}
            type="button"
            onClick={() => onChange(option.value)}
            className={`min-h-[34px] flex-1 rounded-[9px] px-2 text-[13px] font-semibold transition ${
              active
                ? "bg-[var(--color-card)] text-[var(--color-text)] shadow-[0_1px_3px_rgb(13_18_32/0.10)]"
                : "text-[var(--color-text-2)]"
            }`}
          >
            <span className="block truncate">{option.label}</span>
          </button>
        );
      })}
    </div>
  );
}

/* ================================================================ o'lchov */

/** Ikki ustunli raqam bloki. */
export function Metric({
  label,
  value,
  hint,
  tone,
}: {
  label: string;
  value: ReactNode;
  hint?: ReactNode;
  tone?: "default" | "muted";
}) {
  return (
    <div className="min-w-0">
      <p className="truncate text-[12px] font-medium leading-4 text-[var(--color-text-3)]">
        {label}
      </p>
      <div
        className={`mt-0.5 truncate ${tone === "muted" ? "text-[var(--color-text-2)]" : ""}`}
      >
        {value}
      </div>
      {hint ? (
        <p className="mt-0.5 truncate text-[11px] text-[var(--color-text-3)]">
          {hint}
        </p>
      ) : null}
    </div>
  );
}

/**
 * Hero ostidagi raqamlar tasmasi.
 *
 * Har raqamni alohida kartaga solish o'rniga — bitta blok, vertikal
 * ajratgichlar bilan. Bu 3 ta kartaga nisbatan ~70px tejaydi va
 * ekranni tinchroq qiladi.
 */
export function MetricStrip({
  items,
  className = "",
}: {
  items: {
    label: string;
    value: ReactNode;
    tone?: "default" | "success" | "danger" | "warning" | "pending";
    to?: string;
    onClick?: () => void;
  }[];
  className?: string;
}) {
  const toneClass: Record<string, string> = {
    default: "text-[var(--color-text)]",
    success: "text-[var(--color-paid)]",
    danger: "text-[var(--color-unpaid)]",
    warning: "text-[var(--color-partial)]",
    pending: "text-[var(--color-pending)]",
  };

  return (
    <div
      className={`flex overflow-hidden rounded-[var(--radius-card)] border border-[var(--color-border)] bg-[var(--color-card)] ${className}`}
    >
      {items.map((item, index) => {
        const inner = (
          <>
            <span
              className={`tnum block truncate text-[17px] font-bold leading-6 ${
                toneClass[item.tone ?? "default"]
              }`}
            >
              {item.value}
            </span>
            <span className="mt-0.5 block truncate text-[11px] leading-4 text-[var(--color-text-3)]">
              {item.label}
            </span>
          </>
        );
        const cls = `min-w-0 flex-1 px-2 py-2.5 text-center ${
          index > 0 ? "border-l border-[var(--color-line-soft)]" : ""
        }`;

        if (item.to) {
          return (
            <Link
              key={item.label}
              to={item.to}
              className={`${cls} transition active:bg-[var(--color-surface-2)]`}
            >
              {inner}
            </Link>
          );
        }
        if (item.onClick) {
          return (
            <button
              key={item.label}
              type="button"
              onClick={item.onClick}
              className={`${cls} transition active:bg-[var(--color-surface-2)]`}
            >
              {inner}
            </button>
          );
        }
        return (
          <div key={item.label} className={cls}>
            {inner}
          </div>
        );
      })}
    </div>
  );
}

/* ========================================================= tezkor amallar */

/**
 * Tezkor amallar.
 *
 * Bir qatorda 4 ta ustun: ikon doira + qisqa yorliq. Bu «6 ta bir xil
 * katta karta» naqshining o'rnini bosadi — u ekranning yarmini yeb,
 * hech qanday ierarxiya bermasdi.
 */
export function QuickActions({
  items,
  className = "",
}: {
  items: {
    label: string;
    icon: IconName;
    to?: string;
    onClick?: () => void;
    tone?: "accent" | "success" | "danger" | "warning" | "pending";
    badge?: number;
  }[];
  className?: string;
}) {
  const tones: Record<string, string> = {
    accent: "bg-[var(--color-accent-soft)] text-[var(--color-accent)]",
    success: "bg-[var(--color-paid-soft)] text-[var(--color-paid)]",
    danger: "bg-[var(--color-unpaid-soft)] text-[var(--color-unpaid)]",
    warning: "bg-[var(--color-partial-soft)] text-[var(--color-partial)]",
    pending: "bg-[var(--color-pending-soft)] text-[var(--color-pending)]",
  };

  return (
    <div className={`grid grid-cols-4 gap-1 ${className}`}>
      {items.map((item) => {
        const inner = (
          <>
            <span
              className={`relative flex h-12 w-12 items-center justify-center rounded-[16px] ${
                tones[item.tone ?? "accent"]
              }`}
            >
              <Icon name={item.icon} size={22} />
              {item.badge ? (
                <span className="absolute -right-1 -top-1 min-w-[18px] rounded-full bg-[var(--color-unpaid)] px-1 text-center text-[10px] font-bold leading-[18px] text-white">
                  {item.badge > 9 ? "9+" : item.badge}
                </span>
              ) : null}
            </span>
            <span className="mt-1.5 w-full text-center text-[11px] font-semibold leading-[13px] text-[var(--color-text-2)]">
              {item.label}
            </span>
          </>
        );
        const cls =
          "flex min-h-[76px] flex-col items-center justify-start rounded-[var(--radius-md)] px-0.5 py-1 transition active:scale-95";

        if (item.to) {
          return (
            <Link key={item.label} to={item.to} className={cls}>
              {inner}
            </Link>
          );
        }
        return (
          <button key={item.label} type="button" onClick={item.onClick} className={cls}>
            {inner}
          </button>
        );
      })}
    </div>
  );
}

/* ================================================================= progres */

export function ProgressBar({
  percent,
  tone = "accent",
}: {
  percent: number | null;
  tone?: "accent" | "light" | "success";
}) {
  const safe = Math.max(0, Math.min(percent ?? 0, 100));
  const track =
    tone === "light" ? "bg-white/25" : "bg-[var(--color-surface-2)]";
  const fill =
    tone === "light"
      ? "bg-white"
      : tone === "success"
        ? "bg-[var(--color-paid)]"
        : "bg-[var(--color-accent)]";

  return (
    <div
      className={`h-[6px] w-full overflow-hidden rounded-full ${track}`}
      role="progressbar"
      aria-valuenow={safe}
      aria-valuemin={0}
      aria-valuemax={100}
    >
      <div
        className={`h-full rounded-full transition-[width] duration-500 ${fill}`}
        style={{ width: `${safe}%` }}
      />
    </div>
  );
}

/* ==================================================================== hero */

/**
 * Ekranning asosiy moliyaviy sirti.
 *
 * Ichida KARTA BO'LMAYDI — raqamlar ajratgich bilan bo'linadi. Aks
 * holda «karta ichida karta» hosil bo'lib, ierarxiya yo'qoladi.
 */
export function Hero({
  label,
  meta,
  children,
  footer,
  tone = "accent",
}: {
  label: string;
  meta?: ReactNode;
  children: ReactNode;
  footer?: ReactNode;
  tone?: "accent" | "neutral";
}) {
  const accent = tone === "accent";
  return (
    <div
      className={`overflow-hidden rounded-[var(--radius-xl)] px-4 py-4 ${
        accent
          ? "bg-[var(--color-accent)] text-[var(--color-accent-text)]"
          : "border border-[var(--color-border)] bg-[var(--color-card)]"
      }`}
    >
      <div className="flex items-center justify-between gap-3">
        <p
          className={`text-[11px] font-bold uppercase tracking-[0.06em] ${
            accent ? "text-white/70" : "text-[var(--color-text-3)]"
          }`}
        >
          {label}
        </p>
        {meta ? (
          <span
            className={`shrink-0 text-[12px] font-medium ${
              accent ? "text-white/75" : "text-[var(--color-text-3)]"
            }`}
          >
            {meta}
          </span>
        ) : null}
      </div>
      <div className="mt-1.5">{children}</div>
      {footer ? <div className="mt-3.5">{footer}</div> : null}
    </div>
  );
}

/**
 * Hero ichidagi ikki raqam — ajratgich bilan, karta bilan emas.
 */
export function HeroSplit({
  items,
}: {
  items: { label: string; value: ReactNode }[];
}) {
  return (
    <div className="flex">
      {items.map((item, index) => (
        <div
          key={item.label}
          className={`min-w-0 flex-1 ${
            index > 0 ? "border-l border-white/20 pl-3" : "pr-3"
          }`}
        >
          <p className="truncate text-[11px] leading-4 text-white/70">
            {item.label}
          </p>
          {/* Tor ekranda kichrayadi — katta summa uch nuqtaga aylanmasin. */}
          <p className="tnum truncate text-[clamp(13px,3.9vw,15px)] font-bold leading-5">
            {item.value}
          </p>
        </div>
      ))}
    </div>
  );
}

/** Eskirgan nom — mavjud ekranlar uchun saqlangan. */
export { StatusChip as StatusBadge } from "@/shared/ui/status";
