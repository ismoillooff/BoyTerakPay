/**
 * QR to'lov ekrani (15, 16-bo'limlar).
 *
 * ENG MUHIM QOIDA (F-9): frontend to'lovni O'ZI tasdiqlangan deb
 * hisoblamaydi. Ekran serverdan sessiya holatini so'rab turadi va faqat
 * `PAID` javobi kelganda muvaffaqiyat ko'rsatiladi. Brauzer redirect'i,
 * provayder ilovasidan qaytish yoki taymer tugashi tasdiq EMAS.
 *
 * Hisoblagich ham serverdagi `expires_at` dan hisoblanadi — mahalliy
 * taymer telefon soati noto'g'ri bo'lsa yolg'on ko'rsatardi.
 */

import { useEffect, useMemo, useState } from "react";

import { collectorApi } from "@/features/collector/api";
import { QrCanvas } from "@/features/collector/components/QrCanvas";
import type { QrSession } from "@/features/collector/types";
import { formatCountdown, formatTime } from "@/shared/lib/format";
import { useAction, useResource } from "@/shared/lib/useResource";
import { haptic } from "@/shared/telegram/webapp";
import { Button } from "@/shared/ui/primitives";
import { InlineError } from "@/shared/ui/states";
import { formatUzs } from "@/shared/lib/money";
import { Icon } from "@/shared/ui/icons";

const POLL_MS = 3000;

export function QrPaymentView({
  session,
  onFinished,
  onClose,
}: {
  session: QrSession;
  onFinished: () => void;
  onClose: () => void;
}) {
  // Sessiya holati serverdan so'ralib turadi. `session` — dastlabki javob;
  // keyingi haqiqat manbai shu so'rov.
  const polled = useResource<QrSession>(
    `/collector/payment-sessions/${session.public_id}/`,
    { pollMs: POLL_MS },
  );
  const current = polled.data ?? session;
  const paid = current.status === "PAID";

  const cancel = useAction(async () => {
    const result = await collectorApi.cancelQr(session.public_id);
    onClose();
    return result;
  });

  useEffect(() => {
    if (paid) haptic("success");
  }, [paid]);

  if (paid) {
    return (
      <div className="pb-2">
        <div className="py-4 text-center">
          <div className="col-result-mark success" aria-hidden="true">
            <Icon name="check" size={32} />
          </div>
          <p className="text-[15px] font-bold text-[var(--color-paid)]">
            To'lov muvaffaqiyatli
          </p>
          <strong className="col-card-amount" style={{ marginTop: 4, fontSize: "clamp(28px, 9vw, 36px)" }}>
            {formatUzs(current.amount_tiyin, { withCurrency: false })}
            <small> so'm</small>
          </strong>
          <p className="mt-1 text-[13px] text-[var(--color-muted)]">
            {current.market_place_code} · {current.tenant_name}
          </p>
          <p className="mt-3 text-[12px] text-[var(--color-muted)]">
            {current.payment?.provider ? `${current.payment.provider} · ` : ""}
            {current.paid_at ? formatTime(current.paid_at) : ""}
          </p>
        </div>

        <div className="space-y-2">
          <Button
            onClick={() => {
              onFinished();
              onClose();
            }}
          >
            Yopish
          </Button>
        </div>
      </div>
    );
  }

  if (current.status !== "PENDING") {
    return (
      <div className="pb-2">
        <div className="py-6 text-center">
          <div className="col-result-mark muted" aria-hidden="true">
            <Icon name="clock" size={30} />
          </div>
          <p className="mt-2 text-[15px] font-semibold">
            {current.status === "EXPIRED"
              ? "QR muddati tugadi"
              : "QR bekor qilindi"}
          </p>
          <p className="mt-1.5 text-[13px] text-[var(--color-muted)]">
            To'lov amalga oshmadi. Yangi QR yarating yoki naqd qabul qiling.
          </p>
        </div>
        <Button onClick={onClose}>Yopish</Button>
      </div>
    );
  }

  return (
    <div className="pb-2">
      <div className="flex flex-col items-center py-2">
        <strong className="col-card-amount mb-3" style={{ marginTop: 0 }}>
          {formatUzs(current.amount_tiyin, { withCurrency: false })}
          <small> so'm</small>
        </strong>
        <QrCanvas value={current.qr_url ?? session.qr_url ?? ""} />

        <Countdown expiresAt={current.expires_at} initial={current.seconds_left} />

        <p className="mt-1 text-[13px] font-medium text-[var(--color-pending)]">
          {current.opened ? "Sotuvchi QR ni ochdi" : "To'lov kutilmoqda"}
        </p>
        <p className="mt-2 px-2 text-center text-[12px] text-[var(--color-muted)]">
          To'lov provayder tomonidan tasdiqlanganda bu ekran o'zi
          yangilanadi. Ekranni yopmang.
        </p>
      </div>

      {cancel.error ? (
        <InlineError message={cancel.error.message} requestId={cancel.error.requestId} />
      ) : null}

      <div className="mt-3 space-y-2">
        <Button
          variant="ghost"
          loading={cancel.pending}
          onClick={() => void cancel.run()}
        >
          QR ni bekor qilish
        </Button>
      </div>
    </div>
  );
}

/**
 * Hisoblagich.
 *
 * Boshlang'ich qiymat SERVERDAN (`seconds_left`), keyin har soniyada
 * kamayadi. Server javobi kelganda qiymat qayta moslashtiriladi, ya'ni
 * telefon soati bilan server soati farq qilsa ham ekran to'g'ri qoladi.
 */
function Countdown({ expiresAt, initial }: { expiresAt: string; initial: number }) {
  const target = useMemo(() => new Date(expiresAt).getTime(), [expiresAt]);
  const [left, setLeft] = useState(initial);

  useEffect(() => {
    setLeft(initial);
  }, [initial, expiresAt]);

  useEffect(() => {
    const timer = window.setInterval(() => {
      setLeft((current) => {
        // Server bilan sinxron qolish uchun qolgan vaqt mahalliy soatdan
        // ham hisoblanadi va kichigi olinadi.
        const local = Math.max(Math.round((target - Date.now()) / 1000), 0);
        return Math.min(current - 1, local);
      });
    }, 1000);
    return () => window.clearInterval(timer);
  }, [target]);

  const safe = Math.max(left, 0);
  const urgent = safe <= 60;

  return (
    <p
      className={`mt-4 text-[22px] font-bold tabular-nums ${
        urgent ? "text-[var(--color-unpaid)]" : "text-[var(--color-text)]"
      }`}
      aria-live="polite"
    >
      {formatCountdown(safe)}
    </p>
  );
}
