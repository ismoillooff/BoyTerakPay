/**
 * To'lov natijasi — /payment/result?payment=<public_id>
 *
 * QAT'IY QOIDA (F-9): bu sahifa provayderdan qaytganini TASDIQ deb
 * hisoblamaydi. U `payment` parametridan faqat IDENTIFIKATORNI oladi va
 * haqiqiy holatni backenddan so'raydi. URL'dagi hech qanday
 * `status=success` qiymatiga ishonilmaydi — u foydalanuvchi tomonidan
 * qo'lda yozilishi mumkin.
 *
 * Tasdiq kechikishi mumkin (provayder callback'i sekin kelsa), shuning
 * uchun PENDING holatida sahifa qisqa vaqt qayta so'raydi va keyin
 * to'xtaydi — cheksiz so'rov yuborilmaydi.
 */

import { useCallback, useEffect, useRef, useState } from "react";

import type { PublicPaymentStatus } from "@/features/payments/api";
import { paymentsApi } from "@/features/payments/api";
import { PaymentStatusCard } from "@/features/payments/PaymentStatusCard";
import { ApiError } from "@/shared/api/client";
import { getWebApp } from "@/shared/telegram/webapp";
import { ErrorState, FullScreenLoader } from "@/shared/ui/states";

/** Tasdiq kutish oynasi: 2 soniyada bir, ko'pi bilan 30 marta (~1 daqiqa). */
const POLL_INTERVAL_MS = 2000;
const MAX_POLLS = 30;

export function PaymentResultPage() {
  const publicId = new URLSearchParams(window.location.search).get("payment");
  const [state, setState] = useState<
    | { kind: "loading" }
    | { kind: "ready"; data: PublicPaymentStatus; polls: number }
    | { kind: "error"; message: string }
  >({ kind: "loading" });
  const timer = useRef<number | undefined>(undefined);

  const load = useCallback(
    async (polls: number) => {
      if (!publicId) {
        setState({ kind: "error", message: "To'lov identifikatori ko'rsatilmagan." });
        return;
      }
      try {
        const data = await paymentsApi.publicStatus(publicId);
        setState({ kind: "ready", data, polls });
      } catch (error) {
        const message =
          error instanceof ApiError ? error.message : "Holatni olishda xatolik.";
        setState({ kind: "error", message });
      }
    },
    [publicId],
  );

  useEffect(() => {
    void load(0);
    return () => window.clearTimeout(timer.current);
  }, [load]);

  useEffect(() => {
    if (state.kind !== "ready") return;
    // Faqat tasdiq kutilayotgan holatda va cheklangan marta so'raymiz.
    if (state.data.display_status !== "PENDING") return;
    if (state.polls >= MAX_POLLS) return;

    timer.current = window.setTimeout(() => {
      void load(state.polls + 1);
    }, POLL_INTERVAL_MS);
    return () => window.clearTimeout(timer.current);
  }, [state, load]);

  if (state.kind === "loading") {
    return <FullScreenLoader label="Holat tekshirilmoqda…" />;
  }
  if (state.kind === "error") {
    return <ErrorState title="To'lov topilmadi" description={state.message} />;
  }

  const { data } = state;
  const stillWaiting =
    data.display_status === "PENDING" && state.polls >= MAX_POLLS;

  return (
    <div className="mx-auto flex min-h-screen w-full max-w-md flex-col justify-center gap-4 px-4 py-8">
      <PaymentStatusCard
        status={data.display_status}
        amountTiyin={data.amount_tiyin}
        paidAt={data.paid_at}
      />

      {stillWaiting ? (
        <button
          type="button"
          onClick={() => void load(0)}
          className="rounded-xl border border-[var(--color-border)] px-4 py-3 text-sm font-semibold"
        >
          Holatni yangilash
        </button>
      ) : null}

      <ReturnToApp />
    </div>
  );
}

function ReturnToApp() {
  const app = getWebApp();

  // Telegram ichida ochilgan bo'lsa — Mini App'ni yopamiz, u qayta
  // ochilganda dashboard yangi ma'lumot bilan yuklanadi (§39).
  if (app) {
    return (
      <button
        type="button"
        onClick={() => app.close()}
        className="rounded-xl bg-[var(--color-accent)] px-4 py-3 text-sm font-bold text-[var(--color-accent-text)]"
      >
        Ilovaga qaytish
      </button>
    );
  }
  return (
    <p className="text-center text-xs text-[var(--color-muted)]">
      Bu oynani yopishingiz mumkin.
    </p>
  );
}
