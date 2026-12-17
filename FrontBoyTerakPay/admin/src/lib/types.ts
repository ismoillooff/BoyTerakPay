/** Backend javoblari. Summalar har doim TIYINda (butun son). */

export interface AdminUser {
  public_id: string;
  full_name: string;
  phone_normalized: string;
  is_superuser?: boolean;
}

export interface Session {
  access_token: string;
  refresh_token?: string;
  expires_in: number;
  user: AdminUser;
  roles: string[];
  permissions: string[];
  scope: { market_ids: number[]; sector_ids: number[] };
}

export interface Paginated<T> {
  count: number;
  next: string | null;
  previous: string | null;
  results: T[];
}

export interface UserRow {
  public_id: string;
  full_name: string;
  phone_normalized: string;
  status: "INVITED" | "ACTIVE" | "SUSPENDED" | "TERMINATED";
  telegram_link_status: "UNLINKED" | "LINKED" | "REVOKED";
  telegram_user_id: number | null;
  telegram_linked_at: string | null;
  roles: string[];
  places: string[];
  /** Mini App'ga brauzerda (Telegram'siz) parol bilan kira oladimi. */
  has_password: boolean;
  created_at: string;
}

export interface Dashboard {
  as_of: string;
  today: {
    expected_tiyin: number;
    collected_tiyin: number;
    outstanding_tiyin: number;
    charge_count: number;
    paid_count: number;
    collection_rate: number | null;
  };
  debt: { total_outstanding_tiyin: number; debtor_count: number };
  payment_methods: null | {
    today_cash_tiyin: number; today_online_tiyin: number;
    received_total_tiyin: number; received_cash_tiyin: number;
    received_online_tiyin: number; payment_count: number;
  };
  cash_chain: null | {
    collector_cash_in_hand_tiyin: number; cashbox_balance_tiyin: number;
    pending_handovers_tiyin: number; pending_handovers_count: number;
    disputed_handovers_count: number; waiting_cash_confirmations: number;
    disputed_cash_declarations: number;
    collectors: Array<{ collector_id: number; full_name: string; received_tiyin: number; handed_over_tiyin: number; in_hand_tiyin: number }>;
  };
  sectors: Array<{
    market_place__sector__code: string;
    market_place__sector__name: string;
    expected_tiyin: number;
    collected_tiyin: number | null;
    charge_count: number;
  }>;
  trend: Array<{ date: string; expected_tiyin: number; collected_tiyin: number }>;
  debt_trend: Array<{ date: string; outstanding_tiyin: number }>;
  people: {
    sellers: number;
    collectors: number;
    cashiers: number;
    telegram_linked: number;
    awaiting_telegram: number;
    suspended: number;
  };
}

export interface Charge {
  public_id: string;
  billing_date: string;
  market_place_code: string;
  sector_code: string;
  tenant_name: string;
  rate_snapshot_tiyin: number;
  original_amount_tiyin: number;
  discount_amount_tiyin: number;
  payable_amount_tiyin: number;
  status: "UNPAID" | "PARTIAL" | "PAID" | "EXEMPT" | "CANCELLED";
  source: string;
  created_at: string;
}

export interface Debtor {
  tenant_id: number;
  tenant__display_name: string;
  tenant__user__full_name: string;
  outstanding_tiyin: number;
  unpaid_charge_count: number;
  oldest_unpaid_date: string;
}

export interface AuditRow {
  id: number;
  created_at: string;
  action: string;
  outcome: "SUCCESS" | "FAILURE";
  actor_label: string;
  actor_role: string;
  telegram_user_id: number | null;
  entity_type: string;
  entity_id: string;
  metadata: Record<string, unknown>;
  request_id: string;
  before: Record<string, unknown> | null;
  after: Record<string, unknown> | null;
  ip_address: string | null;
  entity_link?: string;
  /** admin / miniapp / telegram_bot / provider / system / django_admin (eski yozuvlarda null). */
  channel?: string | null;
}

export interface StructureMarket {
  id: number;
  code: string;
  name: string;
  sectors: Array<{
    id: number;
    code: string;
    name: string;
    places: Array<{ id: number; code: string; is_occupied: boolean }>;
  }>;
}

export interface MarketPlaceRow {
  id: number;
  public_id: string;
  code: string;
  status: "AVAILABLE" | "OCCUPIED" | "CLOSED";
  description: string;
  collection_order: number;
  sector_id: number;
  sector_code: string;
  market_name: string;
  tenant_name: string | null;
  daily_rate_tiyin: number | null;
}

