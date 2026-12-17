/**
 * Kassir paneli (`/kassir`) — backend `/api/v1/cashier/*` javob turlari.
 * Barcha pul maydonlari — butun TIYIN (`*_tiyin`).
 */

export type HandoverStatus = "PENDING" | "CONFIRMED" | "DISPUTED" | "CANCELLED";

export interface HandoverRow {
  public_id: string;
  reference: string;
  status: HandoverStatus;
  amount_tiyin: number;
  counted_amount_tiyin: number | null;
  mismatch_tiyin: number | null;
  collector_name: string;
  collector_phone_masked: string;
  sector_name: string;
  market_name: string;
  payment_count: number;
  business_date: string;
  created_at: string;
  confirmed_at: string | null;
  disputed_at: string | null;
  cashier_name: string | null;
  dispute_note: string;
  note: string;
}

export interface AuditEvent {
  at: string;
  action: string;
  label: string;
  outcome: string;
  actor: string | null;
  metadata: Record<string, unknown>;
}

export interface HandoverDetail extends HandoverRow {
  collector_note: string | null;
  cashier_note: string | null;
  resolution_note: string | null;
  resolved_by_name: string | null;
  cancel_reason: string | null;
  cashbox_entry: { public_id: string; amount_tiyin: number; business_date: string; created_at: string; actor_name: string } | null;
  audit_timeline: AuditEvent[];
}

export interface Page<T> {
  count: number;
  next: string | null;
  previous: string | null;
  results: T[];
}

export interface KassirDashboard {
  as_of: string;
  today_received_tiyin: number;
  pending: { amount_tiyin: number; count: number };
  confirmed_today: { amount_tiyin: number; count: number };
  disputed: { amount_tiyin: number; count: number };
  cashbox_balance_tiyin: number;
  unread_notifications: number;
  deposited_today_tiyin: number;
  recent_confirmed: HandoverRow[];
  recent_disputes: HandoverRow[];
  oldest_pending_at: string | null;
  stale_pending_count: number;
}

export interface LedgerRow {
  public_id: string;
  created_at: string;
  business_date: string;
  entry_type: string;
  entry_type_label: string;
  in_tiyin: number;
  out_tiyin: number;
  amount_tiyin: number;
  balance_after_tiyin: number;
  market_name: string;
  source: { type: string; public_id: string | null; label: string; collector_name: string | null } | null;
  actor_name: string;
  note: string;
}

export interface DepositRow {
  public_id: string;
  created_at: string;
  business_date: string;
  amount_tiyin: number;
  market_name: string;
  note: string;
  actor_name: string;
}

export interface KassirCollector {
  public_id: string;
  full_name: string;
  phone_masked: string;
  status: string;
  today_handed_over_tiyin: number;
  pending_tiyin: number;
  pending_count: number;
  disputed_tiyin: number;
  disputed_count: number;
  handover_count: number;
  last_handover_at: string | null;
  cash_in_hand_tiyin: number | null;
}

export interface DisputeRow extends HandoverRow {
  difference_tiyin: number;
  reason_code: string | null;
  reason_text: string;
  resolution_note: string | null;
  resolved_by_name: string | null;
}

export interface DaySummary {
  business_date: string;
  market: { public_id: string; name: string; code: string };
  received_tiyin: number;
  received_count: number;
  received_by_me_tiyin: number;
  received_by_me_count: number;
  deposited_tiyin: number;
  ending_balance_tiyin: number;
  pending_count: number;
  pending_tiyin: number;
  disputed_count: number;
  disputed_tiyin: number;
}

export interface DayCloseRecord {
  public_id: string;
  business_date: string;
  market_name: string;
  received_tiyin: number;
  received_count: number;
  deposited_tiyin: number;
  ending_balance_tiyin: number;
  pending_count: number;
  pending_tiyin: number;
  disputed_count: number;
  disputed_tiyin: number;
  acknowledged_open: boolean;
  note: string;
  closed_at: string;
}

export interface KassirNotification {
  public_id: string;
  kind: string;
  title: string;
  body: string;
  created_at: string;
  read_at: string | null;
  link?: Record<string, unknown> | null;
}

export interface KassirProfile {
  public_id: string;
  full_name: string;
  phone: string;
  status: string;
  telegram_linked: boolean;
  roles: string[];
  markets: Array<{ public_id: string; name: string; code: string; organization_name: string }>;
  sessions: Array<{ created_at: string; last_used_at: string | null; expires_at: string; ip_address: string | null; user_agent: string }>;
  last_activity_at: string | null;
}

export const DISPUTE_REASONS: Array<{ value: string; label: string }> = [
  { value: "AMOUNT_MISMATCH", label: "Summa mos emas" },
  { value: "INCOMPLETE_CASH", label: "Pul to'liq emas" },
  { value: "INVALID_DETAILS", label: "Ma'lumot noto'g'ri" },
  { value: "OTHER", label: "Boshqa sabab" },
];

export const HANDOVER_STATUS_LABEL: Record<HandoverStatus, string> = {
  PENDING: "Kutilmoqda",
  CONFIRMED: "Qabul qilingan",
  DISPUTED: "Nizoli",
  CANCELLED: "Bekor qilingan",
};
