/**
 * Operatsion ro'yxatlar konfiguratsiyasi.
 *
 * Har bir tur (to'lov, QR, naqd, topshirish, kassa, murojaat, muammo) uchun:
 * backend endpointi, qo'llab-quvvatlanadigan filtrlar va ustunlar. Filtr
 * nomlari backend query parametrlariga AYNAN mos (apps/reports/admin_operations.py,
 * apps/payments/admin_api.py) — boshqa nom yuborilsa backend jim e'tiborsiz qoldiradi.
 */

import type { ReactNode } from "react";

import { MoneyCell } from "@/components/MoneyCell";
import { StatusBadge } from "@/components/StatusBadge";
import { formatDate, formatDateTime } from "@/lib/format";

export type OpsKind = "payments" | "qr" | "cash" | "handovers" | "cashbox" | "support" | "issues";

// ---------------------------------------------------------------- qator tiplari
export interface PaymentRow {
  public_id: string;
  created_at: string;
  paid_at: string | null;
  business_date: string;
  amount_tiyin: number;
  method: string;
  provider: string | null;
  source: string;
  status: string;
  seller_name: string | null;
  market_place_code: string | null;
  provider_transaction_id: string | null;
}

export interface QrRow {
  public_id: string;
  created_at: string;
  collector: string;
  shop: string;
  sector: string;
  amount_tiyin: number;
  status: string;
  expires_at: string;
  first_opened_at: string | null;
  open_count: number;
  paid_at: string | null;
  payment_public_id: string | null;
}

export interface CashRow {
  public_id: string;
  declared_at: string;
  business_date: string;
  seller: string;
  shop: string | null;
  sector: string | null;
  collector: string;
  amount_tiyin: number;
  status: string;
  source: string;
  resolved_at: string | null;
  rejection_reason: string;
  rejection_note: string;
  payment_public_id: string | null;
}

export interface HandoverRow {
  public_id: string;
  reference: string;
  collector: string;
  cashier: string | null;
  market: string;
  market_id: number;
  amount_tiyin: number;
  counted_amount_tiyin: number | null;
  mismatch_tiyin: number | null;
  status: string;
  created_at: string;
  business_date: string;
  confirmed_at: string | null;
  disputed_at: string | null;
  dispute_note: string;
  resolution_note: string;
  cancel_reason: string;
  payment_count: number;
  balance_snapshot_tiyin: number | null;
}

export interface CashboxRow {
  public_id: string;
  created_at: string;
  business_date: string;
  market: string;
  market_id: number;
  entry_type: string;
  amount_tiyin: number;
  actor: string | null;
  reference: string | null;
  handover_public_id: string | null;
  note: string;
}

export interface TicketRow {
  public_id: string;
  reference: string;
  seller: string;
  market: string;
  shop: string | null;
  category: string;
  subject: string;
  status: string;
  created_at: string;
  last_message_at: string;
  assigned_to: string | null;
  priority: string;
}

export interface IssueRow {
  public_id: string;
  collector: string;
  market: string;
  sector: string;
  shop: string | null;
  seller: string | null;
  category: string;
  description: string;
  status: string;
  created_at: string;
  resolved_at: string | null;
  resolution_note: string;
}

export interface AuditEntry {
  created_at: string;
  action: string;
  outcome: string;
  actor: string | null;
  metadata: Record<string, unknown>;
}

// ---------------------------------------------------------------- lug'atlar
export const SOURCE_OPTIONS = ["COLLECTOR_CASH", "SELLER_DECLARED_CASH", "QR_SESSION", "SELLER_ONLINE", "ADMIN_MANUAL"];

export const SUPPORT_CATEGORY: Record<string, string> = {
  PAYMENT: "To'lov",
  DEBT: "Qarzdorlik",
  MARKET_PLACE: "Savdo joyi",
  CONTRACT: "Shartnoma",
  COLLECTOR: "Pattachi",
  TECHNICAL: "Texnik",
  SUGGESTION: "Taklif",
  OTHER: "Boshqa",
};

