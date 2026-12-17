/**
 * Pulni ko'rsatish.
 *
 * Backend summani TIYINda beradi. Frontend uni hech qachon qayta
 * hisoblamaydi — faqat formatlaydi (53-bo'lim).
 *
 * `tabular-nums` majburiy: ustunlardagi raqamlar bir-birining tagida
 * turishi kerak, aks holda pattachi summalarni ko'z bilan solishtira
 * olmaydi.
 */

import { formatUzs } from "@/shared/lib/money";

type Size = "sm" | "md" | "lg" | "xl" | "card" | "hero";

/*
  Shkala mobil ekran uchun.

  `hero` 30px — 34px da «9 999 999 999 so'm» 320px ekranga sig'masdi.
  320px da `clamp` orqali 26px ga tushadi (§97).
*/
const SIZES: Record<Size, string> = {
  sm: "text-[13px] leading-[18px]",
  md: "text-[15px] leading-5",
  lg: "text-[17px] leading-[22px]",
  xl: "text-[22px] leading-[26px]",
  /*
    Ro'yxat kartasidagi asosiy summa.

    Tor ekranda kichrayadi: 320px da yonidagi «To'lov olish» tugmasi bilan
    bir qatorda turadi va uning ustiga chiqmaydi (§97 da o'lchangan).
  */
  card: "text-[clamp(15px,4.6vw,22px)] leading-[1.2]",
  /*
    `hero` viewport bilan birga kichrayadi.

    320px da 12 xonali summa («10 001 499 999 so'm» — 19 belgi) 26px da
    sahifani gorizontal kengaytirib yuborardi. Pastki chegara shu
    holatdan kelib chiqib tanlangan va real brauzerda o'lchangan (§97).
  */
  hero: "text-[clamp(21px,6.8vw,30px)] leading-[1.14] tracking-[-0.01em]",
};

export function Money({
  tiyin,
  size = "md",
  currency = false,
  className = "",
  tone,
}: {
  tiyin: number;
  size?: Size;
  currency?: boolean;
  className?: string;
  tone?: "default" | "muted" | "positive" | "negative";
}) {
  const toneClass =
    tone === "muted"
      ? "text-[var(--color-text-2)]"
      : tone === "positive"
        ? "text-[var(--color-paid)]"
        : tone === "negative"
          ? "text-[var(--color-unpaid)]"
          : "";

  return (
    <span
      data-money=""
      className={`whitespace-nowrap font-bold ${SIZES[size]} ${toneClass} ${className}`}
    >
      {formatUzs(tiyin, { withCurrency: currency })}
    </span>
  );
}
