/**
 * Ikon to'plami.
 *
 * QAROR: kutubxona qo'shilmaydi. Kerakli ~35 ta ikon shu yerda, bitta
 * chiziq tilida yozilgan — `lucide-react` bundle'ga 50 KB+ qo'shardi,
 * bu esa bozorda sust internetda ochiladigan ilova uchun qimmat (§74).
 *
 * Barcha ikonlar:
 *   - `viewBox="0 0 24 24"`, 1.75 qalinlik, yumaloq uchlar;
 *   - `currentColor` — rang kontekstdan keladi;
 *   - `aria-hidden` — ma'no yonidagi matnda bo'ladi (§73).
 *
 * Emoji UI ikoni sifatida ISHLATILMAYDI: u platformalar aro turlicha
 * chiziladi, rangini boshqarib bo'lmaydi va ilovani o'yinchoqqa
 * o'xshatadi.
 */

import type { SVGProps } from "react";

export type IconName =
  | "home" | "home-fill"
  | "users" | "users-fill"
  | "wallet" | "wallet-fill"
  | "bank" | "bank-fill"
  | "user" | "user-fill"
  | "card" | "card-fill"
  | "store" | "store-fill"
  | "mail" | "mail-fill"
  | "qr" | "cash" | "alert-circle" | "check-circle" | "route" | "upload"
  | "calendar" | "receipt" | "help" | "bell" | "chevron-right"
  | "chevron-left" | "chevron-down" | "search" | "sliders" | "plus" | "close"
  | "arrow-right" | "refresh" | "clock" | "alert-triangle" | "info" | "lock"
  | "inbox" | "trending-up" | "logout" | "globe" | "shield" | "phone"
  | "message" | "flag" | "check" | "minus" | "download" | "map-pin";

type Props = SVGProps<SVGSVGElement> & { name: IconName; size?: number };

