/** Naqd zanjiri hodisalari uchun umumiy nomlar va belgilar. */

import { Badge, type Tone } from "@/components/ui";

export const LEDGER_LABEL: Record<string, string> = {
  CASH_DECLARED: "Sotuvchi «berdim» dedi",
  DECLARATION_CONFIRMED: "Pattachi e'lonni tasdiqladi",
  DECLARATION_REJECTED: "E'lon rad etildi / nizo",
  CASH_COLLECTED: "Naqd qabul qilindi",
  PAYMENT_REVERSED: "To'lov bekor qilindi",
  CASH_RETURNED: "Kassadan qaytarildi (bekor qilingan to'lov)",
  HANDOVER_CREATED: "Kassaga yuborildi",
  HANDOVER_CONFIRMED: "Kassir qabul qildi",
  HANDOVER_DISPUTED: "Topshiriq nizoli",
  HANDOVER_CANCELLED: "Topshiriq bekor qilindi",
  CASHBOX_HANDOVER: "Kassa: topshiriq kirimi",
  CASHBOX_DEPOSIT: "Kassa: bankka topshirildi",
  CASHBOX_ADJUSTMENT: "Kassa: tuzatish",
  CASHBOX_REVERSAL: "Kassa: teskari yozuv",
};

const DIRECTION: Record<string, { label: string; tone: Tone }> = {
  IN: { label: "Kirim", tone: "success" },
  OUT: { label: "Chiqim", tone: "danger" },
  HOLD: { label: "Qoldiqqa ta'sirsiz", tone: "neutral" },
};

export function DirectionBadge({ value }: { value: string }) {
  const d = DIRECTION[value] ?? { label: value, tone: "neutral" as Tone };
  return <Badge value={value} label={d.label} tone={d.tone} />;
}
