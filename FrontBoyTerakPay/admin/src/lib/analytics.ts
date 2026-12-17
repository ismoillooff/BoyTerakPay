/**
 * Admin 2.0 analitika API javoblari (backend: apps/reports/analytics*).
 *
 * Qoida: `*_tiyin` — har doim butun son (tiyin). Foizlar (`*_rate`, `*_pct`)
 * backendda 1 kasr bilan hisoblanadi; maxraj nol bo'lsa `null` keladi.
 */

export type Tiyin = number;
export type IsoDate = string;
export type IsoDateTime = string;

export interface PeriodInfo {
  preset: string;
  date_from: IsoDate;
  date_to: IsoDate;
  days: number;
  compare: string;
  compare_from: IsoDate | null;
  compare_to: IsoDate | null;
  granularity: "day" | "week" | "month";
  timezone: string;
}

export interface Kpi {
  value: number;
  previous: number | null;
  change_pct: number | null;
  trend: number[] | null;
}

export interface RateKpi {
  value: number | null;
  previous: number | null;
  change_pp: number | null;
}

export interface ValueKpi {
  value: number | null;
  count?: number;
}

export type Channel = "CLICK" | "PAYME" | "CASH" | "OTHER";

export interface MixChannel {
  key: Channel;
  amount_tiyin: Tiyin;
  count: number;
  share_pct: number | null;
}

export interface AgingBucket {
  key: "today" | "d1_3" | "d4_7" | "d8_30" | "d30_plus";
  min_days: number;
  max_days: number | null;
  billing_date_from: IsoDate | null;
  billing_date_to: IsoDate;
  amount_tiyin: Tiyin;
  debtor_count: number;
  charge_count: number;
  share_pct: number | null;
}

export interface MoneyFlow {
  flow: {
    click_tiyin: Tiyin;
    payme_tiyin: Tiyin;
    other_online_tiyin: Tiyin;
    online_tiyin: Tiyin;
    cash_tiyin: Tiyin;
    total_tiyin: Tiyin;
    handed_over_confirmed_tiyin?: Tiyin;
    cashbox_inflow_tiyin?: Tiyin;
  };
  cash_chain: null | {
    collector_cash_in_hand_tiyin: Tiyin;
    pending_handovers_tiyin: Tiyin;
    disputed_handovers_tiyin: Tiyin;
    cashbox_balance_tiyin: Tiyin;
  };
}

export interface Overview {
  period: PeriodInfo;
  spark_window: { date_from: IsoDate; date_to: IsoDate; granularity: string };
  cash_chain_available: boolean;
  kpis: {
    charged: Kpi;
    received: Kpi;
    collected: Kpi;
    remaining: Kpi;
    collection_rate: RateKpi;
    online: Kpi;
    cash: Kpi;
    debt: Kpi;
    debtor_count: ValueKpi;
    handed_over: Kpi | null;
    collector_cash_in_hand: ValueKpi | null;
    pending_handovers: ValueKpi | null;
    cashbox_balance: ValueKpi | null;
  };
  payment_mix: { total_tiyin: Tiyin; count: number; channels: MixChannel[] };
  debt_aging: AgingBucket[];
  money_flow: MoneyFlow;
}

export interface ReceivedBucket {
  CLICK: Tiyin;
  PAYME: Tiyin;
  CASH: Tiyin;
  OTHER: Tiyin;
  total: Tiyin;
  count: number;
}

export interface TimeBucket {
  date_from: IsoDate;
  date_to: IsoDate;
  received: ReceivedBucket;
  charged_tiyin: Tiyin;
  collected_tiyin: Tiyin;
  remaining_tiyin: Tiyin;
  collection_rate: number | null;
  debt_tiyin: Tiyin;
}

export interface Timeseries {
  period: PeriodInfo;
  buckets: TimeBucket[];
  summary: {
    received_tiyin: Tiyin;
    charged_tiyin: Tiyin;
    collected_tiyin: Tiyin;
    remaining_tiyin: Tiyin;
    collection_rate: number | null;
    average_daily_received_tiyin: Tiyin;
  };
}

