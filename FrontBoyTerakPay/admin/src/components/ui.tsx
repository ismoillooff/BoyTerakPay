/**
 * Admin 2.0 UI to'plami.
 *
 * Tamoyil: zich, tinch, aniq. Kichik radius, nozik chegara, deyarli soyasiz.
 * Holat hech qachon faqat rang bilan berilmaydi — belgi/matn ham bor.
 * Mavjud eksport nomlari saqlangan (eski sahifalar ishlashda davom etadi).
 */

import { cloneElement, forwardRef, isValidElement, useId, useRef } from "react";
import type {
  ButtonHTMLAttributes,
  ReactElement,
  InputHTMLAttributes,
  KeyboardEvent,
  ReactNode,
  SelectHTMLAttributes,
  TextareaHTMLAttributes,
} from "react";
import { Link } from "react-router-dom";

import { Icon, type IconName } from "@/components/Icon";
import { useFocusTrap } from "@/components/ui/Overlay";
import { formatDateTime } from "@/lib/format";

// ---------------------------------------------------------------- karta
export function Card({
  children,
  className = "",
  padded = true,
}: {
  children: ReactNode;
  className?: string;
  padded?: boolean;
}) {
  return (
    <section
      className={`rounded-[var(--radius-card)] border border-[var(--color-line)] bg-[var(--color-surface)] shadow-[var(--shadow-card)] ${
        padded ? "p-4 sm:p-5" : ""
      } ${className}`}
    >
      {children}
    </section>
  );
}

export function CardTitle({
  children,
  action,
  description,
}: {
  children: ReactNode;
  action?: ReactNode;
  description?: ReactNode;
}) {
  return (
    <div className="flex flex-wrap items-start justify-between gap-3 border-b border-[var(--color-line)] px-4 py-3 sm:px-5">
      <div className="min-w-0">
        <h2 className="text-[13.5px] font-semibold leading-5">{children}</h2>
        {description ? <p className="mt-0.5 text-xs text-[var(--color-ink-muted)]">{description}</p> : null}
      </div>
      {action ? <div className="flex flex-wrap items-center gap-2">{action}</div> : null}
    </div>
  );
}

/** Sarlavhali karta — vidjetlar uchun standart konteyner. */
export function Section({
  title,
  description,
  actions,
  children,
  className = "",
  bodyClassName = "p-4 sm:p-5",
  id,
}: {
  title: ReactNode;
  description?: ReactNode;
  actions?: ReactNode;
  children: ReactNode;
  className?: string;
  bodyClassName?: string;
  id?: string;
}) {
  return (
    <Card padded={false} className={`flex min-w-0 flex-col ${className}`}>
      <div id={id}>
        <CardTitle action={actions} description={description}>{title}</CardTitle>
      </div>
      <div className={`min-w-0 flex-1 ${bodyClassName}`}>{children}</div>
    </Card>
  );
}

export function PageHeader({
  title,
  description,
  actions,
  eyebrow,
  meta,
}: {
  title: string;
  description?: ReactNode;
  actions?: ReactNode;
  eyebrow?: ReactNode;
  meta?: ReactNode;
}) {
  return (
    <header className="mb-5 flex flex-wrap items-end justify-between gap-4">
      <div className="min-w-0">
        {eyebrow ? <div className="mb-1 text-xs font-medium text-[var(--color-ink-muted)]">{eyebrow}</div> : null}
        <h1 className="text-display font-semibold tracking-[-0.01em]">{title}</h1>
        {description ? (
          <p className="mt-0.5 max-w-3xl text-[13px] text-[var(--color-ink-soft)]">{description}</p>
        ) : null}
        {meta ? <div className="mt-2 flex flex-wrap items-center gap-2">{meta}</div> : null}
      </div>
      {actions ? <div className="flex flex-wrap items-center gap-2">{actions}</div> : null}
    </header>
  );
}

// ---------------------------------------------------------------- boshqaruv
type ButtonProps = ButtonHTMLAttributes<HTMLButtonElement> & {
  variant?: "primary" | "secondary" | "danger" | "ghost" | "subtle";
  size?: "md" | "sm" | "xs";
  loading?: boolean;
  icon?: IconName;
};

const BUTTON_VARIANTS = {
  primary: "bg-[var(--color-primary)] text-white shadow-[var(--shadow-control)] hover:bg-[var(--color-primary-hover)]",
  secondary:
    "border border-[var(--color-line)] bg-[var(--color-surface)] text-[var(--color-ink)] shadow-[var(--shadow-control)] hover:border-[var(--color-line-strong)] hover:bg-[var(--color-surface-muted)]",
  danger: "bg-[var(--color-danger)] text-white shadow-[var(--shadow-control)] hover:brightness-110",
  ghost: "text-[var(--color-ink-soft)] hover:bg-[var(--color-surface-sunken)] hover:text-[var(--color-ink)]",
  subtle: "border border-[var(--color-line)] bg-[var(--color-surface-muted)] text-[var(--color-ink)] hover:bg-[var(--color-surface-sunken)]",
};

