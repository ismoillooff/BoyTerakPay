import { useEffect, useRef, useState } from "react";
import { Link } from "react-router-dom";

import heroWallet from "@/assets/seller/payments/seller-payments-hero-wallet.png";
import clickLogo from "@/assets/seller/payments/seller-payments-click-logo.png";
import paymeLogo from "@/assets/seller/payments/seller-payments-payme-logo.png";
import type { PaymentProvider, ProvidersInfo } from "@/features/payments/api";
import { paymentsApi } from "@/features/payments/api";
import { paths } from "@/features/seller/api";
import { SellerBrandHeader } from "@/features/seller/components/SellerBrandHeader";
import { Page } from "@/features/seller/components/SellerShell";
import "@/features/seller/home/tokens.css";
import { useSeller } from "@/features/seller/SellerContext";
import { useCashRequests } from "@/features/seller/useCashRequests";
import type { SellerDashboard, SellerDebt } from "@/features/seller/types";
import { ApiError } from "@/shared/api/client";
import { formatUzs } from "@/shared/lib/money";
import { useResource } from "@/shared/lib/useResource";
import { haptic, openCheckout } from "@/shared/telegram/webapp";
import { Icon, type IconName } from "@/shared/ui/icons";
import { BlockSkeleton, EmptyState, RetryState } from "@/shared/ui/states";

type AmountChoice = "today" | "debt" | "total" | "custom";

const EMPTY_DEBT: SellerDebt = {
  today_due_tiyin: 0,
  previous_debt_tiyin: 0,
  total_due_tiyin: 0,
  available_credit_tiyin: 0,
  unpaid_charge_count: 0,
  oldest_unpaid_date: null,
  overdue_days: 0,
};

const AMOUNT_OPTIONS: {
  choice: Exclude<AmountChoice, "custom">;
  label: string;
  description: string;
  key: keyof Pick<SellerDebt, "today_due_tiyin" | "previous_debt_tiyin" | "total_due_tiyin">;
  icon: IconName;
  tone: "green" | "coral" | "blue";
}[] = [
  {
    choice: "today",
    label: "Bugungi ijara",
    description: "Kunlik belgilangan to'lov",
    key: "today_due_tiyin",
    icon: "calendar",
    tone: "green",
  },
  {
    choice: "debt",
    label: "Jami qarz",
    description: "Oldingi kunlardagi qarz",
    key: "previous_debt_tiyin",
    icon: "alert-circle",
    tone: "coral",
  },
  {
    choice: "total",
    label: "Barchasini to'lash",
    description: "Bugungi ijara + eski qarz",
    key: "total_due_tiyin",
    icon: "wallet",
    tone: "blue",
  },
];

const PROVIDER_VISUAL: Record<
  PaymentProvider,
  {
    label: string;
    subtitle: string;
    logo?: string;
    logoClass: string;
    tone: "payme" | "click" | "mock";
  }
> = {
  PAYME: {
    label: "Payme",
    subtitle: "Onlayn to'lov",
    logo: paymeLogo,
    logoClass: "payme",
    tone: "payme",
  },
  CLICK: {
    label: "Click",
    subtitle: "Onlayn to'lov",
    logo: clickLogo,
    logoClass: "click",
    tone: "click",
  },
  MOCK: {
    label: "Test provayder",
    subtitle: "Sinov to'lovi",
    logoClass: "mock",
    tone: "mock",
  },
};