export interface PerformanceRow {
  id: number;
  public_id: string;
  code: string;
  name: string;
  is_active: boolean;
  market_id?: number;
  market_name?: string;
  charged_tiyin: Tiyin;
  collected_tiyin: Tiyin;
  remaining_tiyin: Tiyin;
  collection_rate: number | null;
  debt_tiyin: Tiyin;
  debtor_count: number;
  active_shops: number;
  cash_tiyin: Tiyin;
  online_tiyin: Tiyin;
}

export interface PerformanceResponse {
  period: PeriodInfo;
  results: PerformanceRow[];
}

export type Severity = "high" | "medium" | "low";

export interface Alert {
  key: string;
  severity: Severity;
  title: string;
  description: string;
  count: number;
  amount_tiyin: Tiyin | null;
  oldest_at: IsoDateTime | null;
  age_seconds: number | null;
  link: string | null;
}

export interface AttentionResponse {
  checked_at: IsoDateTime;
  count: number;
  results: Alert[];
}

export interface PageResponse<T> {
  count: number;
  page: number;
  page_size: number;
  results: T[];
}

// ---------------------------------------------------------------- kunlik to'lov (admin/daily-payments/)
export type DailyStatus = "UNPAID" | "PARTIAL" | "PAID" | "EXEMPT";
/** `OPEN` — UNPAID + PARTIAL; `ALL` — barchasi. */
export type DailyStatusFilter = DailyStatus | "OPEN" | "ALL";

export interface DailyPerson {
  id: number;
  public_id: string;
  full_name: string;
}

export interface DailyPaymentRow {
  charge_public_id: string;
  market_place_id: number;
  market_place_code: string;
  sector_id: number;
  sector_code: string;
  market_name: string;
  tenant_name: string;
  user_public_id: string;
  phone: string;
  status: DailyStatus;
  payable_tiyin: Tiyin;
  paid_tiyin: Tiyin;
  remaining_tiyin: Tiyin;
  channels: Channel[];
  payment_count: number;
  last_paid_at: IsoDateTime | null;
  /** Shu hisoblanma uchun naqdni shaxsan olgan pattachi(lar). */
  cash_collectors: DailyPerson[];
  /** Joy portfeliga kiradigan pattachi(lar). */
  assigned_collectors: DailyPerson[];
}

export interface DailyPaymentsResponse extends PageResponse<DailyPaymentRow> {
  date: IsoDate;
  is_today: boolean;
  summary: {
    charged_tiyin: Tiyin;
    collected_tiyin: Tiyin;
    remaining_tiyin: Tiyin;
    collection_rate: number | null;
    received: {
      total_tiyin: Tiyin;
      count: number;
      cash_tiyin: Tiyin;
      online_tiyin: Tiyin;
      channels: Record<Channel, { amount_tiyin: Tiyin; count: number }>;
      for_day_tiyin: Tiyin;
      old_debt_tiyin: Tiyin;
      advance_tiyin: Tiyin;
    };
    places: Record<DailyStatusFilter, number>;
    missing_charge_count: number;
  };
  counts: Record<DailyStatusFilter, number>;
}

/** `admin/daily-payments/report/` — shu kuni to'laganlar, savdogar kesimida. */
export interface DailyReportRow {
  n: number;
  tenant_id: number;
  user_public_id: string;
  name: string;
  places: string[];
  trade_types: string[];
  cash_tiyin: Tiyin;
  online_tiyin: Tiyin;
  total_tiyin: Tiyin;
  /** Pul qayerga ketdi: shu kun ijarasi / eski qarz / avans. */
  for_day_tiyin: Tiyin;
  old_debt_tiyin: Tiyin;
  advance_tiyin: Tiyin;
  channels: Channel[];
  payment_count: number;
  notes: string[];
  collectors: string[];
  first_paid_at: IsoDateTime | null;
  last_paid_at: IsoDateTime | null;
}