export interface ContractRow {
  public_id: string;
  market_place_code: string;
  sector_code: string;
  market_name: string;
  tenant_name: string;
  tenant_phone: string;
  daily_rate_tiyin: number;
  trade_type: string;
  current_debt_tiyin: number;
  start_date: string;
  end_date: string | null;
  status: string;
}

// Backend: apps/reports/structure_views.py
export interface StructureOverviewSector {
  id: number;
  public_id: string;
  code: string;
  name: string;
  is_active: boolean;
  places: number;
  occupied: number;
  closed: number;
  collectors: number;
}

export interface StructureOverviewMarket {
  id: number;
  public_id: string;
  code: string;
  name: string;
  address: string;
  is_active: boolean;
  full_access: boolean;
  sectors: StructureOverviewSector[];
}

export interface StructureOverview {
  can_create_market: boolean;
  markets: StructureOverviewMarket[];
}

export interface EffectiveRate {
  amount_tiyin: number | null;
  source: "CONTRACT_BASE" | "RATE_PERIOD" | "CALENDAR_EXCEPTION" | null;
  error: string | null;
}

export interface ContractDetail {
  public_id: string;
  status: string;
  start_date: string;
  end_date: string | null;
  note: string;
  trade_type: string;
  daily_rate_tiyin: number;
  effective_rate_today: EffectiveRate;
  rate_periods: Array<{ amount_tiyin: number; valid_from: string; valid_to: string | null; reason: string }>;
  seller: { name: string; phone: string; tenant_id: number; user_public_id: string };
  place: { code: string; sector_code: string; market_name: string };
  current_debt_tiyin: number;
  available_credit_tiyin: number;
  last_billed_date: string | null;
  recent_charges: Array<{ billing_date: string; payable_tiyin: number; status: string; rate_snapshot_tiyin: number }>;
  can_manage: boolean;
  can_manage_rates: boolean;
  first_changeable_date: string | null;
  billing_pauses: Array<{ id: number; start_date: string; end_date: string | null; reason: string; active: boolean; created_by: string | null }>;
  audit_timeline: Array<{ created_at: string; action: string; outcome: string; actor: string | null; metadata: Record<string, unknown> }>;
}

export interface RateRow {
  contract_public_id: string;
  place_code: string;
  sector_code: string;
  market_name: string;
  seller_name: string;
  base_rate_tiyin: number;
  effective_today: EffectiveRate;
  period_count: number;
  next_change: { valid_from: string; amount_tiyin: number } | null;
}

export interface BillingHealth {
  as_of: string;
  last_successful_run: {
    run_id: string;
    billing_date: string;
    finished_at: string | null;
    charges_created: number;
  } | null;
  today_expected_contracts: number;
  today_generated_charges: number;
  today_total_payable_tiyin: number;
  missing_charges_count: number;
  missing_charges: Array<{
    contract_id: number;
    market_place_code: string;
    tenant_name: string;
  }>;
  runs_today: number;
  generation_errors: number;
  healthy: boolean;
}

// ---------------------------------------------------------------- 360° va xavfsizlik
// Backend: apps/users/views_admin.py · views_admin_roles.py
//          apps/reports/security_views.py · apps/notifications/admin_api.py

export interface RoleAssignmentRow {
  id: number;
  public_id: string;
  role: string;
  role_label: string;
  scope_level: "ORGANIZATION" | "MARKET" | "SECTOR" | "SELF";
  scope_label: string;
  organization_id: number | null;
  market_id: number | null;
  sector_id: number | null;
  status: "ACTIVE" | "REVOKED" | "EXPIRED";
  valid_from: string | null;
  valid_to: string | null;
  granted_by: string | null;
  revoked_by: string | null;
  note: string;
}

export interface RoleCatalogRow {
  role: string;
  label: string;
  scope_level: RoleAssignmentRow["scope_level"];
  permissions: string[];
  permission_count: number;
}

export interface RoleCatalog {
  roles: RoleCatalogRow[];
  permissions: Array<{ value: string; label: string }>;
  assignable: string[];
  self_service_roles: string[];
}

export interface UserContractRow {
  public_id: string;
  market_place: string;
  sector: string;
  market: string;
  daily_rate_tiyin: number;
  trade_type: string;
  start_date: string;
  end_date: string | null;
  status: string;
}