const OTHER_SECTIONS: {
  to: string;
  icon: IconName;
  title: string;
  getHint: (debt: SellerDebt) => string;
  tone: "coral" | "green" | "blue" | "orange";
}[] = [
  {
    to: "/seller/payments/debt",
    icon: "alert-circle",
    title: "Qarz tafsiloti",
    getHint: (debt) =>
      debt.unpaid_charge_count > 0
        ? `${debt.unpaid_charge_count} ta to'lanmagan kun`
        : "To'lanmagan kun yo'q",
    tone: "coral",
  },
  {
    to: "/seller/payments/calendar",
    icon: "calendar",
    title: "To'lov kalendari",
    getHint: () => "Oy bo'yicha ko'rinish",
    tone: "blue",
  },
  {
    to: "/seller/payments/history",
    icon: "receipt",
    title: "Cheklar va to'lovlar tarixi",
    getHint: () => "Online va naqd to'lovlar",
    tone: "green",
  },
  {
    to: "/seller/payments/cash-declarations",
    icon: "cash",
    title: "Naqd so'rovlarim",
    getHint: () => "Pattachi tasdig'i holati",
    tone: "orange",
  },
];

function amountFor(choice: AmountChoice, debt: SellerDebt, customSoum: string) {
  if (choice === "today") return debt.today_due_tiyin;
  if (choice === "debt") return debt.previous_debt_tiyin;
  if (choice === "total") return debt.total_due_tiyin;
  return soumToTiyin(customSoum);
}

function selectedCopy(choice: AmountChoice) {
  if (choice === "today") return "Bugungi ijara uchun";
  if (choice === "debt") return "Jami qarz uchun";
  if (choice === "total") return "Barchasini to'lash";
  return "Boshqa summa";
}

/* =====================================================================
   MAIN PAGE
   ===================================================================== */

export function SellerPaymentsPage() {
  const { contract, setUnread } = useSeller();
  const dashboard = useResource<SellerDashboard>(paths.dashboard(contract));
  // Kutilayotgan «naqd berdim» — har ochilishda API'dan.
  const cash = useCashRequests(contract);
  const providers = useResource<ProvidersInfo>("/seller/payments/providers/");

  useEffect(() => {
    const value = dashboard.data?.unread_notifications;
    if (typeof value === "number") setUnread(value);
  }, [dashboard.data?.unread_notifications, setUnread]);

  const data = dashboard.data;
  const debt = data?.debt ?? EMPTY_DEBT;

  return (
    <Page
      title="To'lovlar"
      header={<SellerBrandHeader />}
    >
      {dashboard.loading && !data ? (
        <div className="seller-payments-theme payments-skeleton-wrap">
          <BlockSkeleton height={172} />
          <BlockSkeleton height={108} />
          <BlockSkeleton height={340} />
          <BlockSkeleton height={240} />
        </div>
      ) : dashboard.error ? (
        <RetryState
          description={dashboard.error.message}
          requestId={dashboard.error.requestId}
          code={dashboard.error.code}
          status={dashboard.error.status}
          onRetry={dashboard.reload}
        />
      ) : data && !data.has_active_shop ? (
        <section className="seller-payments-theme payments-empty-state">
          <EmptyState
            icon="store"
            title="Faol savdo joyi topilmadi."
            description="To'lov qilish uchun avval faol shartnoma kerak."
          />
        </section>
      ) : (
        <div className="seller-payments-theme">
          <PaymentsHero />
          <FinancialOverview debt={debt} />
          <PaymentPanel
            contract={contract ?? data?.selected_contract}
            debt={debt}
            providers={providers.data}
            providersLoading={providers.loading && !providers.data}
            providersError={providers.error}
            onRetryProviders={providers.reload}
          />
          <SafePaymentStrip />
          <OtherSections debt={debt} pendingCash={cash.pendingCount} />
        </div>
      )}
    </Page>
  );
}

/* =====================================================================
   HERO — premium composition with illustration + safety chip
   ===================================================================== */

