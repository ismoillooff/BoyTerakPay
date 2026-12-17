import type { CashDeclarationRow, SellerDashboard, SellerPaymentRow } from "@/features/seller/types";

const TODAY_LABELS: Record<string, string> = {
  UNPAID: "To'lanmagan",
  PARTIAL: "Qisman to'langan",
  PAID: "To'langan",
  NO_CHARGE: "Bugun to'lov hisoblanmagan",
};

export function getHomeState(data: SellerDashboard, payments: SellerPaymentRow[], cash: CashDeclarationRow[]) {
  const status = data.today?.status;
  const paid = status === "PAID";
  const noCharge = status === "NO_CHARGE";
  // These existing APIs are account-wide, not contract-filtered. Do not
  // pretend a cash declaration or payment proves today's selected charge paid.
  const pendingPayment = payments.find((row) => row.status === "PENDING" && row.display_status === "PENDING");
  const pendingCash = cash.find((row) => ["DECLARED", "WAITING_COLLECTOR_CONFIRMATION"].includes(row.status));
  return {
    paid,
    noCharge,
    known: Boolean(status && TODAY_LABELS[status]),
    label: status ? TODAY_LABELS[status] ?? "To'lov holati noma'lum" : "To'lov holati mavjud emas",
    pendingPayment,
    pendingCash,
    todayDue: data.debt?.today_due_tiyin ?? null,
    previousDebt: data.debt?.previous_debt_tiyin ?? null,
    totalDue: data.debt?.total_due_tiyin ?? null,
  };
}