export const ISSUE_CATEGORY: Record<string, string> = {
  SHOP_CLOSED: "Joy yopiq",
  SELLER_ABSENT: "Sotuvchi yo'q",
  REFUSED_TO_PAY: "To'lashdan bosh tortdi",
  SELLER_CHANGED: "Sotuvchi almashgan",
  WRONG_PHONE: "Telefon noto'g'ri",
  WRONG_RATE: "Tarif noto'g'ri",
  WRONG_SHOP_DATA: "Joy ma'lumoti noto'g'ri",
  PAYMENT_PROBLEM: "To'lov muammosi",
  QR_NOT_WORKING: "QR ishlamadi",
  OTHER: "Boshqa",
};

export const TICKET_PRIORITY: Record<string, string> = {
  URGENT: "Shoshilinch",
  HIGH: "Yuqori",
  NORMAL: "Oddiy",
  LOW: "Past",
};

const PRIORITY_CLASS: Record<string, string> = {
  URGENT: "text-[var(--color-danger)] font-semibold",
  HIGH: "text-[var(--color-warning)] font-medium",
  NORMAL: "text-[var(--color-ink-soft)]",
  LOW: "text-[var(--color-ink-muted)]",
};

export const REJECTION_REASON: Record<string, string> = {
  NOT_RECEIVED: "Pulni olmadim",
  WRONG_AMOUNT: "Noto'g'ri summa",
  WRONG_COLLECTOR: "Noto'g'ri pattachi",
  OTHER: "Boshqa",
};

// ---------------------------------------------------------------- konfiguratsiya
export type FilterKey =
  | "status" | "market" | "sector" | "collector" | "cashier" | "provider" | "source" | "method"
  | "entry_type" | "category" | "dates" | "priority";

export interface Column<T> {
  label: string;
  align?: "left" | "right" | "center";
  render: (row: T) => ReactNode;
}

export interface OpsConfig<T> {
  title: string;
  description: string;
  endpoint: string;
  detailBase: string;
  searchPlaceholder: string;
  statuses: string[];
  filters: FilterKey[];
  categories?: Record<string, string>;
  /** Navbat turidagi ro'yxatlar avtomatik yangilanadi (ms). */
  refreshMs?: number;
  /** Backend `?export=csv` ni qo'llab-quvvatlaydi (fayl nomi). */
  exportName?: string;
  columns: Column<T>[];
}

const dash = <span className="text-[var(--color-ink-muted)]">—</span>;

export const PAYMENTS: OpsConfig<PaymentRow> = {
  title: "To'lovlar",
  exportName: "tolovlar.csv",
  description: "Barcha online va naqd to'lovlar, provayder izi va FIFO taqsimoti",
  endpoint: "/admin/payments/",
  detailBase: "/payments",
  searchPlaceholder: "Sotuvchi, joy yoki provayder ID",
  statuses: ["PENDING", "CONFIRMED", "FAILED", "REVERSED"],
  filters: ["status", "method", "provider", "source", "market", "sector", "collector", "dates"],
  columns: [
    { label: "Vaqt", render: (r) => <span className="num whitespace-nowrap text-xs">{formatDateTime(r.created_at)}</span> },
    { label: "Sotuvchi", render: (r) => <span className="font-medium">{r.seller_name ?? "—"}</span> },
    { label: "Joy", render: (r) => <span className="num">{r.market_place_code ?? "—"}</span> },
    { label: "Kanal", render: (r) => <StatusBadge value={r.provider ?? r.method} /> },
    { label: "Manba", render: (r) => <StatusBadge value={r.source} /> },
    { label: "Summa", align: "right", render: (r) => <MoneyCell tiyin={r.amount_tiyin} className="font-medium" /> },
    { label: "Holat", render: (r) => <StatusBadge value={r.status} /> },
  ],
};

