/**
 * Tasdiqlash oynasi.
 *
 * Sezgir amallar (bloklash, bekor qilish, Telegramni uzish) SABAB talab
 * qiladi — backend ham uni majburiy qiladi, shuning uchun forma bo'sh
 * sabab bilan yuborilmaydi.
 */

import { useEffect, useId, useRef, useState, type FormEvent } from "react";

import { Icon } from "@/components/Icon";
import { Button, Field, Input, useFocusTrap } from "@/components/ui";

export interface ConfirmRequest {
  title: string;
  description?: string;
  confirmLabel?: string;
  tone?: "danger" | "primary";
  /** Sabab maydoni ko'rsatilsinmi va u majburiymi. */
  requireReason?: boolean;
  reasonLabel?: string;
  onConfirm: (reason: string) => Promise<void> | void;
}

export function ConfirmModal({
  request,
  onClose,
}: {
  request: ConfirmRequest | null;
  onClose: () => void;
}) {
  const [reason, setReason] = useState("");
  const [busy, setBusy] = useState(false);
  const inputRef = useRef<HTMLInputElement>(null);
  const panel = useRef<HTMLFormElement>(null);
  const titleId = useId();
  const descId = useId();

  useEffect(() => {
    setReason("");
    setBusy(false);
    if (request) {
      // Ochilganda fokus sabab maydoniga (yo'q bo'lsa — oynaning o'ziga).
      window.setTimeout(() => (inputRef.current ?? panel.current)?.focus(), 30);
    }
  }, [request]);

  // Jarayon ketayotganda Esc/fon bosilishi oynani yopmasin.
  useFocusTrap(panel, Boolean(request), busy ? undefined : onClose);

  if (!request) return null;

  async function handleSubmit(event: FormEvent) {
    event.preventDefault();
    if (!request) return;
    setBusy(true);
    try {
      await request.onConfirm(reason.trim());
      onClose();
    } finally {
      setBusy(false);
    }
  }

  const danger = request.tone === "danger";

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-[rgb(14_23_38/0.4)] p-4"
      onMouseDown={(event) => {
        if (event.target === event.currentTarget && !busy) onClose();
      }}
    >
      <form
        ref={panel}
        onSubmit={handleSubmit}
        role="alertdialog"
        aria-modal="true"
        aria-labelledby={titleId}
        aria-describedby={request.description ? descId : undefined}
        tabIndex={-1}
        className="animate-scale-in w-full max-w-md rounded-[var(--radius-card)] border border-[var(--color-line)] bg-[var(--color-surface)] p-5 shadow-[var(--shadow-pop)] outline-none"
      >
        <div className="flex items-start gap-3">
          {danger ? (
            <span className="flex h-9 w-9 shrink-0 items-center justify-center rounded-full bg-[var(--color-danger-soft)] text-[var(--color-danger)]" aria-hidden="true">
              <Icon name="alert" size={17} />
            </span>
          ) : null}
          <div className="min-w-0 flex-1">
            <h2 id={titleId} className="text-heading font-semibold">
              {request.title}
            </h2>
            {request.description ? (
              <p id={descId} className="mt-1 text-body text-[var(--color-ink-soft)]">
                {request.description}
              </p>
            ) : null}
          </div>
        </div>

        {request.requireReason ? (
          <div className="mt-4">
            <Field label={request.reasonLabel ?? "Sabab"} required hint="Kamida 3 belgi. Audit jurnalida saqlanadi.">
              <Input
                ref={inputRef}
                value={reason}
                onChange={(e) => setReason(e.target.value)}
                placeholder="Qisqacha yozing"
                required
                minLength={3}
                maxLength={300}
              />
            </Field>
          </div>
        ) : null}

        <div className="mt-5 flex justify-end gap-2">
          <Button type="button" variant="secondary" onClick={onClose} disabled={busy}>
            Bekor qilish
          </Button>
          <Button
            type="submit"
            variant={danger ? "danger" : "primary"}
            loading={busy}
            disabled={request.requireReason && reason.trim().length < 3}
          >
            {request.confirmLabel ?? "Tasdiqlash"}
          </Button>
        </div>
      </form>
    </div>
  );
}

/** Sahifalarda oddiy ishlatish uchun. */
export function useConfirm() {
  const [request, setRequest] = useState<ConfirmRequest | null>(null);
  return {
    request,
    confirm: setRequest,
    close: () => setRequest(null),
  };
}
