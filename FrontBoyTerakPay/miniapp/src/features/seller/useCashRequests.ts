/**
 * Sotuvchining «Naqd berdim» so'rovlari — holat HAR DOIM API'dan.
 *
 * Tugma holati (`Naqd berdim` / `So'rov yuborildi`) lokal holatga emas,
 * backend `summary.pending_count` ga tayanadi: boshqa qurilmadan yuborilgan
 * yoki pattachi hozirgina tasdiqlagan so'rov ham to'g'ri ko'rinadi.
 */

import { paths } from "@/features/seller/api";
import type { CashDeclarationRow, CashDeclarationsResponse } from "@/features/seller/types";
import { useResource } from "@/shared/lib/useResource";
import type { StatusTone } from "@/shared/ui/status";

export const CASH_PENDING_MESSAGE =
  "Avval yuborilgan naqd so'rovingiz pattachi tomonidan ko'rib chiqilmoqda.";

/**
 * Sotuvchi tilidagi holat — «So'rov yuborildi» oynasi va «Naqd so'rovlarim»
 * sahifasi BIR XIL yorliq va rangni ishlatadi.
 * DISPUTED — pattachi «olmadim» dedi: sotuvchi uchun «Bekor qilindi».
 */
export const CASH_STATUS_LABEL: Record<string, string> = {
  WAITING_COLLECTOR_CONFIRMATION: "Kutilmoqda",
  COLLECTOR_CONFIRMED: "Tasdiqlandi",
  DISPUTED: "Bekor qilindi",
  REJECTED: "Bekor qilindi",
  CANCELLED: "Qaytarib olindi",
};

/** Kutilmoqda — sariq, tasdiqlandi — yashil, bekor qilindi — qizil. */
export const CASH_STATUS_TONE: Record<string, StatusTone> = {
  WAITING_COLLECTOR_CONFIRMATION: "partial",
  COLLECTOR_CONFIRMED: "paid",
  DISPUTED: "unpaid",
  REJECTED: "unpaid",
  CANCELLED: "neutral",
};

export function useCashRequests(contract?: string, enabled = true) {
  const resource = useResource<CashDeclarationsResponse>(
    enabled ? paths.cashDeclarations({ contract, page_size: "5" }) : null,
  );
  const summary = resource.data?.summary;
  const pending: CashDeclarationRow[] =
    summary?.pending ??
    (resource.data?.results ?? []).filter((row) => row.status === "WAITING_COLLECTOR_CONFIRMATION");
  return {
    ...resource,
    rows: resource.data?.results ?? [],
    recentResolved: summary?.recent_resolved ?? [],
    pending,
    pendingCount: summary?.pending_count ?? pending.length,
    pendingAmount: summary?.pending_amount_tiyin ?? pending.reduce((sum, row) => sum + row.amount_tiyin, 0),
    hasPending: (summary?.pending_count ?? pending.length) > 0,
  };
}