/** Chiziqli ikonlar — `d` atributi. */
const STROKE: Partial<Record<IconName, string>> = {
  home: "M3.5 10.5 12 4l8.5 6.5V19a1.5 1.5 0 0 1-1.5 1.5h-3.5v-6h-7v6H5A1.5 1.5 0 0 1 3.5 19z",
  users:
    "M15.5 20v-1.6a3.4 3.4 0 0 0-3.4-3.4H6.9a3.4 3.4 0 0 0-3.4 3.4V20M9.5 11.5a3.5 3.5 0 1 0 0-7 3.5 3.5 0 0 0 0 7M20.5 20v-1.6a3.4 3.4 0 0 0-2.6-3.3M15.5 4.6a3.4 3.4 0 0 1 0 6.6",
  wallet:
    "M3.5 8.5A2 2 0 0 1 5.5 6.5h13a2 2 0 0 1 2 2v9a2 2 0 0 1-2 2h-13a2 2 0 0 1-2-2zM3.5 10.5h17M16.5 14.5h1.5",
  bank: "M4 10.5h16M5.5 10.5V17M10 10.5V17M14 10.5V17M18.5 10.5V17M3 20h18M12 3.5 21 8H3z",
  user: "M20 20.5v-1.8a4.2 4.2 0 0 0-4.2-4.2H8.2A4.2 4.2 0 0 0 4 18.7v1.8M12 11.5a3.75 3.75 0 1 0 0-7.5 3.75 3.75 0 0 0 0 7.5",
  card: "M3.5 7.5A2 2 0 0 1 5.5 5.5h13a2 2 0 0 1 2 2v9a2 2 0 0 1-2 2h-13a2 2 0 0 1-2-2zM3.5 10h17M7 14.5h3",
  store:
    "M3.2 9h17.6l-1.3-4A1.5 1.5 0 0 0 18 4H6a1.5 1.5 0 0 0-1.5 1zM5 9v10a1.5 1.5 0 0 0 1.5 1.5h11A1.5 1.5 0 0 0 19 19V9M9.5 20.5V14h5v6.5",
  mail: "M3.5 7.5A2 2 0 0 1 5.5 5.5h13a2 2 0 0 1 2 2v9a2 2 0 0 1-2 2h-13a2 2 0 0 1-2-2zM4 7l8 6 8-6",
  qr: "M4.25 4.25h5.5v5.5h-5.5zM14.25 4.25h5.5v5.5h-5.5zM4.25 14.25h5.5v5.5h-5.5zM14.25 14.25h2.25v2.25h-2.25zM17.5 17.5h2.25v2.25h-2.25zM14.25 19.75h1M19.75 14.25v1",
  cash: "M3.5 7.5A1.5 1.5 0 0 1 5 6h14a1.5 1.5 0 0 1 1.5 1.5v9A1.5 1.5 0 0 1 19 18H5a1.5 1.5 0 0 1-1.5-1.5zM12 14.5a2.5 2.5 0 1 0 0-5 2.5 2.5 0 0 0 0 5M6.5 9v6M17.5 9v6",
  "alert-circle": "M12 8v5M12 16.2v.1M12 20.5a8.5 8.5 0 1 0 0-17 8.5 8.5 0 0 0 0 17",
  "check-circle": "M20.5 11.3V12a8.5 8.5 0 1 1-5-7.8M21 5l-9 9-2.7-2.7",
  route:
    "M6.5 8.5a2.5 2.5 0 1 0 0-5 2.5 2.5 0 0 0 0 5M17.5 20.5a2.5 2.5 0 1 0 0-5 2.5 2.5 0 0 0 0 5M6.5 8.5v3a3 3 0 0 0 3 3h5a3 3 0 0 1 3 3v0.5",
  upload: "M20.5 15.5V19a1.5 1.5 0 0 1-1.5 1.5H5A1.5 1.5 0 0 1 3.5 19v-3.5M16 8l-4-4-4 4M12 4.5V15",
  download: "M20.5 15.5V19a1.5 1.5 0 0 1-1.5 1.5H5A1.5 1.5 0 0 1 3.5 19v-3.5M8 11l4 4 4-4M12 15V4.5",
  calendar:
    "M5.5 5.5h13A1.5 1.5 0 0 1 20 7v12a1.5 1.5 0 0 1-1.5 1.5h-13A1.5 1.5 0 0 1 4 19V7a1.5 1.5 0 0 1 1.5-1.5M8 3.5V7M16 3.5V7M4 10.5h16",
  receipt:
    "M6 3.5h12v17l-2.4-1.6-2.4 1.6-2.4-1.6-2.4 1.6zM9 8.5h6M9 12.5h6",
  help: "M12 20.5a8.5 8.5 0 1 0 0-17 8.5 8.5 0 0 0 0 17M9.6 9.4a2.5 2.5 0 0 1 4.85.83c0 1.67-2.45 2.5-2.45 2.5M12 16.3v.1",
  bell: "M18 8.5a6 6 0 1 0-12 0c0 5-2 6.5-2 6.5h16s-2-1.5-2-6.5M13.7 19a2 2 0 0 1-3.4 0",
  "chevron-right": "m9.5 5.5 6.5 6.5-6.5 6.5",
  "chevron-left": "m14.5 5.5-6.5 6.5 6.5 6.5",
  "chevron-down": "m5.5 9.5 6.5 6.5 6.5-6.5",
  search: "M11 18.5a7.5 7.5 0 1 0 0-15 7.5 7.5 0 0 0 0 15M20.5 20.5l-4.2-4.2",
  sliders: "M4 7h11M19 7h1M4 17h5M13 17h7M17 4.5v5M9 14.5v5",
  plus: "M12 5v14M5 12h14",
  close: "M6 6l12 12M18 6 6 18",
  "arrow-right": "M4.5 12h15M13 5.5l6.5 6.5-6.5 6.5",
  refresh: "M20.5 12a8.5 8.5 0 1 1-2.6-6.1M20.5 4v5h-5",
  clock: "M12 20.5a8.5 8.5 0 1 0 0-17 8.5 8.5 0 0 0 0 17M12 7.5V12l3 1.8",
  "alert-triangle":
    "M10.3 4.3 2.8 17a2 2 0 0 0 1.7 3h15a2 2 0 0 0 1.7-3l-7.5-12.7a2 2 0 0 0-3.4 0M12 9.5v4M12 17.2v.1",
  info: "M12 20.5a8.5 8.5 0 1 0 0-17 8.5 8.5 0 0 0 0 17M12 16v-4.5M12 8.3v.1",
  lock: "M6.5 10.5h11a1.5 1.5 0 0 1 1.5 1.5v7a1.5 1.5 0 0 1-1.5 1.5h-11A1.5 1.5 0 0 1 5 19v-7a1.5 1.5 0 0 1 1.5-1.5M8 10.5V7.5a4 4 0 1 1 8 0v3",
  inbox:
    "M20.5 12.5h-5l-1.5 2.5h-4L8.5 12.5h-5M6.2 4.9 3.7 11.6a2 2 0 0 0-.2.9V18a1.5 1.5 0 0 0 1.5 1.5h14A1.5 1.5 0 0 0 20.5 18v-5.5a2 2 0 0 0-.2-.9l-2.5-6.7a1.5 1.5 0 0 0-1.4-1H7.6a1.5 1.5 0 0 0-1.4 1",
  "trending-up": "M21 7.5 13.5 15l-4-4L3 17.5M15.5 7.5H21v5.5",
  logout: "M9.5 20.5H5.5A1.5 1.5 0 0 1 4 19V5a1.5 1.5 0 0 1 1.5-1.5h4M15.5 16.5l4-4.5-4-4.5M19.5 12h-11",
  globe: "M12 20.5a8.5 8.5 0 1 0 0-17 8.5 8.5 0 0 0 0 17M3.7 12h16.6M12 3.5a13 13 0 0 1 0 17 13 13 0 0 1 0-17",
  shield: "M12 20.5s7-3 7-8.5V6.2l-7-2.7-7 2.7V12c0 5.5 7 8.5 7 8.5",
  phone:
    "M20.5 16.4v2.4a1.6 1.6 0 0 1-1.8 1.6 16 16 0 0 1-6.9-2.5 15.6 15.6 0 0 1-4.8-4.8A16 16 0 0 1 4.5 6.1 1.6 1.6 0 0 1 6.1 4.3h2.4a1.6 1.6 0 0 1 1.6 1.4c.1.8.3 1.5.6 2.2a1.6 1.6 0 0 1-.4 1.7l-1 1a12.8 12.8 0 0 0 4.8 4.8l1-1a1.6 1.6 0 0 1 1.7-.4c.7.3 1.4.5 2.2.6a1.6 1.6 0 0 1 1.5 1.6",
  message: "M20.5 11.7a7.6 7.6 0 0 1-8.2 7.6 8 8 0 0 1-3.4-.8L4 20l1.5-4.4a8 8 0 0 1-.8-3.5 7.6 7.6 0 0 1 7.6-8.2h.5a7.6 7.6 0 0 1 7.7 7.7z",
  flag: "M5 21V4.5M5 15.5s1.5-1.5 5-1.5 5 2 8 2V5c-3 0-4.5-2-8-2s-5 1.5-5 1.5",
  check: "m4.5 12.5 5 5 10-11",
  minus: "M5 12h14",
  "map-pin": "M20 10.5c0 6-8 11-8 11s-8-5-8-11a8 8 0 0 1 16 0M12 13a2.5 2.5 0 1 0 0-5 2.5 2.5 0 0 0 0 5",
};