export interface DailyReportResponse {
  date: IsoDate;
  is_today: boolean;
  markets: string[];
  count: number;
  results: DailyReportRow[];
  totals: { cash_tiyin: Tiyin; online_tiyin: Tiyin; total_tiyin: Tiyin; payment_count: number; payer_count: number };
  collectors: Array<{ id: number; public_id: string; full_name: string; cash_tiyin: Tiyin; payment_count: number }>;
}

export interface CollectorRow {
  id: number;
  public_id: string;
  full_name: string;
  phone: string;
  status: string;
  telegram_linked: boolean;
  markets: string[];
  sectors: Array<{ id: number; code: string; name: string }>;
  assigned_shops: number;
  expected_tiyin: Tiyin;
  collected_tiyin: Tiyin;
  remaining_tiyin: Tiyin;
  collection_rate: number | null;
  cash_collected_tiyin: Tiyin | null;
  cash_payment_count: number | null;
  online_portfolio_tiyin: Tiyin;
  cash_in_hand_tiyin: Tiyin | null;
  pending_handover_tiyin: Tiyin | null;
  pending_handover_count: number | null;
  available_to_hand_over_tiyin: Tiyin | null;
  portfolio_debt_tiyin: Tiyin;
  dispute_count: number;
  open_issue_count: number;
  last_activity_at: IsoDateTime | null;
}

export interface CollectorDetail {
  period: PeriodInfo;
  collector: Pick<
    CollectorRow,
    "id" | "public_id" | "full_name" | "phone" | "status" | "telegram_linked" | "markets" | "sectors" | "assigned_shops" | "last_activity_at"
  > & { roles: string[] };
  kpis: {
    expected: Kpi;
    collected: Kpi;
    remaining: Kpi;
    collection_rate: RateKpi;
    cash_collected: Kpi | null;
    online_portfolio: Kpi;
    portfolio_debt: Kpi;
    disputes: ValueKpi;
    open_issues: ValueKpi;
  };
  cash: null | {
    received_tiyin: Tiyin;
    handed_over_tiyin: Tiyin;
    in_hand_tiyin: Tiyin;
    pending_handover_tiyin: Tiyin;
    available_to_hand_over_tiyin: Tiyin;
    disputed_handover_tiyin: Tiyin;
    received_today_tiyin: Tiyin;
    handed_over_today_tiyin: Tiyin;
    unhanded_payment_count: number;
    confirmed_handover_count: number;
    pending_handover_count: number;
    disputed_handover_count: number;
  };
  series: Array<{
    date_from: IsoDate;
    date_to: IsoDate;
    expected_tiyin: Tiyin;
    collected_tiyin: Tiyin;
    cash_tiyin: Tiyin;
    online_tiyin: Tiyin;
    debt_tiyin: Tiyin;
  }>;
  performance: {
    visits: number;
    visited_shops: number;
    paid_visits: number;
    unpaid_visits: number;
    cash_payment_count: number;
    average_cash_payment_tiyin: Tiyin | null;
    debt_recovered_tiyin: Tiyin;
    confirmed_handover_count: number;
    average_handover_hours: number | null;
    dispute_count: number;
    dispute_rate: number | null;
  };
}

export interface CollectorShopRow {
  place_id: number;
  place_public_id: string;
  code: string;
  sector_code: string;
  place_status: string;
  seller_name: string | null;
  seller_phone: string | null;
  tenant_id: number | null;
  contract_public_id: string | null;
  daily_rate_tiyin: Tiyin | null;
  debt_tiyin: Tiyin;
  today_status: string | null;
  last_payment_at: IsoDateTime | null;
  last_visit_at: IsoDateTime | null;
  last_visit_result: string | null;
  collection_status: "VACANT" | "DEBTOR" | "PAID_TODAY" | "CLEAR";
}

export interface CashierRow {
  id: number;
  public_id: string;
  full_name: string;
  phone: string;
  status: string;
  markets: Array<{ id: number; name: string }>;
  received_tiyin: Tiyin;
  confirmed_count: number;
  disputed_tiyin: Tiyin;
  disputed_count: number;
  market_pending_tiyin: Tiyin;
  market_pending_count: number;
  cashbox_balance_tiyin: Tiyin;
  last_activity_at: IsoDateTime | null;
}