const BUTTON_SIZES = {
  md: "h-9 px-3.5 text-[13.5px] gap-2",
  sm: "h-8 px-3 text-[13px] gap-1.5",
  xs: "h-7 px-2 text-xs gap-1",
};

export const Button = forwardRef<HTMLButtonElement, ButtonProps>(function Button(
  { variant = "primary", size = "md", loading = false, icon, children, className = "", disabled, type = "button", ...rest },
  ref,
) {
  return (
    <button
      ref={ref}
      type={type}
      className={`inline-flex shrink-0 items-center justify-center rounded-[var(--radius-control)] font-medium transition-colors duration-150 disabled:cursor-not-allowed disabled:opacity-50 ${BUTTON_VARIANTS[variant]} ${BUTTON_SIZES[size]} ${className}`}
      disabled={disabled || loading}
      aria-busy={loading || undefined}
      {...rest}
    >
      {loading ? (
        <span className="h-3.5 w-3.5 animate-spin rounded-full border-2 border-current border-t-transparent" aria-hidden="true" />
      ) : icon ? (
        <Icon name={icon} size={size === "md" ? 16 : 14} />
      ) : null}
      {children}
    </button>
  );
});

export function ButtonLink({
  to,
  children,
  variant = "secondary",
  size = "sm",
  icon,
  className = "",
}: {
  to: string;
  children: ReactNode;
  variant?: ButtonProps["variant"];
  size?: ButtonProps["size"];
  icon?: IconName;
  className?: string;
}) {
  return (
    <Link
      to={to}
      className={`inline-flex shrink-0 items-center justify-center rounded-[var(--radius-control)] font-medium transition-colors duration-150 ${BUTTON_VARIANTS[variant ?? "secondary"]} ${BUTTON_SIZES[size ?? "sm"]} ${className}`}
    >
      {icon ? <Icon name={icon} size={14} /> : null}
      {children}
    </Link>
  );
}

/**
 * Forma maydoni: yorliq, majburiy belgi, yordam matni va xato.
 * Bitta element bola bo'lsa, unga `aria-invalid` va `aria-describedby`
 * avtomatik ulanadi — ekran o'quvchi xatoni maydon bilan birga o'qiydi.
 */
export function Field({
  label,
  hint,
  error,
  required,
  children,
}: {
  label: string;
  hint?: string;
  error?: string;
  required?: boolean;
  children: ReactNode;
}) {
  const id = useId();
  const messageId = error || hint ? `${id}-msg` : undefined;
  const enhanced = isValidElement(children)
    ? cloneElement(children as ReactElement<Record<string, unknown>>, {
        "aria-invalid": error ? true : undefined,
        // Chaqiruvchi o'z bog'lanishini bergan bo'lsa, ustidan yozilmaydi.
        "aria-describedby": (children.props as Record<string, unknown>)["aria-describedby"] ?? messageId,
        "aria-required": required || undefined,
      })
    : children;
  return (
    <label className="block min-w-0">
      <span className="mb-1.5 block text-body font-medium">
        {label}
        {required ? (
          <span className="ml-0.5 text-[var(--color-danger)]" aria-hidden="true">
            *
          </span>
        ) : null}
      </span>
      {enhanced}
      {error ? (
        <span id={messageId} className="mt-1 flex items-center gap-1 text-caption text-[var(--color-danger)]" aria-live="polite">
          <Icon name="alert" size={12} className="shrink-0" />
          {error}
        </span>
      ) : hint ? (
        <span id={messageId} className="mt-1 block text-caption text-[var(--color-ink-muted)]">
          {hint}
        </span>
      ) : null}
    </label>
  );
}

const CONTROL =
  "h-9 rounded-[var(--radius-control)] border border-[var(--color-line)] bg-[var(--color-surface)] px-3 text-[13.5px] outline-none transition-colors duration-150 placeholder:text-[var(--color-ink-muted)] hover:border-[var(--color-line-strong)] shadow-[var(--shadow-control)] focus:border-[var(--color-primary)] focus:ring-3 focus:ring-[rgb(14_23_38/0.12)] aria-[invalid=true]:border-[var(--color-danger)] aria-[invalid=true]:focus:ring-[var(--color-danger-soft)] disabled:cursor-not-allowed disabled:bg-[var(--color-surface-sunken)] disabled:text-[var(--color-ink-muted)]";

/**
 * Kenglik: chaqiruvchi prefikssiz `w-*`, `flex-1` yoki `grow` bergan bo'lsa shu
 * ishlatiladi, aks holda `w-full`. CONTROL'da `w-full` doim bo'lsa, CSS
 * tartibida u `w-44` kabi klasslarni bosib ketardi.
 */
function controlWidth(className: string): string {
  return /(^|\s)(w-|flex-1(\s|$)|grow(\s|$))/.test(className) ? "" : "w-full";
}

// forwardRef: modal ochilganda fokusni maydonga o'tkazish uchun kerak.
export const Input = forwardRef<HTMLInputElement, InputHTMLAttributes<HTMLInputElement>>(
  function Input({ className = "", ...rest }, ref) {
    return <input ref={ref} className={`${CONTROL} ${controlWidth(className)} ${className}`} {...rest} />;
  },
);

