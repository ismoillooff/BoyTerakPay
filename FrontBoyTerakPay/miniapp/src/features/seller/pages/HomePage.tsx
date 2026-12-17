import { useEffect, useMemo, useState, type ReactNode } from "react";
import { Link } from "react-router-dom";

import "@/features/seller/home/tokens.css";
import clickIcon from "@/assets/seller/payments/click_icon.png";
import paymeLogoUser from "@/assets/seller/payments/payme_logo_user.png";
import type { PaymentProvider } from "@/features/payments/api";
import { paths } from "@/features/seller/api";
import { CashDeclareSheet } from "@/features/seller/components/CashDeclareSheet";
import { useCashRequests } from "@/features/seller/useCashRequests";
import { SellerBrandHeader } from "@/features/seller/components/SellerBrandHeader";
import { Page } from "@/features/seller/components/SellerShell";
import { ShopSheet } from "@/features/seller/components/ShopSwitcher";
import { useSeller } from "@/features/seller/SellerContext";
import { SellerPaymentSection } from "@/features/seller/SellerPaymentSection";
import { Illustration, type IllustrationKind } from "@/features/seller/home/Illustration";
import type {
  CashDeclarationRow,
  Paginated,
  SellerDashboard,
  SellerDebt,
  SellerPaymentRow,
} from "@/features/seller/types";
import { formatDateTime } from "@/shared/lib/format";
import { formatUzs } from "@/shared/lib/money";
import { useResource } from "@/shared/lib/useResource";
import { haptic } from "@/shared/telegram/webapp";
import { Icon, type IconName } from "@/shared/ui/icons";
import { Sheet } from "@/shared/ui/sheet";
import { BlockSkeleton, EmptyState, RetryState } from "@/shared/ui/states";
import { StatusChip } from "@/shared/ui/status";

function firstName(name?: string) {
  return name?.trim().split(/\s+/)[0] || "do'stimiz";
}

function SectionHeading({ children, action }: { children: ReactNode; action?: ReactNode }) {
  return (
    <div className="home-section-heading">
      <h2>{children}</h2>
      {action}
    </div>
  );
}

function ShopContext({ dashboard, onSwitch }: { dashboard: SellerDashboard; onSwitch: () => void }) {
  const shop = dashboard.shop;
  if (!shop) return null;

  const content = (
    <>
      <span className="home-shop-icon">
        <Icon name="store" size={19} />
      </span>
      <span className="home-shop-copy">
        <strong>{shop.market_place_code}</strong>
        <span>
          {shop.market_name}
          {shop.sector_name ? ` · ${shop.sector_name}` : ""}
        </span>
      </span>
      <Icon name={dashboard.shops.length > 1 ? "chevron-down" : "chevron-right"} size={18} />
    </>
  );

  if (dashboard.shops.length > 1) {
    return (
      <button
        className="home-shop-context"
        type="button"
        onClick={() => {
          haptic("light");
          onSwitch();
        }}
        aria-label="Savdo joyini almashtirish"
      >
        {content}
      </button>
    );
  }

  return (
    <Link className="home-shop-context" to="/seller/shop">
      {content}
    </Link>
  );
}

function SellerWelcomeScene({
  dashboard,
  fullName,
  onSwitch,
}: {
  dashboard: SellerDashboard;
  fullName?: string;
  onSwitch: () => void;
}) {
  return (
    <section className="home-welcome-scene" aria-label="Sotuvchi salomlashuvi">
      <div className="home-greeting">
        <span>Assalomu alaykum,</span>
        {/* Uzun ism (masalan, familiya birinchi yozilgan) 30px'da ikki qatorga
            tushib, subtitrni do'kon kartasi ostiga surardi — shrift kichrayadi. */}
        <h1 className={firstName(fullName).length > 9 ? "is-long" : undefined}>{firstName(fullName)}!</h1>
        <p>Savdoingiz doimo baraka topsin!</p>
      </div>
      <Illustration kind="marketScene" className="home-greeting-art" eager />
      <ShopContext dashboard={dashboard} onSwitch={onSwitch} />
    </section>
  );
}

function pendingPaymentOf(rows: SellerPaymentRow[]) {
  return rows.find((row) => {
    const status = (row.display_status || row.status || "").toUpperCase();
    return status === "PENDING" || status === "CREATED" || status === "PROCESSING";
  });
}

function pendingCashOf(rows: CashDeclarationRow[]) {
  return rows.find((row) => ["DECLARED", "WAITING_COLLECTOR_CONFIRMATION"].includes(row.status));
}

