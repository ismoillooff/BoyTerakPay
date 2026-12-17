/**
 * Brauzerda (Telegram'siz) kirish: telefon + parol.
 *
 * Odatda login — telefon raqam. Telefon bilan bog'lanmagan hisoblar (masalan
 * demo sotuvchi `user`) uchun «Login bilan kirish» rejimi bor: kiritilgan
 * matn o'zgarishsiz yuboriladi, backend uni telefon sifatida normallay
 * olmasa aynan shu qiymat bo'yicha qidiradi.
 *
 * Telegram ichida bu sahifa KO'RINMAYDI — u yerda initData bilan avtomatik
 * kiriladi. Parolni admin panel o'rnatadi; bu yerda «parolni tiklash» yo'q,
 * chunki tasdiqlash kanali (SMS) hali ulanmagan.
 */

import { useId, useState, type FormEvent } from "react";

import { useAuthActions } from "@/features/auth/AuthProvider";
import { ApiError } from "@/shared/api/client";
import { Icon } from "@/shared/ui/icons";
import { Button } from "@/shared/ui/primitives";

const fieldClass =
  "min-h-[52px] w-full rounded-[var(--radius-card)] border border-[var(--color-border)] " +
  "bg-[var(--color-card)] text-[16px] text-[var(--color-text)] outline-none transition " +
  "placeholder:text-[var(--color-text-3)] focus:border-[var(--color-accent)] " +
  "focus:ring-4 focus:ring-[var(--color-accent-soft)]";

/** 9 raqamli mahalliy qismni «90 123 45 67» ko'rinishida ko'rsatadi. */
function formatLocal(digits: string): string {
  const parts = [digits.slice(0, 2), digits.slice(2, 5), digits.slice(5, 7), digits.slice(7, 9)];
  return parts.filter(Boolean).join(" ");
}

function toLocalDigits(raw: string): string {
  let digits = raw.replace(/\D/g, "");
  // To'liq raqam qo'yib yuborilsa (+998 90 …) — prefiksni olib tashlaymiz.
  if (digits.length > 9 && digits.startsWith("998")) digits = digits.slice(3);
  return digits.slice(0, 9);
}