export const Textarea = forwardRef<HTMLTextAreaElement, TextareaHTMLAttributes<HTMLTextAreaElement>>(
  function Textarea({ className = "", ...rest }, ref) {
    return <textarea ref={ref} className={`${CONTROL} ${controlWidth(className)} h-auto min-h-20 py-2 ${className}`} {...rest} />;
  },
);

export function Select({
  className = "",
  children,
  ...rest
}: SelectHTMLAttributes<HTMLSelectElement>) {
  return (
    <select className={`${CONTROL} ${controlWidth(className)} pr-8 ${className}`} {...rest}>
      {children}
    </select>
  );
}

export function SearchInput({
  className = "",
  ...rest
}: InputHTMLAttributes<HTMLInputElement>) {
  return (
    <div className={`relative ${className}`}>
      <Icon
        name="search"
        size={15}
        className="pointer-events-none absolute left-3 top-1/2 -translate-y-1/2 text-[var(--color-ink-muted)]"
      />
      <input className={`${CONTROL} w-full pl-8`} {...rest} />
    </div>
  );
}

// ---------------------------------------------------------------- belgilar
export type Tone = "success" | "warning" | "danger" | "info" | "neutral" | "brand" | "debt" | "cash" | "online";

const TONE_STYLE: Record<Tone, string> = {
  success: "bg-[var(--color-success-soft)] text-[var(--color-success)]",
  warning: "bg-[var(--color-warning-soft)] text-[var(--color-warning)]",
  danger: "bg-[var(--color-danger-soft)] text-[var(--color-danger)]",
  info: "bg-[var(--color-info-soft)] text-[var(--color-info)]",
  neutral: "bg-[var(--color-neutral-soft)] text-[var(--color-ink-soft)]",
  brand: "bg-[var(--color-brand-soft)] text-[var(--color-brand-ink)]",
  debt: "bg-[var(--color-debt-soft)] text-[var(--color-debt)]",
  cash: "bg-[var(--color-cash-soft)] text-[var(--color-cash)]",
  online: "bg-[var(--color-online-payment-soft)] text-[var(--color-online-payment)]",
};

const STATUS: Record<string, [Tone, string]> = {
  PAID: ["success", "To'langan"],
  PARTIAL: ["warning", "Qisman"],
  UNPAID: ["danger", "To'lanmagan"],
  EXEMPT: ["info", "Ozod"],
  CANCELLED: ["neutral", "Bekor qilingan"],
  ACTIVE: ["success", "Faol"],
  INVITED: ["warning", "Taklif qilingan"],
  SUSPENDED: ["danger", "Bloklangan"],
  TERMINATED: ["neutral", "To'xtatilgan"],
  LINKED: ["success", "Ulangan"],
  UNLINKED: ["neutral", "Ulanmagan"],
  REVOKED: ["warning", "Uzilgan"],
  SUCCESS: ["success", "OK"],
  FAILURE: ["danger", "Xato"],
  AVAILABLE: ["success", "Bo'sh"],
  OCCUPIED: ["info", "Band"],
  CLOSED: ["neutral", "Yopiq"],
  ENDED: ["neutral", "Tugagan"],
  PENDING: ["warning", "Kutilmoqda"],
  CONFIRMED: ["success", "Tasdiqlangan"],
  FAILED: ["danger", "Xato"],
  REVERSED: ["danger", "Bekor qilingan"],
  DISPUTED: ["danger", "Nizoli"],
  REJECTED: ["danger", "Rad etilgan"],
  WAITING_COLLECTOR_CONFIRMATION: ["warning", "Pattachi kutilmoqda"],
  COLLECTOR_CONFIRMED: ["success", "Pattachi tasdiqladi"],
  SUBMITTED: ["info", "Yuborilgan"],
  IN_REVIEW: ["warning", "Ko'rib chiqilmoqda"],
  ANSWERED: ["success", "Javob berilgan"],
  OPEN: ["info", "Ochiq"],
  RESOLVED: ["success", "Hal qilingan"],
  EXPIRED: ["neutral", "Muddati tugagan"],
  HANDOVER: ["info", "Topshiriq"],
  DEPOSIT: ["neutral", "Bankka"],
  ADJUSTMENT: ["warning", "Tuzatish"],
  REVERSAL: ["danger", "Teskari"],
  DEBTOR: ["debt", "Qarzdor"],
  VACANT: ["neutral", "Bo'sh joy"],
  PAID_TODAY: ["success", "Bugun to'lagan"],
  CLEAR: ["success", "Qarzsiz"],
  CASH: ["cash", "Naqd"],
  ONLINE: ["online", "Online"],
  CLICK: ["online", "Click"],
  PAYME: ["online", "Payme"],
  high: ["danger", "Yuqori"],
  medium: ["warning", "O'rta"],
  low: ["info", "Past"],

  // --- hisoblash yugurishi
  RUNNING: ["info", "Bajarilmoqda"],
  COMPLETED: ["success", "Tugallandi"],
  COMPLETED_WITH_ERRORS: ["warning", "Xatolar bilan"],

  // --- bildirishnoma yetkazish
  SENT: ["success", "Yuborildi"],
  PROCESSING: ["info", "Yuborilmoqda"],
  RETRYING: ["warning", "Qayta urinish"],
  DEAD: ["danger", "Urinishlar tugadi"],
  SKIPPED: ["neutral", "O'tkazib yuborilgan"],

  // --- webhook
  ACCEPTED: ["success", "Qabul qilindi"],
  DUPLICATE: ["neutral", "Takroriy"],

  // --- to'lov manbasi
  COLLECTOR_CASH: ["cash", "Pattachi naqdi"],
  SELLER_DECLARED_CASH: ["cash", "Sotuvchi e'loni"],
  QR_SESSION: ["online", "QR"],
  SELLER_ONLINE: ["online", "Online"],
  ADMIN_MANUAL: ["neutral", "Admin qo'lda"],
  MOCK: ["neutral", "Test"],

  // --- hisoblanma manbasi
  AUTO_DAILY: ["neutral", "Avtomatik"],
  IMPORT: ["neutral", "Import"],

  // --- tashrif natijasi
  SELLER_ABSENT: ["warning", "Sotuvchi yo'q"],
  SHOP_CLOSED: ["neutral", "Yopiq"],
  REFUSED_TO_PAY: ["danger", "Bosh tortdi"],
  ISSUE_REPORTED: ["warning", "Muammo"],
};

