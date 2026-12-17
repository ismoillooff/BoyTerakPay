/** Oddiy popover: tugma + suzuvchi panel (tashqarini bosish va Esc yopadi). */

import { useEffect, useId, useRef, useState } from "react";
import type { ReactNode } from "react";

export function Popover({
  trigger,
  children,
  align = "end",
  width = "w-72",
  label,
}: {
  trigger: (props: { open: boolean; toggle: () => void; id: string }) => ReactNode;
  children: (close: () => void) => ReactNode;
  align?: "start" | "end";
  width?: string;
  label: string;
}) {
  const [open, setOpen] = useState(false);
  const root = useRef<HTMLDivElement>(null);
  const id = useId();

  useEffect(() => {
    if (!open) return undefined;
    function onDown(event: MouseEvent) {
      if (root.current && !root.current.contains(event.target as Node)) setOpen(false);
    }
    function onKey(event: KeyboardEvent) {
      if (event.key === "Escape") setOpen(false);
    }
    document.addEventListener("mousedown", onDown);
    document.addEventListener("keydown", onKey);
    return () => {
      document.removeEventListener("mousedown", onDown);
      document.removeEventListener("keydown", onKey);
    };
  }, [open]);

  return (
    <div ref={root} className="relative">
      {trigger({ open, toggle: () => setOpen((v) => !v), id })}
      {open ? (
        <div
          id={id}
          role="dialog"
          aria-label={label}
          className={`animate-scale-in absolute top-full z-40 mt-1.5 ${width} ${
            align === "end" ? "right-0" : "left-0"
          } rounded-[var(--radius-card)] border border-[var(--color-line)] bg-[var(--color-surface)] shadow-[var(--shadow-pop)]`}
        >
          {children(() => setOpen(false))}
        </div>
      ) : null}
    </div>
  );
}
