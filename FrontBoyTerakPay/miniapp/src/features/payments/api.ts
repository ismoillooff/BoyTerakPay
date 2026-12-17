/**
 * To'lov API mijozi.
 *
 * INVARIANT: bu modulda «to'lov muvaffaqiyatli» degan qarorni FRONTEND
 * qabul qilmaydi. Holat har doim backenddan o'qiladi — provayderdan
 * qaytish (`return_url`) tasdiq EMAS (F-9).
 */

import { api } from "@/shared/api/client";

export type PaymentProvider = "PAYME" | "CLICK" | "MOCK";

/** Backenddagi moliyaviy holat. */
export type PaymentStatus = "PENDING" | "CONFIRMED" | "FAILED" | "REVERSED";

/** Foydalanuvchiga ko'rsatiladigan holat — moliyaviy manba EMAS. */
export type PaymentDisplayStatus =
  | "PAID"
  | "PENDING"
  | "FAILED"
  | "CANCELLED"
  | "EXPIRED";

export interface PaymentRow {
  payment_id: string;
  provider: PaymentProvider | null;
  amount_tiyin: number;
  status: PaymentStatus;
  display_status: PaymentDisplayStatus;
  created_at: string;
  paid_at: string | null;
  expires_at: string | null;
  checkout_url?: string;
}

export interface ProvidersInfo {
  providers: PaymentProvider[];
  online_available: boolean;
  min_amount_tiyin: number;
  max_amount_tiyin: number;
}

export interface PublicPaymentStatus {
  payment_id: string;
  status: PaymentStatus;
  display_status: PaymentDisplayStatus;
  amount_tiyin: number;
  provider: PaymentProvider | null;
  paid_at: string | null;
}

export const paymentsApi = {
  providers: (signal?: AbortSignal) =>
    api.get<ProvidersInfo>("/seller/payments/providers/", signal),

  create: (
    body: {
      market_place_id?: number;
      contract?: string;
      amount_tiyin: number;
      provider: PaymentProvider;
    },
    signal?: AbortSignal,
  ) => api.post<PaymentRow>("/seller/payments/create/", body, signal),

  detail: (publicId: string, signal?: AbortSignal) =>
    api.get<PaymentRow>(`/seller/payments/${publicId}/`, signal),

  /**
   * Natija sahifasi uchun — autentifikatsiyasiz.
   *
   * Faqat holat va summa qaytadi; ijarachi yoki qarz ma'lumoti emas.
   */
  publicStatus: (publicId: string, signal?: AbortSignal) =>
    api.get<PublicPaymentStatus>(
      `/payments/public/${publicId}/status/`,
      signal,
    ),
};

/** Provayder tugmalari uchun ko'rinish ma'lumoti. */
export const PROVIDER_META: Record<
  PaymentProvider,
  { label: string; accent: string; text: string }
> = {
  // Rang va nom rasmiy brend ko'rinishiga yaqin tutiladi; logotip fayllari
  // brend qo'llanmasiga muvofiq alohida qo'shiladi.
  PAYME: { label: "Payme", accent: "#00CCCC", text: "#0B2C2C" },
  CLICK: { label: "Click", accent: "#00A9E0", text: "#FFFFFF" },
  MOCK: { label: "Test provayder", accent: "#6B7280", text: "#FFFFFF" },
};