const TONE_ICON: Partial<Record<Tone, IconName>> = {
  success: "check",
  danger: "alert",
  warning: "clock",
  debt: "alert",
};

export function Badge({ value, label, tone }: { value: string; label?: string; tone?: Tone }) {
  const [statusTone, statusLabel] = STATUS[value] ?? ["neutral", value];
  const finalTone = tone ?? statusTone;
  const icon = TONE_ICON[finalTone];
  return (
    <span
      className={`inline-flex items-center gap-1 whitespace-nowrap rounded-[var(--radius-badge)] px-1.5 py-0.5 text-caption font-medium ${TONE_STYLE[finalTone]}`}
    >
      {icon ? <Icon name={icon} size={11} strokeWidth={2.4} /> : null}
      {label ?? statusLabel}
    </span>
  );
}

export function statusLabel(value: string): string {
  return STATUS[value]?.[1] ?? value;
}

// ---------------------------------------------------------------- o'zgarish
/**
 * O'zgarish ko'rsatkichi: strelka + ishora + matn (rangga tayanmaydi).
 * `invert` — o'sish YOMON bo'lgan ko'rsatkich (qarz, qoldiq).
 */
export function Delta({
  value,
  unit = "%",
  invert = false,
  label,
}: {
  value: number | null | undefined;
  unit?: "%" | "pp";
  invert?: boolean;
  label?: string;
}) {
  if (value === null || value === undefined) {
    return <span className="text-xs text-[var(--color-ink-muted)]" title="Taqqoslash uchun oldingi davr ma'lumoti yo'q">— {label}</span>;
  }
  const up = value > 0;
  const flat = value === 0;
  const good = flat ? null : invert ? !up : up;
  const color = good === null ? "text-[var(--color-ink-muted)]" : good ? "text-[var(--color-success)]" : "text-[var(--color-danger)]";
  const text = `${up ? "+" : flat ? "" : "−"}${Math.abs(value).toFixed(1).replace(".", ",")}${unit === "pp" ? " p.p." : "%"}`;
  return (
    <span className={`inline-flex items-center gap-0.5 text-xs font-medium ${color}`}>
      {flat ? null : <Icon name={up ? "arrow-up" : "arrow-down"} size={12} strokeWidth={2.4} />}
      <span className="num">{text}</span>
      {label ? <span className="ml-1 font-normal text-[var(--color-ink-muted)]">{label}</span> : null}
    </span>
  );
}

// ---------------------------------------------------------------- statistika
export function InfoTip({ text }: { text: string }) {
  const id = useId();
  return (
    <span className="group relative inline-flex">
      <button
        type="button"
        aria-describedby={id}
        aria-label="Izoh"
        // Ikon 13px, bosiladigan maydon ~25px (WCAG 2.5.8); manfiy margin
        // qatordagi joylashuvni o'zgartirmaydi.
        className="-m-1.5 rounded p-1.5 text-[var(--color-ink-muted)] hover:text-[var(--color-ink-soft)]"
      >
        <Icon name="info" size={13} />
      </button>
      <span
        role="tooltip"
        id={id}
        // Yashirin holatda `display: none`: opacity-0 tooltip layoutda qolib,
        // karta o'ng chetida mobil sahifani ~90px gorizontal siljitardi.
        className="pointer-events-none absolute left-1/2 top-full z-40 mt-1.5 hidden w-60 max-w-[calc(100vw-2rem)] -translate-x-1/2 rounded-md bg-[var(--color-ink)] px-2.5 py-2 text-[11.5px] font-normal leading-snug text-white shadow-[var(--shadow-pop)] group-focus-within:block group-hover:block"
      >
        {text}
      </span>
    </span>
  );
}

