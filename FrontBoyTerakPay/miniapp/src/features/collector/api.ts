/**
 * Pattachi paneli API mijozi.
 *
 * Barcha yo'llar shu yerda — komponentlarda qattiq yozilgan URL bo'lmasin.
 * Sektor tanlovi so'rov parametri sifatida uzatiladi, LEKIN u xavfsizlik
 * chegarasi emas: backend baribir biriktirmalarni tekshiradi (44-bo'lim).
 */

import { api } from "@/shared/api/client";
import type {
  CashConfirmationsResponse,
  CashBalance,
  CashDeclarationRow,
  CollectionsResponse,
  CollectorMe,
  Dashboard,
  DayCloseSummary,
  DebtorsResponse,
  HandoverRow,
  IssueMeta,
  IssueRow,
  NotificationsResponse,
  Paginated,
  PaymentDetail,
  Performance,
  QrSession,
  RouteResponse,
  ShopDetail,
  ShopListResponse,
} from "@/features/collector/types";

const BASE = "/collector";

/** Bo'sh qiymatlarni tashlab, so'rov satrini yig'adi. */
export function query(params: Record<string, string | number | undefined | null>): string {
  const search = new URLSearchParams();
  for (const [key, value] of Object.entries(params)) {
    if (value === undefined || value === null || value === "") continue;
    search.set(key, String(value));
  }
  const text = search.toString();
  return text ? `?${text}` : "";
}

// ---------------------------------------------------------------- yo'llar
export const paths = {
  me: () => `${BASE}/me/`,
  assignments: () => `${BASE}/assignments/`,
  dashboard: (sector?: string) => `${BASE}/dashboard/${query({ sector })}`,
  shops: (params: Record<string, string | number | undefined>) =>
    `${BASE}/shops/${query(params)}`,
  shop: (publicId: string, sector?: string) =>
    `${BASE}/shops/${publicId}/${query({ sector })}`,
  debtors: (params: Record<string, string | undefined>) =>
    `${BASE}/debtors/${query(params)}`,
  route: (sector?: string) => `${BASE}/route/${query({ sector })}`,
  qrSession: (publicId: string) => `${BASE}/payment-sessions/${publicId}/`,
  cashConfirmations: (params: Record<string, string | undefined>) =>
    `${BASE}/cash-confirmations/${query(params)}`,
  cashConfirmation: (publicId: string) => `${BASE}/cash-confirmations/${publicId}/`,
  collections: (params: Record<string, string | number | undefined>) =>
    `${BASE}/collections/${query(params)}`,
  collection: (publicId: string) => `${BASE}/collections/${publicId}/`,
  cashBalance: (sector?: string) => `${BASE}/cash-balance/${query({ sector })}`,
  handovers: (params: Record<string, string | undefined>) =>
    `${BASE}/handovers/${query(params)}`,
  handover: (publicId: string) => `${BASE}/handovers/${publicId}/`,
  issues: (params: Record<string, string | undefined>) =>
    `${BASE}/issues/${query(params)}`,
  issuesMeta: () => `${BASE}/issues/meta/`,
  notifications: (params: Record<string, string | undefined>) =>
    `${BASE}/notifications/${query(params)}`,
  performance: (sector?: string) => `${BASE}/performance/${query({ sector })}`,
  dayClose: (sector?: string) => `${BASE}/day-close/${query({ sector })}`,
};

// ---------------------------------------------------------------- amallar
export const collectorApi = {
  me: () => api.get<CollectorMe>(paths.me()),
  dashboard: (sector?: string) => api.get<Dashboard>(paths.dashboard(sector)),
  shops: (params: Record<string, string | number | undefined>) =>
    api.get<ShopListResponse>(paths.shops(params)),
  shop: (publicId: string, sector?: string) =>
    api.get<ShopDetail>(paths.shop(publicId, sector)),
  debtors: (params: Record<string, string | undefined>) =>
    api.get<DebtorsResponse>(paths.debtors(params)),
  route: (sector?: string) => api.get<RouteResponse>(paths.route(sector)),
  performance: (sector?: string) => api.get<Performance>(paths.performance(sector)),
  issuesMeta: () => api.get<IssueMeta>(paths.issuesMeta()),
  cashBalance: (sector?: string) => api.get<CashBalance>(paths.cashBalance(sector)),
  collections: (params: Record<string, string | number | undefined>) =>
    api.get<CollectionsResponse>(paths.collections(params)),
  collection: (publicId: string) => api.get<PaymentDetail>(paths.collection(publicId)),
  cashConfirmations: (params: Record<string, string | undefined>) =>
    api.get<CashConfirmationsResponse>(paths.cashConfirmations(params)),
  handovers: (params: Record<string, string | undefined>) =>
    api.get<Paginated<HandoverRow>>(paths.handovers(params)),
  issues: (params: Record<string, string | undefined>) =>
    api.get<Paginated<IssueRow>>(paths.issues(params)),
  notifications: (params: Record<string, string | undefined>) =>
    api.get<NotificationsResponse>(paths.notifications(params)),

  // --- moliyaviy amallar: har birida idempotentlik kaliti (48-bo'lim)
  createQr: (body: {
    market_place: string;
    amount_tiyin: number;
    preset: "today" | "total" | "custom";
    idempotency_key: string;
  }) => api.post<QrSession>(`${BASE}/payment-sessions/`, body),

  qrSession: (publicId: string) => api.get<QrSession>(paths.qrSession(publicId)),

  cancelQr: (publicId: string) =>
    api.post<QrSession>(`${BASE}/payment-sessions/${publicId}/cancel/`),

  takeCash: (body: {
    market_place: string;
    amount_tiyin: number;
    preset: "today" | "total" | "custom";
    note?: string;
    idempotency_key: string;
  }) => api.post<CashDeclarationRow>(`${BASE}/cash-payments/`, body),

  confirmCash: (publicId: string) =>
    api.post<CashDeclarationRow>(
      `${BASE}/cash-confirmations/${publicId}/confirm/`,
    ),

  rejectCash: (publicId: string, body: { reason: string; note?: string }) =>
    api.post<CashDeclarationRow>(
      `${BASE}/cash-confirmations/${publicId}/reject/`,
      body,
    ),

  createHandover: (body: {
    amount_tiyin: number;
    note?: string;
    idempotency_key: string;
  }) => api.post<HandoverRow>(`${BASE}/handovers/`, body),

  createIssue: (body: {
    category: string;
    description?: string;
    market_place?: string;
    sector?: string;
    idempotency_key: string;
  }) => api.post<IssueRow>(`${BASE}/issues/`, body),

  recordVisit: (publicId: string, body: { result: string; note?: string }) =>
    api.post<{ result: string; visited_at: string }>(
      `${BASE}/shops/${publicId}/visit/`,
      body,
    ),

  dayClose: (sector?: string) => api.get<DayCloseSummary>(paths.dayClose(sector)),
  closeDay: (body: { note?: string }, sector?: string) =>
    api.post<DayCloseSummary>(paths.dayClose(sector), body),

  markNotificationRead: (publicId: string) =>
    api.post<{ changed: boolean; unread_count: number }>(
      `${BASE}/notifications/${publicId}/read/`,
    ),
  markAllNotificationsRead: () =>
    api.post<{ marked: number; unread_count: number }>(
      `${BASE}/notifications/read-all/`,
    ),
};
