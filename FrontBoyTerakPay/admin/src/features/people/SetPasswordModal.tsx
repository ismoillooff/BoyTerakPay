/**
 * Mini App'ga brauzerda (Telegram'siz) kirish uchun parol o'rnatish.
 *
 * Parol faqat shu oynada ko'rinadi: backend uni qaytarmaydi va auditga
 * yozmaydi. Admin uni foydalanuvchiga o'zi yetkazadi. Talablar backend
 * validatorlari bilan bir xil (kamida 10 belgi, faqat raqam emas, oddiy
 * parol emas) — server xabari oynada ko'rsatiladi.
 */

import { useEffect, useId, useRef, useState, type FormEvent } from "react";

import { Button, Field, Input, useFocusTrap } from "@/components/ui";
import { ApiError, api } from "@/lib/api";

const MIN_LENGTH = 10;

export function SetPasswordModal({
  open,
  userPublicId,
  userName,
  hasPassword,
  onClose,
  onSaved,
}: {
  open: boolean;
  userPublicId: string;
  userName: string;
  hasPassword: boolean;
  onClose: () => void;
  onSaved: () => void;
}) {
  const [password, setPassword] = useState("");
  const [visible, setVisible] = useState(true);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | undefined>();
  const inputRef = useRef<HTMLInputElement>(null);
  const panel = useRef<HTMLFormElement>(null);
  const titleId = useId();
  const descId = useId();

  useEffect(() => {
    setPassword("");
    setError(undefined);
    setBusy(false);
    setVisible(true);
    if (open) window.setTimeout(() => inputRef.current?.focus(), 30);
  }, [open]);

  useFocusTrap(panel, open, busy ? undefined : onClose);

  if (!open) return null;

  async function handleSubmit(event: FormEvent) {
    event.preventDefault();
    if (password.length < MIN_LENGTH) return;
    setBusy(true);
    setError(undefined);
    try {
      await api.post(`/admin/users/${userPublicId}/set-password/`, { password });
      onSaved();
      onClose();
    } catch (caught) {
      setError(caught instanceof ApiError ? caught.friendlyMessage : "Parol saqlanmadi.");
      setBusy(false);
    }
  }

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
        role="dialog"
        aria-modal="true"
        aria-labelledby={titleId}
        aria-describedby={descId}
        tabIndex={-1}
        className="animate-scale-in w-full max-w-md rounded-[var(--radius-card)] border border-[var(--color-line)] bg-[var(--color-surface)] p-5 shadow-[var(--shadow-pop)] outline-none"
      >
        <h2 id={titleId} className="text-heading font-semibold">
          {hasPassword ? "Parolni almashtirish" : "Parol o'rnatish"}
        </h2>
        <p id={descId} className="mt-1 text-body text-[var(--color-ink-soft)]">
          {userName} Mini App'ga brauzerda (app.boyterak.uz) telefon raqami va shu parol bilan kiradi.
          {hasPassword ? " Eski parol va u bilan ochilgan sessiyalar darhol bekor bo'ladi." : ""}
        </p>

        <div className="mt-4">
          <Field
            label="Yangi parol"
            required
            error={error}
            hint={`Kamida ${MIN_LENGTH} belgi; faqat raqamdan iborat yoki oddiy parol qabul qilinmaydi.`}
          >
            <Input
              ref={inputRef}
              type={visible ? "text" : "password"}
              autoComplete="new-password"
              spellCheck={false}
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              minLength={MIN_LENGTH}
              maxLength={128}
              required
            />
          </Field>
          <label className="mt-2 inline-flex cursor-pointer items-center gap-2 text-body text-[var(--color-ink-soft)]">
            <input type="checkbox" checked={visible} onChange={(e) => setVisible(e.target.checked)} />
            Parolni ko'rsatish
          </label>
        </div>

        <div className="mt-5 flex justify-end gap-2">
          <Button type="button" variant="secondary" onClick={onClose} disabled={busy}>
            Bekor qilish
          </Button>
          <Button type="submit" loading={busy} disabled={password.length < MIN_LENGTH}>
            Saqlash
          </Button>
        </div>
      </form>
    </div>
  );
}
