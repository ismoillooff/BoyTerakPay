/**
 * Sotuvchi kabineti — backend javoblarining tiplari.
 *
 * Summalar TIYINda; frontend faqat formatlaydi.
 */

export interface SellerShop {
  contract_public_id: string;
  market_place_id: number;
  market_place_code: string;
  market_place_status: string;
  sector_code: string;
  sector_name: string;
  market_name: string;
  daily_rate_tiyin: number;
  start_date: string;
  end_date: string | null;
  contract_status: string;
  collector: { full_name: string; phone: string } | null;
}

export interface SellerDebt {
  tenant_id?: number;
  as_of?: string;
  total_payable_tiyin?: number;
  total_paid_tiyin?: number;
  total_remaining_tiyin?: number;
  today_due_tiyin: number;
  previous_debt_tiyin: number;
  total_due_tiyin: number;
  available_credit_tiyin: number;
  unpaid_charge_count: number;
  oldest_unpaid_date: string | null;
  overdue_days: number;
}

export interface SellerToday {
  charge_public_id: string | null;
  amount_tiyin: number;
  status: string;
  has_charge: boolean;
}

export interface SellerChargeRow {
  public_id: string;
  billing_date: string;
  amount_tiyin: number;
  status: string;
}

export interface SellerDashboard {
  has_active_shop: boolean;
  as_of?: string;
  selected_contract?: string;
  shops: SellerShop[];
  shop?: SellerShop;
  today: SellerToday | null;
  debt: SellerDebt | null;
  recent: SellerChargeRow[];
  unread_notifications?: number;
}

export interface SellerMe {
  user: {
    public_id: string;
    full_name: string;
    phone_normalized: string;
    status: string;
  };
  telegram: { linked: boolean; username: string; linked_at: string | null };
  markets: { tenant_id: number; market_name: string }[];
  roles: string[];
  shops: SellerShop[];
}

export interface SellerUnpaidDay {
  public_id: string;
  billing_date: string;
  amount_tiyin: number;
  status: string;
}

export interface SellerDebtResponse {
  contract: string;
  summary: SellerDebt;
  unpaid_days: SellerUnpaidDay[];
}

export interface CalendarDay {
  date: string;
  is_today: boolean;
  is_future: boolean;
  status: string;
  amount_tiyin: number;
  public_id: string | null;
}

export interface CalendarResponse {
  year: number;
  month: number;
  days: CalendarDay[];
  totals: {
    charged_tiyin: number;
    unpaid_tiyin: number;
    paid_tiyin: number;
    charged_days: number;
  };
}

export interface SellerPaymentRow {
  payment_id: string;
  provider: string | null;
  method?: string;
  amount_tiyin: number;
  status: string;
  display_status: string;
  created_at: string;
  paid_at: string | null;
  market_place_code?: string | null;
}

export interface SellerPaymentDetail extends SellerPaymentRow {
  allocations: { billing_date: string; amount_tiyin: number }[];
  allocated_tiyin: number;
  debt_after: number;
}

export interface CashDeclarationRow {
  public_id: string;
  status: string;
  /** Sotuvchi tilidagi holat (backend hisoblaydi). */
  state?: "pending" | "confirmed" | "rejected" | "cancelled";
  amount_tiyin: number;
  market_place_code: string | null;
  collector_name: string;
  declared_at: string;
  resolved_at: string | null;
  rejection_reason: string;
  rejection_reason_label?: string | null;
  rejection_note?: string | null;
}

/** `GET /seller/cash-declarations/` — sahifalangan ro'yxat + kutilayotganlar xulosasi. */
export interface CashDeclarationsResponse extends Paginated<CashDeclarationRow> {
  summary?: {
    pending_count: number;
    pending_amount_tiyin: number;
    pending: CashDeclarationRow[];
    /** Oxirgi hal qilinganlar (tasdiqlangan / bekor qilingan). */
    recent_resolved?: CashDeclarationRow[];
  };
}

export interface TicketRow {
  public_id: string;
  reference: string;
  category: string;
  subject: string;
  status: string;
  created_at: string;
  last_message_at: string;
  market_place_code: string | null;
}

export interface TicketDetail extends TicketRow {
  is_open: boolean;
  messages: {
    public_id: string;
    author_role: string;
    author_label: string;
    body: string;
    created_at: string;
  }[];
}

export interface SupportMeta {
  categories: { value: string; label: string }[];
  statuses: { value: string; label: string }[];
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

export interface Paginated<T> {
  count: number;
  next: string | null;
  previous: string | null;
  results: T[];
}

export interface NotificationsResponse extends Paginated<NotificationRow> {
  unread_count: number;
}