export function Stat({
  label,
  value,
  unit,
  hint,
  tone = "default",
  loading = false,
}: {
  label: string;
  value: string;
  unit?: string;
  hint?: ReactNode;
  tone?: "default" | "positive" | "negative" | "muted";
  loading?: boolean;
}) {
  const color = {
    default: "text-[var(--color-ink)]",
    positive: "text-[var(--color-success)]",
    negative: "text-[var(--color-danger)]",
    muted: "text-[var(--color-ink-muted)]",
  }[tone];

  return (
    <Card>
      <p className="text-[12.5px] font-medium text-[var(--color-ink-soft)]">{label}</p>
      {loading ? (
        <div className="skeleton mt-2 h-7 w-32" />
      ) : (
        <p className={`num mt-1.5 text-[22px] font-semibold leading-tight tracking-[-0.01em] ${color}`}>
          {value}
          {unit ? <span className="ml-1 text-[13px] font-normal text-[var(--color-ink-muted)]">{unit}</span> : null}
        </p>
      )}
      {hint ? <p className="mt-1.5 text-xs text-[var(--color-ink-muted)]">{hint}</p> : null}
    </Card>
  );
}

/** Kichik ko'rsatkich (detal sahifalar ichida, kartasiz). */
export function Metric({
  label,
  value,
  hint,
  tone = "default",
}: {
  label: string;
  value: ReactNode;
  hint?: ReactNode;
  tone?: "default" | "positive" | "negative" | "warning";
}) {
  const color = {
    default: "",
    positive: "text-[var(--color-success)]",
    negative: "text-[var(--color-danger)]",
    warning: "text-[var(--color-warning)]",
  }[tone];
  return (
    <div className="min-w-0">
      <dt className="text-xs text-[var(--color-ink-muted)]">{label}</dt>
      <dd className={`num mt-0.5 truncate text-[15px] font-semibold ${color}`}>{value}</dd>
      {hint ? <dd className="mt-0.5 text-[11.5px] text-[var(--color-ink-muted)]">{hint}</dd> : null}
    </div>
  );
}

export function ProgressBar({
  value,
  label,
  tone,
}: {
  value: number | null | undefined;
  label?: string;
  tone?: "brand" | "success" | "warning" | "danger";
}) {
  const pct = value === null || value === undefined ? 0 : Math.max(0, Math.min(100, value));
  const auto = value === null || value === undefined ? "brand" : value >= 90 ? "success" : value >= 70 ? "brand" : value >= 50 ? "warning" : "danger";
  const color = {
    brand: "bg-[var(--color-brand)]",
    success: "bg-[var(--color-success)]",
    warning: "bg-[var(--color-warning)]",
    danger: "bg-[var(--color-danger)]",
  }[tone ?? auto];
  return (
    <div
      className="h-1.5 w-full overflow-hidden rounded-full bg-[var(--color-surface-sunken)]"
      role="progressbar"
      aria-valuenow={value ?? undefined}
      aria-valuemin={0}
      aria-valuemax={100}
      aria-label={label}
    >
      <div className={`h-full rounded-full ${color} transition-[width] duration-500`} style={{ width: `${pct}%` }} />
    </div>
  );
}

// ---------------------------------------------------------------- jadval
export function Table({ children, sticky = false, className = "" }: { children: ReactNode; sticky?: boolean; className?: string }) {
  return (
    <div className={`scrollbar-thin overflow-x-auto ${sticky ? "table-sticky max-h-[70vh] overflow-y-auto" : ""} ${className}`}>
      <table className="w-full border-collapse text-[13px]">{children}</table>
    </div>
  );
}

export function Th({
  children,
  align = "left",
  className = "",
  width,
  "aria-sort": ariaSort,
}: {
  children?: ReactNode;
  align?: "left" | "right" | "center";
  className?: string;
  width?: string;
  "aria-sort"?: "ascending" | "descending" | "none";
}) {
  return (
    <th
      scope="col"
      aria-sort={ariaSort}
      style={width ? { width } : undefined}
      className={`whitespace-nowrap border-b border-[var(--color-line)] bg-[var(--color-surface-muted)] px-3 py-2 text-[11px] font-semibold uppercase tracking-[0.04em] text-[var(--color-ink-muted)] first:pl-4 last:pr-4 ${
        align === "right" ? "text-right" : align === "center" ? "text-center" : "text-left"
      } ${className}`}
    >
      {children}
    </th>
  );
}

export function Td({
  children,
  align = "left",
  className = "",
}: {
  children?: ReactNode;
  align?: "left" | "right" | "center";
  className?: string;
}) {
  return (
    <td
      className={`border-b border-[var(--color-line-soft)] px-3 py-2.5 align-middle first:pl-4 last:pr-4 ${
        align === "right" ? "num text-right" : align === "center" ? "text-center" : ""
      } ${className}`}
    >
      {children}
    </td>
  );
}

