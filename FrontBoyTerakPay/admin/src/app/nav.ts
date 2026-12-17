/**
 * Yon menyu tuzilishi.
 *
 * `permission` — menyuni ko'rsatish sharti. Bu XAVFSIZLIK EMAS, faqat UX:
 * ishlamaydigan sahifa ko'rsatilmasin. Haqiqiy cheklov backendda.
 *
 * `usesPeriod` — sahifa global davr (sana oralig'i + taqqoslash) bilan
 * ishlaydi; yuqori paneldagi davr tanlagichi faqat shunday sahifalarda
 * ko'rinadi (davr ta'sir qilmaydigan sahifada uni ko'rsatish chalg'itardi).
 *
 * Menyu ikki qavatli: kundalik operatsion nazorat uchun kerak bo'lgan
 * bo'limlar (`section: "pinned"`) doim ro'yxatda turadi, qolganlari esa
 * yig'iladigan guruhlarda (`section: "more"`). Guruhlar pul zanjirining
 * bo'g'inlari bo'yicha ajratilgan (naqd → hisob → tuzilma → moliya),
 * chunki admin odatda bitta bo'g'in ichida ishlaydi.
 */

import type { IconName } from "@/components/Icon";

export interface NavItem {
  to: string;
  label: string;
  icon: IconName;
  permission?: string;
  group: NavGroup;
  usesPeriod?: boolean;
  /** Menyuda ko'rsatilmaydi (masalan, faqat ichki havola bilan ochiladi). */
  hidden?: boolean;
  /**
   * Bo'lim rejalashtirilgan: sahifa hali yo'q. Layout `<Outlet/>` o'rniga
   * `PlannedState` ko'rsatadi (App.tsx dagi `*` → `/` qaytishi ishlamaydi).
   * Sahifa qurilganda: App.tsx ga route qo'shing va shu maydonni o'chiring.
   */
  planned?: PlannedInfo;
}

export interface PlannedInfo {
  description: string;
  capabilities: string[];
  /** Hozircha shu ma'lumotni qayerdan ko'rish mumkin. */
  alternatives?: Array<{ label: string; href: string }>;
  /** Faqat dasturchilar uchun (UI'da ko'rsatilmaydi). */
  endpoint: string;
}

export type NavGroup =
  | "overview"
  | "people"
  | "cash"
  | "billing"
  | "structure"
  | "finance"
  | "service"
  | "security"
  | "system";

/** `pinned` — ro'yxat doim ochiq; `more` — "Qo'shimcha" ostidagi dropdown. */
export type NavSection = "pinned" | "more";

export interface NavGroupDef {
  key: NavGroup;
  label: string;
  /** Yig'ilgan menyuda va dropdown tugmasida ko'rsatiladi. */
  icon: IconName;
  section: NavSection;
}

/** Yig'iladigan guruhlar ustidagi sarlavha. */
export const NAV_MORE_LABEL = "Qo'shimcha";

export const NAV_GROUPS: NavGroupDef[] = [
  { key: "overview", label: "Asosiy", icon: "dashboard", section: "pinned" },
  { key: "people", label: "Odamlar", icon: "users", section: "pinned" },

  { key: "cash", label: "Naqd nazorati", icon: "cashbox", section: "more" },
  { key: "billing", label: "Hisob va billing", icon: "charge", section: "more" },
  { key: "structure", label: "Bozor tuzilmasi", icon: "market", section: "more" },
  { key: "finance", label: "Moliya va hisobotlar", icon: "finance", section: "more" },
  { key: "service", label: "Xizmat", icon: "support", section: "more" },
  { key: "security", label: "Xavfsizlik", icon: "shield", section: "more" },
  { key: "system", label: "Tizim", icon: "settings", section: "more" },
];

