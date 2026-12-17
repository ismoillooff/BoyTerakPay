/** Sana, telefon va matn formatlash. */

export function formatDate(value: string | null | undefined): string {
  if (!value) return "—";
  return new Date(value).toLocaleDateString("ru-RU", {
    timeZone: "Asia/Tashkent",
    day: "2-digit",
    month: "2-digit",
    year: "numeric",
  });
}

export function formatDateTime(value: string | null | undefined): string {
  if (!value) return "—";
  return new Date(value).toLocaleString("ru-RU", {
    timeZone: "Asia/Tashkent",
    day: "2-digit",
    month: "2-digit",
    year: "numeric",
    hour: "2-digit",
    minute: "2-digit",
  });
}

export function formatDayShort(iso: string): string {
  return `${iso.slice(8, 10)}.${iso.slice(5, 7)}`;
}

export function todayIso(): string {
  return new Intl.DateTimeFormat("en-CA", {
    timeZone: "Asia/Tashkent", year: "numeric", month: "2-digit", day: "2-digit",
  }).format(new Date());
}

/** +998901234567 → +998 90 123 45 67 */
export function formatPhone(phone: string): string {
  const match = /^\+998(\d{2})(\d{3})(\d{2})(\d{2})$/.exec(phone);
  return match ? `+998 ${match[1]} ${match[2]} ${match[3]} ${match[4]}` : phone;
}

/** Davomiylik: 45 → «45 son», 600 → «10 daq», 7200 → «2 soat», 172800 → «2 kun». */
export function formatAge(seconds: number | null | undefined): string {
  if (seconds === null || seconds === undefined) return "—";
  if (seconds < 60) return `${seconds} son`;
  if (seconds < 3600) return `${Math.floor(seconds / 60)} daq`;
  if (seconds < 86400) return `${Math.floor(seconds / 3600)} soat`;
  return `${Math.floor(seconds / 86400)} kun`;
}

/** Oldingi vaqt: «5 daq oldin». */
export function formatAgo(value: string | null | undefined): string {
  if (!value) return "—";
  const seconds = Math.max(0, Math.floor((Date.now() - new Date(value).getTime()) / 1000));
  return seconds < 60 ? "hozirgina" : `${formatAge(seconds)} oldin`;
}

const MONTHS = ["yan", "fev", "mar", "apr", "may", "iyn", "iyl", "avg", "sen", "okt", "noy", "dek"];

/** Grafik o'qi yorlig'i bo'lak turiga qarab: kun «15.09», hafta «15.09», oy «sen 26». */
export function formatBucket(dateFrom: string, granularity: string): string {
  if (granularity === "month") return `${MONTHS[Number(dateFrom.slice(5, 7)) - 1]} ${dateFrom.slice(2, 4)}`;
  return formatDayShort(dateFrom);
}

/** Tooltip uchun to'liq bo'lak nomi. */
export function formatBucketLong(dateFrom: string, dateTo: string, granularity: string): string {
  const d = (iso: string) => `${iso.slice(8, 10)}.${iso.slice(5, 7)}.${iso.slice(0, 4)}`;
  if (granularity === "day" || dateFrom === dateTo) return d(dateFrom);
  return `${d(dateFrom)} – ${d(dateTo)}`;
}