export const QR: OpsConfig<QrRow> = {
  title: "QR to'lovlar",
  description: "Bir martalik sessiyalar. Maxfiy token hech qachon ko'rsatilmaydi.",
  endpoint: "/admin/qr/",
  detailBase: "/qr",
  searchPlaceholder: "Joy kodi yoki sotuvchi",
  statuses: ["ACTIVE", "PAID", "EXPIRED", "CANCELLED"],
  filters: ["status", "provider", "market", "sector", "collector", "dates"],
  columns: [
    { label: "Yaratildi", render: (r) => <span className="num whitespace-nowrap text-xs">{formatDateTime(r.created_at)}</span> },
    { label: "Pattachi", render: (r) => r.collector },
    { label: "Joy", render: (r) => <span className="num">{r.shop} <span className="text-xs text-[var(--color-ink-muted)]">{r.sector}</span></span> },
    { label: "Summa", align: "right", render: (r) => <MoneyCell tiyin={r.amount_tiyin} /> },
    { label: "Ochilgan", align: "right", render: (r) => <span className="num">{r.open_count || "—"}</span> },
    { label: "Holat", render: (r) => <StatusBadge value={r.status} /> },
    { label: "Tugaydi", render: (r) => <span className="num text-xs">{formatDateTime(r.expires_at)}</span> },
  ],
};

export const CASH: OpsConfig<CashRow> = {
  title: "Naqd e'lonlari",
  description: "Sotuvchi «berdim» e'loni → pattachi tasdig'i. E'lon to'lov emas: to'lov faqat pattachi tasdiqlaganda yaratiladi.",
  endpoint: "/admin/cash/",
  detailBase: "/cash",
  searchPlaceholder: "Sotuvchi yoki joy kodi",
  statuses: ["WAITING_COLLECTOR_CONFIRMATION", "COLLECTOR_CONFIRMED", "REJECTED", "DISPUTED", "CANCELLED"],
  filters: ["status", "market", "sector", "collector", "dates"],
  refreshMs: 60_000,
  columns: [
    { label: "E'lon qilindi", render: (r) => <span className="num whitespace-nowrap text-xs">{formatDateTime(r.declared_at)}</span> },
    { label: "Sotuvchi", render: (r) => <span className="font-medium">{r.seller}</span> },
    { label: "Joy", render: (r) => (r.shop ? <span className="num">{r.shop}</span> : dash) },
    { label: "Pattachi", render: (r) => r.collector },
    { label: "Summa", align: "right", render: (r) => <MoneyCell tiyin={r.amount_tiyin} /> },
    { label: "Holat", render: (r) => <StatusBadge value={r.status} /> },
  ],
};

export const HANDOVERS: OpsConfig<HandoverRow> = {
  title: "Kassaga topshirish",
  exportName: "topshiriqlar.csv",
  description: "Pattachi → kassir. Kassir sanab tasdiqlamaguncha pul pattachi javobgarligida qoladi.",
  endpoint: "/admin/handovers/",
  detailBase: "/handovers",
  searchPlaceholder: "Raqam: HO-10293",
  statuses: ["PENDING", "CONFIRMED", "DISPUTED", "CANCELLED"],
  filters: ["status", "market", "collector", "cashier", "dates"],
  refreshMs: 60_000,
  columns: [
    { label: "Raqam", render: (r) => <span className="num font-medium">{r.reference}</span> },
    { label: "Yaratildi", render: (r) => <span className="num whitespace-nowrap text-xs">{formatDateTime(r.created_at)}</span> },
    { label: "Pattachi", render: (r) => r.collector },
    { label: "Kassir", render: (r) => r.cashier ?? dash },
    { label: "Bozor", render: (r) => <span className="text-xs">{r.market}</span> },
    { label: "E'lon", align: "right", render: (r) => <MoneyCell tiyin={r.amount_tiyin} /> },
    {
      label: "Sanaldi",
      align: "right",
      render: (r) =>
        r.counted_amount_tiyin === null ? dash : (
          <MoneyCell tiyin={r.counted_amount_tiyin} tone={r.mismatch_tiyin ? "negative" : "default"} />
        ),
    },
    { label: "Holat", render: (r) => <StatusBadge value={r.status} /> },
  ],
};

