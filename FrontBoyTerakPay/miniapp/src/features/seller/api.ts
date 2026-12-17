/**
 * Sotuvchi kabineti API mijozi.
 *
 * Barcha yo'llar shu yerda — komponentlarda qattiq yozilgan URL bo'lmasin.
 * `contract` parametri tanlangan savdo joyini bildiradi; egalik baribir
 * backendda tekshiriladi (begona shartnoma → 404).
 */

import { api } from "@/shared/api/client";
import type {
  CalendarResponse,
  CashDeclarationRow,
  NotificationsResponse,
  Paginated,
  SellerDashboard,
  SellerDebtResponse,
  SellerMe,
  SellerPaymentDetail,
  SellerPaymentRow,
  SellerShop,
  SupportMeta,
  TicketDetail,
  TicketRow,
} from "@/features/seller/types";

function query(params: Record<string, string | number | undefined | null>): string {
  const search = new URLSearchParams();
  for (const [key, value] of Object.entries(params)) {
    if (value === undefined || value === null || value === "") continue;
    search.set(key, String(value));
  }
  const text = search.toString();
  return text ? `?${text}` : "";
}

const BASE = "/seller";

export const paths = {
  me: () => `${BASE}/me/`,
  dashboard: (contract?: string) => `${BASE}/dashboard/${query({ contract })}`,
  shops: () => `${BASE}/shops/`,
  shop: (contract: string) => `${BASE}/shops/${contract}/`,
  debt: (contract?: string) => `${BASE}/debt/${query({ contract })}`,
  charges: (params: Record<string, string | undefined>) =>
    `${BASE}/charges/${query(params)}`,
  calendar: (params: Record<string, string | number | undefined>) =>
    `${BASE}/calendar/${query(params)}`,
  payments: (params: Record<string, string | undefined>) =>
    `${BASE}/payments/${query(params)}`,
  payment: (publicId: string) => `${BASE}/payments/${publicId}/`,
  cashDeclarations: (params: Record<string, string | undefined>) =>
    `${BASE}/cash-declarations/${query(params)}`,
  support: (params: Record<string, string | undefined>) =>
    `${BASE}/support/${query(params)}`,
  supportMeta: () => `${BASE}/support/meta/`,
  ticket: (publicId: string) => `${BASE}/support/${publicId}/`,
  notifications: (params: Record<string, string | undefined>) =>
    `${BASE}/notifications/${query(params)}`,
};

export const sellerApi = {
  me: () => api.get<SellerMe>(paths.me()),
  dashboard: (contract?: string) => api.get<SellerDashboard>(paths.dashboard(contract)),
  shop: (contract: string) =>
    api.get<SellerShop & { rate_history: RateHistoryRow[] }>(paths.shop(contract)),
  debt: (contract?: string) => api.get<SellerDebtResponse>(paths.debt(contract)),
  calendar: (params: Record<string, string | number | undefined>) =>
    api.get<CalendarResponse>(paths.calendar(params)),
  payments: (params: Record<string, string | undefined>) =>
    api.get<Paginated<SellerPaymentRow>>(paths.payments(params)),
  payment: (publicId: string) => api.get<SellerPaymentDetail>(paths.payment(publicId)),
  support: (params: Record<string, string | undefined>) =>
    api.get<Paginated<TicketRow>>(paths.support(params)),
  supportMeta: () => api.get<SupportMeta>(paths.supportMeta()),
  ticket: (publicId: string) => api.get<TicketDetail>(paths.ticket(publicId)),
  notifications: (params: Record<string, string | undefined>) =>
    api.get<NotificationsResponse>(paths.notifications(params)),

  // --- yozuv amallari
  declareCash: (body: {
    amount_tiyin: number;
    contract?: string;
    idempotency_key: string;
    /** Kutilayotgan so'rov bor, sotuvchi ongli ravishda qo'shimcha yuboryapti. */
    additional?: boolean;
  }) => api.post<CashDeclarationRow>(`${BASE}/cash-declarations/`, body),
  /** Sotuvchi o'z KUTILAYOTGAN so'rovini qaytarib oladi. */
  cancelCash: (publicId: string) =>
    api.post<CashDeclarationRow>(`${BASE}/cash-declarations/${publicId}/cancel/`, {}),
  /** Barcha kutilayotgan so'rovlarni qaytarib olish. */
  cancelPendingCash: (contract?: string) =>
    api.post<{ cancelled: number }>(`${BASE}/cash-declarations/cancel-pending/`, contract ? { contract } : {}),

  createTicket: (body: {
    category: string;
    subject: string;
    body: string;
    contract?: string;
    attach_shop?: boolean;
  }) => api.post<TicketDetail>(`${BASE}/support/`, body),

  replyTicket: (publicId: string, body: { body: string }) =>
    api.post<TicketDetail>(`${BASE}/support/${publicId}/messages/`, body),

  markNotificationRead: (publicId: string) =>
    api.post<{ changed: boolean; unread_count: number }>(
      `${BASE}/notifications/${publicId}/read/`,
    ),
  markAllNotificationsRead: () =>
    api.post<{ marked: number; unread_count: number }>(
      `${BASE}/notifications/read-all/`,
    ),
};

export interface RateHistoryRow {
  amount_tiyin: number;
  valid_from: string;
  valid_to: string | null;
  is_current: boolean;
  reason: string;
}