export const NAV: NavItem[] = [
  // --- Asosiy (doim ko'rinadi): kunlik operatsion nazorat zanjiri
  { to: "/", label: "Dashboard", icon: "dashboard", permission: "report.view", group: "overview", usesPeriod: true },
  { to: "/daily-payments", label: "Kunlik to'lov", icon: "calendar-check", permission: "billing.view", group: "overview" },
  { to: "/work-queue", label: "Ish navbati", icon: "check", permission: "report.view", group: "overview" },
  { to: "/risk", label: "Risk monitoringi", icon: "alert", permission: "report.view", group: "overview" },
  { to: "/cash-chain", label: "Naqd zanjiri", icon: "flow", permission: "cashbox.view", group: "overview" },
  { to: "/reconciliation", label: "Solishtirish", icon: "reconcile", permission: "payment.view", group: "overview" },
  { to: "/debtors", label: "Qarzdorlar", icon: "debt", permission: "billing.view", group: "overview" },
  { to: "/payments", label: "To'lovlar", icon: "payment", permission: "payment.view", group: "overview" },

  // --- Odamlar (doim ko'rinadi)
  { to: "/sellers", label: "Sotuvchilar", icon: "seller", permission: "user.view", group: "people", usesPeriod: true },
  { to: "/collectors", label: "Pattachilar", icon: "collector", permission: "report.view", group: "people", usesPeriod: true },
  { to: "/cashiers", label: "Kassirlar", icon: "cashier", permission: "cashbox.view", group: "people", usesPeriod: true },
  { to: "/users", label: "Foydalanuvchilar", icon: "users", permission: "user.view", group: "people" },

  // --- Naqd nazorati
  { to: "/cash", label: "Naqd e'lonlari", icon: "cash", permission: "payment.view", group: "cash" },
  { to: "/handovers", label: "Topshirishlar", icon: "handover", permission: "cashbox.view", group: "cash" },
  { to: "/cashbox", label: "Kassa jurnali", icon: "cashbox", permission: "cashbox.view", group: "cash" },
  { to: "/disputes", label: "Nizolar", icon: "dispute", permission: "report.view", group: "cash" },

  // --- Hisob va billing
  {
    to: "/billing",
    label: "Hisoblash yugurishlari",
    icon: "flow",
    permission: "billing.health_view",
    group: "billing",
  },
  { to: "/charges", label: "Hisoblanmalar", icon: "charge", permission: "billing.view", group: "billing" },
  { to: "/qr", label: "QR to'lovlar", icon: "qr", permission: "payment.view", group: "billing" },
  { to: "/calendar", label: "Hisoblash kalendari", icon: "calendar", permission: "billing.view", group: "billing" },

  // --- Bozor tuzilmasi
  { to: "/markets", label: "Bozorlar", icon: "market", permission: "structure.view", group: "structure", usesPeriod: true },
  { to: "/sectors", label: "Sektorlar", icon: "sector", permission: "structure.view", group: "structure", usesPeriod: true },
  { to: "/places", label: "Savdo joylari", icon: "place", permission: "structure.view", group: "structure" },
  { to: "/contracts", label: "Shartnomalar", icon: "contract", permission: "structure.view", group: "structure" },
  { to: "/rates", label: "Tariflar", icon: "rate", permission: "billing.view", group: "structure" },

  // --- Moliya va hisobotlar
  { to: "/finance", label: "Moliyaviy nazorat", icon: "finance", permission: "payment.view", group: "finance", usesPeriod: true },
  { to: "/analytics", label: "Analitika", icon: "analytics", permission: "report.view", group: "finance", usesPeriod: true },
  { to: "/reports", label: "Hisobotlar", icon: "report", permission: "report.view", group: "finance" },
  { to: "/providers", label: "Provayderlar", icon: "wallet", permission: "payment.view", group: "finance" },
  {
    to: "/provider-transactions",
    label: "Provayder jurnali",
    icon: "external",
    permission: "payment.view",
    group: "finance",
  },

  // --- Xizmat
  { to: "/support", label: "Murojaatlar", icon: "support", permission: "report.view", group: "service" },
  { to: "/issues", label: "Muammolar", icon: "issue", permission: "report.view", group: "service" },
  { to: "/notifications", label: "Bildirishnomalar", icon: "notification", group: "service" },

  // --- Xavfsizlik: kim, qachon, nima qildi + kirish nazorati (sessiya, rol)
  { to: "/audit", label: "Audit jurnali", icon: "audit", permission: "audit.view", group: "security" },
  { to: "/activity", label: "Faollik", icon: "clock", permission: "report.view", group: "security" },
  {
    to: "/security",
    label: "Xavfsizlik monitoringi",
    icon: "shield",
    permission: "audit.view",
    group: "security",
  },
  {
    to: "/sessions",
    label: "Sessiyalar",
    icon: "lock",
    permission: "audit.view",
    group: "security",
  },
  {
    to: "/roles",
    label: "Adminlar va rollar",
    icon: "key",
    permission: "user.view",
    group: "security",
  },

  // --- Tizim
  { to: "/settings", label: "Sozlamalar va holat", icon: "settings", permission: "billing.health_view", group: "system" },
  { to: "/maintenance", label: "Zaxira va texnik xizmat", icon: "download", permission: "billing.health_view", group: "system" },
];

/** Joriy yo'l uchun menyu elementi (eng uzun mos prefiks). */
export function navItemFor(pathname: string): NavItem | undefined {
  if (pathname === "/") return NAV[0];
  return [...NAV]
    .filter((item) => item.to !== "/" && (pathname === item.to || pathname.startsWith(`${item.to}/`)))
    .sort((a, b) => b.to.length - a.to.length)[0];
}
