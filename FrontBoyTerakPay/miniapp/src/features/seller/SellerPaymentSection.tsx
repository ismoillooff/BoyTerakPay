/**
 * Sotuvchining online to'lov bo'limi (§37, §38).
 *
 * Oqim:
 *   summa tanlash → provayder tanlash → backend Payment yaratadi
 *   → provayder checkout ochiladi → qaytish → natija sahifasi
 *
 * QAT'IY QOIDA: bu komponent hech qachon to'lovni PAID deb ko'rsatmaydi.
 * U faqat kutilayotgan to'lov yaratadi va provayderga yo'naltiradi;
 * tasdiq faqat provayder callback'idan keladi (F-9).
 */

import { useState } from "react";

import clickIcon from "@/assets/seller/payments/click_icon.png";
import paymeLogoUser from "@/assets/seller/payments/payme_logo_user.png";
import safeCardImg from "@/assets/seller/payments/safe_payment_card.png";
import type { PaymentProvider, ProvidersInfo } from "@/features/payments/api";
import { paymentsApi } from "@/features/payments/api";
import { ApiError } from "@/shared/api/client";
import { formatUzs } from "@/shared/lib/money";
import { useResource } from "@/shared/lib/useResource";
import { haptic, openCheckout } from "@/shared/telegram/webapp";
import { Icon, type IconName } from "@/shared/ui/icons";
import { BlockSkeleton } from "@/shared/ui/states";

interface DashboardDebt {
  total_due_tiyin: number;
  today_due_tiyin: number;
  previous_debt_tiyin: number;
}

interface DashboardResponse {
  has_active_shop: boolean;
  selected_contract?: string;
  debt: DashboardDebt | null;
  today: { amount_tiyin: number; status: string; has_charge: boolean } | null;
}

type AmountChoice = "today" | "total" | "custom";