export function Tr({
  children,
  onClick,
  className = "",
  selected = false,
}: {
  children: ReactNode;
  onClick?: () => void;
  className?: string;
  /** Drawer'da ochilgan qator — belgilab turiladi. */
  selected?: boolean;
}) {
  function onKeyDown(event: KeyboardEvent<HTMLTableRowElement>) {
    if (onClick && (event.key === "Enter" || event.key === " ")) {
      event.preventDefault();
      onClick();
    }
  }
  return (
    <tr
      aria-selected={selected || undefined}
      className={`transition-colors duration-100 hover:bg-[var(--color-surface-muted)] ${onClick ? "cursor-pointer focus-visible:bg-[var(--color-brand-soft)] focus-visible:outline-offset-[-2px]" : ""} ${selected ? "bg-[var(--color-brand-soft)]/60" : ""} ${className}`}
      onClick={onClick}
      onKeyDown={onClick ? onKeyDown : undefined}
      tabIndex={onClick ? 0 : undefined}
    >
      {children}
    </tr>
  );
}

// ---------------------------------------------------------------- holatlar
function EmptyIllustration() {
  return (
    <svg width="72" height="56" viewBox="0 0 72 56" fill="none" aria-hidden="true">
      <rect x="10" y="12" width="52" height="36" rx="6" fill="var(--color-surface-sunken)" />
      <rect x="18" y="20" width="22" height="4" rx="2" fill="var(--color-line-strong)" />
      <rect x="18" y="29" width="36" height="3" rx="1.5" fill="var(--color-line)" />
      <rect x="18" y="36" width="28" height="3" rx="1.5" fill="var(--color-line)" />
      <circle cx="56" cy="14" r="8" fill="var(--color-brand-soft)" />
      <path d="M53 14.5l2 2 4-4.5" stroke="var(--color-brand)" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" />
    </svg>
  );
}

export function EmptyState({
  title,
  description,
  action,
  compact = false,
  icon,
}: {
  title: string;
  description?: string;
  action?: ReactNode;
  compact?: boolean;
  /** Illyustratsiya o'rniga ikonka (kichik vidjetlarda). */
  icon?: IconName;
}) {
  return (
    <div className={`animate-fade-up px-6 text-center ${compact ? "py-8" : "py-14"}`}>
      <div className="mx-auto mb-3 flex justify-center">
        {icon ? (
          <span className="flex h-10 w-10 items-center justify-center rounded-full bg-[var(--color-surface-sunken)] text-[var(--color-ink-muted)]">
            <Icon name={icon} size={18} />
          </span>
        ) : (
          <EmptyIllustration />
        )}
      </div>
      <p className="text-[13.5px] font-medium">{title}</p>
      {description ? (
        <p className="mx-auto mt-1 max-w-md text-[13px] text-[var(--color-ink-soft)]">{description}</p>
      ) : null}
      {action ? <div className="mt-4">{action}</div> : null}
    </div>
  );
}

export function ErrorState({
  title,
  description,
  requestId,
  onRetry,
  compact = false,
}: {
  title: string;
  description?: string;
  requestId?: string;
  onRetry?: () => void;
  compact?: boolean;
}) {
  return (
    <div className={`animate-fade-up px-6 text-center ${compact ? "py-8" : "py-14"}`} role="alert">
      <div className="mx-auto mb-3 flex h-10 w-10 items-center justify-center rounded-full bg-[var(--color-danger-soft)] text-[var(--color-danger)]">
        <Icon name="alert" size={18} />
      </div>
      <p className="text-[13.5px] font-medium">{title}</p>
      {description ? (
        <p className="mx-auto mt-1 max-w-md text-[13px] text-[var(--color-ink-soft)]">{description}</p>
      ) : null}
      {onRetry ? (
        <div className="mt-4">
          <Button variant="secondary" size="sm" icon="refresh" onClick={onRetry}>
            Qayta urinish
          </Button>
        </div>
      ) : null}
      {requestId ? (
        <p className="mt-4 font-mono text-[11px] text-[var(--color-ink-muted)]">{requestId}</p>
      ) : null}
    </div>
  );
}

export function Skeleton({ className = "" }: { className?: string }) {
  return <div className={`skeleton ${className}`} aria-hidden="true" />;
}

export function TableSkeleton({ rows = 8 }: { rows?: number }) {
  return (
    <div className="space-y-2 p-4" aria-busy="true" aria-label="Yuklanmoqda">
      {Array.from({ length: rows }).map((_, index) => (
        <div key={index} className="skeleton h-9" style={{ opacity: 1 - index * 0.08 }} />
      ))}
    </div>
  );
}