function heroStatus({
  data,
  pendingPayment,
  pendingCash,
}: {
  data: SellerDashboard;
  pendingPayment?: SellerPaymentRow;
  pendingCash?: CashDeclarationRow;
}) {
  const status = data.today?.status;
  if (pendingCash) return { label: "Naqd to'lov tasdiqlanishi kutilmoqda", icon: "clock" as IconName };
  if (pendingPayment) return { label: "To'lov tekshirilmoqda", icon: "clock" as IconName };
  if (status === "PAID") return { label: "To'langan", icon: "check" as IconName };
  if (status === "PARTIAL") return { label: "Qisman to'langan", icon: "clock" as IconName };
  if (status === "NO_CHARGE") return { label: "Bugun to'lov hisoblanmagan", icon: "info" as IconName };
  return { label: "To'lov kutilmoqda", icon: "alert-circle" as IconName };
}

export function TodayHero({
  data,
  pendingPayment,
  pendingCash,
  onCash,
  onPayProvider,
}: {
  data: SellerDashboard;
  pendingPayment?: SellerPaymentRow;
  pendingCash?: CashDeclarationRow;
  onPay?: () => void;
  onCash: () => void;
  onPayProvider: (provider: PaymentProvider) => void;
}) {
  const today = data.today;
  const debt = data.debt;
  const isPaid = today?.status === "PAID";
  const isNoCharge = today?.status === "NO_CHARGE";
  const isPending = Boolean(pendingPayment || pendingCash);
  const hasPreviousDebt = (debt?.previous_debt_tiyin ?? 0) > 0;
  const canPay = !isPaid && !isNoCharge && !isPending;
  const status = heroStatus({ data, pendingPayment, pendingCash });
  // Karta bugun QANCHA TO'LASH KERAKLIGINI ko'rsatadi, hisoblangan summani
  // emas: to'langan (yoki hisoblanmagan) kun — 0; qisman / tasdiq kutilayotgan
  // kun — qolgan summa (naqd e'loni tasdiqlanmaguncha qarz kamaymaydi).
  const amount = isPaid || isNoCharge ? 0 : debt?.today_due_tiyin ?? today?.amount_tiyin ?? 0;
  const needsDebtAttention = hasPreviousDebt && !isPaid && !isNoCharge && !isPending;
  const art: IllustrationKind = needsDebtAttention ? "receiptAlert" : "receiptSuccess";
  const className = [
    "home-hero",
    canPay ? "is-actionable" : "",
    isPending ? "is-pending" : "",
    isPaid || isNoCharge ? "is-settled" : "",
    hasPreviousDebt ? "has-debt" : "",
  ].filter(Boolean).join(" ");

  return (
    <section className={className}>
      <div className="home-hero-content">
        <p className="home-eyebrow">Bugungi to'lov</p>
        <strong className="home-amount">
          {formatUzs(amount, { withCurrency: false })}
          <small> so'm</small>
        </strong>
        <p className="home-status">
          <span className="home-status-mark">
            <Icon name={status.icon} size={13} />
          </span>
          {status.label}
        </p>
        {hasPreviousDebt && !isPending ? (
          <p className="home-debt-note">
            <span>Eski qarz</span>
            <b>{formatUzs(debt!.previous_debt_tiyin)}</b>
          </p>
        ) : null}
      </div>

      <Illustration kind={art} eager className="home-hero-art" />

      <div className="home-hero-methods" role="group" aria-label="To'lov usullari">
        <button
          type="button"
          className="home-hero-method-btn payme"
          onClick={() => onPayProvider("PAYME")}
          aria-label="Payme orqali to'lash"
        >
          <img
            src={paymeLogoUser}
            alt="Payme"
            className="home-hero-method-payme-logo"
            decoding="async"
          />
        </button>

        <button
          type="button"
          className="home-hero-method-btn cash"
          onClick={onCash}
          aria-label="Naqd to'lov deklaratsiyasi"
        >
          <span className="home-hero-method-icon cash">
            <Icon name="cash" size={18} />
          </span>
          <span className="home-hero-method-label">Naqd</span>
        </button>

        <button
          type="button"
          className="home-hero-method-btn click"
          onClick={() => onPayProvider("CLICK")}
          aria-label="Click orqali to'lash"
        >
          <span className="home-hero-method-icon click">
            <img src={clickIcon} alt="" width={20} height={20} />
          </span>
          <span className="home-hero-method-label">Click</span>
        </button>
      </div>
    </section>
  );
}

const summaryItems: {
  label: string;
  key: keyof Pick<SellerDebt, "today_due_tiyin" | "previous_debt_tiyin" | "total_due_tiyin">;
  icon: IconName;
  to: string;
  tone: "green" | "coral" | "blue";
}[] = [
  { label: "Bugun", key: "today_due_tiyin", icon: "calendar", to: "/seller/payments", tone: "green" },
  { label: "Eski qarz", key: "previous_debt_tiyin", icon: "alert-circle", to: "/seller/payments/debt", tone: "coral" },
  { label: "Jami", key: "total_due_tiyin", icon: "wallet", to: "/seller/payments/debt", tone: "blue" },
];