/**
 * To'ldirilgan variantlar — FAQAT faol tab uchun.
 *
 * Faol holat rangdan tashqari SHAKL bilan ham farqlanadi: quyoshda
 * so'ngan ekranda rang yagona farqlovchi bo'lib qololmaydi (§73).
 */
const FILL: Partial<Record<IconName, string>> = {
  "home-fill": "M11.36 3.3a1 1 0 0 1 1.28 0l8 6.6a1 1 0 0 1 .36.77V19a2 2 0 0 1-2 2h-3.5a1 1 0 0 1-1-1v-5h-5v5a1 1 0 0 1-1 1H5a2 2 0 0 1-2-2v-8.33a1 1 0 0 1 .36-.77z",
  "users-fill":
    "M9.5 12a3.75 3.75 0 1 0 0-7.5 3.75 3.75 0 0 0 0 7.5M2.5 18.6A4.6 4.6 0 0 1 7.1 14h4.8a4.6 4.6 0 0 1 4.6 4.6V20a1 1 0 0 1-1 1H3.5a1 1 0 0 1-1-1zM17 5.2a1 1 0 0 1 1.2-.75 3.9 3.9 0 0 1 0 7.6A1 1 0 0 1 17 11.3a1 1 0 0 1 .74-1.2 1.9 1.9 0 0 0 0-3.7A1 1 0 0 1 17 5.2M18.4 14.2a1 1 0 0 1 1.17-.8A4.1 4.1 0 0 1 22 17.4V20a1 1 0 1 1-2 0v-2.6a2.1 2.1 0 0 0-1.6-2.03 1 1 0 0 1-.78-1.17",
  "wallet-fill":
    "M3 9a3 3 0 0 1 3-3h12a3 3 0 0 1 3 3v1H3zM3 12h18v5a3 3 0 0 1-3 3H6a3 3 0 0 1-3-3zm13 3.5a1 1 0 1 0 0 2h1.5a1 1 0 1 0 0-2z",
  "bank-fill":
    "M11.5 2.6a1 1 0 0 1 1 0l8.5 4.5A1 1 0 0 1 20.5 9h-17a1 1 0 0 1-.47-1.88zM5 10.5h2V17H5zM9.5 10.5h2V17h-2zM13.5 10.5h2V17h-2zM18 10.5h2V17h-2zM2.5 19a1 1 0 0 1 1-1h17a1 1 0 1 1 0 2h-17a1 1 0 0 1-1-1",
  "user-fill":
    "M12 12a4 4 0 1 0 0-8 4 4 0 0 0 0 8M3.5 19.2A5.2 5.2 0 0 1 8.7 14h6.6a5.2 5.2 0 0 1 5.2 5.2V20a1 1 0 0 1-1 1h-15a1 1 0 0 1-1-1z",
  "card-fill":
    "M2.5 8a3 3 0 0 1 3-3h13a3 3 0 0 1 3 3v.8h-19zM2.5 11h19v5.5a3 3 0 0 1-3 3h-13a3 3 0 0 1-3-3zm4 3a1 1 0 1 0 0 2H10a1 1 0 1 0 0-2z",
  "store-fill":
    "M6 3h12a2.5 2.5 0 0 1 2.37 1.71L21.6 8.4A1 1 0 0 1 20.65 9.7H3.35A1 1 0 0 1 2.4 8.4l1.23-3.69A2.5 2.5 0 0 1 6 3M4.5 11.2h15V19a2.5 2.5 0 0 1-2.5 2.5h-1.5V15a1 1 0 0 0-1-1h-4a1 1 0 0 0-1 1v6.5H7A2.5 2.5 0 0 1 4.5 19z",
  "mail-fill":
    "M2.5 8.2 11.4 15a1 1 0 0 0 1.2 0l8.9-6.8V17a3 3 0 0 1-3 3H5.5a3 3 0 0 1-3-3zM21.3 6.2 12 13.3 2.7 6.2A3 3 0 0 1 5.5 4.5h13a3 3 0 0 1 2.8 1.7",
};

export function Icon({ name, size = 20, ...rest }: Props) {
  const filled = FILL[name];
  const stroke = STROKE[name];

  return (
    <svg
      width={size}
      height={size}
      viewBox="0 0 24 24"
      fill="none"
      aria-hidden="true"
      focusable="false"
      {...rest}
    >
      {filled ? (
        <path d={filled} fill="currentColor" />
      ) : (
        <path
          d={stroke}
          stroke="currentColor"
          strokeWidth={1.75}
          strokeLinecap="round"
          strokeLinejoin="round"
        />
      )}
    </svg>
  );
}

/** Tab uchun: faol bo'lsa to'ldirilgan variant. */
export function tabIcon(base: IconName, active: boolean): IconName {
  const fill = `${base}-fill` as IconName;
  return active && FILL[fill] ? fill : base;
}
