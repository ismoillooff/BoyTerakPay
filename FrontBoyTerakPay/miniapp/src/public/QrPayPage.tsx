/**
 * QR to'lov sahifasi — /pay/<secure_token>
 *
 * Sotuvchi pattachining QR kodini skanerlab shu sahifani ochadi.
 * Autentifikatsiya YO'Q: tokenning O'ZI maxfiy kalit.
 *
 * Ekranda MINIMAL ma'lumot: savdo joyi kodi va summa. Ijarachi ID si,
 * shartnoma, qarz tarixi KO'RSATILMAYDI — QR fotosurati begona qo'lga
 * tushsa ham u hech narsa oshkor qilmaydi.
 */

import { useCallback, useEffect, useState } from "react";

import type { PaymentProvider } from "@/features/payments/api";
import { ProviderPicker } from "@/features/payments/ProviderPicker";
import { ApiError, api } from "@/shared/api/client";
import { formatUzs } from "@/shared/lib/money";
import { openCheckout } from "@/shared/telegram/webapp";
import { ErrorState, FullScreenLoader } from "@/shared/ui/states";

interface QrSession {
  status: "PENDING" | "PAID" | "EXPIRED" | "CANCELLED";
  amount_tiyin: number;
  market_place_code: string;
  tenant_name: string;
  market_name: string;
  expires_at: string;
  seconds_left: number;
  is_open: boolean;
  providers: PaymentProvider[];
  online_available: boolean;
}

interface QrIntent {
  provider: PaymentProvider;
  checkout_url: string;
  amount_tiyin: number;
  session: string;
}

export function QrPayPage({ token }: { token: string }) {
  const [session, setSession] = useState<QrSession | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState<PaymentProvider | null>(null);
  const [secondsLeft, setSecondsLeft] = useState(0);

  const load = useCallback(async () => {
    try {
      const data = await api.get<QrSession>(`/qr/${token}/`);
      setSession(data);
      setSecondsLeft(data.seconds_left);
      setError(null);
    } catch (cause) {
      setError(
        cause instanceof ApiError
          ? cause.message
          : "QR ochilmadi. Pattachidan yangi QR so'rang.",
      );
    }
  }, [token]);

  useEffect(() => {
    void load();
  }, [load]);

  // Taymer BACKEND bergan `expires_at` dan kelib chiqadi — frontend o'z
  // hisobini yuritmaydi, aks holda soat farqi chalg'itardi.
  useEffect(() => {
    if (secondsLeft <= 0) return;
    const id = window.setInterval(() => {
      setSecondsLeft((value) => Math.max(value - 1, 0));
    }, 1000);
    return () => window.clearInterval(id);
  }, [secondsLeft]);

  const pick = async (provider: PaymentProvider) => {
    setBusy(provider);
    try {
      const intent = await api.post<QrIntent>(`/qr/${token}/intent/`, {
        provider,
      });
      openCheckout(intent.checkout_url);
    } catch (cause) {
      setError(
        cause instanceof ApiError ? cause.message : "To'lovni boshlab bo'lmadi.",
      );
      setBusy(null);
    }
  };

  if (error && !session) {
    return <ErrorState title="QR yaroqsiz" description={error} />;
  }
  if (!session) {
    return <FullScreenLoader label="Yuklanmoqda…" />;
  }

  const expired = !session.is_open || secondsLeft <= 0;

  return (
    <div className="mx-auto flex min-h-screen w-full max-w-md flex-col justify-center gap-4 px-4 py-8">
      <div className="rounded-2xl border border-[var(--color-border)] bg-[var(--color-surface)] p-6 text-center">
        <p className="text-sm text-[var(--color-muted)]">{session.market_name}</p>
        <h1 className="mt-1 text-3xl font-bold">{session.market_place_code}</h1>
        <p className="mt-4 text-4xl font-bold tabular-nums">
          {formatUzs(session.amount_tiyin)}
        </p>
        {!expired ? (
          <p className="mt-3 text-sm text-[var(--color-muted)]">
            Amal qilish muddati: {formatCountdown(secondsLeft)}
          </p>
        ) : null}
      </div>

      {session.status === "PAID" ? (
        <p className="rounded-xl bg-emerald-50 p-4 text-center text-sm font-semibold text-emerald-700">
          Bu to'lov allaqachon amalga oshirilgan.
        </p>
      ) : expired ? (
        <p className="rounded-xl bg-[var(--color-surface-2)] p-4 text-center text-sm text-[var(--color-muted)]">
          QR muddati tugadi. Pattachidan yangi QR so'rang.
        </p>
      ) : (
        <ProviderPicker
          providers={session.providers}
          onPick={(provider) => void pick(provider)}
          busyProvider={busy}
        />
      )}

      {error ? (
        <p className="text-center text-sm text-red-600">{error}</p>
      ) : null}

      <p className="text-center text-xs text-[var(--color-muted)]">
        To'lov {session.providers.length > 0 ? "to'lov tizimi" : "kassa"} sahifasida
        amalga oshiriladi. Karta ma'lumotlaringiz bizga yuborilmaydi.
      </p>
    </div>
  );
}

function formatCountdown(seconds: number): string {
  const minutes = Math.floor(seconds / 60);
  const rest = seconds % 60;
  return `${minutes}:${String(rest).padStart(2, "0")}`;
}