function PaymentsHero() {
  return (
    <section className="payments-hero" aria-labelledby="payments-page-title">
      {/* Decorative leaf SVGs */}
      <svg className="payments-hero-leaf payments-hero-leaf--1" viewBox="0 0 32 32" fill="none" aria-hidden="true">
        <ellipse cx="12" cy="16" rx="10" ry="14" fill="rgba(255,255,255,.08)" transform="rotate(-22 12 16)" />
      </svg>
      <svg className="payments-hero-leaf payments-hero-leaf--2" viewBox="0 0 24 24" fill="none" aria-hidden="true">
        <ellipse cx="12" cy="12" rx="8" ry="10" fill="rgba(255,255,255,.06)" transform="rotate(18 12 12)" />
      </svg>

      <div className="payments-hero-copy">
        <h1 id="payments-page-title">To'lovlar</h1>
        <p>
          O'z vaqtida to'lov —{"\u00A0"}barqaror savdo!
        </p>

        {/* Safety chip */}
        <span className="payments-hero-chip" aria-label="Xavfsiz to'lov sahifasi">
          <span className="payments-hero-chip-icon">
            <Icon name="shield" size={13} />
          </span>
          <span className="payments-hero-chip-copy">
            <strong>Xavfsiz to'lov</strong>
            <span>Ma'lumotlaringiz himoyalangan</span>
          </span>
          <Icon name="chevron-right" size={14} />
        </span>
      </div>

      <img
        src={heroWallet}
        alt=""
        className="payments-hero-art"
        decoding="async"
      />
    </section>
  );
}

/* =====================================================================
   FINANCIAL OVERVIEW — three-column summary strip
   ===================================================================== */

function FinancialOverview({ debt }: { debt: SellerDebt }) {
  return (
    <section className="payments-overview" aria-label="Moliyaviy ko'rsatkichlar">
      <OverviewItem
        icon="calendar"
        label="Bugungi ijara"
        tone="green"
        value={debt.today_due_tiyin}
      />
      <OverviewItem
        icon="alert-circle"
        label="Jami qarz"
        tone={debt.previous_debt_tiyin > 0 ? "coral" : "muted"}
        value={debt.previous_debt_tiyin}
        showDot={debt.previous_debt_tiyin > 0}
      />
      <OverviewItem
        icon="wallet"
        label="Umumiy summa"
        tone="blue"
        value={debt.total_due_tiyin}
      />
    </section>
  );
}

function OverviewItem({
  icon,
  label,
  tone,
  value,
  showDot,
}: {
  icon: IconName;
  label: string;
  tone: "green" | "coral" | "blue" | "muted";
  value: number;
  showDot?: boolean;
}) {
  return (
    <div className="payments-overview-item">
      <span className={`payments-overview-icon ${tone}`}>
        <Icon name={icon} size={15} />
        {showDot ? <span className="payments-overview-dot" aria-hidden="true" /> : null}
      </span>
      <strong className={tone === "coral" ? "danger" : ""}>
        {formatUzs(value, { withCurrency: false })}
      </strong>
      <span>{label}</span>
    </div>
  );
}

/* =====================================================================
   PAYMENT PANEL — amount selector + providers
   ===================================================================== */

