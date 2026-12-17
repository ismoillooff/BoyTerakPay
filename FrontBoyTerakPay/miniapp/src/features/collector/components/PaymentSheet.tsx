/**
 * To'lov qabul qilish oqimi (14–17-bo'limlar).
 *
 * Bosqichlar: summa → usul → (QR yoki naqd tasdig'i).
 *
 * Qat'iy qoidalar:
 *   * summani SERVER hal qiladi — «bugungi» yoki «jami» tanlansa,
 *     mijoz yuborgan raqam emas, backend hisobi ishlatiladi;
 *   * naqd tasdig'i ikki bosqichli — tasodifan bosilgan tugma pulni
 *     qabul qilingan deb yozib qo'ymasligi kerak (17-bo'lim);
 *   * server javobi kelmaguncha hech narsa «bajarildi» deb ko'rsatilmaydi
 *     (47-bo'lim).
 */

import { useEffect, useMemo, useState } from "react";

import { collectorApi } from "@/features/collector/api";
import { useCollector } from "@/features/collector/CollectorContext";
import {
  AmountField,
  somToTiyin,
  tiyinToSomText,
} from "@/features/collector/components/AmountField";
import { QrPaymentView } from "@/features/collector/components/QrPaymentView";
import { Callout } from "@/features/collector/components/ui";
import type { QrSession, ShopRow } from "@/features/collector/types";
import { newIdempotencyKey } from "@/shared/lib/idempotency";
import { useAction } from "@/shared/lib/useResource";
import { formatUzs } from "@/shared/lib/money";
import { haptic } from "@/shared/telegram/webapp";
import { Button } from "@/shared/ui/primitives";
import { Sheet } from "@/shared/ui/sheet";
import { InlineError } from "@/shared/ui/states";
import { Icon } from "@/shared/ui/icons";

type Preset = "today" | "total" | "custom";
type Step = "amount" | "cash-confirm" | "cash-done" | "qr";