export interface SellerControlChannel {
  confirmed_count: number;
  confirmed_tiyin: number;
}

export interface SellerControl {
  as_of: string;
  today_charge_tiyin: number;
  today_charge_count: number;
  places: Array<{
    contract_public_id: string;
    market_place: string;
    sector: string;
    market: string;
    trade_type: string | null;
    daily_rate_tiyin: number;
    collector: { public_id: string; full_name: string } | null;
  }>;
  payments: {
    by_channel: Record<"cash" | "qr" | "online", SellerControlChannel>;
    reversed: { count: number; tiyin: number };
    pending: { count: number; tiyin: number };
  };
  cash_declarations: Record<string, { count: number; tiyin: number }>;
}

export interface UserDetail extends UserRow {
  last_login: string | null;
  notes: string;
  telegram_events: Array<{
    created_at: string;
    event_type: string;
    telegram_user_id: number | null;
    performed_by: string | null;
    reason: string;
  }>;
  role_assignments: RoleAssignmentRow[];
  tenants: Array<{
    id: number;
    public_id: string;
    display_name: string;
    market: string;
    market_id: number;
    status: string;
  }>;
  contracts: UserContractRow[];
  collector: null | {
    assignments: Array<{
      id: number;
      sector_id: number;
      sector: string;
      sector_name: string;
      market: string;
      status: string;
      valid_from: string | null;
      valid_to: string | null;
    }>;
    active_sectors: number;
  };
  cashier: null | { markets: Array<{ id: number; name: string }> };
  finance: null | {
    outstanding_tiyin: number;
    available_credit_tiyin: number;
    unpaid_charge_count: number;
    overdue_days: number;
    confirmed_payment_count: number;
    last_payment_at: string | null;
  };
  active_sessions: number;
  /** Sotuvchi nazorati — faqat qamrovdagi ijara profillari bo'yicha (backend hisoblaydi). */
  seller_control: SellerControl | null;
  audit_timeline: Array<{
    created_at: string;
    action: string;
    outcome: "SUCCESS" | "FAILURE";
    actor_label: string | null;
    metadata: Record<string, unknown>;
    before: Record<string, unknown> | null;
    after: Record<string, unknown> | null;
  }>;
}

export interface AdminSessionRow {
  jti: string;
  user_public_id: string;
  user_name: string;
  user_status: string;
  is_self: boolean;
  created_at: string;
  expires_at: string;
  last_used_at: string | null;
  revoked_at: string | null;
  ip_address: string | null;
  user_agent: string | null;
}

export interface SecurityEvent {
  id: number;
  created_at: string;
  action: string;
  outcome: "SUCCESS" | "FAILURE";
  actor_label: string | null;
  actor_role: string | null;
  entity_type: string | null;
  entity_id: string | null;
  ip_address: string | null;
  user_agent: string | null;
  request_id: string | null;
  metadata: Record<string, unknown>;
}

export interface SecurityOverview {
  window_hours: number;
  checked_at: string;
  summary: {
    failed_logins: number;
    lockouts: number;
    active_sessions: number;
    blocked_access_attempts: number;
    rebind_attempts: number;
    rejected_webhooks: number;
    sensitive_actions: number;
  };
  failed_logins: SecurityEvent[];
  failed_login_by_ip: Array<{ ip_address: string; count: number }>;
  identity_events: SecurityEvent[];
  sensitive_actions: SecurityEvent[];
  rejected_webhooks: Array<{
    received_at: string;
    provider: string;
    operation: string | null;
    processing_status: string;
    response_code: number;
    remote_ip: string | null;
    note: string | null;
  }>;
}

export interface AdminAccountRow {
  public_id: string;
  full_name: string;
  phone_normalized: string;
  status: string;
  last_login: string | null;
  active_sessions: number;
  roles: RoleAssignmentRow[];
}

export interface NotificationQueueRow {
  public_id: string;
  created_at: string;
  kind: string;
  recipient: string;
  recipient_public_id: string;
  telegram_status: string;
  attempt_count: number;
  available_at: string | null;
  last_attempt_at: string | null;
  sent_at: string | null;
  error: string | null;
  read_at: string | null;
  dedupe_key: string | null;
  retryable: boolean;
}

