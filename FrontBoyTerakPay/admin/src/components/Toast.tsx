/**
 * Toast bildirishnomalari.
 *
 * Kutubxona qo'shilmadi: kerak bo'lgan narsa — navbat, avtomatik yopilish
 * va ekran o'quvchi uchun `role="status"`. Bu 100 qatorga sig'adi.
 */

import {
  createContext,
  useCallback,
  useContext,
  useMemo,
  useState,
  type ReactNode,
} from "react";

import { Icon, type IconName } from "@/components/Icon";

type ToastTone = "success" | "error" | "info";

interface Toast {
  id: number;
  tone: ToastTone;
  message: string;
}

interface ToastValue {
  success: (message: string) => void;
  error: (message: string) => void;
  info: (message: string) => void;
}

const ToastContext = createContext<ToastValue | null>(null);

export function useToast(): ToastValue {
  const value = useContext(ToastContext);
  if (!value) throw new Error("useToast ToastProvider ichida chaqirilishi kerak");
  return value;
}

const TONE_STYLE: Record<ToastTone, { accent: string; icon: IconName }> = {
  success: { accent: "text-[var(--color-success)]", icon: "check" },
  error: { accent: "text-[var(--color-danger)]", icon: "alert" },
  info: { accent: "text-[var(--color-info)]", icon: "info" },
};

export function ToastProvider({ children }: { children: ReactNode }) {
  const [toasts, setToasts] = useState<Toast[]>([]);

  const dismiss = useCallback((id: number) => {
    setToasts((current) => current.filter((t) => t.id !== id));
  }, []);

  const push = useCallback(
    (tone: ToastTone, message: string) => {
      const id = Date.now() + Math.random();
      // Bir vaqtda ko'pi bilan 4 ta — eskisi siqib chiqariladi.
      setToasts((current) => [...current.slice(-3), { id, tone, message }]);
      // Xato xabarlari uzoqroq turadi — ularni o'qish kerak.
      const ttl = tone === "error" ? 7000 : 4000;
      window.setTimeout(() => dismiss(id), ttl);
    },
    [dismiss],
  );

  const value = useMemo<ToastValue>(
    () => ({
      success: (message) => push("success", message),
      error: (message) => push("error", message),
      info: (message) => push("info", message),
    }),
    [push],
  );

  const polite = toasts.filter((t) => t.tone !== "error");
  const assertive = toasts.filter((t) => t.tone === "error");

  return (
    <ToastContext.Provider value={value}>
      {children}
      <div className="pointer-events-none fixed bottom-4 right-4 z-[60] flex w-[calc(100%-2rem)] max-w-sm flex-col gap-2">
        {/* Xato darhol o'qiladi (assertive), qolganlari navbat bilan (polite). */}
        <div role="alert" aria-live="assertive" className="flex flex-col gap-2">
          {assertive.map((toast) => (
            <ToastItem key={toast.id} toast={toast} onDismiss={dismiss} />
          ))}
        </div>
        <div role="status" aria-live="polite" className="flex flex-col gap-2">
          {polite.map((toast) => (
            <ToastItem key={toast.id} toast={toast} onDismiss={dismiss} />
          ))}
        </div>
      </div>
    </ToastContext.Provider>
  );
}

function ToastItem({ toast, onDismiss }: { toast: Toast; onDismiss: (id: number) => void }) {
  const style = TONE_STYLE[toast.tone];
  return (
    <div className="animate-fade-up pointer-events-auto flex items-start gap-2.5 rounded-[var(--radius-card)] border border-[var(--color-line)] bg-[var(--color-surface)] py-2.5 pl-3 pr-2 text-body text-[var(--color-ink)] shadow-[var(--shadow-pop)]">
      <Icon name={style.icon} size={16} className={`mt-0.5 shrink-0 ${style.accent}`} />
      <p className="min-w-0 flex-1 break-words">{toast.message}</p>
      <button
        type="button"
        onClick={() => onDismiss(toast.id)}
        aria-label="Xabarni yopish"
        className="shrink-0 rounded-[var(--radius-control)] p-1 text-[var(--color-ink-muted)] hover:bg-[var(--color-surface-sunken)] hover:text-[var(--color-ink)]"
      >
        <Icon name="x" size={14} />
      </button>
    </div>
  );
}