export function PaymentSheet({
  shop,
  open,
  onClose,
  onPaid,
  method = null,
}: {
  shop: ShopRow | null;
  open: boolean;
  onClose: () => void;
  /** Muvaffaqiyatli to'lovdan keyin ro'yxatni yangilash uchun. */
  onPaid: () => void;
  /**
   * Oldindan tanlangan usul.
   *
   * Savdo joyi kartasida pattachi «QR» yoki «Naqd» ni bevosita bosadi —
   * shunda oyna faqat summa so'raydi va ikkinchi marta usul tanlashni
   * talab qilmaydi (16-bo'lim).
   */
  method?: "qr" | "cash" | null;
}) {
  const [step, setStep] = useState<Step>("amount");
  const [preset, setPreset] = useState<Preset>("total");
  const [custom, setCustom] = useState("");
  const [session, setSession] = useState<QrSession | null>(null);
  const [receipt, setReceipt] = useState<{ amount_tiyin: number } | null>(null);

  // Idempotentlik kaliti amal boshlanganda BIR MARTA yaratiladi va
  // qayta urinishlarda o'zgarmaydi (48-bo'lim).
  const [key, setKey] = useState(() => newIdempotencyKey("pay"));
  const { onlineAvailable } = useCollector();

  useEffect(() => {
    if (!open) return;
    setStep("amount");
    setPreset(shop && shop.today_due_tiyin > 0 ? "today" : "total");
    setCustom("");
    setSession(null);
    setReceipt(null);
    setKey(newIdempotencyKey("pay"));
  }, [open, shop]);

  const amountTiyin = useMemo(() => {
    if (!shop) return 0;
    if (preset === "today") return shop.today_due_tiyin;
    if (preset === "total") return shop.total_due_tiyin;
    return somToTiyin(custom);
  }, [shop, preset, custom]);

  const cash = useAction(async () => {
    if (!shop) return null;
    const result = await collectorApi.takeCash({
      market_place: shop.market_place_public_id,
      amount_tiyin: amountTiyin,
      preset,
      idempotency_key: key,
    });
    haptic("success");
    setReceipt({ amount_tiyin: result.amount_tiyin });
    setStep("cash-done");
    onPaid();
    return result;
  });

  const qr = useAction(async () => {
    if (!shop) return null;
    const result = await collectorApi.createQr({
      market_place: shop.market_place_public_id,
      amount_tiyin: amountTiyin,
      preset,
      idempotency_key: key,
    });
    setSession(result);
    setStep("qr");
    return result;
  });

  if (!shop) return null;

  const invalid =
    amountTiyin <= 0 || amountTiyin > shop.total_due_tiyin;

  // --- QR ekrani o'z sarlavhasi va yopish mantiqi bilan ishlaydi
  if (step === "qr" && session) {
    return (
      <Sheet
        open={open}
        onClose={onClose}
        title={shop.market_place_code}
        subtitle={shop.tenant_name ?? undefined}
        dismissable
      >
        <QrPaymentView
          session={session}
          onFinished={() => {
            onPaid();
          }}
          onClose={onClose}
        />
      </Sheet>
    );
  }

  if (step === "cash-done" && receipt) {
    return (
      <Sheet open={open} onClose={onClose} title="Naqd qabul qilindi">
        <div className="py-4 text-center">
          <div className="col-result-mark success" aria-hidden="true">
            <Icon name="check" size={32} />
          </div>
          <strong className="col-card-amount" style={{ marginTop: 0 }}>
            {formatUzs(receipt.amount_tiyin, { withCurrency: false })}
            <small> so'm</small>
          </strong>
          <p className="mt-1 text-[13px] text-[var(--color-muted)]">
            {shop.market_place_code} · {shop.tenant_name}
          </p>
          <div className="mt-4 text-left">
            <Callout tone="info" icon="cash">
              Bu summa endi sizning qo'lingizdagi naqd hisobiga qo'shildi.
              Kun oxirida uni kassaga topshirasiz.
            </Callout>
          </div>
        </div>
        <div className="pb-2">
          <Button onClick={onClose}>Yopish</Button>
        </div>
      </Sheet>
    );
  }

  if (step === "cash-confirm") {
    return (
      <Sheet
        open={open}
        onClose={() => setStep("amount")}
        title="Naqd qabul qilish"
        subtitle={`${shop.market_place_code} · ${shop.tenant_name}`}
        dismissable={!cash.pending}
        footer={
          <>
            {cash.error ? (
              <InlineError
                message={cash.error.message}
                requestId={cash.error.requestId}
              />
            ) : null}
            <Button
              variant="success"
              loading={cash.pending}
              onClick={() => void cash.run()}
            >
              Qabul qildim
            </Button>
            <Button
              variant="ghost"
              disabled={cash.pending}
              onClick={() => setStep("amount")}
            >
              Bekor qilish
            </Button>
          </>
        }
      >
        <div className="py-2 text-center">
          <strong className="col-card-amount" style={{ marginTop: 0, fontSize: "clamp(28px, 9vw, 36px)" }}>
            {formatUzs(amountTiyin, { withCurrency: false })}
            <small> so'm</small>
          </strong>
          <p className="mt-4 text-[15px] font-medium">
            Naqd pulni haqiqatan qabul qilganingizni tasdiqlaysizmi?
          </p>
          <p className="mt-2 text-[13px] text-[var(--color-muted)]">
            Tasdiqlangandan keyin bu summa sizning javobgarligingizdagi
            naqd pulga aylanadi.
          </p>
        </div>
      </Sheet>
    );
  }

  return (
    <Sheet
      open={open}
      onClose={onClose}
      title="To'lov olish"
      subtitle={`${shop.market_place_code} · ${shop.tenant_name}`}
      footer={
        <>
          {qr.error ? (
            <InlineError message={qr.error.message} requestId={qr.error.requestId} />
          ) : null}
          {method === "qr" ? (
            <Button
              disabled={invalid || !onlineAvailable}
              loading={qr.pending}
              onClick={() => void qr.run()}
            >
              QR yaratish
            </Button>
          ) : method === "cash" ? (
            <Button
              disabled={invalid}
              onClick={() => {
                haptic("medium");
                setStep("cash-confirm");
              }}
            >
              Naqdni qabul qilish
            </Button>
          ) : (
            <div className="grid grid-cols-2 gap-2">
              <Button
                variant="secondary"
                disabled={invalid || !onlineAvailable}
                loading={qr.pending}
                onClick={() => void qr.run()}
              >
                QR
              </Button>
              <Button
                disabled={invalid}
                onClick={() => {
                  haptic("medium");
                  setStep("cash-confirm");
                }}
              >
                Naqd
              </Button>
            </div>
          )}
          {!onlineAvailable && method !== "cash" ? (
            <p className="text-center text-[12px] text-[var(--color-muted)]">
              Online to'lov hozircha ulanmagan — naqd qabul qiling.
            </p>
          ) : null}
        </>
      }
    >
      <div className="space-y-2.5 pb-2">
        <PresetOption
          selected={preset === "today"}
          disabled={shop.today_due_tiyin <= 0}
          label="Bugungi to'lov"
          amount={shop.today_due_tiyin}
          onSelect={() => setPreset("today")}
        />
        <PresetOption
          selected={preset === "total"}
          label="Jami qarz"
          hint={
            shop.previous_debt_tiyin > 0
              ? `Oldingi qarz: ${formatUzs(shop.previous_debt_tiyin)}`
              : undefined
          }
          amount={shop.total_due_tiyin}
          onSelect={() => setPreset("total")}
        />
        <PresetOption
          selected={preset === "custom"}
          label="Boshqa summa"
          onSelect={() => {
            setPreset("custom");
            if (!custom) setCustom(tiyinToSomText(shop.today_due_tiyin));
          }}
        />

        {preset === "custom" ? (
          <AmountField
            value={custom}
            onChange={setCustom}
            max={shop.total_due_tiyin}
            autoFocus
          />
        ) : null}
      </div>
    </Sheet>
  );
}

function PresetOption({
  selected,
  disabled = false,
  label,
  hint,
  amount,
  onSelect,
}: {
  selected: boolean;
  disabled?: boolean;
  label: string;
  hint?: string;
  amount?: number;
  onSelect: () => void;
}) {
  return (
    <button
      type="button"
      disabled={disabled}
      onClick={onSelect}
      aria-pressed={selected}
      className="col-option disabled:opacity-45"
      style={{ minHeight: 60 }}
    >
      <span className="flex min-w-0 items-center gap-3">
        <span className="col-option-mark" aria-hidden="true">
          {selected ? <Icon name="check" size={13} /> : null}
        </span>
        <span className="min-w-0">
          <span className="block text-[15px] font-semibold">{label}</span>
          {hint ? (
            <span className="block text-[12px] text-[var(--color-muted)]" style={{ overflowWrap: "anywhere" }}>
              {hint}
            </span>
          ) : null}
        </span>
      </span>
      {amount !== undefined ? (
        <span className="shrink-0 text-[16px] font-extrabold tabular-nums">{formatUzs(amount)}</span>
      ) : null}
    </button>
  );
}