export interface NotificationHealth {
  configured: boolean;
  healthy: boolean;
  pending: number;
  processing: number;
  dead: number;
  sent_today: number;
  failed_today: number;
  stuck_processing: number;
  oldest_pending_age_seconds: number;
}

// ---------------------------------------------------------------- naqd zanjiri va operatsion markaz
// Backend: apps/reports/cash_chain*.py · center_views.py · operations_center.py

export interface LedgerRow {
  at: string;
  type: string;
  direction: "IN" | "OUT" | "HOLD";
  amount_tiyin: number;
  effect_tiyin: number;
  balance_after_tiyin: number;
  source_type: "PAYMENT" | "HANDOVER";
  source_public_id: string;
  link: string;
  seller: string | null;
  shop: string | null;
  reference?: string;
  actor?: string | null;
  note: string;
}

export interface CollectorLedger {
  opening_balance_tiyin: number;
  closing_balance_tiyin: number;
  totals: { in_tiyin: number; out_tiyin: number };
  current_balance_tiyin: number;
  consistent: boolean;
  pending_handover_tiyin: number;
  disputed_handover_tiyin: number;
  count: number;
  page: number;
  page_size: number;
  results: LedgerRow[];
}

export interface CollectorOverview {
  collector: {
    id: number;
    public_id: string;
    full_name: string;
    phone: string;
    status: string;
    telegram_linked: boolean;
    markets: string[];
    sectors: Array<{ id: number; code: string; name: string }>;
    last_activity_at: string | null;
  };
  kpis: {
    collected_today_tiyin: number | null;
    collected_week_tiyin: number | null;
    collected_month_tiyin: number | null;
    in_hand_tiyin: number | null;
    handed_over_today_tiyin: number | null;
    handed_over_total_tiyin: number | null;
    pending_handover_tiyin: number | null;
    pending_handover_count: number;
    disputed_handover_count: number;
    waiting_declaration_count: number;
    waiting_declaration_tiyin: number;
    rejected_declaration_count: number;
    confirmed_declaration_count: number;
    cancelled_declaration_count: number;
    declaration_count: number;
    disputed_declaration_count: number;
    /** Portfel joylarining bugungi hisoblanmalari (yig'im rejasi). */
    today_plan_tiyin: number;
    /** Reja − shu pattachi bugun olgan naqd; cashbox.view bo'lmasa null. */
    today_remaining_tiyin: number | null;
    portfolio_outstanding_tiyin: number;
    debtor_shop_count: number;
    assigned_shop_count: number;
    visited_today: number;
    unvisited_today: number;
    efficiency_pct: number | null;
    rank: number | null;
    rank_of: number;
  };
  alerts: Array<{ severity: "high" | "medium" | "low"; title: string; detail: string }>;
}

export interface CashCollectedRow {
  public_id: string;
  confirmed_at: string | null;
  business_date: string;
  seller: string | null;
  shop: string | null;
  sector: string | null;
  market: string | null;
  amount_tiyin: number;
  status: string;
  source: string;
  allocations: Array<{ billing_date: string; amount_tiyin: number }>;
  allocated_tiyin: number;
}

export interface CollectorVisits {
  date: string;
  route: Array<{ place_public_id: string; code: string; sector: string; order: number; seller: string | null; visited_at: string | null; result: string | null; note: string }>;
  visited: number;
  total: number;
  location_tracking: boolean;
  history: Array<{ visited_at: string; billing_date: string; code: string; sector: string; result: string; note: string }>;
}

export interface CollectorAssignmentRow {
  id: number;
  sector_id: number;
  sector: string;
  sector_name: string;
  market: string;
  status: string;
  valid_from: string | null;
  valid_to: string | null;
  assigned_by: string | null;
  revoke_reason: string | null;
  in_scope: boolean;
}

export interface CashChainStage {
  key: string;
  label: string;
  count: number;
  amount_tiyin: number;
  kind: "now" | "period";
  link: string;
  hint: string;
}

export interface CashChainBoard {
  date_from: string;
  date_to: string;
  cash_chain_available: boolean;
  stages: CashChainStage[];
  disputed_handovers: { count: number; amount_tiyin: number };
}

export interface ChainLedgerRow {
  at: string;
  type: string;
  direction: "IN" | "OUT" | "HOLD";
  seller: string | null;
  collector: string | null;
  cashier: string | null;
  shop: string | null;
  amount_tiyin: number;
  source_type: string;
  link: string;
  status: string;
  reference?: string | null;
  note?: string;
}