function FinancialSummary({ debt }: { debt: SellerDashboard["debt"] }) {
  if (!debt) return null;

  return (
    <section className="home-summary" aria-label="Moliyaviy ma'lumotlar">
      {summaryItems.map((item) => {
        const value = debt[item.key];
        const tone = item.key === "previous_debt_tiyin" && value <= 0 ? "muted" : item.tone;
        return (
          <Link to={item.to} className="home-summary-item" key={item.key}>
            <span className={`home-summary-icon ${tone}`}>
              <Icon name={item.icon} size={15} />
            </span>
            <strong className={tone === "coral" ? "danger" : ""}>{formatUzs(value, { withCurrency: false })}</strong>
            <span>{item.label}</span>
          </Link>
        );
      })}
    </section>
  );
}

function Reminder({ attention }: { attention: boolean }) {
  return (
    <Link to="/seller/payments/calendar" className={`home-reminder ${attention ? "is-attention" : ""}`}>
      <Illustration kind={attention ? "calendarAlert" : "calendar"} className="home-reminder-art" />
      <span className="home-reminder-copy">
        <strong>Tartibli to'lov —<br />barqaror savdo!</strong>
        <span>O'z vaqtida to'lov savdo joyingizni barqaror saqlaydi.</span>
      </span>
      <span className="home-reminder-arrow">
        <Icon name="arrow-right" size={17} />
      </span>
    </Link>
  );
}

const actions = [
  { label: "To'lov qilish", icon: "card", tone: "green" },
  { label: "Naqd berdim", icon: "cash", tone: "coral" },
  { label: "Kalendar", icon: "calendar", tone: "blue", to: "/seller/payments/calendar" },
  { label: "Murojaat", icon: "mail", tone: "orange", to: "/seller/support" },
] as const;

