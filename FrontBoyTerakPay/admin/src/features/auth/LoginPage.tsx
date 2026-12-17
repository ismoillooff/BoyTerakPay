import { useState, type FormEvent } from "react";
import { Navigate, useLocation } from "react-router-dom";

import { useAuth } from "@/features/auth/AuthProvider";
import { ApiError } from "@/lib/api";
import { Button, Field, InlineAlert, Input } from "@/components/ui";

export function LoginPage() {
  const { login, status } = useAuth();
  const location = useLocation();
  const [loginId, setLoginId] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  if (status === "authenticated") {
    const from = (location.state as { from?: string } | null)?.from ?? "/";
    return <Navigate to={from} replace />;
  }

  async function handleSubmit(event: FormEvent) {
    event.preventDefault();
    setBusy(true);
    setError(null);
    try {
      await login(loginId, password);
    } catch (caught) {
      setError(
        caught instanceof ApiError
          ? caught.kind === "validation" || caught.kind === "unauthorized"
            ? caught.message
            : caught.friendlyMessage
          : "Kutilmagan xatolik yuz berdi.",
      );
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="grid min-h-screen lg:grid-cols-2">
      {/* Chap tomon — brend paneli. Kichik ekranda yashiriladi. */}
      <div className="relative hidden flex-col justify-between bg-[var(--color-sidebar)] p-12 text-white lg:flex">
        <div className="flex items-center gap-3">
          <span className="flex h-9 w-9 items-center justify-center rounded-[var(--radius-control)] bg-[var(--color-brand)] text-[15px] font-bold" aria-hidden="true">
            B
          </span>
          <div>
            <p className="text-heading font-semibold tracking-tight">Boyterak Pay</p>
            <p className="text-label text-[var(--color-sidebar-text)]">Bozor ijarasi va yig'im boshqaruvi</p>
          </div>
        </div>
        <div className="max-w-md">
          <p className="text-[15px] leading-relaxed text-[var(--color-sidebar-strong)]/80">
            Kunlik ijara, qarzdorlik, naqd zanjiri va to'lovlar — barchasi bitta
            joyda, har bir harakat audit jurnalida.
          </p>
        </div>
        <p className="text-xs text-[var(--color-sidebar-text)]">
          Sotuvchi va pattachilar Telegram bot orqali kiradi.
        </p>
      </div>

      {/* O'ng tomon — forma */}
      <div className="flex items-center justify-center bg-[var(--color-surface)] px-4 py-12">
        <div className="w-full max-w-sm">
          <div className="mb-8">
            <h1 className="text-display font-semibold tracking-tight">Tizimga kirish</h1>
            <p className="mt-1 text-body text-[var(--color-ink-soft)]">
              Boyterak Pay boshqaruv paneli
            </p>
          </div>

          <form onSubmit={handleSubmit} className="space-y-4" noValidate>
            <Field label="Telefon raqami" hint="Masalan: +998 90 123 45 67">
              <Input
                type="tel"
                name="login"
                autoComplete="username"
                value={loginId}
                onChange={(e) => setLoginId(e.target.value)}
                placeholder="+998 __ ___ __ __"
                required
                autoFocus
              />
            </Field>

            <Field label="Parol" hint="Bir necha marta noto'g'ri kiritilsa, kirish vaqtincha bloklanadi.">
              <Input
                type="password"
                name="password"
                autoComplete="current-password"
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                required
              />
            </Field>

            {error ? <InlineAlert tone="danger">{error}</InlineAlert> : null}

            <Button type="submit" loading={busy} className="w-full">
              Kirish
            </Button>
          </form>

          <p className="mt-8 text-center text-xs text-[var(--color-ink-muted)]">
            Kirish huquqi bo'lmasa, bozor ma'muriyatiga murojaat qiling.
          </p>
        </div>
      </div>
    </div>
  );
}
