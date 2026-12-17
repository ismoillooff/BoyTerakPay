/**
 * Qayta aloqa: tooltip, ikonka-tugma, ichki ogohlantirish va sahifa
 * holatlari (ruxsat yo'q, filtr natija bermadi, rejalashtirilgan bo'lim).
 *
 * Holat hech qachon faqat rang bilan berilmaydi — har doim ikonka + matn.
 */

import { forwardRef, useId, type ButtonHTMLAttributes, type ReactNode } from "react";

import { Link } from "react-router-dom";

import { Icon, type IconName } from "@/components/Icon";

// ---------------------------------------------------------------- tooltip
type Side = "top" | "bottom" | "right" | "left";

const SIDE: Record<Side, string> = {
  top: "bottom-full left-1/2 mb-1.5 -translate-x-1/2",
  bottom: "top-full left-1/2 mt-1.5 -translate-x-1/2",
  right: "left-full top-1/2 ml-2 -translate-y-1/2",
  left: "right-full top-1/2 mr-2 -translate-y-1/2",
};

/**
 * Yengil tooltip: hover VA klaviatura fokusida ko'rinadi (CSS, JS holatsiz).
 * Trigger ichidagi element tooltip matnini `aria-describedby` orqali oladi.
 */
export function Tooltip({
  content,
  side = "top",
  children,
  className = "",
}: {
  content: ReactNode;
  side?: Side;
  children: (describedBy: string) => ReactNode;
  className?: string;
}) {
  const id = useId();
  return (
    <span className={`group/tip relative inline-flex ${className}`}>
      {children(id)}
      <span
        role="tooltip"
        id={id}
        className={`pointer-events-none absolute z-50 w-max max-w-64 rounded-[var(--radius-control)] bg-[var(--color-ink)] px-2 py-1 text-caption font-normal text-white opacity-0 shadow-[var(--shadow-pop)] transition-opacity duration-100 group-hover/tip:opacity-100 group-focus-within/tip:opacity-100 ${SIDE[side]}`}
      >
        {content}
      </span>
    </span>
  );
}

// ---------------------------------------------------------------- ikonka-tugma
type IconButtonProps = Omit<ButtonHTMLAttributes<HTMLButtonElement>, "children"> & {
  icon: IconName;
  /** Majburiy: ekran o'quvchi va tooltip uchun. */
  label: string;
  size?: "md" | "sm" | "xs";
  variant?: "ghost" | "secondary" | "danger";
  tooltip?: boolean;
  tooltipSide?: Side;
  badge?: number | null;
};

const ICON_BTN_SIZE = { md: "h-9 w-9", sm: "h-8 w-8", xs: "h-7 w-7" };
const ICON_BTN_VARIANT = {
  ghost: "text-[var(--color-ink-soft)] hover:bg-[var(--color-surface-sunken)] hover:text-[var(--color-ink)]",
  secondary:
    "border border-[var(--color-line)] bg-[var(--color-surface)] text-[var(--color-ink-soft)] hover:border-[var(--color-line-strong)] hover:text-[var(--color-ink)]",
  danger: "text-[var(--color-danger)] hover:bg-[var(--color-danger-soft)]",
};

export const IconButton = forwardRef<HTMLButtonElement, IconButtonProps>(function IconButton(
  { icon, label, size = "sm", variant = "ghost", tooltip = true, tooltipSide = "bottom", badge, className = "", type = "button", ...rest },
  ref,
) {
  const button = (describedBy?: string) => (
    <button
      ref={ref}
      type={type}
      aria-label={badge ? `${label}, ${badge} ta` : label}
      aria-describedby={describedBy}
      className={`relative inline-flex shrink-0 items-center justify-center rounded-[var(--radius-control)] transition-colors duration-150 disabled:cursor-not-allowed disabled:opacity-50 ${ICON_BTN_SIZE[size]} ${ICON_BTN_VARIANT[variant]} ${className}`}
      {...rest}
    >
      <Icon name={icon} size={size === "xs" ? 14 : 17} />
      {badge ? (
        <span className="num absolute -right-0.5 -top-0.5 min-w-4 rounded-full bg-[var(--color-danger)] px-1 text-center text-[10px] font-semibold leading-4 text-white" aria-hidden="true">
          {badge > 99 ? "99+" : badge}
        </span>
      ) : null}
    </button>
  );
  if (!tooltip) return button();
  return (
    <Tooltip content={label} side={tooltipSide}>
      {() => button()}
    </Tooltip>
  );
});

export function Spinner({ size = 14, label }: { size?: number; label?: string }) {
  return (
    <span
      role={label ? "status" : undefined}
      aria-label={label}
      aria-hidden={label ? undefined : true}
      className="inline-block animate-spin rounded-full border-2 border-current border-t-transparent"
      style={{ width: size, height: size }}
    />
  );
}

// ---------------------------------------------------------------- ichki ogohlantirish
type AlertTone = "info" | "success" | "warning" | "danger";

const ALERT_STYLE: Record<AlertTone, { box: string; icon: IconName }> = {
  info: { box: "border-[var(--color-info)]/25 bg-[var(--color-info-soft)] text-[var(--color-ink)]", icon: "info" },
  success: { box: "border-[var(--color-success)]/25 bg-[var(--color-success-soft)] text-[var(--color-ink)]", icon: "check" },
  warning: { box: "border-[var(--color-warning)]/25 bg-[var(--color-warning-soft)] text-[var(--color-ink)]", icon: "clock" },
  danger: { box: "border-[var(--color-danger)]/25 bg-[var(--color-danger-soft)] text-[var(--color-ink)]", icon: "alert" },
};