export function SellerPaymentSection({
  contract,
  initialProvider,
  onClose,
}: {
  contract?: string;
  initialProvider?: PaymentProvider | null;
  onClose?: () => void;
} = {}) {
  const dashboard = useResource<DashboardResponse>(
    contract ? `/seller/dashboard/?contract=${contract}` : "/seller/dashboard/",
  );
  const providers = useResource<ProvidersInfo>("/seller/payments/providers/");

  const debt = dashboard.data?.debt ?? null;
  const todayDue = debt?.today_due_tiyin ?? 0;
  const totalDue = debt?.total_due_tiyin ?? 0;

  const [choice, setChoice] = useState<AmountChoice>(
    todayDue > 0 ? "today" : totalDue > 0 ? "total" : "custom",
  );
  const [customSoum, setCustomSoum] = useState("");
  const [busy, setBusy] = useState<PaymentProvider | null>(null);
  const [error, setError] = useState<string | null>(null);

  const amountTiyin =
    choice === "today"
      ? todayDue
      : choice === "total"
        ? totalDue
        : soumToTiyin(customSoum);

  const info = providers.data;
  const belowMin = Boolean(info && amountTiyin > 0 && amountTiyin < info.min_amount_tiyin);
  const aboveMax = Boolean(info && amountTiyin > info.max_amount_tiyin);
  const canPay = amountTiyin > 0 && !belowMin && !aboveMax;

  // Foydalanuvchi Bosh sahifada aynan bitta provayderni (Payme yoki Click) tanlagan bo'lsa,
  // modalda faqat o'sha bitta to'lov tugmasi ko'rsatiladi!
  const availableProviders = (info?.providers ?? []).filter((p) => {
    if (!initialProvider) return true;
    return p === initialProvider;
  });

  const pay = async (provider: PaymentProvider) => {
    haptic("light");
    setBusy(provider);
    setError(null);
    try {
      const payment = await paymentsApi.create({
        amount_tiyin: amountTiyin,
        provider,
        contract: contract ?? dashboard.data?.selected_contract,
      });
      if (!payment.checkout_url) {
        throw new Error("Checkout havolasi kelmadi.");
      }
      openCheckout(payment.checkout_url);
    } catch (cause) {
      haptic("error");
      setError(
        cause instanceof ApiError
          ? cause.message
          : "To'lovni boshlab bo'lmadi. Qaytadan urinib ko'ring.",
      );
    } finally {
      setBusy(null);
    }
  };

  if (dashboard.loading || providers.loading) {
    return (
      <div className="space-y-3 py-2">
        <BlockSkeleton height={88} />
        <BlockSkeleton height={52} />
        <BlockSkeleton height={52} />
        <BlockSkeleton height={50} />
      </div>
    );
  }

  if (info && !info.online_available) {
    return (
      <div className="payment-modal-empty-state">
        <span className="payment-modal-empty-icon">
          <Icon name="alert-circle" size={24} />
        </span>
        <strong>Online to'lov hozircha ulanmagan</strong>
        <p>To'lovni bozordagi pattachiga naqd topshirishingiz mumkin.</p>
        {onClose ? (
          <button type="button" className="payment-modal-close-btn" onClick={onClose}>
            Yopish
          </button>
        ) : null}
      </div>
    );
  }

  return (
    <div className="payment-modal-wrap">
      {/* 1. Header Banner with Amount and 3D Art */}
      <div className="payment-modal-hero">
        <div className="payment-modal-hero-content">
          <div className="payment-modal-provider-badge">
            {initialProvider === "PAYME" ? (
              <>
                <img src={paymeLogoUser} alt="Payme" className="payment-modal-badge-logo" />
                <span>Onlayn to'lov</span>
              </>
            ) : initialProvider === "CLICK" ? (
              <>
                <img src={clickIcon} alt="Click" className="payment-modal-badge-icon" />
                <span>Click to'lov</span>
              </>
            ) : (
              <>
                <Icon name="shield" size={13} />
                <span>Xavfsiz to'lov</span>
              </>
            )}
          </div>
          <span className="payment-modal-hero-eyebrow">To'lanadigan summa</span>
          <strong className="payment-modal-hero-amount">
            {formatUzs(amountTiyin, { withCurrency: false })}
            <small> so'm</small>
          </strong>
        </div>

        <img
          src={safeCardImg}
          alt=""
          className="payment-modal-hero-art"
          aria-hidden="true"
        />
      </div>

      {/* 2. Amount Selector Cards */}
      <div className="payment-modal-section-heading">
        <span>To'lov summasi</span>
      </div>

      <div className="payment-modal-options" role="radiogroup" aria-label="To'lov summasi">
        <AmountCard
          selected={choice === "today"}
          onSelect={() => {
            haptic("light");
            setChoice("today");
          }}
          icon="calendar"
          tone="green"
          label="Bugungi ijara"
          subtitle="Kunlik belgilangan to'lov"
          value={formatUzs(todayDue)}
          disabled={todayDue <= 0}
        />

        {totalDue > todayDue || todayDue <= 0 ? (
          <AmountCard
            selected={choice === "total"}
            onSelect={() => {
              haptic("light");
              setChoice("total");
            }}
            icon="wallet"
            tone="blue"
            label="Jami qarz"
            subtitle="Barcha hisoblangan qarzlar"
            value={formatUzs(totalDue)}
            disabled={totalDue <= 0}
          />
        ) : null}

        <AmountCard
          selected={choice === "custom"}
          onSelect={() => {
            haptic("light");
            setChoice("custom");
          }}
          icon="plus"
          tone="gray"
          label="Boshqa summa"
          subtitle="O'zingiz xohlagan miqdor"
          value=""
        />

        {choice === "custom" ? (
          <div className="payment-modal-custom-field">
            <input
              inputMode="numeric"
              value={customSoum}
              onChange={(event) =>
                setCustomSoum(event.target.value.replace(/[^\d]/g, ""))
              }
              placeholder="Masalan: 50 000"
              className="payment-modal-custom-input"
              autoFocus
            />
            <span className="payment-modal-custom-suffix">so'm</span>
          </div>
        ) : null}
      </div>

      {belowMin && info ? (
        <p className="payment-modal-limits-warning" role="alert">
          <Icon name="alert-triangle" size={14} />
          <span>Eng kam to'lov summasi {formatUzs(info.min_amount_tiyin)}.</span>
        </p>
      ) : null}
      {aboveMax && info ? (
        <p className="payment-modal-limits-warning" role="alert">
          <Icon name="alert-triangle" size={14} />
          <span>Eng ko'p to'lov summasi {formatUzs(info.max_amount_tiyin)}.</span>
        </p>
      ) : null}

      {/* 3. Action Buttons (ONLY the selected provider button!) */}
      <div className="payment-modal-actions">
        {initialProvider === "PAYME" ? (
          <button
            type="button"
            className="payment-modal-pay-btn payme"
            disabled={!canPay || Boolean(busy)}
            onClick={() => pay("PAYME")}
          >
            {busy === "PAYME" ? (
              <>
                <span className="payment-modal-spinner" />
                <span>Ochilmoqda…</span>
              </>
            ) : (
              <>
                <img src={paymeLogoUser} alt="" className="payment-modal-btn-payme-logo" />
                <span>orqali to'lash</span>
                <Icon name="arrow-right" size={17} />
              </>
            )}
          </button>
        ) : initialProvider === "CLICK" ? (
          <button
            type="button"
            className="payment-modal-pay-btn click"
            disabled={!canPay || Boolean(busy)}
            onClick={() => pay("CLICK")}
          >
            {busy === "CLICK" ? (
              <>
                <span className="payment-modal-spinner" />
                <span>Ochilmoqda…</span>
              </>
            ) : (
              <>
                <img src={clickIcon} alt="" className="payment-modal-btn-click-icon" />
                <span>Click orqali to'lash</span>
                <Icon name="arrow-right" size={17} />
              </>
            )}
          </button>
        ) : (
          /* Agar Bosh sahifadan provayder tanlanmagan bo'lsa, ikkala provayder tugmasi ko'rsatiladi */
          <div className="space-y-2">
            {availableProviders.map((provider) => {
              if (provider === "PAYME") {
                return (
                  <button
                    key="PAYME"
                    type="button"
                    className="payment-modal-pay-btn payme"
                    disabled={!canPay || Boolean(busy)}
                    onClick={() => pay("PAYME")}
                  >
                    {busy === "PAYME" ? (
                      <>
                        <span className="payment-modal-spinner" />
                        <span>Ochilmoqda…</span>
                      </>
                    ) : (
                      <>
                        <img src={paymeLogoUser} alt="" className="payment-modal-btn-payme-logo" />
                        <span>orqali to'lash</span>
                        <Icon name="arrow-right" size={17} />
                      </>
                    )}
                  </button>
                );
              }
              if (provider === "CLICK") {
                return (
                  <button
                    key="CLICK"
                    type="button"
                    className="payment-modal-pay-btn click"
                    disabled={!canPay || Boolean(busy)}
                    onClick={() => pay("CLICK")}
                  >
                    {busy === "CLICK" ? (
                      <>
                        <span className="payment-modal-spinner" />
                        <span>Ochilmoqda…</span>
                      </>
                    ) : (
                      <>
                        <img src={clickIcon} alt="" className="payment-modal-btn-click-icon" />
                        <span>Click orqali to'lash</span>
                        <Icon name="arrow-right" size={17} />
                      </>
                    )}
                  </button>
                );
              }
              return null;
            })}
          </div>
        )}

        {error ? (
          <p className="payment-modal-error-msg" role="alert">
            <Icon name="alert-circle" size={14} />
            <span>{error}</span>
          </p>
        ) : null}

        {/* 4. Trust and Security Badge */}
        <div className="payment-modal-trust-note">
          <Icon name="lock" size={13} />
          <span>
            To'lov rasmiy to'lov tizimi sahifasida amalga oshiriladi. Karta ma'lumotlaringiz xavfsiz himoyalangan.
          </span>
        </div>

        {/* 5. Clean Close Button */}
        {onClose ? (
          <button
            type="button"
            className="payment-modal-close-btn"
            onClick={onClose}
          >
            Yopish
          </button>
        ) : null}
      </div>
    </div>
  );
}

