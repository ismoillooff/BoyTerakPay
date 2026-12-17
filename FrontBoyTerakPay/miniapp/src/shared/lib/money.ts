/**
 * Pulni ko'rsatish.
 *
 * Backend summalarni TIYINda (butun son) beradi. Frontend ularni hech qachon
 * float arifmetikasi bilan qayta hisoblamaydi — faqat formatlaydi.
 */

const MINOR_UNITS = 100;

export function formatUzs(tiyin: number, options: { withCurrency?: boolean } = {}): string {
  const { withCurrency = true } = options;
  const negative = tiyin < 0;
  const absolute = Math.abs(tiyin);
  const whole = Math.trunc(absolute / MINOR_UNITS);
  const minor = absolute % MINOR_UNITS;

  let text = whole.toLocaleString("ru-RU").replace(/ /g, " ");
  if (minor > 0) text += `,${String(minor).padStart(2, "0")}`;
  if (negative) text = `-${text}`;
  return withCurrency ? `${text} so'm` : text;
}
