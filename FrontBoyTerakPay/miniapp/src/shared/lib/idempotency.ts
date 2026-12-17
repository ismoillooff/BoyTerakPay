/**
 * Idempotentlik kaliti — ikki marta bosishdan himoya (48-bo'lim).
 *
 * Kalit AMAL BOSHLANGANDA bir marta yaratiladi va qayta urinishlarda
 * O'ZGARMAYDI. Aks holda tarmoq uzilib qayta yuborilganda server buni
 * yangi to'lov deb qabul qilardi.
 */

export function newIdempotencyKey(prefix: string): string {
  const random =
    typeof crypto !== "undefined" && "randomUUID" in crypto
      ? crypto.randomUUID()
      : `${Date.now()}-${Math.random().toString(36).slice(2)}`;
  return `${prefix}:${random}`.slice(0, 64);
}