export interface CashierEvent {
  at: IsoDateTime | null;
  kind: "HANDOVER" | "CASHBOX";
  status: string;
  amount_tiyin: Tiyin;
  counted_amount_tiyin: Tiyin | null;
  counterparty: string | null;
  reference: string | null;
  link: string;
}

export interface CashierDetail {
  period: PeriodInfo;
  cashier: Pick<CashierRow, "id" | "public_id" | "full_name" | "phone" | "status" | "markets" | "last_activity_at"> & {
    roles: string[];
  };
  kpis: {
    received: Kpi;
    confirmed_count: ValueKpi;
    disputed: ValueKpi;
    market_pending: ValueKpi;
    average_handover_tiyin: ValueKpi;
    cashbox_balance: ValueKpi;
  };
  cashbox_movement: Record<string, { amount_tiyin: Tiyin; count: number }>;
  series: Array<{ date_from: IsoDate; date_to: IsoDate; received_tiyin: Tiyin }>;
  timeline: CashierEvent[];
}

export interface ProviderStatus {
  provider: "CLICK" | "PAYME";
  confirmed_tiyin: Tiyin;
  confirmed_count: number;
  failed_count: number;
  pending_count: number;
  reversed_count: number;
  success_rate: number | null;
  last_success_at: IsoDateTime | null;
  callbacks_24h: number;
  failed_callbacks_24h: number;
}

export interface FinancialEvent {
  at: IsoDateTime | null;
  kind: "PAYMENT" | "CASH" | "HANDOVER";
  status: string;
  amount_tiyin: Tiyin;
  title: string;
  detail: string;
  link: string;
}

export interface FinanceControl {
  period: PeriodInfo;
  cash_chain_available: boolean;
  totals: {
    charged_tiyin: Tiyin;
    collected_tiyin: Tiyin;
    outstanding_tiyin: Tiyin;
    collection_rate: number | null;
    received_tiyin: Tiyin;
    online_tiyin: Tiyin;
    cash_tiyin: Tiyin;
    debt_tiyin: Tiyin;
    credit_balance_tiyin: Tiyin;
    pending_provider_tiyin: Tiyin;
    pending_provider_count: number;
    failed_tiyin: Tiyin;
    failed_count: number;
    reversed_tiyin: Tiyin;
    reversed_count: number;
    disputed_cash_tiyin: Tiyin;
    disputed_cash_count: number;
  };
  cash_chain: null | {
    collector_cash_received_tiyin: Tiyin;
    handed_over_confirmed_tiyin: Tiyin;
    collector_cash_in_hand_tiyin: Tiyin;
    pending_handovers_tiyin: Tiyin;
    pending_handovers_count: number;
    disputed_handovers_tiyin: Tiyin;
    disputed_handovers_count: number;
    available_to_hand_over_tiyin: Tiyin;
    cashbox_balance_tiyin: Tiyin;
    handed_over_in_period_tiyin: Tiyin;
    handed_over_in_period_count: number;
  };
  money_flow: MoneyFlow;
  providers: ProviderStatus[];
  recent_events: FinancialEvent[];
}

export interface Anomaly {
  type: string;
  label: string;
  section: "provider" | "allocations" | "billing" | "handovers" | "cash" | "notifications";
  severity: Severity;
  entity_type: string;
  entity_public_id: string | null;
  link: string;
  amount_tiyin: Tiyin | null;
  occurred_at: IsoDateTime | null;
  age_seconds: number | null;
  provider: string | null;
  reference: string | null;
  details: Record<string, unknown>;
}

export interface ReconciliationResponse extends PageResponse<Anomaly> {
  summary: {
    types: Array<{ type: string; label: string; section: string; count: number; amount_tiyin: Tiyin }>;
    total: number;
    checked_at: IsoDateTime;
  };
}

