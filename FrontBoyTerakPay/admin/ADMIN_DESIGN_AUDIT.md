# Admin panel — dizayn auditi

> Sana: 2026-09-21 · Qamrov: `FrontBoyTerakPay/admin/src` (~9.1k qator TSX/TS)
> Muallif: design-system agent. Backend/API kontraktlari o'zgartirilmagan.

## 1. Umumiy xulosa

Poydevor yaxshi: "Admin 2.0" tokenlari (`styles/index.css` `@theme`), zich
tipografiya, kichik radius, `num` (tabular-nums), holat hech qachon faqat rang
bilan berilmaydi (Badge'da ikonka + matn), `prefers-reduced-motion` hurmat
qilinadi. Tashqi UI/chart kutubxonasi yo'q — hammasi qo'lda (`charts.tsx`,
`Icon.tsx`).

Asosiy muammo — **bir xillik yo'q**: sahifalarning yarmi umumiy komponentlarni
chetlab o'tadi, uchta turli jadval uslubi, ikki xil sahifa sarlavhasi, bir
nechta joyda Tailwind palitra ranglari to'g'ridan-to'g'ri ishlatilgan.

## 2. Mavjud komponentlar

| Fayl | Komponentlar | Holat |
|---|---|---|
| `components/ui.tsx` | Card, CardTitle, Section, PageHeader, Button, ButtonLink, Field, Input, Textarea, Select, SearchInput, Badge, Delta, InfoTip, Stat, Metric, ProgressBar, Table/Th/Td/Tr, EmptyState, ErrorState, Skeleton, TableSkeleton, Pagination, Tabs, Segmented, Drawer, DetailList, Timeline, Toolbar | Sifatli, lekin yetishmaydiganlari bor (quyida) |
| `DataTable.tsx` | server sahifalash, saralash, holatlar | **Hech bir sahifada ishlatilmaydi** |
| `KpiCard.tsx`, `StatGrid.tsx` | KPI (delta+sparkline), oddiy stat qatori | Yaxshi |
| `EntityHeader.tsx`, `DetailDrawer.tsx` | 360° sarlavha, tafsilot drawer | Faqat `CollectorPages` ishlatadi |
| `Toast.tsx` | toast navbati | `teal-*`/`red-*` xom ranglar, yopish tugmasi yo'q, ikonkasiz |
| `ConfirmModal.tsx` | sabab talab qiluvchi tasdiq | `rounded-xl`, fokus tuzog'i yo'q, `aria-labelledby` yo'q |
| `charts.tsx` | LineChart, BarChart, Donut, Sparkline, RankBars | Yaxshi |
| `shell/*` | GlobalSearch, MarketControl, PeriodControl, NotificationCenter | Yaxshi |

**Yetishmaydi:** IconButton (tooltip bilan), Checkbox, Switch, Tooltip
(umumiy), Modal (umumiy), ErrorState'dan tashqari NoPermission/NoResults
holatlari, Breadcrumbs (header ichida inline yozilgan), FilterBar, KeyValueGrid,
PlannedState ("hali ulanmagan" sahifa), MetricCard (Stat ≈ bor).

## 3. Sahifalar qaysi patternni ishlatadi

| Sahifa | Sarlavha | Jadval | Holatlar | Izoh |
|---|---|---|---|---|
| Dashboard | PageHeader | xom `<table>` ×2 (widgets, pattachilar) | to'liq | Th/Td ishlatilmaydi — uslub farqlanadi |
| Collectors (+360) | **qo'lda `<h1>`** | Table/Th/Td | to'liq | EntityHeader ✓ |
| Sellers / Users | PageHeader | UsersTable (Table/Th/Td) | to'liq | `CollectorsPage` PeoplePages'da ham bor (dublikat) |
| Operations (payments, qr, cash, handovers, cashbox, support, issues) | PageHeader | Table | qisman | Filtrlar `Card` ichida grid, `Toolbar` emas; qatorlar bir qatorda siqilgan kod; `bg-slate-100` |
| Billing (charges, debtors, rates) | PageHeader | Table | to'liq | — |
| Structure (sectors, places, contracts) | PageHeader | Table | to'liq | — |
| Audit | PageHeader | Table | to'liq | — |
| Settings/Health | PageHeader | Table | ErrorState | `teal-*` xom rang |
| Login | o'z | — | — | `slate-300`, `red-*` xom ranglar |
| Analytics, Finance, Markets, Notifications, Cashiers | **STUB** | — | — | Parallel agent ustida ishlayapti |
| `/security`, `/roles` | navda bor | — | — | **Marshrut yo'q** → `*` orqali `/` ga qaytadi (bug) |

## 4. Nomuvofiqliklar

1. **Jadval uslubi uch xil:** `Table/Th/Td` (ko'p sahifa), dashboard'dagi xom
   `<table>` (boshqa padding, sarlavha foni yo'q), `DataTable` (hech kim
   ishlatmaydi).
2. **Sahifa sarlavhasi:** `PageHeader` vs qo'lda `h1` (CollectorsPage).
3. **Filtr qatori:** `Toolbar` (Collectors) vs `Card > grid` (Operations).
4. **Xom Tailwind ranglar:** `Toast.tsx`, `LoginPage.tsx`, `CreateSellerPage`,
   `CreateCollectorPage` (xato bannerlari), `SettingsPage`, `OperationsPages`.
   Token tizimini chetlab o'tadi.
5. **Radius:** `rounded-xl` (ConfirmModal), `rounded-lg` (toast, bannerlar)
   — tokenlar `--radius-card: 10px`. Talab: 6–8px.
6. **Qarz yoshi ranglari** `widgets.tsx` ichida hex bilan qattiq yozilgan.
7. **Font o'lchamlari:** 17 xil `text-[Npx]` qiymati (10–22px). Semantik
   shkala yo'q.
8. **Pul semantikasi tokenlari yo'q:** qarz/naqd/online uchun ranglar faqat
   grafik `series-*` sifatida bor; matn/badge uchun alohida token yo'q.
9. **Navigatsiya:** `/security` va `/roles` sahifasi yo'q; Users "People"
   oxirida; Billing guruhida "Debt", "Provider transactions" yo'q;
   "Health" alohida emas.
10. **Breadcrumbs** faqat guruh → sahifa; detal sahifalarda ("Pattachi 360")
    oxirgi bo'g'in yo'q.
11. **Mobil drawer:** Esc bilan yopilmaydi, fokus tuzog'i yo'q.
12. **Header**: 768–1024px oralig'ida qidiruv + bozor + davr + bildirishnoma
    + profil bitta qatorga sig'maydi.

## 5. Tokenlar (mavjud)

`canvas, surface, surface-muted, surface-sunken, line(-soft/-strong),
ink(-soft/-muted), brand(-hover/-soft/-ink), success/warning/danger/info
(+ -soft), neutral-soft, paid/partial/unpaid (eski), series-* (8 ta),
sidebar-*, radius-card 10px, radius-control 7px, shadow-card/pop/drawer`.

## 6. Qaror va reja

- **Tokenlar:** radius 8/6px ga tushiriladi; talab qilingan semantik aliaslar
  qo'shiladi (`text-primary`, `text-muted`, `border`, `money-positive`,
  `money-negative`, `debt`, `cash`, `online-payment`), shkala `--text-*`.
  Eski nomlar saqlanadi — hech bir sahifa sinmaydi.
- **ui.tsx:** mavjud eksportlar o'zgarmaydi; yangi: IconButton, Tooltip,
  Checkbox, Switch, Modal, Breadcrumbs, FilterBar, KeyValueGrid, NoPermission,
  NoResults, PlannedState, MetricCard, StatusBadge re-eksport.
- **Shell:** nav guruhlari talab bo'yicha qayta tartiblanadi; yo'q sahifalar
  uchun `PlannedPage`; breadcrumbs komponentga chiqariladi; mobil drawer Esc +
  fokus.
- **Dashboard:** "Bugun nima qilish kerak" (tezkor amallar + e'tibor) yuqoriga,
  jadvallar `Table/Th/Td` ga o'tkaziladi, qarz yoshi ranglari tokenga.
- **Sahifalar:** parallel agent `features/*` ustida ishlayapti — rollout faqat
  kelishilgan fayllarda (qarang: yakuniy hisobot).

## 7. Bajarildi (2026-09-21)

| Bosqich | Natija |
|---|---|
| B. Tokenlar | radius 8/6/4px; `border`, `text-primary/secondary/muted`, `money-positive/negative`, `debt`, `cash`, `online-payment` (+`-soft`), `aging-0..4`; matn shkalasi `text-micro…metric`; `--control-h-*`, `--focus-ring`. Eski nomlar saqlangan. |
| C. Shell | Nav TZ bo'yicha (9 guruh); ikki qatorli header (qidiruv/bildirishnoma/profil + breadcrumbs/bozor/davr); `Breadcrumbs` (… › Tafsilot / Yangi); mobil menyu fokus tuzog'i + Esc; `document.title`; `NavItem.planned` + `PlannedPage` mexanizmi. |
| D. Komponentlar | `components/ui/{Overlay,Feedback,Form,Data}.tsx` → `ui.tsx` dan re-eksport: Modal, useFocusTrap, IconButton, Tooltip, Spinner, InlineAlert, NoPermission, NoResults, PlannedState, Checkbox, Switch, FormSection, FormActions, Breadcrumbs, FilterBar, KeyValueGrid, MetricCard, Truncate. `ApiErrorState` (403/tarmoq/server). Field a11y (aria-invalid/-describedby), Drawer/ConfirmModal fokus tuzog'i, Toast tokenlar + yopish + assertive xato, Badge tonlari debt/cash/online, DataTable (NoResults, 403, selectedKey, truncate, aria-sort), StatGrid `href`. |
| E. Dashboard | Bugungi navbat + tezkor amallar yuqorida; E'tibor grafik yonida; pattachilar reytingi (undirish / qo'ldagi naqd); so'nggi to'lovlar «Xato» filtri; tizim holati kartalari; barcha jadvallar `Table/Th/Td`. Mock yo'q. |
| F. Sahifalar | Login, Sotuvchi/Pattachi qo'shish, Sozlamalar — shu agent. Qolganlari (Operations, Users, Cashiers, Structure, Audit…) — parallel agent, §4 ro'yxati bo'yicha. |
| G. QA | typecheck ✓, vitest 30/30 ✓ (yangi: `components/__tests__/designSystem.test.tsx`, `app/__tests__/Layout.test.tsx`), build ✓. Brauzer skrinshotlari o'tkazilmadi — serverda Chromium kutubxonalari (`libnspr4`, `libnss3`) yo'q. |

## 8. Keyingi o'zgarish: neytral uslub (2026-09-21 08:55, boyterakproect-9f)

Foydalanuvchi so'rovi bilan (tezkor amallar tugmalari uslubi asosida): yon menyu oq +
`border-r` (`--color-nav`, `--color-nav-hover`, `--color-nav-active`); asosiy tugma to'q
neytral (`--color-primary` #0e1726); `--shadow-control`; Segmented/Tabs neytral. Ko'k
(`--color-brand`) endi faqat havola va `:focus-visible` uchun. `--color-sidebar-*` faqat
LoginPage'ning to'q paneli uchun qoldi. Maydon fokusi: `--color-primary` chegara +
`rgb(14 23 38 / 0.12)` halqa; `aria-invalid` qizil holati ustun turadi.