const ALERT_ICON_COLOR: Record<AlertTone, string> = {
  info: "text-[var(--color-info)]",
  success: "text-[var(--color-success)]",
  warning: "text-[var(--color-warning)]",
  danger: "text-[var(--color-danger)]",
};

/** Forma xatosi, sahifa ichidagi ogohlantirish. Xom `red-50` bannerlar o'rniga. */
export function InlineAlert({
  tone = "info",
  title,
  children,
  action,
  className = "",
}: {
  tone?: AlertTone;
  title?: ReactNode;
  children?: ReactNode;
  action?: ReactNode;
  className?: string;
}) {
  const style = ALERT_STYLE[tone];
  return (
    <div
      role={tone === "danger" ? "alert" : "status"}
      className={`animate-fade-up flex items-start gap-2.5 rounded-[var(--radius-control)] border px-3 py-2.5 text-body ${style.box} ${className}`}
    >
      <Icon name={style.icon} size={15} className={`mt-0.5 shrink-0 ${ALERT_ICON_COLOR[tone]}`} />
      <div className="min-w-0 flex-1">
        {title ? <p className="font-medium">{title}</p> : null}
        {children ? <div className={title ? "mt-0.5 text-[var(--color-ink-soft)]" : ""}>{children}</div> : null}
      </div>
      {action ? <div className="shrink-0">{action}</div> : null}
    </div>
  );
}

// ---------------------------------------------------------------- sahifa holatlari
function StateFrame({
  icon,
  tone,
  title,
  description,
  action,
  compact,
  children,
}: {
  icon: IconName;
  tone: "neutral" | "warning" | "brand";
  title: string;
  description?: ReactNode;
  action?: ReactNode;
  compact?: boolean;
  children?: ReactNode;
}) {
  const circle = {
    neutral: "bg-[var(--color-surface-sunken)] text-[var(--color-ink-soft)]",
    warning: "bg-[var(--color-warning-soft)] text-[var(--color-warning)]",
    brand: "bg-[var(--color-brand-soft)] text-[var(--color-brand)]",
  }[tone];
  return (
    <div className={`animate-fade-up px-6 text-center ${compact ? "py-8" : "py-14"}`}>
      <div className={`mx-auto mb-3 flex h-10 w-10 items-center justify-center rounded-full ${circle}`}>
        <Icon name={icon} size={18} />
      </div>
      <p className="text-title font-medium">{title}</p>
      {description ? <div className="mx-auto mt-1 max-w-md text-body text-[var(--color-ink-soft)]">{description}</div> : null}
      {children}
      {action ? <div className="mt-4 flex justify-center gap-2">{action}</div> : null}
    </div>
  );
}

/** Foydalanuvchida ruxsat yo'q (backend 403 yoki UI ruxsat tekshiruvi). */
export function NoPermission({
  title = "Bu bo'limga ruxsatingiz yo'q",
  description = "Kerakli rol biriktirilmagan. Zarur bo'lsa, tizim administratoriga murojaat qiling.",
  action,
  compact,
}: {
  title?: string;
  description?: ReactNode;
  action?: ReactNode;
  compact?: boolean;
}) {
  return <StateFrame icon="lock" tone="warning" title={title} description={description} action={action} compact={compact} />;
}

/** Ma'lumot bor, lekin tanlangan filtrlarga mos keladigani yo'q. */
export function NoResults({
  title = "Tanlangan filtrlar bo'yicha natija yo'q",
  description = "Qidiruv so'zini yoki filtrlarni o'zgartirib ko'ring.",
  onReset,
  compact,
}: {
  title?: string;
  description?: ReactNode;
  onReset?: () => void;
  compact?: boolean;
}) {
  return (
    <StateFrame
      icon="filter"
      tone="neutral"
      title={title}
      description={description}
      compact={compact}
      action={
        onReset ? (
          <button
            type="button"
            onClick={onReset}
            className="inline-flex h-8 items-center gap-1.5 rounded-[var(--radius-control)] border border-[var(--color-line)] bg-[var(--color-surface)] px-3 text-label font-medium hover:border-[var(--color-line-strong)]"
          >
            <Icon name="x" size={14} />
            Filtrlarni tozalash
          </button>
        ) : undefined
      }
    />
  );
}

/**
 * Rejalashtirilgan bo'lim: navigatsiyada bor, lekin ma'lumot manbasi hali
 * ulanmagan. Foydalanuvchiga texnik tafsilot ko'rsatilmaydi — faqat nima
 * bo'lishi va hozircha qayerdan ko'rish mumkinligi.
 */
export function PlannedState({
  title,
  description,
  capabilities = [],
  alternatives = [],
}: {
  title: string;
  description: ReactNode;
  capabilities?: string[];
  alternatives?: Array<{ label: string; href: string }>;
}) {
  return (
    <StateFrame icon="clock" tone="brand" title={title} description={description}>
      {capabilities.length ? (
        <ul className="mx-auto mt-4 max-w-md space-y-1.5 text-left text-body text-[var(--color-ink-soft)]">
          {capabilities.map((item) => (
            <li key={item} className="flex items-start gap-2">
              <Icon name="check" size={14} className="mt-0.5 shrink-0 text-[var(--color-ink-muted)]" />
              {item}
            </li>
          ))}
        </ul>
      ) : null}
      {alternatives.length ? (
        <p className="mt-4 text-label text-[var(--color-ink-muted)]">
          Hozircha:{" "}
          {alternatives.map((alt, index) => (
            <span key={alt.href}>
              {index ? ", " : ""}
              <Link to={alt.href} className="font-medium text-[var(--color-brand)] hover:underline">
                {alt.label}
              </Link>
            </span>
          ))}
        </p>
      ) : null}
    </StateFrame>
  );
}