function QuickActions({
  onPay,
  onCash,
  cashPending = false,
}: {
  onPay: () => void;
  onCash: () => void;
  /** Kutilayotgan «naqd berdim» bor — tugma «So'rov yuborildi», ro'yxatga olib boradi. */
  cashPending?: boolean;
}) {
  return (
    <section>
      <SectionHeading action={<Link to="/seller/payments">Barchasini ko'rish <Icon name="arrow-right" size={14} /></Link>}>
        Tezkor amallar
      </SectionHeading>
      <div className="home-actions">
        {actions.map((action, index) => {
          const content = (
            <>
              <span className={`home-action-icon ${action.tone}`}>
                <Icon name={action.icon} size={19} />
              </span>
              <span>{action.label}</span>
            </>
          );
          if (index === 0) {
            return <button key={action.label} type="button" onClick={onPay}>{content}</button>;
          }
          if (index === 1) {
            return cashPending ? (
              <button key={action.label} type="button" onClick={onCash} aria-label="Naqd so'rov yuborildi — holatini ko'rish">
                <span className={`home-action-icon ${action.tone}`}>
                  <Icon name="clock" size={19} />
                </span>
                <span>So'rov yuborildi</span>
              </button>
            ) : (
              // `aria-label` KO'RINADIGAN matn bilan boshlanadi (WCAG 2.5.3):
              // ovozli boshqaruv «Naqd berdim» deganda ham tugmani topadi.
              <button key={action.label} aria-label="Naqd berdim — naqd to'lov deklaratsiyasi" type="button" onClick={onCash}>
                {content}
              </button>
            );
          }
          return "to" in action ? (
            <Link key={action.label} to={action.to}>
              {content}
            </Link>
          ) : null;
        })}
      </div>
    </section>
  );
}

function GrowthBanner() {
  return (
    <Link to="/seller/support" className="home-growth-banner">
      <span className="home-growth-copy">
        <strong>Savdoingiz o'sishi uchun biz doimo yoningizdamiz!</strong>
        <small>Boyterak Pay bilan yanada qulay.</small>
      </span>
      <Illustration kind="market" className="home-growth-art" />
      <span className="home-growth-arrow">
        <Icon name="chevron-right" size={22} />
      </span>
    </Link>
  );
}

function RecentPayments({ payments }: { payments: SellerPaymentRow[] }) {
  const rows = payments.slice(0, 3);

  return (
    <section>
      <SectionHeading action={<Link to="/seller/payments/history">Barchasi <Icon name="arrow-right" size={14} /></Link>}>
        So'nggi to'lovlar
      </SectionHeading>
      {rows.length ? (
        <div className="home-recent-list">
          {rows.map((payment) => (
            <Link className="home-payment-row" key={payment.payment_id} to={`/seller/payments/history/${payment.payment_id}`}>
              <span className="home-date-badge">
                <Icon name={payment.method === "CASH" ? "cash" : "card"} size={17} />
              </span>
              <span className="home-payment-label">
                <strong>
                  {payment.method === "CASH" ? "Naqd" : payment.provider ?? "Online"}
                  {payment.market_place_code ? ` · ${payment.market_place_code}` : ""}
                </strong>
                <small>{formatDateTime(payment.created_at)}</small>
              </span>
              <span className="home-payment-value">
                <b>{formatUzs(payment.amount_tiyin)}</b>
                <StatusChip status={payment.display_status} />
              </span>
              <Icon name="chevron-right" size={17} />
            </Link>
          ))}
        </div>
      ) : (
        <div className="home-empty-list">Hozircha to'lovlar yo'q.</div>
      )}
    </section>
  );
}

export function SellerHomePage() {
  const { contract, me, shops, setUnread } = useSeller();
  const dashboard = useResource<SellerDashboard>(paths.dashboard(contract));
  const payments = useResource<Paginated<SellerPaymentRow>>(paths.payments({ contract, page_size: "5" }));
  // Holat API'dan (summary.pending_count) — lokal holatga tayanilmaydi.
  const cash = useCashRequests(contract);
  const [paying, setPaying] = useState(false);
  const [declaring, setDeclaring] = useState(false);
  const [switching, setSwitching] = useState(false);
  const [selectedProvider, setSelectedProvider] = useState<PaymentProvider | null>(null);
  const data = dashboard.data;

  const handlePayProvider = (provider: PaymentProvider) => {
    haptic("light");
    setSelectedProvider(provider);
    setPaying(true);
  };

  const closePayingSheet = () => {
    setPaying(false);
    setSelectedProvider(null);
  };

  useEffect(() => {
    if (typeof data?.unread_notifications === "number") {
      setUnread(data.unread_notifications);
    }
  }, [data?.unread_notifications, setUnread]);

  const paymentRows = payments.data?.results ?? [];
  const cashRows = cash.data?.results ?? [];
  const pendingPayment = useMemo(() => pendingPaymentOf(paymentRows), [paymentRows]);
  const pendingCash = useMemo(() => cash.pending[0] ?? pendingCashOf(cashRows), [cash.pending, cashRows]);
  const hasAttentionReminder = Boolean(
    pendingCash || pendingPayment || (data?.debt?.total_due_tiyin ?? 0) > 0,
  );

  return (
    <Page
      title="Bosh"
      header={<SellerBrandHeader />}
    >
      <div className="seller-home-theme">
        {dashboard.loading && !data ? (
          <div className="home-skeleton-wrap">
            <BlockSkeleton height={76} />
            <BlockSkeleton height={196} />
            <BlockSkeleton height={92} />
            <BlockSkeleton height={104} />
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
          <EmptyState
            title="Faol savdo joyi topilmadi"
            description="Bozor ma'muriyatiga murojaat qiling."
            icon="store"
          />
        ) : data ? (
          <>
            <SellerWelcomeScene
              dashboard={data}
              fullName={me?.user.full_name}
              onSwitch={() => setSwitching(true)}
            />
            <TodayHero
              data={data}
              pendingPayment={pendingPayment}
              pendingCash={pendingCash}
              onPay={() => {
                setSelectedProvider(null);
                setPaying(true);
              }}
              // Doim «Naqd berdim» oynasi ochiladi; kutilayotgan so'rov bo'lsa oyna
              // o'zi «So'rov yuborildi» holatini ko'rsatadi (API'dan qayta olinadi).
              onCash={() => setDeclaring(true)}
              onPayProvider={handlePayProvider}
            />
            <FinancialSummary debt={data.debt} />
            <Reminder attention={hasAttentionReminder} />
            <QuickActions
              onPay={() => {
                setSelectedProvider(null);
                setPaying(true);
              }}
              onCash={() => setDeclaring(true)}
              cashPending={cash.hasPending}
            />
            <GrowthBanner />
            <RecentPayments payments={paymentRows} />
          </>
        ) : null}
      </div>

      <Sheet
        open={paying}
        onClose={closePayingSheet}
        title={
          selectedProvider === "PAYME"
            ? "Payme orqali to'lov"
            : selectedProvider === "CLICK"
              ? "Click orqali to'lov"
              : "To'lov qilish"
        }
      >
        <SellerPaymentSection
          contract={contract}
          initialProvider={selectedProvider}
          onClose={closePayingSheet}
        />
      </Sheet>
      <CashDeclareSheet
        open={declaring}
        onClose={() => {
          setDeclaring(false);
          cash.reload();
        }}
        debt={data?.debt ?? null}
        onDeclared={() => {
          dashboard.reload();
          cash.reload();
        }}
      />
      {shops.length > 1 ? <ShopSheet open={switching} onClose={() => setSwitching(false)} /> : null}
    </Page>
  );
}