export interface DebtorRow {
  tenant_id: number;
  tenant_public_id: string;
  user_public_id: string;
  name: string;
  phone: string | null;
  market_name: string;
  places: string[];
  outstanding_tiyin: Tiyin;
  unpaid_charge_count: number;
  oldest_unpaid_date: IsoDate | null;
  overdue_days: number;
}

export interface DebtorsResponse extends PageResponse<DebtorRow> {
  summary: { debtor_count: number; outstanding_tiyin: Tiyin; as_of: IsoDate };
}

export interface DebtAnalytics {
  period: PeriodInfo;
  kpis: {
    total_debt: Kpi;
    new_debt: Kpi;
    recovered_debt: Kpi;
    debtor_count: ValueKpi;
    average_debt: ValueKpi;
    oldest_debt_days: { value: number | null; date: IsoDate | null };
    collection_rate: RateKpi;
  };
  trend: Array<{ date_from: IsoDate; date_to: IsoDate; debt_tiyin: Tiyin }>;
  aging: AgingBucket[];
  by_market: Array<{ id: number; name: string; outstanding_tiyin: Tiyin; open_charges: number }>;
  by_sector: Array<{ id: number; code: string; market_name: string; outstanding_tiyin: Tiyin; open_charges: number }>;
  top_debtors: DebtorRow[];
}

export interface PaymentAnalytics {
  period: PeriodInfo;
  kpis: {
    confirmed: { count: number; amount_tiyin: Tiyin };
    pending: { count: number; amount_tiyin: Tiyin };
    failed: { count: number; amount_tiyin: Tiyin };
    reversed: { count: number; amount_tiyin: Tiyin };
    average_tiyin: ValueKpi;
    success_rate: { value: number | null };
  };
  providers: Array<{
    key: Channel;
    confirmed_tiyin: Tiyin;
    confirmed_count: number;
    failed_count: number;
    pending_count: number;
    reversed_count: number;
    share_pct: number | null;
    success_rate: number | null;
    average_tiyin: Tiyin | null;
  }>;
  series: Array<ReceivedBucket & { date_from: IsoDate; date_to: IsoDate }>;
}

export interface SellerAnalytics {
  period: PeriodInfo;
  kpis: {
    active_sellers: ValueKpi;
    debtors: ValueKpi;
    paid_on_day: { value: number; date: IsoDate };
    unpaid_on_day: { value: number; date: IsoDate };
    credit_holders: { value: number; amount_tiyin: Tiyin };
    average_debt: ValueKpi;
  };
  method_distribution: Array<{ key: Channel; seller_count: number }>;
  payment_frequency: Array<{ bucket: string; seller_count: number }>;
  top_debtors: DebtorRow[];
}

export interface Lookups {
  markets: Array<{ id: number; public_id: string; code: string; name: string; is_active: boolean; full_access: boolean }>;
  sectors: Array<{ id: number; public_id: string; code: string; name: string; market_id: number; is_active: boolean }>;
  collectors: Array<{ id: number; public_id: string; full_name: string; status: string }>;
  cashiers: Array<{ id: number; public_id: string; full_name: string; status: string }>;
  providers: string[];
}

export interface SearchResponse {
  query: string;
  groups: Array<{ key: string; label: string; results: Array<{ title: string; subtitle: string; link: string }> }>;
}

export interface AdminNotification {
  public_id: string;
  kind: string;
  title: string;
  body: string;
  link: Record<string, unknown>;
  created_at: IsoDateTime;
  read_at: IsoDateTime | null;
}

export const CHANNEL_LABEL: Record<Channel, string> = {
  CLICK: "Click",
  PAYME: "Payme",
  CASH: "Naqd",
  OTHER: "Boshqa online",
};

export const CHANNEL_COLOR: Record<Channel, string> = {
  CLICK: "var(--color-series-click)",
  PAYME: "var(--color-series-payme)",
  CASH: "var(--color-series-cash)",
  OTHER: "var(--color-series-other)",
};

export const AGING_LABEL: Record<AgingBucket["key"], string> = {
  today: "Bugun",
  d1_3: "1–3 kun",
  d4_7: "4–7 kun",
  d8_30: "8–30 kun",
  d30_plus: "30+ kun",
};
