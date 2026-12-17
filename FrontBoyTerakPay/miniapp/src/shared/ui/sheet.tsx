/**
 * Pastki oyna (bottom sheet).
 *
 * Nima uchun modal emas: pattachi telefonini bir qo'lda ushlaydi, ekranning
 * yuqori qismi barmoq yetmaydigan joyda. Amal tugmalari pastda bo'lishi
 * kerak (56-bo'lim).
 *
 * Klaviatura ochilganda oyna siqilib qolmasligi uchun balandlik `dvh` da
 * va ichki qism siljiydi (78-bo'lim).
 */

import { useEffect, type ReactNode } from "react";

export function Sheet({
  open,
  onClose,
  title,
  subtitle,
  children,
  footer,
  dismissable = true,
}: {
  open: boolean;
  onClose: () => void;
  title: string;
  subtitle?: ReactNode;
  children: ReactNode;
  footer?: ReactNode;
  /** Moliyaviy amal bajarilayotganda tashqariga bosib yopib bo'lmaydi. */
  dismissable?: boolean;
}) {
  useEffect(() => {
    if (!open) return;
    const previous = document.body.style.overflow;
    document.body.style.overflow = "hidden";
    return () => {
      document.body.style.overflow = previous;
    };
  }, [open]);

  useEffect(() => {
    if (!open || !dismissable) return;
    const onKey = (event: KeyboardEvent) => {
      if (event.key === "Escape") onClose();
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [open, dismissable, onClose]);

  if (!open) return null;

  return (
    <div className="fixed inset-0 z-[var(--z-sheet)] flex flex-col items-center justify-end">
      <button
        type="button"
        aria-label="Yopish"
        onClick={dismissable ? onClose : undefined}
        className="sheet-backdrop absolute inset-0 bg-[rgb(9_13_20/0.45)]"
        disabled={!dismissable}
      />
      <div
        role="dialog"
        aria-modal="true"
        aria-label={title}
        className="sheet-panel relative flex max-h-[88dvh] w-full max-w-[520px] flex-col rounded-t-[var(--radius-xl)] bg-[var(--color-card)] shadow-[var(--shadow-sheet)]"
      >
        <div className="shrink-0 px-4 pb-2.5 pt-2.5">
          {/* Tortish dastagi — varaq ekan, dialog emasligini bildiradi. */}
          <div className="mx-auto mb-3 h-1 w-9 rounded-full bg-[var(--color-border)]" />
          <h2 className="text-[17px] font-bold leading-[22px]">{title}</h2>
          {subtitle ? (
            <div className="mt-0.5 text-[13px] text-[var(--color-text-2)]">
              {subtitle}
            </div>
          ) : null}
        </div>

        <div className="min-h-0 flex-1 overflow-y-auto overscroll-none px-4 pb-1">{children}</div>

        {footer ? (
          <div
            className="shrink-0 space-y-2 border-t border-[var(--color-line-soft)] px-4 pt-3"
            // 12px + iOS uy indikatori: tugma hech qachon ekran chetiga yopishmaydi.
            style={{ paddingBottom: "calc(12px + var(--safe-bottom))" }}
          >
            {footer}
          </div>
        ) : (
          <div style={{ paddingBottom: "calc(12px + var(--safe-bottom))" }} />
        )}
      </div>
    </div>
  );
}