function AmountCard({
  selected,
  onSelect,
  icon,
  tone,
  label,
  subtitle,
  value,
  disabled,
}: {
  selected: boolean;
  onSelect: () => void;
  icon: IconName;
  tone: "green" | "blue" | "gray";
  label: string;
  subtitle: string;
  value: string;
  disabled?: boolean;
}) {
  return (
    <button
      type="button"
      role="radio"
      aria-checked={selected}
      disabled={disabled}
      onClick={onSelect}
      className={`payment-modal-option-card ${selected ? "is-selected" : ""}`}
    >
      <div className="payment-modal-option-left">
        <span className={`payment-modal-option-icon ${tone}`}>
          <Icon name={icon} size={17} />
        </span>
        <div className="payment-modal-option-copy">
          <strong>{label}</strong>
          <small>{disabled ? "Qarz yo'q" : subtitle}</small>
        </div>
      </div>

      <div className="payment-modal-option-right">
        {value && !disabled ? (
          <span className="payment-modal-option-value">{value}</span>
        ) : null}
        <span className="payment-modal-radio" aria-hidden="true">
          {selected ? <span className="payment-modal-radio-dot" /> : null}
        </span>
      </div>
    </button>
  );
}

/**
 * So'm satrini tiyinga aylantiradi.
 *
 * Faqat butun son arifmetikasi — `parseFloat` yaxlitlash siljishini
 * keltirib chiqarardi. Server baribir qayta tekshiradi.
 */
function soumToTiyin(raw: string): number {
  const digits = raw.replace(/[^\d]/g, "");
  if (!digits) return 0;
  return Number(digits) * 100;
}
