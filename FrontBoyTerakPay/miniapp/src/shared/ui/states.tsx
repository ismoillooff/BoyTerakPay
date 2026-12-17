/**
 * Holat ekranlari.
 *
 * Sarlavha har doim PROP orqali beriladi. Qattiq yozilgan bitta «Xatolik»
 * sarlavhasi turli domenlarga (auth, to'lov, ro'yxat) yaramaydi va
 * foydalanuvchini adashtiradi.
 */

import type { ReactNode } from "react";

import { Icon, type IconName } from "@/shared/ui/icons";

interface StateProps {
  title: string;
  description?: string;
  /** Ikon NOMI (emoji emas — §15). */
  icon?: IconName;
  action?: ReactNode;
  tone?: "neutral" | "danger" | "success";
}

/**
 * Bo'sh/xato holati.
 *
 * `min-h-[70vh]` ATAYLAB olib tashlangan: auditda u ro'yxat tagida
 * 350px o'lik bo'shliq hosil qilib, ekranni «buzilgan»dek ko'rsatgan
 * edi. Endi holat kontent OQIMIDA turadi va o'z balandligini oladi.
 */
export function CenteredState({
  title,
  description,
  icon,
  action,
  tone = "neutral",
}: StateProps) {
  const tones = {
    neutral: "bg-[var(--color-surface-2)] text-[var(--color-text-3)]",
    danger: "bg-[var(--color-unpaid-soft)] text-[var(--color-unpaid)]",
    success: "bg-[var(--color-paid-soft)] text-[var(--color-paid)]",
  };
  return (
    <div className="flex flex-col items-center px-8 py-12 text-center">
      {icon ? (
        <div
          className={`mb-3 flex h-14 w-14 items-center justify-center rounded-[18px] ${tones[tone]}`}
        >
          <Icon name={icon} size={26} />
        </div>
      ) : null}
      <h2 className="text-[16px] font-bold text-[var(--color-text)]">{title}</h2>
      {description ? (
        <p className="mt-1.5 max-w-[300px] text-[13px] leading-[19px] text-[var(--color-text-2)]">
          {description}
        </p>
      ) : null}
      {action ? <div className="mt-5 w-full max-w-[260px]">{action}</div> : null}
    </div>
  );
}

export function ErrorState(props: StateProps & { requestId?: string }) {
  return (
    <div>
      <CenteredState {...props} icon={props.icon ?? "alert-triangle"} tone="danger" />
      {props.requestId ? (
        <p className="px-8 pb-6 text-center font-mono text-[11px] text-[var(--color-muted)]">
          {props.requestId}
        </p>
      ) : null}
    </div>
  );
}

export function EmptyState(props: StateProps) {
  return <CenteredState {...props} icon={props.icon ?? "inbox"} />;
}

export function FullScreenLoader({ label }: { label?: string }) {
  return (
    <div className="flex min-h-[60dvh] flex-col items-center justify-center gap-3">
      <div
        className="h-7 w-7 animate-spin rounded-full border-2 border-[var(--color-surface-2)] border-t-[var(--color-accent)]"
        role="status"
        aria-label={label ?? "Yuklanmoqda"}
      />
      {label ? (
        <p className="text-[13px] text-[var(--color-text-3)]">{label}</p>
      ) : null}
    </div>
  );
}

export function CardSkeleton() {
  return (
    <div className="space-y-3">
      <div className="skeleton h-24 rounded-2xl" />
      <div className="skeleton h-16 rounded-2xl" />
      <div className="skeleton h-16 rounded-2xl" />
    </div>
  );
}

/**
 * Tarmoq xatosi — QAYTA URINISH tugmasi bilan.
 *
 * Bozor ichida internet uzilib turadi (47-bo'lim). Foydalanuvchi
 * sahifani yopib qayta ochishga majbur bo'lmasligi kerak.
 */
export function RetryState({
  title = "Ma'lumotni yuklab bo'lmadi.",
  description,
  requestId,
  code,
  status,
  onRetry,
}: {
  title?: string;
  description?: string;
  requestId?: string;
  /** Xato kodi va HTTP holati — ekran rasmidan muammoni aniqlash uchun. */
  code?: string;
  status?: number;
  onRetry: () => void;
}) {
  return (
    <div className="flex flex-col items-center px-8 py-12 text-center">
      <div className="mb-3 flex h-14 w-14 items-center justify-center rounded-[18px] bg-[var(--color-unpaid-soft)] text-[var(--color-unpaid)]">
        <Icon name="refresh" size={26} />
      </div>
      <h2 className="text-[16px] font-bold">{title}</h2>
      {description ? (
        <p className="mt-1.5 max-w-[300px] text-[13px] leading-[19px] text-[var(--color-text-2)]">
          {description}
        </p>
      ) : null}
      <button
        type="button"
        onClick={onRetry}
        className="mt-5 inline-flex min-h-[46px] items-center gap-2 rounded-[var(--radius-card)] bg-[var(--color-accent)] px-6 text-[15px] font-semibold text-[var(--color-accent-text)] transition active:scale-[0.98]"
      >
        <Icon name="refresh" size={17} />
        Qayta urinish
      </button>
      {/*
        Texnik satr ATAYLAB ko'rinadi. Foydalanuvchi uni o'qimasligi
        mumkin, lekin u ekran rasmini yuborganda muammo bir qarashda
        aniqlanadi: 404 — server eski, 502 — server o'chgan, request_id —
        jurnalda topish uchun kalit.
      */}
      {code || status || requestId ? (
        <p className="mt-4 font-mono text-[11px] text-[var(--color-muted)]">
          {[code, status ? `HTTP ${status}` : null, requestId]
            .filter(Boolean)
            .join(" · ")}
        </p>
      ) : null}
    </div>
  );
}

/** Ro'yxat skeleti — to'liq ekranli spinner o'rniga (58-bo'lim). */
export function ListSkeleton({ rows = 4 }: { rows?: number }) {
  return (
    <div className="space-y-2.5">
      {Array.from({ length: rows }, (_, index) => (
        <div key={index} className="skeleton h-[92px] rounded-[var(--radius-card)]" />
      ))}
    </div>
  );
}

export function BlockSkeleton({ height = 140 }: { height?: number }) {
  return (
    <div
      className="skeleton rounded-[var(--radius-card)]"
      style={{ height: `${height}px` }}
    />
  );
}

/** Sahifa ichidagi kichik xato satri (masalan amal bajarilmadi). */
export function InlineError({
  message,
  requestId,
  code,
  status,
}: {
  message: string;
  requestId?: string;
  /** Moliyaviy amal xatosida kod va holat ham ko'rsatiladi (60-bo'lim). */
  code?: string;
  status?: number;
}) {
  return (
    <div
      role="alert"
      className="rounded-xl bg-[color-mix(in_srgb,var(--color-unpaid)_10%,transparent)] px-3.5 py-2.5"
    >
      <p className="text-[13px] font-medium text-[var(--color-unpaid)]">{message}</p>
      {code || status || requestId ? (
        <p className="mt-1 font-mono text-[10px] text-[var(--color-muted)]">
          {[code, status ? `HTTP ${status}` : null, requestId]
            .filter(Boolean)
            .join(" · ")}
        </p>
      ) : null}
    </div>
  );
}
