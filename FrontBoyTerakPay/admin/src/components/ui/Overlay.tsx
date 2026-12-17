/**
 * Qatlamlar: fokus tuzog'i va umumiy Modal.
 *
 * Drawer, Modal, ConfirmModal va mobil menyu bir xil qoidaga bo'ysunadi:
 * ochilganda fokus ichkariga o'tadi, Tab tashqariga chiqmaydi, Esc yopadi,
 * yopilganda fokus chaqirgan elementga qaytadi.
 */

import { useEffect, useId, useRef, type ReactNode, type RefObject } from "react";

import { Icon } from "@/components/Icon";

const FOCUSABLE =
  'a[href], button:not([disabled]), input:not([disabled]):not([type="hidden"]), select:not([disabled]), textarea:not([disabled]), [tabindex]:not([tabindex="-1"])';

export function useFocusTrap(
  ref: RefObject<HTMLElement | null>,
  active: boolean,
  onEscape?: () => void,
) {
  // onEscape har renderda yangi bo'lishi mumkin — effektni qayta ishga tushirmasin.
  const escape = useRef(onEscape);
  escape.current = onEscape;

  useEffect(() => {
    if (!active) return undefined;
    const previous = document.activeElement as HTMLElement | null;
    const node = ref.current;
    if (node && !node.contains(document.activeElement)) node.focus();

    function onKey(event: KeyboardEvent) {
      if (event.key === "Escape" && escape.current) {
        event.stopPropagation();
        escape.current();
        return;
      }
      if (event.key !== "Tab" || !node) return;
      const items = Array.from(node.querySelectorAll<HTMLElement>(FOCUSABLE)).filter(
        (el) => el.offsetParent !== null || el === document.activeElement,
      );
      if (!items.length) {
        event.preventDefault();
        return;
      }
      const first = items[0];
      const last = items[items.length - 1];
      if (event.shiftKey && (document.activeElement === first || document.activeElement === node)) {
        event.preventDefault();
        last.focus();
      } else if (!event.shiftKey && document.activeElement === last) {
        event.preventDefault();
        first.focus();
      }
    }

    document.addEventListener("keydown", onKey);
    return () => {
      document.removeEventListener("keydown", onKey);
      previous?.focus?.();
    };
  }, [active, ref]);
}

/** Markazdagi dialog. Xavfli amal uchun `ConfirmModal` ishlating. */
export function Modal({
  open,
  onClose,
  title,
  description,
  children,
  footer,
  size = "md",
}: {
  open: boolean;
  onClose: () => void;
  title: ReactNode;
  description?: ReactNode;
  children?: ReactNode;
  footer?: ReactNode;
  size?: "sm" | "md" | "lg";
}) {
  const panel = useRef<HTMLDivElement>(null);
  const titleId = useId();
  const descId = useId();
  useFocusTrap(panel, open, onClose);
  if (!open) return null;
  const width = { sm: "max-w-sm", md: "max-w-md", lg: "max-w-2xl" }[size];
  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-[rgb(14_23_38/0.4)] p-4"
      onMouseDown={(event) => {
        if (event.target === event.currentTarget) onClose();
      }}
    >
      <div
        ref={panel}
        role="dialog"
        aria-modal="true"
        aria-labelledby={titleId}
        aria-describedby={description ? descId : undefined}
        tabIndex={-1}
        className={`animate-scale-in flex max-h-[calc(100vh-2rem)] w-full ${width} flex-col rounded-[var(--radius-card)] border border-[var(--color-line)] bg-[var(--color-surface)] shadow-[var(--shadow-pop)] outline-none`}
      >
        <div className="flex items-start justify-between gap-3 px-5 pb-1 pt-4">
          <div className="min-w-0">
            <h2 id={titleId} className="text-heading font-semibold">
              {title}
            </h2>
            {description ? (
              <p id={descId} className="mt-1 text-body text-[var(--color-ink-soft)]">
                {description}
              </p>
            ) : null}
          </div>
          <button
            type="button"
            onClick={onClose}
            aria-label="Yopish"
            className="-mr-1 rounded-[var(--radius-control)] p-1.5 text-[var(--color-ink-muted)] hover:bg-[var(--color-surface-sunken)] hover:text-[var(--color-ink)]"
          >
            <Icon name="x" size={16} />
          </button>
        </div>
        {children ? <div className="scrollbar-thin min-h-0 flex-1 overflow-y-auto px-5 py-3">{children}</div> : null}
        {footer ? (
          <div className="flex flex-wrap justify-end gap-2 border-t border-[var(--color-line)] px-5 py-3">{footer}</div>
        ) : null}
      </div>
    </div>
  );
}