export function LoginPage({ notice }: { notice?: string }) {
  const { login } = useAuthActions();
  const [mode, setMode] = useState<"phone" | "login">("phone");
  const [digits, setDigits] = useState("");
  const [loginId, setLoginId] = useState("");
  const [password, setPassword] = useState("");
  const [showPassword, setShowPassword] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const phoneId = useId();
  const passwordId = useId();
  const errorId = useId();

  const identifierReady = mode === "phone" ? digits.length === 9 : loginId.trim().length > 0;
  const canSubmit = identifierReady && password.length > 0 && !busy;

  async function handleSubmit(event: FormEvent) {
    event.preventDefault();
    if (!canSubmit) return;
    setBusy(true);
    setError(null);
    try {
      await login(mode === "phone" ? `+998${digits}` : loginId.trim(), password);
    } catch (caught) {
      setError(
        caught instanceof ApiError ? caught.message : "Kutilmagan xatolik. Qayta urinib ko'ring.",
      );
      setBusy(false);
    }
  }

  const message = error ?? notice ?? null;

  return (
    <main className="flex min-h-[100dvh] flex-col bg-[var(--color-bg)] px-4 pb-[max(24px,env(safe-area-inset-bottom))] pt-[max(40px,env(safe-area-inset-top))]">
      <div className="mx-auto flex w-full max-w-[400px] flex-1 flex-col justify-center">
        <header className="mb-7 flex flex-col items-center text-center">
          <span
            className="mb-4 flex h-14 w-14 items-center justify-center rounded-[18px] bg-[var(--color-accent)] text-[var(--color-accent-text)]"
            aria-hidden="true"
          >
            <svg viewBox="0 0 28 28" width="28" height="28" fill="none">
              <path
                d="M14 24V12m0 8-5-4m5 1 5-4M9 24h10"
                stroke="currentColor"
                strokeWidth="1.8"
                strokeLinecap="round"
              />
              <ellipse cx="9" cy="8" rx="4" ry="5.5" fill="currentColor" transform="rotate(-28 9 8)" />
              <ellipse cx="19" cy="7" rx="4" ry="5.5" fill="currentColor" transform="rotate(28 19 7)" />
              <ellipse cx="21" cy="14" rx="2.5" ry="3.5" fill="currentColor" transform="rotate(35 21 14)" />
            </svg>
          </span>
          <h1 className="text-[22px] font-bold leading-[28px] text-[var(--color-text)]">
            Boyterak Pay
          </h1>
          <p className="mt-1 text-[14px] leading-[20px] text-[var(--color-text-2)]">
            Hisobingizga kiring
          </p>
        </header>

        <form
          onSubmit={handleSubmit}
          noValidate
          className="rounded-[var(--radius-card)] bg-[var(--color-card)] p-5 shadow-[0_1px_2px_rgb(13_18_32/0.06)]"
          aria-describedby={message ? errorId : undefined}
        >
          <div className="space-y-4">
            <div>
              <label htmlFor={phoneId} className="mb-1.5 block text-[13px] font-semibold text-[var(--color-text)]">
                {mode === "phone" ? "Telefon raqam" : "Login"}
              </label>
              {mode === "phone" ? (
                <div className="relative">
                  <span className="pointer-events-none absolute inset-y-0 left-3.5 flex items-center text-[16px] text-[var(--color-text-2)]">
                    +998
                  </span>
                  <input
                    id={phoneId}
                    type="tel"
                    inputMode="numeric"
                    autoComplete="tel-national"
                    placeholder="90 123 45 67"
                    className={`${fieldClass} pl-[62px] pr-3.5 tabular-nums`}
                    value={formatLocal(digits)}
                    onChange={(e) => setDigits(toLocalDigits(e.target.value))}
                    disabled={busy}
                    required
                    autoFocus
                  />
                </div>
              ) : (
                <input
                  id={phoneId}
                  type="text"
                  autoComplete="username"
                  autoCapitalize="none"
                  autoCorrect="off"
                  spellCheck={false}
                  className={`${fieldClass} px-3.5`}
                  value={loginId}
                  onChange={(e) => setLoginId(e.target.value)}
                  maxLength={32}
                  disabled={busy}
                  required
                  autoFocus
                />
              )}
              <button
                type="button"
                className="mt-1.5 min-h-[32px] text-[13px] font-semibold text-[var(--color-accent)] active:text-[var(--color-accent-press)]"
                onClick={() => {
                  setMode((value) => (value === "phone" ? "login" : "phone"));
                  setError(null);
                }}
                disabled={busy}
              >
                {mode === "phone" ? "Login bilan kirish" : "Telefon raqam bilan kirish"}
              </button>
            </div>

            <div>
              <label htmlFor={passwordId} className="mb-1.5 block text-[13px] font-semibold text-[var(--color-text)]">
                Parol
              </label>
              <div className="relative">
                <input
                  id={passwordId}
                  type={showPassword ? "text" : "password"}
                  autoComplete="current-password"
                  className={`${fieldClass} pl-3.5 pr-[92px]`}
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  disabled={busy}
                  required
                />
                <button
                  type="button"
                  className="absolute inset-y-0 right-0 flex min-w-[44px] items-center justify-center rounded-r-[var(--radius-card)] px-3.5 text-[13px] font-semibold text-[var(--color-accent)] active:text-[var(--color-accent-press)]"
                  onClick={() => setShowPassword((value) => !value)}
                  aria-label={showPassword ? "Parolni yashirish" : "Parolni ko'rsatish"}
                  aria-pressed={showPassword}
                >
                  {showPassword ? "Yashirish" : "Ko'rsatish"}
                </button>
              </div>
            </div>

            {message ? (
              <p
                id={errorId}
                role="alert"
                className={`flex gap-2 rounded-xl px-3 py-2.5 text-[13px] leading-[18px] ${
                  error
                    ? "bg-[var(--color-unpaid-soft)] text-[var(--color-unpaid)]"
                    : "bg-[var(--color-partial-soft)] text-[var(--color-alert)]"
                }`}
              >
                <Icon name="alert-circle" size={16} className="mt-px shrink-0" />
                <span>{message}</span>
              </p>
            ) : null}

            <Button type="submit" loading={busy} disabled={!canSubmit}>
              Kirish
            </Button>
          </div>
        </form>

        <p className="mt-5 px-2 text-center text-[12px] leading-[18px] text-[var(--color-text-3)]">
          Parolni bozor ma'muriyatidan oling. Telegram'dagi bot orqali ochsangiz,
          parolsiz avtomatik kirasiz.
        </p>
      </div>
    </main>
  );
}
