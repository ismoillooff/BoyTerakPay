import { api } from "@/shared/api/client";
import type { CashboxEntry, CashboxResponse, CashierDashboard, CashierMe, Handover, HistoryResponse, NotificationsResponse, Paginated } from "./types";

const BASE = "/cashier";
export function query(params: Record<string, string | number | undefined>) {
  const value = new URLSearchParams();
  Object.entries(params).forEach(([key, item]) => { if (item !== undefined && item !== "") value.set(key, String(item)); });
  return value.size ? `?${value}` : "";
}
export const cashierPaths = {
  me: `${BASE}/me/`, dashboard: `${BASE}/dashboard/`,
  handovers: (params: Record<string, string | number | undefined> = {}) => `${BASE}/handovers/${query(params)}`,
  handover: (id: string) => `${BASE}/handovers/${id}/`,
  history: (params: Record<string, string | number | undefined> = {}) => `${BASE}/history/${query(params)}`,
  cashbox: (params: Record<string, string | number | undefined> = {}) => `${BASE}/cashbox/${query(params)}`,
  cashboxEntry: (id: string) => `${BASE}/cashbox/${id}/`,
  notifications: (unread = false) => `${BASE}/notifications/${query({ unread: unread ? "1" : undefined })}`,
};
export const cashierApi = {
  me: () => api.get<CashierMe>(cashierPaths.me),
  dashboard: () => api.get<CashierDashboard>(cashierPaths.dashboard),
  handovers: (params: Record<string, string | number | undefined> = {}) => api.get<Paginated<Handover>>(cashierPaths.handovers(params)),
  handover: (id: string) => api.get<Handover>(cashierPaths.handover(id)),
  history: (params: Record<string, string | number | undefined> = {}) => api.get<HistoryResponse>(cashierPaths.history(params)),
  cashbox: () => api.get<CashboxResponse>(cashierPaths.cashbox()),
  cashboxEntry: (id: string) => api.get<CashboxEntry>(cashierPaths.cashboxEntry(id)),
  confirm: (id: string, amount: number, idempotencyKey: string) => api.post<Handover>(`${BASE}/handovers/${id}/confirm/`, { counted_amount_tiyin: amount, idempotency_key: idempotencyKey }),
  dispute: (id: string, body: { counted_amount_tiyin: number; reason: string; note?: string }) => api.post<Handover>(`${BASE}/handovers/${id}/dispute/`, body),
  notifications: (unread = false) => api.get<NotificationsResponse>(cashierPaths.notifications(unread)),
  markRead: (id: string) => api.post<{ changed: boolean; unread_count: number }>(`${BASE}/notifications/${id}/read/`),
  markAllRead: () => api.post<{ marked: number; unread_count: number }>(`${BASE}/notifications/read-all/`),
};