function PaymentPanel({
  contract,
  debt,
  providers,
  providersLoading,
  providersError,
  onRetryProviders,
}: {
  contract?: string;
  debt: SellerDebt;
  providers: ProvidersInfo | null;
  providersLoading: boolean;
  providersError: ApiError | null;
  onRetryProviders: () => void;
}) {
  const [choice, setChoice] = useState<AmountChoice>("total");
  const [customSoum, setCustomSoum] = useState("");
  const [busyProvider, setBusyProvider] = useState<PaymentProvider | null>(null);
  const [error, setError] = useState<string | null>(null);
  const customInputRef = useRef<HTMLInputElement>(null);

  useEffect(() => {
    if (choice !== "custom") return;
    window.requestAnimationFrame(() => {
      customInputRef.current?.scrollIntoView({ block: "center", behavior: "smooth" });
    });
  }, [choice]);

  const amountTiyin = amountFor(choice, debt, customSoum);
  const belowMin = Boolean(
    providers && amountTiyin > 0 && amountTiyin < providers.min_amount_tiyin,
  );
  const aboveMax = Boolean(providers && amountTiyin > providers.max_amount_tiyin);
  const hasOnlineProviders = Boolean(
    providers?.online_available && providers.providers.length > 0,
  );
  const canPay =
    hasOnlineProviders && amountTiyin > 0 && !belowMin && !aboveMax && !busyProvider;

  const pay = async (provider: PaymentProvider) => {
    if (!canPay) return;
    haptic("light");
    setBusyProvider(provider);
    setError(null);
    try {
      const payment = await paymentsApi.create({
        amount_tiyin: amountTiyin,
        provider,
        contract,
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
      setBusyProvider(null);
    }
  };

  return (
    <section className="payments-panel" aria-labelledby="payments-pay-title">
      {/* Amount selector heading */}
      <div className="payments-section-heading">
        <div className="payments-section-heading-left">
          <span className="payments-heading-icon">
            <Icon name="wallet" size={16} />
          </span>
          <div>
            <h2 id="payments-amount-title">To'lash summasi</h2>
            <p>Qancha to'lamoqchisiz?</p>
          </div>
        </div>
      </div>

      {/* Selected amount display */}
      <div className="payments-selected-amount" aria-live="polite">
        <div className="payments-selected-left">
          <span className="payments-selected-chip">
            <Icon name="shield" size={12} />
            <span>{selectedCopy(choice)}</span>
          </span>
          <span className="payments-selected-label">To'lanadigan summa</span>
        </div>
        <div className="payments-selected-right">
          <strong className="payments-selected-val">
            {formatUzs(amountTiyin, { withCurrency: false })}
            <small> so'm</small>
          </strong>
        </div>
      </div>

      {/* Amount choice options list */}
      <div className="payments-choice-grid" role="group" aria-label="To'lov summasini tanlash">
        {AMOUNT_OPTIONS.map((option) => {
          const value = debt[option.key];
          return (
            <AmountChoiceCard
              key={option.choice}
              selected={choice === option.choice}
              disabled={value <= 0}
              icon={option.icon}
              tone={option.tone}
              label={option.label}
              description={option.description}
              value={value}
              onSelect={() => setChoice(option.choice)}
            />
          );
        })}

        {/* Custom amount card in the same unified list */}
        <button
          type="button"
          className={`payments-choice-card payments-choice-card--custom ${choice === "custom" ? "is-selected" : ""}`}
          onClick={() => {
            haptic("light");
            setChoice("custom");
          }}
          aria-pressed={choice === "custom"}
        >
          <div className="payments-choice-left">
            <span className="payments-choice-icon gray">
              <Icon name="plus" size={15} />
            </span>
            <div className="payments-choice-copy">
              <span className="payments-choice-label">Boshqa summa kiritish</span>
              <small className="payments-choice-sub">O'zingiz xohlagan miqdor</small>
            </div>
          </div>
          <div className="payments-choice-right">
            {choice === "custom" && customSoum ? (
              <strong className="payments-choice-val">
                {formatUzs(soumToTiyin(customSoum), { withCurrency: false })} so'm
              </strong>
            ) : (
              <span className="payments-choice-custom-hint">Kiritish</span>
            )}
            <span className="payments-choice-radio" aria-hidden="true">
              {choice === "custom" ? <span className="payments-choice-radio-dot" /> : null}
            </span>
          </div>
        </button>
      </div>

      {choice === "custom" ? (
        <div className="payments-custom-field-wrap">
          <div className="payments-custom-input-box">
            <input
              ref={customInputRef}
              inputMode="numeric"
              placeholder="Masalan: 50 000"
              value={customSoum}
              onChange={(event) =>
                setCustomSoum(event.target.value.replace(/[^\d]/g, ""))
              }
              className="payments-custom-input"
              autoFocus
            />
            <span className="payments-custom-suffix">so'm</span>
          </div>
          <p className="payments-custom-note">Summa so'mda, faqat raqamlar bilan kiritiladi</p>
        </div>
      ) : null}

      {belowMin && providers ? (
        <p className="payments-limit-note" role="alert">
          Eng kam summa {formatUzs(providers.min_amount_tiyin)}.
        </p>
      ) : null}
      {aboveMax && providers ? (
        <p className="payments-limit-note" role="alert">
          Eng ko'p summa {formatUzs(providers.max_amount_tiyin)}.
        </p>
      ) : null}

      {/* Payment method section */}
      <div className="payments-method-block">
        <div className="payments-section-heading">
          <div className="payments-section-heading-left">
            <span className="payments-heading-icon payments-heading-icon--blue">
              <Icon name="card" size={16} />
            </span>
            <div>
              <h2 id="payments-pay-title">To'lov usuli</h2>
              <p>O'zingizga qulay usulni tanlang</p>
            </div>
          </div>
        </div>

        {providersLoading ? (
          <div className="payments-provider-skeleton">
            <BlockSkeleton height={74} />
            <BlockSkeleton height={74} />
          </div>
        ) : providersError ? (
          <div className="payments-provider-error">
            <p>{providersError.message}</p>
            <button type="button" onClick={onRetryProviders}>
              <Icon name="refresh" size={16} />
              Qayta urinish
            </button>
          </div>
        ) : providers && !providers.online_available ? (
          <p className="payments-provider-empty">
            Online to'lov hozircha ulanmagan. To'lovni pattachiga naqd
            topshirishingiz mumkin.
          </p>
        ) : providers && providers.providers.length > 0 ? (
          <div className="payments-provider-grid">
            {providers.providers.map((provider) => (
              <ProviderMethodCard
                key={provider}
                provider={provider}
                busy={busyProvider === provider}
                disabled={!canPay || Boolean(busyProvider)}
                onPay={() => void pay(provider)}
              />
            ))}
          </div>
        ) : (
          <p className="payments-provider-empty">
            Online to'lov hozircha ulanmagan. Naqd to'lovdan foydalaning.
          </p>
        )}
      </div>

      {error ? (
        <p className="payments-action-error" role="alert">
          {error}
        </p>
      ) : null}

      <SecurityNotice />
    </section>
  );
}

/* =====================================================================
   AMOUNT CHOICE CARD
   ===================================================================== */

function AmountChoiceCard({
  selected,
  disabled,
  icon,
  tone = "green",
  label,
  description,
  value,
  onSelect,
}: {
  selected: boolean;
  disabled: boolean;
  icon: IconName;
  tone?: "green" | "coral" | "blue" | "gray";
  label: string;
  description: string;
  value: number;
  onSelect: () => void;
}) {
  return (
    <button
      type="button"
      className={`payments-choice-card ${selected ? "is-selected" : ""} ${tone}`}
      aria-pressed={selected}
      disabled={disabled}
      onClick={() => {
        haptic("light");
        onSelect();
      }}
    >
      <div className="payments-choice-left">
        <span className={`payments-choice-icon ${tone}`}>
          <Icon name={icon} size={15} />
        </span>
        <div className="payments-choice-copy">
          <span className="payments-choice-label">{label}</span>
          <small className="payments-choice-sub">
            {disabled ? "To'lov yo'q" : description}
          </small>
        </div>
      </div>
      <div className="payments-choice-right">
        <strong className="payments-choice-val">
          {disabled ? "—" : formatUzs(value, { withCurrency: false }) + " so'm"}
        </strong>
        <span className="payments-choice-radio" aria-hidden="true">
          {selected ? <span className="payments-choice-radio-dot" /> : null}
        </span>
      </div>
    </button>
  );
}

/* =====================================================================
   PROVIDER METHOD CARD
   ===================================================================== */

function ProviderMethodCard({
  provider,
  busy,
  disabled,
  onPay,
}: {
  provider: PaymentProvider;
  busy: boolean;
  disabled: boolean;
  onPay: () => void;
}) {
  const visual = PROVIDER_VISUAL[provider];
  return (
    <button
      type="button"
      className={`payments-provider-card ${visual.tone}`}
      aria-label={`${visual.label} orqali to'lash`}
      disabled={disabled}
      onClick={onPay}
    >
      <span className={`payments-provider-logo-frame ${visual.logoClass}`}>
        {visual.logo ? (
          <img src={visual.logo} alt="" aria-hidden="true" decoding="async" />
        ) : (
          <Icon name="card" size={24} />
        )}
      </span>
      {busy ? (
        <span className="payments-provider-busy">
          <span className="payments-provider-spinner" />
          <small>Tayyorlanmoqda...</small>
        </span>
      ) : (
        <span className="payments-provider-arrow">
          <Icon name="arrow-right" size={17} />
        </span>
      )}
    </button>
  );
}

/* =====================================================================
   SECURITY NOTICE — compact coral notice
   ===================================================================== */

function SecurityNotice() {
  return (
    <p className="payments-security-note">
      <Icon name="info" size={16} />
      <span>
        To'lov to'lov tizimi sahifasida amalga oshiriladi. Karta
        ma'lumotlaringiz bizga yuborilmaydi.
      </span>
    </p>
  );
}

/* =====================================================================
   SAFE PAYMENT STRIP — trust indicators
   ===================================================================== */

function SafePaymentStrip() {
  return (
    <section className="payments-safe-strip" aria-label="Xavfsiz to'lov">
      <div className="payments-safe-header">
        <span className="payments-safe-shield">
          <Icon name="shield" size={18} />
        </span>
        <div className="payments-safe-copy">
          <h2>Xavfsiz to'lov</h2>
          <p>Ma'lumotlaringiz ishonchli himoyalangan</p>
        </div>
      </div>
      <div className="payments-safe-items">
        <SafeItem icon="lock" label="Himoyalangan ulanish" />
        <SafeItem icon="route" label="Provayder orqali" />
        <SafeItem icon="shield" label="Ma'lumotlar xavfsiz" />
      </div>
    </section>
  );
}

function SafeItem({ icon, label }: { icon: IconName; label: string }) {
  return (
    <span className="payments-safe-item">
      <Icon name={icon} size={15} />
      {label}
    </span>
  );
}

/* =====================================================================
   OTHER SECTIONS — navigation list
   ===================================================================== */

function OtherSections({ debt, pendingCash = 0 }: { debt: SellerDebt; pendingCash?: number }) {
  return (
    <section className="payments-sections" aria-labelledby="payments-sections-title">
      <div className="payments-section-heading">
        <div className="payments-section-heading-left">
          <div>
            <h2 id="payments-sections-title">Boshqa bo'limlar</h2>
          </div>
        </div>
      </div>
      <div className="payments-list-card">
        {OTHER_SECTIONS.map((item) => (
          <PaymentSectionRow key={item.to} item={item} debt={debt} pendingCash={pendingCash} />
        ))}
      </div>
    </section>
  );
}

function PaymentSectionRow({
  item,
  debt,
  pendingCash = 0,
}: {
  item: (typeof OTHER_SECTIONS)[number];
  debt: SellerDebt;
  pendingCash?: number;
}) {
  return (
    <Link className="payments-section-row" to={item.to} onClick={() => haptic("light")}>
      <span className={`payments-section-icon ${item.tone}`}>
        <Icon name={item.icon} size={18} />
      </span>
      <span className="payments-section-copy">
        <strong>{item.title}</strong>
        <small>
          {item.to === "/seller/payments/cash-declarations" && pendingCash
            ? `${pendingCash} ta so'rov pattachi tasdig'ini kutmoqda`
            : item.getHint(debt)}
        </small>
      </span>
      <Icon name="chevron-right" size={18} />
    </Link>
  );
}

/**
 * So'm satrini tiyinga aylantiradi.
 *
 * Faqat butun son arifmetikasi — server baribir qayta tekshiradi.
 */
function soumToTiyin(raw: string): number {
  const digits = raw.replace(/[^\d]/g, "");
  if (!digits) return 0;
  return Number(digits) * 100;
}
