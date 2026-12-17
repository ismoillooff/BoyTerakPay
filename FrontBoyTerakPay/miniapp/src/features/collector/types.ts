/**
 * Pattachi paneli — backend javoblarining tiplari.
 *
 * Barcha summalar TIYINda (`*_tiyin`). Frontend ularni faqat formatlaydi,
 * hech qachon qayta hisoblamaydi (53-bo'lim).
 */

export interface SectorRef {
  sector_public_id: string;
  sector_id: number;
  sector_code: string;
  sector_name: string;
  market_id: number;
  market_name: string;
}

export interface CollectionSummary {
  expected_tiyin: number;
  collected_tiyin: number;
  remaining_tiyin: number;
  collection_rate: number | null;
  cash_tiyin: number;
  online_tiyin: number;
  charge_count: number;
  paid_count: number;
  unpaid_count: number;
  partial_count: number;
}

export interface CashBalance {
  received_tiyin: number;
  handed_over_tiyin: number;
  in_hand_tiyin: number;
  pending_handover_tiyin: number;
  available_to_hand_over_tiyin: number;
  disputed_handover_tiyin: number;
  received_today_tiyin: number;
  handed_over_today_tiyin: number;
  unhanded_payment_count: number;
}

export interface PendingCounts {
  cash_confirmations: number;
  open_qr_sessions: number;
  open_issues: number;
  disputed_handovers: number;
}

export interface ShopCounts {
  total_places: number;
  active_contracts: number;
  vacant_places: number;
  paid_today: number;
  partial_today: number;
  unpaid_today: number;
  visited_today: number;
}

export interface ActivityRow {
  kind: "PAYMENT" | "CASH_DECLARATION";
  public_id: string;
  at: string;
  market_place_code: string | null;
  tenant_name: string;
  amount_tiyin: number;
  method: string;
  status: string;
}

export interface RouteProgress {
  total: number;
  done: number;
  percent: number | null;
}

export interface Dashboard {
  as_of: string;
  online_payment_available?: boolean;
  sectors: SectorRef[];
  collection: CollectionSummary;
  shops: ShopCounts;
  route: RouteProgress;
  debt: { total_tiyin: number; debtor_count: number };
  debt_recovered_today_tiyin: number;
  cash: CashBalance;
  pending: PendingCounts;
  recent: ActivityRow[];
}

export interface ShopRow {
  market_place_public_id: string;
  market_place_code: string;
  collection_order: number;
  sector_code: string;
  sector_name: string;
  market_name: string;
  contract_public_id: string | null;
  tenant_name: string | null;
  tenant_phone: string | null;
  daily_rate_tiyin: number;
  today_amount_tiyin: number;
  today_due_tiyin: number;
  previous_debt_tiyin: number;
  total_due_tiyin: number;
  today_status: string;
  today_charge_public_id: string | null;
  unpaid_charge_count: number;
  oldest_unpaid_date: string | null;
  overdue_days: number;
  visit_result: string | null;
  has_open_qr: boolean;
  has_waiting_cash: boolean;
  place_status: string;
  /** Faqat marshrut javobida. */
  is_done?: boolean;
  is_current?: boolean;
}

export interface Paginated<T> {
  count: number;
  next: string | null;
  previous: string | null;
  results: T[];
}

export interface ShopListResponse extends Paginated<ShopRow> {
  filters: string[];
  sorts: string[];
}

export interface DebtorsResponse {
  total_tiyin: number;
  count: number;
  buckets: Record<string, number>;
  results: ShopRow[];
}

export interface RouteResponse {
  as_of: string;
  total: number;
  done: number;
  current_index: number | null;
  results: ShopRow[];
}

export interface ChargeRow {
  public_id: string;
  billing_date: string;
  amount_tiyin: number;
  paid_tiyin: number;
  due_tiyin: number;
  status: string;
}

export interface PaymentRow {
  public_id: string;
  amount_tiyin: number;
  method: string;
  source: string;
  status: string;
  market_place_code: string | null;
  tenant_name: string;
  collector_name: string | null;
  business_date: string;
  created_at: string;
  confirmed_at: string | null;
}

export interface PaymentDetail extends PaymentRow {
  note: string;
  reversal_reason: string;
  allocated_tiyin: number;
  allocations: {
    billing_date: string;
    amount_tiyin: number;
    charge_public_id: string;
    charge_status: string;
  }[];
  provider: { name: string; status: string; received_at: string } | null;
}