export interface DebtTraceRow {
  public_id: string;
  billing_date: string;
  contract_public_id: string;
  place: string;
  rate_tiyin: number;
  discount_tiyin: number;
  payable_tiyin: number;
  paid_tiyin: number;
  remaining_tiyin: number;
  status: string;
  source: string;
  age_days: number | null;
  note: string;
  allocations: Array<{
    payment_public_id: string;
    amount_tiyin: number;
    counted: boolean;
    payment_status: string;
    method: string;
    provider: string | null;
    source: string;
    collector: string | null;
    paid_at: string | null;
  }>;
}

export interface DebtTrace extends Paginated<DebtTraceRow> {
  as_of: string;
  summary: { outstanding_tiyin: number; open_charges: number };
  aging: Array<{ key: string; amount_tiyin: number; charge_count: number; debtor_count: number; share_pct: number | null }>;
  gaps?: Array<{ date: string; reason: string; detail: string }>;
}

export interface WorkItem {
  category: string;
  priority: "high" | "medium" | "low";
  title: string;
  object: string;
  detail: string;
  amount_tiyin: number | null;
  created_at: string | null;
  age_seconds: number | null;
  responsible_role: string;
  action: string;
  link: string;
}

export interface WorkQueue {
  count: number;
  page: number;
  page_size: number;
  results: WorkItem[];
  summary: Record<string, { count: number; high: number; amount_tiyin: number }>;
  categories: Record<string, string>;
}

export interface RiskEvent {
  key: string;
  type: string;
  severity: "high" | "medium" | "low";
  title: string;
  reason: string;
  entity: string;
  link: string;
  amount_tiyin: number | null;
  first_seen: string | null;
  last_seen: string | null;
  fingerprint: string;
  score: number;
  status: "OPEN" | "ACKNOWLEDGED" | "RESOLVED";
  review: { note: string; by: string; at: string } | null;
}

export interface RiskOverview {
  count: number;
  page: number;
  page_size: number;
  results: RiskEvent[];
  summary: { open: number; high_open: number; acknowledged: number; resolved: number; by_type: Record<string, number> };
  types: Record<string, string>;
}

export interface ActivityRow extends AuditRow {
  category: string | null;
  label: string;
}

export interface ProviderOverview {
  checked_at: string;
  providers: Array<{
    provider: "PAYME" | "CLICK";
    enabled: boolean;
    environment: string;
    stats_7d: { confirmed: number; pending: number; failed: number; reversed: number };
    success_rate: number | null;
    last_success_at: string | null;
    last_callback_at: string | null;
    callbacks_24h: number;
    failed_callbacks_24h: number;
    duplicates_7d: number;
    response_codes_7d: Array<{ response_code: number; processing_status: string; n: number }>;
  }>;
  settings: {
    mock_provider_enabled: boolean;
    payme_fiscal_configured: boolean;
    payment_session_ttl_seconds: number;
    pending_alert_minutes: number;
    min_amount_tiyin: number;
    max_amount_tiyin: number;
  };
}

export interface Maintenance {
  database: { size_bytes: number; wal_bytes: number; shm_bytes: number };
  cache: { backend: string; entries: number | null; max_entries: number | null };
  backups: Array<{ name: string; size_bytes: number; checksum_file: boolean }>;
  latest_backup_at: string | null;
  offsite_enabled: boolean;
  retention_days: number;
  services: Array<{ unit: string; active: string | null; sub?: string; since: string | null }>;
  notes: Array<{ id: number; created_at: string; category: string; body: string; author: string }>;
  can_trigger_backup: boolean;
}

export interface CalendarExceptionRow {
  id: number;
  market: string;
  market_id: number;
  date: string;
  kind: "NO_CHARGE" | "MARKET_CLOSED" | "ALTERNATE_RATE";
  alternate_rate_tiyin: number | null;
  reason: string;
  created_by: string | null;
  removable: boolean;
}

export interface BulkRatePreview {
  preview: boolean;
  summary: { contracts: number; eligible: number; daily_delta_tiyin: number; monthly_delta_tiyin: number };
  results?: Array<{ contract_public_id: string; place: string; seller: string; current_tiyin: number | null; new_tiyin: number | null; delta_tiyin: number | null; eligible: boolean; skip_reason: string | null }>;
  applied?: number;
}