export const CASHBOX: OpsConfig<CashboxRow> = {
  title: "Kassa jurnali",
  exportName: "kassa-jurnali.csv",
  description: "Append-only: kirim, bankka topshirish, tuzatish va teskari yozuvlar. Qoldiq faqat shu jurnaldan hisoblanadi.",
  endpoint: "/admin/cashbox/",
  detailBase: "/cashbox",
  searchPlaceholder: "Topshiriq raqami yoki izoh",
  statuses: [],
  filters: ["entry_type", "market", "cashier", "dates"],
  columns: [
    { label: "Vaqt", render: (r) => <span className="num whitespace-nowrap text-xs">{formatDateTime(r.created_at)}</span> },
    { label: "Biznes kuni", render: (r) => <span className="num text-xs">{formatDate(r.business_date)}</span> },
    { label: "Bozor", render: (r) => <span className="text-xs">{r.market}</span> },
    { label: "Tur", render: (r) => <StatusBadge value={r.entry_type} /> },
    { label: "Summa", align: "right", render: (r) => <MoneyCell tiyin={r.amount_tiyin} tone="auto" className="font-medium" /> },
    { label: "Operator", render: (r) => r.actor ?? dash },
    { label: "Manba / izoh", render: (r) => <span className="text-xs">{r.reference ?? r.note ?? "—"}</span> },
  ],
};

export const SUPPORT: OpsConfig<TicketRow> = {
  title: "Murojaatlar",
  exportName: "murojaatlar.csv",
  description: "Sotuvchilar bilan operator yozishmasi",
  endpoint: "/admin/support/",
  detailBase: "/support",
  searchPlaceholder: "Raqam, mavzu yoki sotuvchi",
  statuses: ["SUBMITTED", "IN_REVIEW", "ANSWERED", "CLOSED"],
  filters: ["status", "priority", "category", "market", "sector", "dates"],
  categories: SUPPORT_CATEGORY,
  refreshMs: 60_000,
  columns: [
    { label: "Raqam", render: (r) => <span className="num font-medium">{r.reference}</span> },
    { label: "Muhimlik", render: (r) => <span className={`text-xs ${PRIORITY_CLASS[r.priority] ?? ""}`}>{TICKET_PRIORITY[r.priority] ?? r.priority}</span> },
    { label: "Oxirgi xabar", render: (r) => <span className="num whitespace-nowrap text-xs">{formatDateTime(r.last_message_at)}</span> },
    { label: "Sotuvchi", render: (r) => r.seller },
    { label: "Tur", render: (r) => <span className="text-xs">{SUPPORT_CATEGORY[r.category] ?? r.category}</span> },
    { label: "Mavzu", render: (r) => <span className="line-clamp-1 max-w-[18rem]">{r.subject}</span> },
    { label: "Operator", render: (r) => r.assigned_to ?? <span className="text-xs text-[var(--color-warning)]">biriktirilmagan</span> },
    { label: "Holat", render: (r) => <StatusBadge value={r.status} /> },
  ],
};

export const ISSUES: OpsConfig<IssueRow> = {
  title: "Pattachi muammolari",
  description: "Maydondan yuborilgan operatsion muammolar",
  endpoint: "/admin/issues/",
  detailBase: "/issues",
  searchPlaceholder: "Tavsif, pattachi yoki joy",
  statuses: ["OPEN", "IN_REVIEW", "RESOLVED", "CLOSED"],
  filters: ["status", "category", "market", "sector", "collector", "dates"],
  categories: ISSUE_CATEGORY,
  refreshMs: 60_000,
  columns: [
    { label: "Vaqt", render: (r) => <span className="num whitespace-nowrap text-xs">{formatDateTime(r.created_at)}</span> },
    { label: "Pattachi", render: (r) => r.collector },
    { label: "Joy", render: (r) => <span className="num">{r.shop ?? r.sector}</span> },
    { label: "Tur", render: (r) => <span className="text-xs">{ISSUE_CATEGORY[r.category] ?? r.category}</span> },
    { label: "Tavsif", render: (r) => <span className="line-clamp-1 max-w-[20rem] text-xs text-[var(--color-ink-soft)]">{r.description || "—"}</span> },
    { label: "Holat", render: (r) => <StatusBadge value={r.status} /> },
  ],
};

// Har tur o'z qator tipi bilan; ro'yxat komponenti umumiy (qator turi `unknown`).
export const CONFIGS: Record<OpsKind, OpsConfig<never>> = {
  payments: PAYMENTS as OpsConfig<never>,
  qr: QR as OpsConfig<never>,
  cash: CASH as OpsConfig<never>,
  handovers: HANDOVERS as OpsConfig<never>,
  cashbox: CASHBOX as OpsConfig<never>,
  support: SUPPORT as OpsConfig<never>,
  issues: ISSUES as OpsConfig<never>,
};