export interface IssueRow {
  public_id: string;
  category: string;
  status: string;
  description: string;
  market_place_code: string | null;
  tenant_name: string | null;
  created_at: string;
  resolved_at: string | null;
  resolution_note: string;
}

export interface ShopDetail {
  market_place_public_id: string;
  market_place_code: string;
  collection_order: number;
  place_status: string;
  description: string;
  sector_code: string;
  sector_name: string;
  market_name: string;
  as_of: string;
  has_contract: boolean;
  contract_public_id?: string;
  contract_status?: string;
  daily_rate_tiyin?: number;
  start_date?: string;
  end_date?: string | null;
  tenant: {
    tenant_id: number;
    name: string;
    phone: string;
    status: string;
  } | null;
  money: {
    today_amount_tiyin: number;
    today_due_tiyin: number;
    previous_debt_tiyin: number;
    total_due_tiyin: number;
    today_status: string;
    today_charge_public_id: string | null;
    unpaid_charge_count: number;
    oldest_unpaid_date: string | null;
    overdue_days: number;
  } | null;
  visit_result?: string | null;
  charges: ChargeRow[];
  payments: PaymentRow[];
  open_issues: IssueRow[];
}

export interface QrSession {
  public_id: string;
  status: string;
  amount_tiyin: number;
  market_place_code: string;
  tenant_name: string;
  expires_at: string;
  seconds_left: number;
  created_at: string;
  paid_at: string | null;
  opened: boolean;
  payment: {
    public_id: string;
    amount_tiyin: number;
    confirmed_at: string | null;
    provider: string | null;
  } | null;
  token?: string;
  qr_url?: string;
}

export interface CashDeclarationRow {
  public_id: string;
  status: string;
  source: string;
  amount_tiyin: number;
  market_place_code: string | null;
  tenant_name: string;
  declared_by: string;
  declared_at: string;
  resolved_at: string | null;
  rejection_reason: string;
  rejection_note: string;
  payment_public_id: string | null;
}

export interface HandoverRow {
  public_id: string;
  reference: string;
  status: string;
  amount_tiyin: number;
  market_name: string;
  business_date: string;
  created_at: string;
  confirmed_at: string | null;
  cashier_name: string | null;
  counted_amount_tiyin: number | null;
  mismatch_tiyin: number | null;
  dispute_note: string;
  payment_count: number;
  balance_snapshot_tiyin?: number;
  note?: string;
  cancel_reason?: string;
  resolution_note?: string;
}

export interface NotificationRow {
  public_id: string;
  kind: string;
  title: string;
  body: string;
  link: { screen?: string; public_id?: string };
  created_at: string;
  read_at: string | null;
  is_read: boolean;
}

export interface PeriodStats {
  date_from: string;
  date_to: string;
  expected_tiyin: number;
  collected_tiyin: number;
  remaining_tiyin: number;
  collection_rate: number | null;
  cash_tiyin: number;
  online_tiyin: number;
  my_collected_tiyin: number;
  my_payment_count: number;
  my_cash_tiyin: number;
  shops_visited: number;
  shops_unpaid: number;
}

export interface Performance {
  as_of: string;
  today: PeriodStats;
  week: PeriodStats;
  month: PeriodStats;
}

export interface CollectorMe {
  user: {
    public_id: string;
    full_name: string;
    phone_normalized: string;
    status: string;
  };
  telegram: { linked: boolean; username: string };
  roles: string[];
  sectors: SectorRef[];
  shops_count: number;
  today: CollectionSummary;
  unread_notifications: number;
  /** Online provayder ulanganmi — QR tugmasini ko'rsatish qarori. */
  online_payment_available: boolean;
}

export interface DayCloseSummary {
  as_of: string;
  collection: CollectionSummary;
  cash: CashBalance;
  pending: PendingCounts;
  debt_recovered_today_tiyin: number;
  warnings: {
    code: string;
    message: string;
    amount_tiyin?: number;
    count?: number;
  }[];
  closed: boolean;
  closed_at: string | null;
}

export interface IssueMeta {
  categories: { value: string; label: string }[];
  statuses: { value: string; label: string }[];
  visit_results: { value: string; label: string }[];
  charge_statuses: { value: string; label: string }[];
}

export interface CollectionsResponse extends Paginated<PaymentRow> {
  totals: {
    total_tiyin: number;
    cash_tiyin: number;
    online_tiyin: number;
    count: number;
  };
}

export interface CashConfirmationsResponse extends Paginated<CashDeclarationRow> {
  waiting_count: number;
}

export interface NotificationsResponse extends Paginated<NotificationRow> {
  unread_count: number;
}
