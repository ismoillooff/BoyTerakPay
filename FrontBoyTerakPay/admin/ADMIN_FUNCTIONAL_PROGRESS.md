# Admin panel — funksional holat

> Sana: 2026-09-21 06:30 UTC · Tekshirgan: boyterakproect-05 (faqat o'qib tekshirish).
> Funksional kod muallifi: boyterakproect-fc. Dizayn tizimi: [ADMIN_DESIGN_AUDIT.md](ADMIN_DESIGN_AUDIT.md).

## 0. Diqqat: production holati

| Nima | Holat |
|---|---|
| `admin/dist` (nginx uni to'g'ridan-to'g'ri beradi) | 06:12 da build qilingan — yangi frontend **jonli** |
| `boyterakpay-api.service` | 2026-09-18 04:02 dan beri restart qilinmagan — **eski kod** |
| Qo'llanmagan migratsiyalar | `audit.0010`–`audit.0013` (4 ta) |
| Natija | Jonli backendda yangi endpointlar **404**: `analytics/overview`, `analytics/collectors`, `analytics/cashiers`, `analytics/finance-control`, `audit/meta`, `roles`, `security/overview`, `sessions`, `notifications/queue`, `billing/runs`. Eski endpointlar (`payments/`, `users/`) ishlaydi. Dashboard va ko'p sahifalar productionda ma'lumot yuklay olmaydi. |

**Qaror kerak (foydalanuvchi):** backend deploy — `migrate` → `boyterakpay-api` restart →
worker → bot (qarang: Bot 2.0 deploy tartibi). Ungacha tekshiruv buildlarini
`npx vite build --outDir <boshqa papka>` bilan qiling, `npm run build` bilan emas.

## 1. Router — talab qilingan sahifalar

| Route | Komponent | Fayl | Holat |
|---|---|---|---|
| `/collectors`, `/collectors/:id` | `CollectorsPage`, `Collector360Page` | `features/collectors/CollectorPages.tsx` | ✅ haqiqiy (PeoplePages dagi dublikat o'chirilgan) |
| `/sectors` | `SectorsPage` | `features/structure/MarketPages.tsx` | ✅ |
| `/disputes` | `DisputesPage` | `features/operations/OperationsPages.tsx` | ✅ |
| `/reconciliation` | `ReconciliationPage` | `features/finance/FinancePages.tsx` | ✅ |
| `/debtors` | `DebtorsPage` | `features/finance/FinancePages.tsx` | ✅ |

## 2. STUB sahifalar

**Qolmadi.** `grep -r STUB src` — 0 natija. Oxirgi STUB (`NotificationsPage`)
06:25 da haqiqiy sahifaga almashtirildi.

## 3. Modullar va endpointlar

Backend ustuni — kodda (`apps/*/urls*.py`) mavjudligi; jonli serverda — §0.

| Modul | Route | Endpointlar | Backend kodda | Holat |
|---|---|---|---|---|
| Kassirlar | `/cashiers`, `/cashiers/new`, `/cashiers/:id` | `GET /admin/analytics/cashiers/`, `GET …/{uuid}/`, `POST /admin/cashiers/` | ✅ | ✅ list + 360 (Dinamika, Hodisalar) + create + toast |
| Users 360 | `/users/:id`, `/sellers/:id` | `GET /admin/users/{uuid}/`, `POST …/suspend|reactivate|telegram-unlink/`, `…/roles/` (+revoke), related: `payments/`, `cash/`, `support/` | ✅ | ✅ tablar: Umumiy, Rollar, To'lovlar, Naqd, Murojaatlar, Telegram, Audit |
| Finance Control | `/finance` | `GET /admin/analytics/finance-control/` | ✅ | ✅ |
| Solishtirish | `/reconciliation` | `GET /admin/analytics/reconciliation/`, `export/reconciliation.csv` | ✅ | ✅ bo'lim/jiddiylik/tur filtrlari |
| Qarzdorlar | `/debtors` | `GET /admin/debtors/`, `GET /admin/analytics/debt/`, `export/debtors.csv` | ✅ | ✅ |
| Bildirishnomalar | `/notifications` | `GET /admin/notifications/` (+`read/`), `GET /admin/notifications/queue/`, `POST …/{uuid}/retry/` | ✅ | ✅ "Mening xabarlarim" + "Yetkazish navbati" (retry faqat DEAD/FAILED) |
| Tizim holati | `/settings`, Dashboard | `GET /billing/health/`, `operations/system-health|backup-health|notification-health/` | ✅ | ✅ (Settings'ga system-health qo'shilmoqda) |
| Provayder holati | `/provider-transactions`, `/reconciliation` | `GET /admin/payments/provider-events/?kind=transactions|webhooks`, `GET /admin/payments/health/` | ✅ | ✅ |
| Audit | `/audit` | `GET /admin/audit/` (action, outcome, entity_type, entity_id, search, date_from/to), `audit/meta/`, `audit/export.csv` | ✅ | ✅ before/after diff, metadata JSON, CSV |
| Xavfsizlik | `/security`, `/sessions`, `/roles` | `security/overview|admins/`, `sessions/` (+revoke), `roles/` | ✅ | ✅ |
| Hisoblash | `/billing` | `GET /billing/runs/` | ✅ | ✅ |

## 4. Topilgan kamchiliklar (backlog)

| # | Joy | Muammo | Priority |
|---|---|---|---|
| 1 | Production | Backend deploy qilinmagan — §0 | **Critical** |
| 2 | `CashierPages.tsx` → `CreateCashierPage` | Mijoz tomonida validatsiya yo'q (telefon formati, bo'sh ism) — faqat server xatosi; `FormSection/FormActions` ishlatilmagan (Sotuvchi/Pattachi formalaridan farqli) | High |
| 3 | `AuditPage.tsx` | Xom `before`/`after` JSON uchun expand/collapse yo'q (faqat diff + metadata); backend `entity_id` filtrini qo'llaydi, UI'da maydon yo'q | Medium |
| 4 | `UserDetailPage.tsx` | Admin sessiyalari faqat son ("Faol admin sessiyalari"); ro'yxat va bekor qilish `/sessions` sahifasida — foydalanuvchi bo'yicha havola yo'q | Medium |
| 5 | `CashierPages.tsx` ro'yxat | `DataTable`/`FilterBar` o'rniga eski `Toolbar` + qo'lda jadval — filtr natija bermasa `NoResults` yo'q | Low |
| 6 | Vizual QA | Brauzer skrinshotlari olinmagan — serverda Chromium kutubxonalari (`libnspr4`, `libnss3`) yo'q | Low |

## 5. QA (06:30)

- `npm run typecheck` ✅
- `vitest run` ✅ 4 fayl, 34 test
- Build ✅ — `--outDir` scratch papkaga (jonli `dist` o'zgartirilmadi)