export function Pagination({
  count,
  page,
  pageSize,
  onChange,
}: {
  count: number;
  page: number;
  pageSize: number;
  onChange: (page: number) => void;
}) {
  const pages = Math.max(1, Math.ceil(count / pageSize));
  if (count === 0) return null;

  return (
    <nav
      aria-label="Sahifalash"
      className="flex flex-wrap items-center justify-between gap-3 border-t border-[var(--color-line)] px-4 py-2.5"
    >
      <p className="num text-xs text-[var(--color-ink-muted)]">
        {(page - 1) * pageSize + 1}–{Math.min(page * pageSize, count)} / {count}
      </p>
      <div className="flex items-center gap-1.5">
        <Button size="xs" variant="secondary" icon="chevron-left" disabled={page <= 1} onClick={() => onChange(page - 1)} aria-label="Oldingi sahifa">
          Oldingi
        </Button>
        <span className="num px-1.5 text-xs text-[var(--color-ink-soft)]">
          {page} / {pages}
        </span>
        <Button size="xs" variant="secondary" disabled={page >= pages} onClick={() => onChange(page + 1)} aria-label="Keyingi sahifa">
          Keyingi
          <Icon name="chevron-right" size={14} />
        </Button>
      </div>
    </nav>
  );
}

// ---------------------------------------------------------------- tablar
export function Tabs<T extends string>({
  tabs,
  value,
  onChange,
  label,
  size = "md",
}: {
  tabs: Array<{ value: T; label: string; count?: number | null }>;
  value: T;
  onChange: (value: T) => void;
  label: string;
  size?: "md" | "sm";
}) {
  const refs = useRef<Array<HTMLButtonElement | null>>([]);
  function onKeyDown(event: KeyboardEvent<HTMLButtonElement>, index: number) {
    if (event.key !== "ArrowRight" && event.key !== "ArrowLeft") return;
    event.preventDefault();
    const next = (index + (event.key === "ArrowRight" ? 1 : -1) + tabs.length) % tabs.length;
    refs.current[next]?.focus();
    onChange(tabs[next].value);
  }
  return (
    <div
      role="tablist"
      aria-label={label}
      className="scrollbar-thin flex gap-1 overflow-x-auto border-b border-[var(--color-line)]"
    >
      {tabs.map((tab, index) => {
        const active = tab.value === value;
        return (
          <button
            key={tab.value}
            ref={(el) => {
              refs.current[index] = el;
            }}
            type="button"
            role="tab"
            aria-selected={active}
            tabIndex={active ? 0 : -1}
            onClick={() => onChange(tab.value)}
            onKeyDown={(event) => onKeyDown(event, index)}
            className={`-mb-px inline-flex shrink-0 items-center gap-1.5 whitespace-nowrap border-b-2 px-2.5 font-medium transition-colors ${
              size === "sm" ? "py-2 text-[12.5px]" : "py-2.5 text-[13px]"
            } ${
              active
                ? "border-[var(--color-primary)] text-[var(--color-ink)]"
                : "border-transparent text-[var(--color-ink-muted)] hover:text-[var(--color-ink-soft)]"
            }`}
          >
            {tab.label}
            {tab.count ? (
              <span className="num rounded bg-[var(--color-surface-sunken)] px-1.5 text-[11px] text-[var(--color-ink-soft)]">
                {tab.count}
              </span>
            ) : null}
          </button>
        );
      })}
    </div>
  );
}

/** Kichik segmentli tanlagich (grafik davri, rejim). */
export function Segmented<T extends string>({
  options,
  value,
  onChange,
  label,
}: {
  options: Array<{ value: T; label: string }>;
  value: T;
  onChange: (value: T) => void;
  label: string;
}) {
  return (
    // Tor ekranda 4–5 variant sig'maydi — boshqaruv gorizontal suriladi,
    // sahifani esa kengaytirmaydi.
    <div role="radiogroup" aria-label={label} className="scrollbar-thin inline-flex max-w-full overflow-x-auto rounded-[var(--radius-control)] border border-[var(--color-line)] bg-[var(--color-surface)] p-0.5 shadow-[var(--shadow-control)]">
      {options.map((option) => {
        const active = option.value === value;
        return (
          <button
            key={option.value}
            type="button"
            role="radio"
            aria-checked={active}
            onClick={() => onChange(option.value)}
            className={`num min-h-6 shrink-0 whitespace-nowrap rounded-[5px] px-2 py-1 text-[12px] font-medium transition-colors ${
              active
                ? "bg-[var(--color-surface-sunken)] text-[var(--color-ink)]"
                : "text-[var(--color-ink-muted)] hover:text-[var(--color-ink-soft)]"
            }`}
          >
            {option.label}
          </button>
        );
      })}
    </div>
  );
}

