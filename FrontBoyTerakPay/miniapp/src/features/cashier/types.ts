export interface CashierMe {
  user: { public_id: string; full_name: string; phone_masked: string; telegram_linked: boolean };
  role: "CASHIER";
  markets: { public_id: string; name: string; organization_name: string }[];
  sectors: { public_id: string; name: string; code: string; market_name: string }[];
  pending_handovers_tiyin: number;
  pending_handovers_count: number;
  cashbox_balance_tiyin: number;
  unread_notifications: number;
}

export interface CashierDashboard {
  as_of: string;
  today_received_tiyin: number;
  pending: { amount_tiyin: number; count: number };
  confirmed_today: { amount_tiyin: number; count: number };
  disputed: { amount_tiyin: number; count: number };
  cashbox_balance_tiyin: number;
  unread_notifications: number;
}

export interface Handover {
  public_id: string; reference: string; status: string; amount_tiyin: number;
  counted_amount_tiyin: number | null; mismatch_tiyin: number | null;
  collector_name: string; collector_phone_masked: string; sector_name: string;
  sector_names: string[]; market_name: string; payment_count: number;
  balance_snapshot_tiyin: number; business_date: string; created_at: string;
  confirmed_at: string | null; disputed_at: string | null; cashier_name: string | null;
  dispute_note: string; note: string;
}

export interface Paginated<T> { count: number; next: string | null; previous: string | null; results: T[] }
export interface HistoryResponse extends Paginated<Handover> {
  summary: { confirmed_amount: number; confirmed_count: number; disputed_amount: number; disputed_count: number };
}
export interface CashboxEntry {
  public_id: string; entry_type: string; amount_tiyin: number; market_name: string;
  handover_public_id: string | null; handover_reference: string | null;
  actor_name: string; business_date: string; note: string; created_at: string;
}
export interface CashboxResponse {
  as_of: string; balance_tiyin: number; today_in_tiyin: number;
  today_adjustments_tiyin: number; confirmed_handovers_count: number;
  entries: CashboxEntry[]; count: number; next: string | null; previous: string | null;
}
export interface NotificationRow {
  public_id: string; kind: string; title: string; body: string;
  link: { screen?: string; public_id?: string }; created_at: string;
  read_at: string | null; is_read: boolean;
}
export interface NotificationsResponse extends Paginated<NotificationRow> { unread_count: number }
