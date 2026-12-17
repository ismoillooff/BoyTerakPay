/**
 * Forma elementlari: Checkbox, Switch va forma tartibi (bo'lim, amallar).
 * Matnli maydonlar (`Field`, `Input`, `Select`, `Textarea`) — `ui.tsx` da.
 */

import { forwardRef, useId, type InputHTMLAttributes, type ReactNode } from "react";

type CheckboxProps = Omit<InputHTMLAttributes<HTMLInputElement>, "type"> & {
  label: ReactNode;
  hint?: ReactNode;
};

export const Checkbox = forwardRef<HTMLInputElement, CheckboxProps>(function Checkbox(
  { label, hint, className = "", id, ...rest },
  ref,
) {
  const auto = useId();
  const inputId = id ?? auto;
  const hintId = hint ? `${inputId}-hint` : undefined;
  return (
    <div className={`flex items-start gap-2.5 ${className}`}>
      <input
        ref={ref}
        id={inputId}
        type="checkbox"
        aria-describedby={hintId}
        className="mt-0.5 h-4 w-4 shrink-0 cursor-pointer rounded-[4px] border-[var(--color-line-strong)] accent-[var(--color-brand)] disabled:cursor-not-allowed"
        {...rest}
      />
      <label htmlFor={inputId} className="min-w-0 cursor-pointer select-none">
        <span className="block text-body font-medium">{label}</span>
        {hint ? (
          <span id={hintId} className="mt-0.5 block text-caption text-[var(--color-ink-muted)]">
            {hint}
          </span>
        ) : null}
      </label>
    </div>
  );
});

/** On/off almashtirgich — darhol kuchga kiradigan sozlamalar uchun. */
export function Switch({
  checked,
  onChange,
  label,
  hint,
  disabled,
  id,
}: {
  checked: boolean;
  onChange: (next: boolean) => void;
  label: ReactNode;
  hint?: ReactNode;
  disabled?: boolean;
  id?: string;
}) {
  const auto = useId();
  const switchId = id ?? auto;
  const labelId = `${switchId}-label`;
  const hintId = hint ? `${switchId}-hint` : undefined;
  return (
    <div className="flex items-start justify-between gap-4">
      <div className="min-w-0">
        <span id={labelId} className="block text-body font-medium">
          {label}
        </span>
        {hint ? (
          <span id={hintId} className="mt-0.5 block text-caption text-[var(--color-ink-muted)]">
            {hint}
          </span>
        ) : null}
      </div>
      <button
        id={switchId}
        type="button"
        role="switch"
        aria-checked={checked}
        aria-labelledby={labelId}
        aria-describedby={hintId}
        disabled={disabled}
        onClick={() => onChange(!checked)}
        className={`relative inline-flex h-5 w-9 shrink-0 items-center rounded-full transition-colors duration-150 disabled:cursor-not-allowed disabled:opacity-50 ${
          checked ? "bg-[var(--color-primary)]" : "bg-[var(--color-line-strong)]"
        }`}
      >
        <span
          aria-hidden="true"
          className={`inline-block h-4 w-4 rounded-full bg-white shadow-sm transition-transform duration-150 ${
            checked ? "translate-x-[18px]" : "translate-x-0.5"
          }`}
        />
        <span className="sr-only">{checked ? "Yoqilgan" : "O'chirilgan"}</span>
      </button>
    </div>
  );
}

/** Forma bo'limi: chapda sarlavha/izoh, o'ngda maydonlar (keng ekranda). */
export function FormSection({
  title,
  description,
  children,
}: {
  title: string;
  description?: ReactNode;
  children: ReactNode;
}) {
  return (
    <fieldset className="grid gap-4 border-b border-[var(--color-line)] py-5 first:pt-0 last:border-b-0 last:pb-0 lg:grid-cols-[minmax(0,15rem)_minmax(0,1fr)] lg:gap-8">
      <div>
        <legend className="text-title font-semibold">{title}</legend>
        {description ? <p className="mt-1 text-label text-[var(--color-ink-muted)]">{description}</p> : null}
      </div>
      <div className="grid min-w-0 gap-4 sm:grid-cols-2">{children}</div>
    </fieldset>
  );
}

/** Forma oxiridagi amallar qatori. */
export function FormActions({ children, note }: { children: ReactNode; note?: ReactNode }) {
  return (
    <div className="mt-5 flex flex-wrap items-center justify-between gap-3 border-t border-[var(--color-line)] pt-4">
      <p className="text-caption text-[var(--color-ink-muted)]">
        {note ?? (
          <>
            <span className="text-[var(--color-danger)]">*</span> — majburiy maydon
          </>
        )}
      </p>
      <div className="flex flex-wrap items-center gap-2">{children}</div>
    </div>
  );
}