// ---------------------------------------------------------------- drawer
export function Drawer({
  open,
  onClose,
  title,
  subtitle,
  children,
  footer,
  width = "max-w-xl",
}: {
  open: boolean;
  onClose: () => void;
  title: ReactNode;
  subtitle?: ReactNode;
  children: ReactNode;
  footer?: ReactNode;
  width?: string;
}) {
  const panel = useRef<HTMLDivElement>(null);
  const titleId = useId();
  useFocusTrap(panel, open, onClose);
  if (!open) return null;
  return (
    <div className="fixed inset-0 z-50 flex justify-end">
      <div className="absolute inset-0 bg-[rgb(14_23_38/0.35)]" onClick={onClose} aria-hidden="true" />
      <div
        ref={panel}
        role="dialog"
        aria-modal="true"
        aria-labelledby={titleId}
        tabIndex={-1}
        className={`animate-slide-in relative flex h-full w-full ${width} flex-col bg-[var(--color-surface)] shadow-[var(--shadow-drawer)] outline-none`}
      >
        <div className="flex items-start justify-between gap-3 border-b border-[var(--color-line)] px-5 py-4">
          <div className="min-w-0">
            <h2 id={titleId} className="truncate text-heading font-semibold">{title}</h2>
            {subtitle ? <p className="mt-0.5 text-xs text-[var(--color-ink-muted)]">{subtitle}</p> : null}
          </div>
          <Button variant="ghost" size="xs" onClick={onClose} aria-label="Yopish">
            <Icon name="x" size={16} />
          </Button>
        </div>
        <div className="scrollbar-thin flex-1 overflow-y-auto px-5 py-4">{children}</div>
        {footer ? <div className="border-t border-[var(--color-line)] px-5 py-3">{footer}</div> : null}
      </div>
    </div>
  );
}

// ---------------------------------------------------------------- detal
export function DetailList({
  items,
  columns = 3,
}: {
  items: Array<{ label: string; value: ReactNode; mono?: boolean }>;
  columns?: 2 | 3 | 4;
}) {
  const grid = { 2: "sm:grid-cols-2", 3: "sm:grid-cols-2 xl:grid-cols-3", 4: "sm:grid-cols-2 xl:grid-cols-4" }[columns];
  return (
    <dl className={`grid gap-x-6 gap-y-3.5 ${grid}`}>
      {items.map((item) => (
        <div key={item.label} className="min-w-0">
          <dt className="text-xs text-[var(--color-ink-muted)]">{item.label}</dt>
          <dd className={`mt-0.5 break-words text-[13.5px] font-medium ${item.mono ? "font-mono text-[12px]" : ""}`}>
            {item.value ?? "—"}
          </dd>
        </div>
      ))}
    </dl>
  );
}

export interface TimelineItem {
  at: string | null;
  title: ReactNode;
  description?: ReactNode;
  actor?: string | null;
  tone?: Tone;
}

/** Moliyaviy/audit timeline — vaqt, aktor, amal, xavfsiz metadata. */
export function Timeline({ items, empty = "Hodisalar yo'q" }: { items: TimelineItem[]; empty?: string }) {
  if (!items.length) return <p className="py-4 text-center text-[13px] text-[var(--color-ink-muted)]">{empty}</p>;
  return (
    <ol className="relative space-y-4 pl-5">
      <span className="absolute bottom-1 left-[5px] top-1 w-px bg-[var(--color-line)]" aria-hidden="true" />
      {items.map((item, index) => (
        <li key={index} className="relative">
          <span
            className={`absolute -left-5 top-1 h-[11px] w-[11px] rounded-full border-2 border-[var(--color-surface)] ${
              {
                success: "bg-[var(--color-success)]",
                warning: "bg-[var(--color-warning)]",
                danger: "bg-[var(--color-danger)]",
                info: "bg-[var(--color-info)]",
                neutral: "bg-[var(--color-line-strong)]",
                brand: "bg-[var(--color-brand)]",
                debt: "bg-[var(--color-debt)]",
                cash: "bg-[var(--color-cash)]",
                online: "bg-[var(--color-online-payment)]",
              }[item.tone ?? "neutral"]
            }`}
            aria-hidden="true"
          />
          <div className="flex flex-wrap items-baseline justify-between gap-x-3">
            <p className="text-[13px] font-medium">{item.title}</p>
            <time className="num text-[11.5px] text-[var(--color-ink-muted)]">{formatDateTime(item.at)}</time>
          </div>
          {item.actor ? <p className="text-xs text-[var(--color-ink-soft)]">{item.actor}</p> : null}
          {item.description ? <div className="mt-0.5 text-xs text-[var(--color-ink-muted)]">{item.description}</div> : null}
        </li>
      ))}
    </ol>
  );
}

/** Sahifa ichidagi filtr qatori. */
export function Toolbar({ children, end }: { children: ReactNode; end?: ReactNode }) {
  return (
    <div className="flex flex-wrap items-center gap-2 border-b border-[var(--color-line)] px-4 py-3">
      <div className="flex min-w-0 flex-1 flex-wrap items-center gap-2">{children}</div>
      {end ? <div className="flex items-center gap-2">{end}</div> : null}
    </div>
  );
}

// ---------------------------------------------------------------- qo'shimcha modullar
// Yangi komponentlar alohida fayllarda; import yo'li bir xil qolsin deb shu
// yerdan qayta eksport qilinadi: `import { Modal } from "@/components/ui"`.
export { Modal, useFocusTrap } from "@/components/ui/Overlay";
export { IconButton, InlineAlert, NoPermission, NoResults, PlannedState, Spinner, Tooltip } from "@/components/ui/Feedback";
export { Checkbox, FormActions, FormSection, Switch } from "@/components/ui/Form";
export { Breadcrumbs, FilterBar, KeyValueGrid, MetricCard, Truncate } from "@/components/ui/Data";
export type { Crumb, KeyValue, MetricTone } from "@/components/ui/Data";
