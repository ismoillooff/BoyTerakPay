/**
 * Pulni ko'rsatish.
 *
 * Backend TIYINda butun son beradi. Frontend uni QAYTA HISOBLAMAYDI —
 * faqat formatlaydi. Float arifmetikasi yo'q: qisqa ko'rinish ham butun
 * sonli bo'lish bilan quriladi.
 */

const MINOR = 100;

function groupDigits(value: number): string {
  return String(value).replace(/\B(?=(\d{3})+(?!\d))/g, " ");
}

export function formatUzs(tiyin: number): string {
  const negative = tiyin < 0;
  const abs = Math.abs(tiyin);
  const whole = Math.trunc(abs / MINOR);
  const minor = abs % MINOR;
  let text = groupDigits(whole);
  if (minor > 0) text += `,${String(minor).padStart(2, "0")}`;
  return `${negative ? "−" : ""}${text}`;
}

/** Summa + valyuta: «1 250 000 so'm». */
export function formatMoney(tiyin: number | null | undefined): string {
  if (tiyin === null || tiyin === undefined) return "—";
  return `${formatUzs(tiyin)} so'm`;
}

/**
 * Katta summalar uchun qisqa ko'rinish: «12,4 mln», «850 ming».
 * Butun sonli: 1 kasr xonasi o'ndan birlarda hisoblanadi (yaxlitlash pastga).
 */
export function formatUzsShort(tiyin: number): string {
  const negative = tiyin < 0;
  const som = Math.trunc(Math.abs(tiyin) / MINOR);
  const sign = negative ? "−" : "";
  if (som >= 1_000_000_000) {
    const tenths = Math.trunc(som / 100_000_000);
    return `${sign}${Math.trunc(tenths / 10)}${tenths % 10 ? `,${tenths % 10}` : ""} mlrd`;
  }
  if (som >= 1_000_000) {
    const tenths = Math.trunc(som / 100_000);
    return `${sign}${Math.trunc(tenths / 10)}${tenths % 10 ? `,${tenths % 10}` : ""} mln`;
  }
  if (som >= 10_000) return `${sign}${groupDigits(Math.trunc(som / 1000))} ming`;
  return `${sign}${groupDigits(som)}`;
}

/** Foiz (backend 1 kasr bilan beradi). null → «—» (maxraj nol — N/A). */
export function formatPercent(value: number | null | undefined, digits = 1): string {
  if (value === null || value === undefined) return "—";
  return `${value.toFixed(digits).replace(".", ",")}%`;
}

/** Kiritish maydonidan UZS → tiyin. Noto'g'ri kiritishda null. Float ishlatilmaydi. */
export function uzsToTiyin(input: string): number | null {
  const cleaned = input.replace(/\s/g, "").replace(",", ".");
  const match = /^(\d+)(?:\.(\d{1,2}))?$/.exec(cleaned);
  if (!match) return null;
  const whole = Number(match[1]);
  const minor = Number((match[2] ?? "").padEnd(2, "0") || "0");
  if (!Number.isSafeInteger(whole) || whole > Math.floor(Number.MAX_SAFE_INTEGER / MINOR)) return null;
  return whole * MINOR + minor;
}
