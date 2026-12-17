# Boyterak Pay Loyihasi Haqida To'liq Ma'lumot

> Ushbu hujjat **koddan o'qib** tuzilgan (taxmin yo'q). Har bir da'vo yonida
> fayl yo'li ko'rsatilgan. Ma'lumot yetishmagan joylar `Aniqlashtirish kerak`
> deb belgilangan.
>
> Tahlil sanasi: **2026-09-21**
> Repository: `/root/MiniAppTelegram/BoyTerakProect/BoyTerakPay`
> Kod hajmi: ~69 400 qator (Python + TS/TSX, `venv`/`node_modules`/migratsiyasiz)

---

## 1. Loyiha Haqida Umumiy Tushuncha

### Boyterak Pay nima?

**Bozor (dehqon/savdo bozori) savdo joylari ijarasini kunlik hisoblash, yig'ish
va moliyaviy nazorat qilish platformasi.** Bu klassik "e-wallet / P2P transfer"
fintech emas — bu **ijara billing + naqd pul zanjiri (cash chain) + online
to'lov** tizimi.

Manba: `README.md:3`, `DocsBoyTerakPay/01-architecture.md`.

Platforma to'rtta ishlaydigan qismdan iborat:

| Qism | Texnologiya | Papka |
|---|---|---|
| Backend API | Django 5.2 + DRF | `BackendBoyTerakPay/` |
| Telegram bot | aiogram 3.15 | `BotBoyTerakPay/` |
| Telegram Mini App (3 ta panel) | React 18 + TS + Tailwind v4 | `FrontBoyTerakPay/miniapp/` |
| Admin SPA | React 18 + TS + Tailwind v4 | `FrontBoyTerakPay/admin/` |

### Loyiha qanday muammoni hal qiladi?

Bozorda har bir savdo joyi (`MarketPlace`) uchun kunlik ijara olinadi. An'anaviy
usulda bu daftarda yuritiladi va uchta muammo tug'iladi:

1. **Qarzni hech kim aniq bilmaydi** — kim qancha qarz, qaysi kundan beri.
2. **Naqd pul yo'lda yo'qoladi** — pattachi (yig'uvchi) oldi, kassaga yetdimi?
3. **Nizoni hal qilib bo'lmaydi** — "berdim" / "olmadim" holatida dalil yo'q.

Boyterak Pay bu uchalasini hal qiladi:

- **Qarz saqlanmaydi — hisoblanadi.** `DailyCharge` (kunlik hisoblanma) minus
  taqsimlangan to'lovlar. `apps/billing/debt.py`, `apps/reports/metrics.py`.
- **Pattachi qoldig'i ham saqlanmaydi — hisoblanadi.** Tasdiqlangan naqd minus
  kassir tasdiqlagan topshirishlar. `apps/reports/metrics.py:400`
  (`collector_cash_balances`), `apps/cashbox/models.py` (izoh: "O'ZGARUVCHAN
  QOLDIQ MAYDONI YO'Q").
- **Har bir pul o'tishi holat mashinasi + audit bilan qayd etiladi.**
  `apps/cash/models.py` — `CashDeclaration` alohida model sifatida ataylab
  ajratilgan, chunki "sotuvchi berdim dedi, pattachi olmadim dedi" holati
  **to'lov emas**, lekin yo'qolmasligi kerak.

### Asosiy foydalanuvchilar kimlar?

Koddan olingan 9 ta rol (`apps/roles/constants.py:15-24`):

| Rol | Kim | Qayerda ishlaydi |
|---|---|---|
| `SELLER` | Savdo joyi ijarachisi (sotuvchi) | Mini App `/seller` + bot |
| `COLLECTOR` | Pattachi — naqd yig'uvchi | Mini App `/collector` + bot |
| `CASHIER` | Kassir — pattachidan pul qabul qiladi | Mini App `/cashier` + bot + admin (cheklangan) |
| `SECTOR_MANAGER` | Sektor boshqaruvchisi | Admin SPA |
| `MARKET_ADMIN` | Bozor administratori | Admin SPA |
| `FINANCE_ADMIN` | Moliya administratori (reversal, adjustment) | Admin SPA |
| `SUPER_ADMIN` | Bosh administrator | Admin SPA |
| `OWNER` | Egasi — barcha ruxsat | Admin SPA |
| `AUDITOR` | Faqat o'qish | Admin SPA |

Mini App'ga faqat 3 rol kiradi: `MINI_APP_PANEL_BY_ROLE`
(`apps/roles/constants.py:151`). Admin SPA'ga `SELLER`/`COLLECTOR` parol bilan
ham kira olmaydi — `ADMIN_PANEL_ROLES` (`apps/users/services_admin_auth.py:43`).

### Platformaning asosiy maqsadi

`DocsBoyTerakPay/05-financial-invariants.md` va kod izohlaridan kelib chiqib:

**"Har bir tiyin qayerdan kelgani va qayerga ketgani har doim isbotlanadigan
bo'lsin"** — moliyaviy invariantlar (F-1…F-10) DB constraint darajasida
majburlangan, audit jurnali append-only, tasdiqlangan moliyaviy yozuv
o'chirilmaydi (faqat reversal/adjustment).

---

## 2. Texnologiyalar

### Frontend

| Nima | Versiya | Manba |
|---|---|---|
| React | ^18.3.1 | `FrontBoyTerakPay/admin/package.json` |
| TypeScript | ^5.6.3 | ikkala SPA |
| Vite | ^8.3.0 (rolldown) | `vite.config.ts` |
| Tailwind CSS | v4 (`@tailwindcss/vite`) | ikkala SPA |
| react-router-dom | ^7.18.3 | ikkala SPA |
| Vitest + Testing Library | ^5.0.1 / ^16.3.3 | unit testlar |
| Playwright | ^1.63.0 | e2e |
| `@fontsource-variable/inter` | ^5.3.0 | admin shrifti |

**Diqqat:** admin SPA'da **tashqi chart/jadval/state kutubxonasi YO'Q.**
Grafiklar qo'lda yozilgan inline SVG: `admin/src/components/charts.tsx` (635
qator — `LineChart`, `BarChart`, `Donut`, `Sparkline`, `RankBars`).
Ma'lumot yuklash — o'z hooki `admin/src/lib/useApi.ts` (react-query yo'q).

### Backend

`BackendBoyTerakPay/requirements/base.txt`:

```
Django==5.2.5
djangorestframework==3.15.2
PyJWT==2.9.0
django-cors-headers==4.4.0
django-environ==0.11.2
django-filter==24.3
phonenumbers==8.13.45
argon2-cffi==23.1.0
qrcode[pil]==7.4.2
httpx==0.27.2
gunicorn==23.0.0
```

Dev qo'shimchalari: `pytest`, `pytest-django`, `pytest-cov`, `ruff`.

### Database

**SQLite** (`config/settings/base.py:104-122`), ataylab tanlangan (ADR-0003):

```python
"PRAGMA journal_mode=WAL;"
"PRAGMA synchronous=NORMAL;"
"PRAGMA busy_timeout=15000;"
"PRAGMA foreign_keys=ON;"
"PRAGMA temp_store=MEMORY;"
"transaction_mode": "IMMEDIATE"   # SELECT ... FOR UPDATE yo'qligini qoplaydi
```

`IMMEDIATE` rejimi lost-update muammosini yopadi. Kesh — `DatabaseCache`
(`boyterakpay_cache` jadvali), chunki Redis ishlatilmaydi va `LocMemCache`
jarayonlar aro bo'lishilmaydi (throttling/replay himoyasi uchun muhim).

**Docker, Redis, Celery ishlatilmaydi** — ADR-0004…0007. Fon vazifalari
idempotent `manage.py` buyruqlari + systemd timer'lar orqali.

### Auth tizimi

**Uchta ALOHIDA JWT auditoriyasi** (`core/tokens.py:25-27`), bir-birini
almashtira olmaydi:

| `aud` | Kim uchun | TTL | Qanday olinadi |
|---|---|---|---|
| `miniapp` | Telegram Mini App | 3600s | `POST /auth/telegram/miniapp/` (initData HMAC) |
| `admin` | Admin SPA | access 1800s / refresh 86400s | `POST /auth/admin/login/` (telefon + parol) |
| `bot` | Bot 2.0 delegatsiya | 300s | `POST /internal/bot/session/` (servis tokeni, faqat loopback) |

Asosiy qoidalar (`core/authentication.py`, `core/tokens.py:56`):

- **Rol tokendan O'QILMAYDI.** Har so'rovda bazadan qayta hisoblanadi
  (`build_access_context`). Admin rolni bekor qilsa, eski token darhol 403 oladi.
- Parol hash: **Argon2** (`PASSWORD_HASHERS`), min uzunlik 10.
- `AdminSession` modeli — refresh tokenni **server tomondan bekor qilish**
  imkoni (`jti`, `revoked_at`). `suspend_user()` barcha sessiyalarni yopadi.
- Bot tokeni uch darvoza bilan himoyalangan: servis tokeni + loopback +
  faqat `/api/v1/internal/bot/api/{seller,collector,cashier}/` prefiksi +
  `tg` claim hozirgi Telegram ID ga mos bo'lishi shart.

### Payment / transaction texnologiyalari

Ikkita real provayder ulangan (`apps/payments/providers/`):

| Provayder | Protokol | Fayl | Qator |
|---|---|---|---|
| **Payme** | Merchant API (JSON-RPC, Basic auth) | `providers/payme.py` | 1194 |
| **Click** | SHOP API (Prepare/Complete, MD5 imzo) | `providers/click.py` | 730 |
| MOCK | faqat dev/test (`PAYMENT_MOCK_PROVIDER_ENABLED`) | `providers/` | — |

- Pul **butun son, tiyinda** — `core/fields.py: MoneyField`. Float ishlatilmaydi
  (frontendda ham: `admin/src/lib/money.ts: uzsToTiyin`).
- Idempotentlik: `ProviderTransaction` da `UNIQUE(provider, provider_event_id)`.
- `PaymentWebhookEvent` — har bir callback yoziladi (`request_hash`, `remote_ip`,
  `response_code`).
- Payme fiskalizatsiya (soliq cheki) tayyorlangan: `PAYME_IKPU_CODE`,
  `PAYME_PACKAGE_CODE`, `PAYME_VAT_PERCENT` (`base.py:270-290`). IKPU bo'sh
  bo'lsa `detail` umuman yuborilmaydi.
- QR to'lov: `PaymentSession` — bir martalik token, bazada **faqat SHA-256
  xeshi** (`apps/qr_payments/models.py`).

### Portlar (CLAUDE.md port qonuniga muvofiq)

| Xizmat | Port |
|---|---|
| Backend (gunicorn, `boyterakpay-api.service`) | **8002** |
| Mini App dev | 3120 |
| Admin dev | 3121 |

Productionda nginx: `boyterak.nyrosoft.uz` — `/` → admin SPA, `/app/` → Mini App,
`/api/` → backend, `/django-admin/` → Django admin,
`click.nyrosoft.uz` → faqat Click callback'lari.

---

## 3. Loyiha Strukturasi

```
BoyTerakPay/
├── BackendBoyTerakPay/         Django + DRF
│   ├── config/
│   │   ├── settings/           base.py · dev.py · prod.py · test.py
│   │   ├── urls.py             ildiz
│   │   └── api_urls.py         /api/v1/ marshrutlari (авторизация chegaralari)
│   ├── core/                   umumiy qatlam (framework emas, "yadro")
│   │   ├── authentication.py   3 ta JWT sxemasi
│   │   ├── tokens.py           JWT chiqarish/tekshirish
│   │   ├── internal_auth.py    bot servis tokeni + loopback
│   │   ├── admin_views.py      AdminAPIView (faqat aud=admin)
│   │   ├── fields.py           MoneyField (tiyin, butun son)
│   │   ├── money.py, dates.py, phone.py, telegram.py
│   │   ├── errors.py           yagona xato konverti
│   │   ├── middleware.py       RequestIDMiddleware
│   │   ├── logging.py          JSON log + request_id
│   │   ├── pagination.py       DefaultPagination (25)
│   │   └── database_backup.py  VACUUM INTO + checksum
│   └── apps/                   17 domen moduli (quyida)
├── BotBoyTerakPay/             aiogram 3 (Bot 2.0 — ekran mexanizmi)
│   └── bot/
│       ├── screens/            engine.py + seller/ collector/ cashier/
│       ├── handlers/           start · contact · navigation · inputs · fallback
│       ├── api/client.py       backendga httpx mijoz
│       ├── formatters/         matn formatlash
│       └── texts/uz.py         barcha matnlar (i18n uchun yagona nuqta)
├── FrontBoyTerakPay/
│   ├── miniapp/                Telegram Mini App (3 panel)
│   └── admin/                  Admin SPA
├── DocsBoyTerakPay/            37 ta hujjat + deploy/ (nginx, systemd)
├── IMG_BOYTERAK/, BOYTERAK_*_ASSETS/   dizayn assetlari
├── README.md
└── PAYME_TESTING.md
```

### Backend modullari (`apps/`) — har biri nima qiladi

| Modul | Vazifa | Asosiy modellar |
|---|---|---|
| `audit` | Append-only hodisalar jurnali. `save()` va `delete()` override qilingan — yozuv **o'zgartirilmaydi va o'chirilmaydi**. Backup buyruqlari shu yerda. | `AuditLog` |
| `users` | Identity: telefon = login (`USERNAME_FIELD = phone_normalized`), Telegram bog'lash, admin sessiya. | `User`, `TelegramLinkEvent`, `AdminSession` |
| `roles` | RBAC yagona manbasi: `Role`, `Permission`, `ROLE_PERMISSIONS`, `ScopeLevel`. | `RoleAssignment` |
| `markets` | Tashkilot va bozor. | `Organization`, `Market` |
| `sectors` | Bozor bo'linmalari. | `Sector` |
| `shops` | Fizik savdo joylari (`A-024` kabi kod). | `MarketPlace` |
| `tenants` | Ijarachi (user ↔ market bog'lanishi) + **sotuvchi kabineti API** (`seller_api.py`, 453 qator). | `Tenant` |
| `contracts` | Ijara shartnomasi — qarz shartnomaga bog'lanadi, savdo joyiga emas. | `RentalContract` |
| `billing` | Kunlik hisoblash yadrosi: stavka davrlari, kalendar istisnolari, pauza, yugurish jurnali, hisoblanma. | `RentalRate`, `BillingPolicy`, `BillingCalendarException`, `ContractBillingPause`, `BillingRun`, `DailyCharge` |
| `payments` | To'lov yadrosi, FIFO taqsimot, avans, provayder integratsiyalari, webhook, admin to'lov API. | `Payment`, `PaymentAllocation`, `CreditEntry`, `ProviderTransaction`, `PaymentWebhookEvent` |
| `collectors` | Pattachi biriktirmasi, tashrif, muammo, kun yopish + **pattachi paneli API** (`collector_api.py`, 1006 qator; `selectors.py`, 1073 qator). | `CollectorAssignment`, `CollectorIssue`, `CollectionVisit`, `CollectorDayClose` |
| `cash` | Naqd e'loni va uning tasdiqlanish tarixi. | `CashDeclaration` |
| `cashbox` | Pattachi → kassir topshirish va kassa jurnali + **kassir paneli API**. | `CashHandover`, `CashboxEntry` |
| `qr_payments` | Bir martalik QR sessiyalari (token xeshlanadi). | `PaymentSession` |
| `notifications` | Outbox: biznes tranzaksiya faqat yozuv yaratadi, alohida worker Telegram'ga yuboradi. Retry/backoff bilan. | `Notification` |
| `support` | Sotuvchi ↔ operator yozishmasi. | `SupportTicket`, `SupportMessage` |
| `reports` | **Admin panel API** — analitika, tuzilma boshqaruvi, operatsiyalar, audit ko'rinishi. Modeli yo'q (faqat o'qish + orkestratsiya). | — |

### Eng muhim fayllar

| Fayl | Nega muhim |
|---|---|
| `config/api_urls.py` | Barcha авторизация chegaralari bitta joyda |
| `apps/roles/constants.py` | RBAC ning YAGONA manbasi — `if role == "..."` kod bo'ylab tarqalmaydi |
| `core/authentication.py` | 3 auditoriya, rol har so'rovda qayta hisoblanadi |
| `apps/reports/scope.py` | `sector_ids` va `market_ids` ni aniq ajratadi (qamrov kengaymaydi) |
| `apps/reports/metrics.py` (459 q.) | Barcha moliyaviy agregatlar bitta joyda |
| `apps/payments/allocation.py` (318 q.) | FIFO taqsimot + avans |
| `apps/billing/services.py` (575 q.) | Kunlik hisoblash generatori |
| `FrontBoyTerakPay/admin/src/app/nav.ts` | Admin menyu tuzilmasi (7 guruh, 27 element) |
| `FrontBoyTerakPay/admin/src/lib/analytics.ts` (541 q.) | Admin 2.0 API tiplari — backend bilan shartnoma |

---

## 4. User Panel Tahlili

Mini App uchta panelni ochadi (`miniapp/src/app/App.tsx`). Panel foydalanuvchi
roliga qarab tanlanadi; marshrut darajasidagi tekshiruv **xavfsizlik chegarasi
emas** — har API so'rovida backend qayta tekshiradi.

### 4.1. Sotuvchi paneli (`/seller`) — ✅ to'liq

`miniapp/src/features/seller/` · 12 sahifa · `SellerApp.tsx`

| Sahifa | Marshrut | Fayl | Backend endpoint | Nima ishlaydi |
|---|---|---|---|---|
| **Dashboard (Bosh sahifa)** | `/seller` | `pages/HomePage.tsx` (506 q.) | `GET /seller/dashboard/` | Uchta savolga javob: bugun qancha to'layman · jami qarzim · qanday to'layman. Illustratsiyali holat (`home/Illustration.tsx`, `home/homeState.ts`) |
| **To'lovlar** | `/seller/payments` | `pages/PaymentsPage.tsx` (773 q.) | `GET /seller/payments/`, `POST /seller/payments/create/`, `GET /seller/payments/providers/` | Provayder tanlash (Payme/Click), summa kiritish, checkout havolasi |
| **To'lov tafsiloti** | `/seller/payments/history/:id` | `pages/PaymentDetailPage.tsx` | `GET /seller/payments/{uuid}/` | Holat, FIFO taqsimot |
| **Qarz** | `/seller/payments/debt` | `pages/DebtPage.tsx` | `GET /seller/debt/` | Ochiq hisoblanmalar |
| **Kalendar** | `/seller/payments/calendar` | `pages/CalendarPage.tsx` (386 q.) | `GET /seller/calendar/` | Oylik kun-kun to'langan/to'lanmagan |
| **Tarix** | `/seller/payments/history` | `pages/HistoryPage.tsx` | `GET /seller/payments/` | — |
| **Naqd e'lonlari** | `/seller/payments/cash-declarations` | `pages/CashDeclarationsPage.tsx` | `GET/POST /seller/cash-declarations/` | "Pattachiga naqd berdim" e'loni (`components/CashDeclareSheet.tsx`) |
| **Savdo joyim (Joyim)** | `/seller/shop` | `pages/ShopPage.tsx` (570 q.) | `GET /seller/shops/`, `/seller/shops/{uuid}/` | Shartnoma, tarif, sektor; ko'p joy bo'lsa `ShopSwitcher` |
| **Murojaat (Support)** | `/seller/support` | `pages/SupportPage.tsx` (427 q.) | `GET/POST /seller/support/`, `/support/meta/` | Ticket yaratish |
| **Murojaat tafsiloti** | `/seller/support/:id` | `pages/TicketDetailPage.tsx` | `/seller/support/{uuid}/messages/` | Yozishma |
| **Bildirishnomalar** | `/seller/notifications` | `pages/NotificationsPage.tsx` (312 q.) | `GET /seller/notifications/`, `.../read/`, `read-all/` | Deep link bilan |
| **Profil** | `/seller/profile` | `pages/ProfilePage.tsx` (536 q.) | `GET /seller/me/` | Telefon, Telegram holati |

**Wallet / Balance bo'limi YO'Q va bo'lmasligi kerak** — bu e-wallet emas.
"Balans" o'rnida ikki tushuncha bor: **qarz** (`outstanding`) va **avans**
(`CreditEntry` — ortiqcha to'lov keyingi kunlarga qo'llaniladi, qaytarilmaydi —
S-6 qarori).

**Transfers (P2P o'tkazma) YO'Q** — biznes modelda kerak emas.

**Yaxshilash imkoniyatlari:**
- `PaymentsPage.tsx` 773 qator — bitta faylda provayder tanlash, summa
  validatsiyasi, checkout va natija. Bo'laklarga ajratish foydali.
- To'lov natijasi uchun polling `payment_status: 120/min` throttle'ga tayanadi;
  WebSocket/SSE yo'q (ADR bo'yicha ataylab).

### 4.2. Pattachi paneli (`/collector`) — ✅ to'liq

`miniapp/src/features/collector/` · 16 sahifa · 25 endpoint
(`apps/collectors/urls.py`).

| Sahifa | Marshrut | Fayl | Backend |
|---|---|---|---|
| Bosh sahifa | `/collector` | `pages/HomePage.tsx` | `GET /collector/dashboard/` — **bitta so'rov bilan 6 savolga javob** |
| Savdo joylari | `/collector/shops` | `pages/ShopsPage.tsx` | `GET /collector/shops/` (status filtri bilan) |
| Joy tafsiloti | `/collector/shops/:id` | `pages/ShopDetailPage.tsx` (346 q.) | `/collector/shops/{uuid}/`, `.../visit/` |
| Qarzdorlar | `/collector/debtors` | `pages/DebtorsPage.tsx` | `GET /collector/debtors/` |
| Marshrut | `/collector/route` | `pages/RoutePage.tsx` | `GET /collector/route/` |
| Yig'im | `/collector/collection` | `pages/CollectionPage.tsx` | `POST /collector/cash-payments/` |
| Yig'im tarixi | `/collector/collection/history` | `pages/CollectionHistoryPage.tsx` | `GET /collector/collections/` |
| Naqd tasdiqlash | `/collector/cash-confirmations` | `pages/CashConfirmationsPage.tsx` | `.../confirm/`, `.../reject/` |
| Kassa | `/collector/cashbox` | `pages/CashboxPage.tsx` (351 q.) | `GET /collector/cash-balance/`, `POST /collector/handovers/` |
| Topshirish tafsiloti | `/collector/cashbox/:id` | `pages/HandoverDetailPage.tsx` | `/collector/handovers/{uuid}/` |
| Muammolar | `/collector/issues` | `pages/IssuesPage.tsx` | `GET/POST /collector/issues/`, `/issues/meta/` |
| Kun yopish | `/collector/day-close` | `pages/DayClosePage.tsx` | `POST /collector/day-close/` |
| Samaradorlik | `/collector/profile/performance` | `pages/PerformancePage.tsx` | `GET /collector/performance/` |
| Bildirishnomalar | `/collector/notifications` | `pages/NotificationsPage.tsx` | `/collector/notifications/` |
| Profil | `/collector/profile` | `pages/ProfilePage.tsx` (348 q.) | `GET /collector/me/`, `/assignments/` |

QR to'lov: `components/QrCanvas.tsx` + `QrPaymentView.tsx`, sessiya
`POST /collector/payment-sessions/`. QR ichida faqat token, bazada SHA-256 xeshi.

### 4.3. Kassir paneli (`/cashier`) — ✅ to'liq

`miniapp/src/features/cashier/` · 8 sahifa · `apps/cashbox/cashier_api.py` (323 q.)

Home · Handovers (+detail, confirm/dispute) · Cashbox (+entry detail) · History ·
Notifications · Profile.

**Diqqat:** `CashierApp.tsx` va `features/cashier/pages/index.tsx` — kod juda
zich yozilgan (bir qatorda bir nechta JSX), boshqa panellardan uslubi farq qiladi.

### 4.4. Ochiq (auth'siz) sahifalar

`miniapp/src/public/`:
- `QrPayPage.tsx` — `/pay/{token}` — QR ochiladi, `GET /qr/{token}/`
- `PaymentResultPage.tsx` — `/payment/result` — **return URL status manbai
  emas**, haqiqiy holat `GET /payments/public/{uuid}/status/` dan olinadi (F-9).

### 4.5. Telegram bot (Bot 2.0)

`BotBoyTerakPay/bot/screens/` — bot Mini App bilan **aynan bir xil view'larni**
`/api/v1/internal/bot/api/` orqali chaqiradi, alohida biznes mantiq yo'q
(`config/api_urls.py:20-32`). Ekran mexanizmi: `screens/engine.py` (414 q.).

---

## 5. Admin Panel Hozirgi Holati

> **Bu bo'lim loyihaning eng muhim topilmasi.** Backend admin API deyarli
> to'liq, lekin frontend'ning katta qismi **stub** (bo'sh zaglushka), bir
> qismi esa yozilgan bo'lsa ham **router'ga ulanmagan**, va **deploydagi
> build umuman eski**.

### 5.1. Umumiy holat: uchta alohida muammo qatlami

#### Qatlam 1 — 15 ta marshrut STUB ko'rsatadi

`grep -rn "STUB" FrontBoyTerakPay/admin/src` natijasi — 8 ta fayl:

| Fayl | Eksportlari | Qaysi marshrut |
|---|---|---|
| `features/analytics/AnalyticsPage.tsx` (4 q.) | `AnalyticsPage` | `/analytics` |
| `features/collectors/CollectorPages.tsx` (8 q.) | `CollectorsPage`, `Collector360Page` | `/collectors`, `/collectors/:id` |
| `features/cashiers/CashierPages.tsx` (12 q.) | `CashiersPage`, `Cashier360Page`, `CreateCashierPage` | `/cashiers`, `/cashiers/:id`, `/cashiers/new` |
| `features/finance/FinancePages.tsx` (12 q.) | `FinanceControlPage`, `ReconciliationPage`, `DebtorsPage` | `/finance`, `/reconciliation`, `/debtors` |
| `features/structure/MarketPages.tsx` (8 q.) | `MarketsPage`, `SectorsPage` | `/markets`, `/sectors` |
| `features/service/ServicePages.tsx` (8 q.) | `DisputesPage`, `NotificationsPage` | `/disputes`, `/notifications` |
| `features/structure/StructurePages.tsx:354-361` | `ContractDetailPage`, `RatesPage` | `/contracts/:id`, `/rates` |

Har biri literal `<p>STUB:XPage</p>` qaytaradi.

#### Qatlam 2 — 5 ta ISHLAYDIGAN sahifa router'ga ulanmagan ⚠️

Bu **eng tez tuzatiladigan** muammo: kod allaqachon yozilgan, faqat
`App.tsx` dagi import noto'g'ri modulga ishora qiladi.

| Sahifa | Ishlaydigan implementatsiya | `App.tsx` nimani import qiladi |
|---|---|---|
| `CollectorsPage` | `features/people/PeoplePages.tsx:32` (UsersTable, role=COLLECTOR) | `features/collectors/CollectorPages` → **STUB** |
| `SectorsPage` | `features/structure/StructurePages.tsx:138` (to'liq jadval + Stat) | `features/structure/MarketPages` → **STUB** |
| `DisputesPage` | `features/operations/OperationsPages.tsx:171` (nizolar navbati) | `features/service/ServicePages` → **STUB** |
| `ReconciliationPage` | `features/operations/OperationsPages.tsx:176` (4 Stat + mismatch) | `features/finance/FinancePages` → **STUB** |
| `DebtorsPage` | `features/billing/BillingPages.tsx:227` (jami qarz, top qarzdor) | `features/finance/FinancePages` → **STUB** |

Manba: `admin/src/app/App.tsx:20-62`.

#### Qatlam 3 — deploydagi `dist/` eski avlod ⚠️⚠️

```
admin/dist/            qurilgan: 2026-09-18 03:54
admin/src/app/App.tsx  o'zgartirilgan: 2026-09-19 14:12
admin/src/features/dashboard/DashboardPage.tsx : 2026-09-19 14:12
admin/src/lib/analytics.ts : 2026-09-19 14:01
```

`admin/dist/assets/` ichida qidiruv natijasi:

| Qidirilgan matn | Topildimi |
|---|---|
| `"Analitika"` (yangi nav) | ❌ yo'q |
| `"Finance Control"` (yangi nav) | ❌ yo'q |
| `"Pattachilar samaradorligi"` (yangi dashboard) | ❌ yo'q |
| `"Reconciliation"` | ✅ bor (eski OperationsPages'dan) |

**Xulosa:** `https://boyterak.nyrosoft.uz/` da hozir **Admin 1.0** ishlayapti.
Admin 2.0 (yangi dashboard, analitika, nav) hech qachon qurilmagan.

#### Qatlam 4 — backend ham restart qilinmagan ⚠️⚠️

```
boyterakpay-api.service  ActiveEnterTimestamp = 2026-09-18 04:02:30 UTC
apps/reports/analytics/  o'zgartirilgan  = 2026-09-19 13:20–13:43
apps/reports/analytics_views.py          = 2026-09-19 13:35
```

Ya'ni **`/api/v1/admin/analytics/*` endpointlari kodda bor, lekin
ishlayotgan jarayonda yo'q** — hozir ular 404 qaytaradi.

Qo'shimcha: **1 ta migratsiya qo'llanilmagan**:

```
[ ] audit.0010_admin_structure_actions
```

(`manage.py showmigrations --plan` — 55 ta qo'llangan, 1 ta kutmoqda.)

### 5.2. Bo'lim-bo'lim tahlil

#### A) Admin Dashboard — ✅ yaxshi yozilgan, lekin deploy qilinmagan

- **Fayl:** `admin/src/features/dashboard/DashboardPage.tsx` (356 q.) +
  `widgets.tsx` (422 q.) + `MoneyFlow.tsx` (135 q.) + `components/charts.tsx` (635 q.)
- **API:** `GET /admin/analytics/overview/`, `/attention/`, `/sectors/`,
  `/collectors/`, `/timeseries/`, `GET /admin/payments/?page_size=8`
- **Hozirgi funksiyasi:** 8 ta KPI karta (Hisoblandi · Tushum · Undirish
  darajasi · Jami qarzdorlik · Online · Naqd · Pattachilar qo'lida · Kassada),
  tushum dinamikasi grafigi, to'lov tarkibi (donut), qarz yoshi (aging),
  pul oqimi diagrammasi, pattachilar samaradorligi jadvali, e'tibor paneli,
  sektor heat-table, so'nggi to'lovlar.
- **Kuchli tomonlari:**
  - "Halollik qoidasi" bajarilgan: `cash_chain_available=false` bo'lsa
    `unavailable` ko'rsatiladi, soxta `0 so'm` emas.
  - Har bir KPI'da `info` tooltip — ta'rif aniq yozilgan.
  - Har bir vidjet mustaqil yuklanadi — biri xato bersa boshqalari ishlaydi.
  - Polling 5 daqiqa va faqat sahifa ko'rinib turganda.
- **Kamchiliklari:**
  - KPI havolalarining ko'pi **STUB sahifalarga olib boradi**:
    `/debtors`, `/collectors?sort=...`, `/analytics?tab=revenue`.
  - Dashboard uchun test yo'q (`admin/src/features/operations/__tests__/`
    dan boshqa test yo'q).

#### B) Users management — ✅ ishlaydi, lekin cheklangan

- **Fayl:** `features/people/PeoplePages.tsx` + `UsersTable.tsx` (266 q.)
- **API:** `GET /admin/users/` (search/role/status/telegram filtrlari),
  `GET /admin/users/{uuid}/`, `POST .../suspend/`, `.../reactivate/`,
  `.../telegram-unlink/`
- **Nima ishlaydi:** qidiruv (ism, telefon, Telegram username/ID, savdo joyi
  kodi), rol/holat/Telegram filtri, sahifalash, bloklash (sabab majburiy),
  tiklash, Telegram uzish (sabab majburiy) — `ConfirmModal` + `Toast` bilan.
- **Kamchiliklar:**
  - **Foydalanuvchi detallari sahifasi YO'Q.** Backend
    `GET /admin/users/{uuid}/` Telegram tarixini ham qaytaradi
    (`telegram_events`), lekin UI uni hech qayerda ko'rsatmaydi.
  - **Foydalanuvchini tahrirlash YO'Q** — backendda ham `PATCH` endpoint yo'q
    (`Permission.USER_UPDATE` faqat support/issue amallarida ishlatiladi).
  - **Rol berish/olib tashlash UI YO'Q** — `Permission.ROLE_ASSIGN` mavjud,
    lekin faqat `collectors/{id}/assignments/` (sektor biriktirish) endpointi bor.
    Umumiy rol boshqaruvi endpointi yo'q.

#### C) Sotuvchi / Pattachi / Kassir yaratish

| Sahifa | Fayl | Holat |
|---|---|---|
| Sotuvchi qo'shish | `features/people/CreateSellerPage.tsx` (223 q.) | ✅ ishlaydi — `POST /admin/sellers/` (User+Tenant+Contract+Role bitta tranzaksiyada) |
| Pattachi qo'shish | `features/people/CreateCollectorPage.tsx` (181 q.) | ✅ ishlaydi — `POST /admin/collectors/` |
| **Kassir qo'shish** | `features/cashiers/CashierPages.tsx` | ❌ **STUB** — backend `POST /admin/cashiers/` tayyor (`structure_views.py:373`) |

#### D) Transactions / Payments management — ✅ eng mukammal bo'lim

- **Fayl:** `features/operations/OperationsPages.tsx` (195 q. — juda zich yozilgan)
- 7 ta operatsion ro'yxat bitta generik komponentdan: `payments`, `qr`, `cash`,
  `handovers`, `cashbox`, `support`, `issues`.
- **API:** `/admin/payments/`, `/admin/qr/`, `/admin/cash/`, `/admin/handovers/`,
  `/admin/cashbox/`, `/admin/support/`, `/admin/issues/` (+ har biriga `{uuid}/`)
- **Filtrlar:** qidiruv (debounce 350ms), status, bozor ID, sektor ID,
  provayder, manba, pattachi ID, kassir ID, sana oralig'i, URL'ga yoziladi.
- **Tafsilot sahifasi:** `DetailGrid` + FIFO taqsimot + avans/kredit +
  provayder tranzaksiyalari + webhooklar + moliyaviy timeline + audit timeline.
- **Mutatsiyalar (ruxsat + sabab + UUID tasdig'i bilan):**
  - To'lovni reversal qilish (`payment.reverse`)
  - Naqd nizosini hal qilish (CONFIRM/REJECT)
  - Topshirish nizosini hal qilish (CONFIRM_DECLARED/CANCEL)
  - Kassa tuzatishi (signed append-only entry, idempotency_key bilan)
  - Support: reply / status / close
  - Issue: review / resolve
- **Kamchiliklar:**
  - **Bozor/sektor/pattachi filtri "ID kiriting" `Input` orqali** — admin ID
    ni yoddan bilishi kerak. `GET /admin/lookups/` endpointi mavjud va
    `lib/lookups.tsx` yozilgan, lekin bu sahifada ishlatilmagan.
  - `DetailGrid` — **generik `Object.entries()` dump**. Maydon nomlari
    `displayKey()` orqali "payable amount tiyin" kabi chiqadi. Professional
    ko'rinmaydi.
  - `ObjectTable` faqat birinchi 8 ustunni ko'rsatadi (`keys.slice(0, 8)`).
  - Kod uslubi: butun fayl bir qatorli JSX — o'qish va qo'llab-quvvatlash qiyin,
    boshqa modullardan keskin farq qiladi.
  - CSV eksport faqat `/reports` sahifasida, operatsion ro'yxatlarda yo'q.

#### E) Reports — ✅ ishlaydi

- **Fayl:** `OperationsPages.tsx:190` (`ReportsPage`)
- **API:** `GET /admin/reports/`, `GET /admin/reports/export.csv`
- 8 ta Stat (Hisoblangan · Yig'ilgan · Qoldiq qarz · Yig'im darajasi · Online+naqd ·
  Avans · PENDING · Reversal), kunlik bar chart, kesimlar: method / provider /
  collector / market-sector / day.
- **CSV injection himoyasi bor** (`analytics_views.py:36 csv_safe`).
- **Kamchiliklar:** grafiklar `SimpleBarChart` — `components/charts.tsx` dagi
  professional `BarChart`/`LineChart` ishlatilmagan. Faqat oxirgi 14 qator
  ko'rsatiladi (`rows.slice(-14)`).

#### F) Settings — ✅ ishlaydi (lekin nomi chalg'ituvchi)

- **Fayl:** `features/settings/SettingsPage.tsx` (219 q.)
- **API:** `GET /billing/health/?as_of=`, `GET /admin/operations/backup-health/`
- Hisoblash salomatligi (eng muhim savol: "bugungi hisoblanmalar to'liq
  yaratildimi?"), yaratilmagan hisoblanmalar ro'yxati, oxirgi muvaffaqiyatli
  yugurish, joriy sessiya, backup salomatligi.
- **Bu Settings emas — bu "System Health".** Hech qanday sozlama
  o'zgartirilmaydi (faqat o'qish). Haqiqiy sozlamalar (`.env`) UI'dan
  boshqarilmaydi.
- **Ishlatilmayotgan API'lar:** `/admin/operations/notification-health/` va
  `/admin/operations/system-health/` backendda bor, UI'da yo'q.

#### G) Roles / permissions — ❌ UI YO'Q

- Backend RBAC to'liq (`apps/roles/`), lekin **admin panelda rol ko'rish yoki
  berish sahifasi yo'q**. Rollar faqat:
  - sotuvchi/pattachi/kassir yaratishda avtomatik beriladi;
  - Django admin (`/django-admin/`) orqali qo'lda o'zgartiriladi;
  - `UsersTable` da faqat **o'qib ko'rsatiladi** (`user.roles.join(", ")`).

#### H) Notifications (admin) — ❌ STUB

- `features/service/ServicePages.tsx:6` — `<p>STUB:NotificationsPage</p>`
- Lekin **NotificationCenter shell'da ishlaydi**:
  `components/shell/NotificationCenter.tsx` (189 q.) — `GET /admin/notifications/`,
  `POST /admin/notifications/read/`.
- Ya'ni popover ishlaydi, to'liq sahifa yo'q.

#### I) Support / tickets — ✅ ishlaydi

`OperationsPages` ichida `support` turi sifatida. Reply / IN_REVIEW / CLOSE.
Kamchilik: javob maydoni **bir qatorli `Input`** (`textarea` emas), 2 belgidan
uzun bo'lishi yetarli.

#### J) Audit — ✅ ishlaydi

- **Fayl:** `features/audit/AuditPage.tsx` (239 q.)
- **API:** `GET /admin/audit/` (action/outcome/search/date_from filtrlari)
- Hodisa turlari guruhlangan `optgroup` bilan. Backend `_attach_entity_links()`
  orqali obyektga havola qo'shadi (`views.py:155`).

#### K) Structure (Bozor) — ⚠️ faqat o'qish

| Sahifa | Holat | Backend imkoniyati |
|---|---|---|
| `/places` (Savdo joylari) | ✅ ro'yxat + filtr | `POST/PATCH /admin/structure/places/` **ishlatilmagan** |
| `/contracts` (Shartnomalar) | ✅ ro'yxat + filtr | — |
| `/contracts/:id` | ❌ STUB | `GET /admin/contracts/{uuid}/` tayyor |
| `/markets` (Bozorlar) | ❌ STUB | `POST/PATCH /admin/structure/markets/` tayyor |
| `/sectors` (Sektorlar) | ❌ STUB (ishlaydigani mavjud, ulanmagan) | `POST/PATCH /admin/structure/sectors/` tayyor |
| `/rates` (Tariflar) | ❌ STUB | `GET /admin/rates/` tayyor |

Shartnomani tugatish (`POST /admin/contracts/{uuid}/end/`) va izoh qo'shish
(`.../note/`) endpointlari bor, **UI'da yo'q**.

#### L) Billing / Charges — ✅ ishlaydi

- `features/billing/BillingPages.tsx:34` — kun bo'yicha hisoblanmalar,
  status filtri, bekor qilish / ozod qilish (sabab majburiy).
- **Kamchilik:** `POST /billing/charges/manual/` (qo'lda hisoblanma yaratish)
  backendda bor, UI'da yo'q.

### 5.3. Backend admin API — ishlatilmayotgan endpointlar

Quyidagilar **backendda to'liq yozilgan**, lekin admin frontend ularni
umuman chaqirmaydi:

| Endpoint | Nima beradi | Fayl |
|---|---|---|
| `GET /admin/analytics/markets/` | Bozor kesimi | `analytics_views.py:108` |
| `GET /admin/analytics/finance-control/` | Moliyaviy nazorat paneli | `:123` |
| `GET /admin/analytics/reconciliation/` | Anomaliyalar ro'yxati | `:131` |
| `GET /admin/analytics/debt/` | Qarz analitikasi | `:151` |
| `GET /admin/analytics/payments/` | To'lov analitikasi | `:163` |
| `GET /admin/analytics/sellers/` | Sotuvchi analitikasi | `:172` |
| `GET /admin/analytics/collectors/{uuid}/` | Pattachi 360° | `:222` |
| `GET /admin/analytics/collectors/{uuid}/shops/` | Pattachi portfeli | `:235` |
| `GET /admin/analytics/cashiers/` + `{uuid}/` | Kassirlar | `:245`, `:260` |
| `GET /admin/analytics/export/{kind}.csv` | Analitik CSV | `:286` |
| `GET /admin/debtors/` | Qarzdorlar (yangi) | `:181` |
| `GET /admin/search/` | Global qidiruv | `:277` — faqat shell'da ishlatiladi |
| `GET /admin/structure/overview/` | Tuzilma sahifasi | `structure_views.py:46` |
| `POST/PATCH markets, sectors, places` | Tuzilma CRUD | `structure_views.py` |
| `GET /admin/contracts/{uuid}/`, `/end/`, `/note/` | Shartnoma boshqaruvi | `:210`, `:257`, `:274` |
| `GET /admin/rates/` | Tarif davrlari | `:284` |
| `POST /admin/collectors/{uuid}/assignments/` + `/revoke/` | Sektor biriktirish | `:347`, `:359` |
| `POST /admin/cashiers/` | Kassir yaratish | `:373` |
| `GET /admin/operations/notification-health/` | Bildirishnoma worker holati | `admin_operations.py:167` |
| `GET /admin/operations/system-health/` | Disk, tizim | `:176` |
| `POST /billing/charges/manual/` | Qo'lda hisoblanma | `billing/views.py:200` |
| `GET /billing/tenants/{id}/charges/`, `/market-places/{id}/charges/`, `/debt/{id}/` | Kesim tarixi | `billing/views.py` |

### 5.4. Security / permission holati (admin panel)

✅ **Kuchli tomonlar:**
- Admin API'lar **faqat `aud=admin`** tokenni qabul qiladi
  (`core/admin_views.py`). Mini App tokeni bilan CASHIER rolidagi foydalanuvchi
  admin ma'lumotini o'qiy olmaydi — bu ataylab yopilgan.
- Har bir view'da `required_permission` majburiy; ko'rsatilmasa
  `AssertionError` (`apps/roles/permissions.py:30`).
- Qamrov (`scope_from_request`): so'rov parametri qamrovni **kengaytira
  olmaydi**, faqat toraytiradi. Begona UUID → xavfsiz 404.
- Moliyaviy mutatsiyalar: ruxsat + sabab + aniq tasdiq (UUID/reference qo'lda
  kiritiladi) + idempotency_key + audit.
- Menyu ruxsat bo'yicha yig'iladi, lekin **kodda ochiq yozilgan**:
  "Bu XAVFSIZLIK EMAS, faqat UX" (`admin/src/app/nav.ts:4`).
- CSV formula injection himoyasi (`csv_safe`).
- Naqd ruxsati yo'q rolda (`SECTOR_MANAGER`) naqd raqamlari `null` qilinadi
  (`analytics_views.py:52 _hide_cash`).

⚠️ **Zaif nuqtalar:**
- **Login brute-force:** throttle `admin_login: 10/min` (`ScopedRateThrottle`,
  DatabaseCache). **Akkaunt darajasida lockout yo'q** — faqat IP/anon bo'yicha
  chelak. Audit yoziladi (`ADMIN_LOGIN_FAILED`), lekin avtomatik bloklash yo'q.
- **2FA yo'q.** Kod "2FA uchun tayyor" deb belgilangan
  (`services_admin_auth.py:8`) — `authenticate_admin()` yagona nuqta.
- **Refresh token `localStorage`da** (`admin/src/lib/api.ts:12`). Qaror
  ongli: qisqa access TTL + server tomonda bekor qilish. Lekin XSS holatida
  refresh token o'qiladi.
- **Admin SPA domen ildizida** (`/`), Mini App bilan **bir xil origin**da
  (`nginx: boyterak.nyrosoft.uz`). `DocsBoyTerakPay/10-open-questions.md` S-15
  da alohida domen tavsiya qilingan, bajarilmagan.
- `README.md` da "Panel `127.0.0.1` bilan cheklangan" deb yozilgan —
  **bu endi to'g'ri emas**, panel ochiq internetda.
- **IP allowlist yo'q** admin uchun.
- **Audit ko'rish permission** `AUDITOR` va yuqoridagilarda; OK.

### 5.5. UI/UX holati (admin)

✅ **Yaxshi:**
- Professional dizayn tizimi: `components/ui.tsx` (932 q.) — Card, PageHeader,
  Stat, Metric, Badge, Table, Pagination, Tabs, Segmented, Drawer,
  DetailList, Timeline, EmptyState, ErrorState, Skeleton, InfoTip, Delta.
- CSS o'zgaruvchilari (`--color-brand`, `--color-ink-muted`, `--radius-card`) —
  `styles/index.css`.
- Layout: yig'iladigan sidebar (holati `localStorage`da), mobil drawer,
  global qidiruv, bozor tanlagich, davr tanlagich, bildirishnoma markazi,
  profil popover (`app/Layout.tsx`, 306 q.).
- Menyu 7 guruhga bo'lingan, badge'lar bilan
  (`GET /admin/operations/summary/` — stale_payments, pending_handovers,
  open_disputes, open_support, open_issues).
- Xato holati: `ErrorState` + `request_id` ko'rsatiladi (support uchun).
- Responsive visual smoke test bor: 1024/1280/1366/1440/1920
  (`admin/test-results/admin-operations-*`).

❌ **Professional ko'rinmaydigan joylar:**
1. **15 ta sahifada `STUB:XPage` matni** — foydalanuvchi uchun buzilgan panel.
2. **`OperationsPages.tsx` — inline uslubdagi UI:** `DetailGrid` xom kalitlarni
   ko'rsatadi, `ObjectTable` `JSON.stringify()` qiladi, `CashboxAdjustment`
   formasi "Bozor ID" matn maydoni.
3. **ID bilan filtrlash** — dropdown o'rniga raqam kiritish.
4. **Ikki xil dizayn avlodi aralashgan:** `Stat`/`Card` (eski) va
   `KpiCard`/`Section`/`Metric` (yangi, faqat Dashboard'da).
5. **Grafik kutubxonasi ikki xil:** professional `charts.tsx` faqat
   Dashboard'da; Reports'da primitiv `SimpleBarChart`.
6. **`DataTable.tsx` (123 q.) komponenti yozilgan, lekin hech qayerda
   ishlatilmagan** (butun `src/` bo'ylab import yo'q — tekshirilgan).

---

## 6. Admin Panelni Mukammallashtirish Rejasi

### 6.1. Qaysi bo'limlar QO'SHILISHI kerak

| Bo'lim | Sabab | Backend holati |
|---|---|---|
| **Analytics (to'liq)** | 6 ta analitik endpoint ishlatilmayapti | ✅ tayyor |
| **Collector 360°** | Pattachi bo'yicha to'liq ko'rinish | ✅ tayyor (`people.py:242`) |
| **Cashier 360° + yaratish** | Kassirlarni boshqarish mutlaqo yo'q | ✅ tayyor |
| **Finance Control** | Moliyaviy nazorat markazi | ✅ tayyor (`finance.py:78`) |
| **Reconciliation (yangi)** | Anomaliya ro'yxati (hozir faqat 4 ta raqam) | ✅ tayyor (`finance.py:498`) |
| **Markets / Sectors CRUD** | Tuzilma faqat Django admin orqali boshqariladi | ✅ tayyor |
| **Rates (tariflar)** | Stavka davrlari ko'rinmaydi | ✅ tayyor |
| **Contract 360°** | Shartnoma tarixi, tugatish, izoh | ✅ tayyor |
| **User detail (360°)** | Telegram tarixi, rollar, to'lov tarixi | ⚠️ qisman |
| **Admins & Roles** | Rol berish/olib tashlash UI | ❌ endpoint yo'q |
| **Notifications (sahifa)** | Popover'dan tashqari to'liq ro'yxat | ✅ tayyor |
| **System Health** | notification-health + system-health | ✅ tayyor |
| **Audit Log kengaytirilgan** | Diff (before/after) ko'rinishi | ⚠️ ma'lumot bor, UI yo'q |

### 6.2. Qaysi bo'limlar QAYTA ISHLANISHI kerak

| Bo'lim | Muammo | Yechim |
|---|---|---|
| `OperationsPages.tsx` | Bitta 195-qatorli zich fayl, 7 ta ro'yxat + 2 ta boshqa sahifa | Modullarga bo'lish: `operations/list/`, `operations/detail/`, har bir tur uchun aniq serializer-aware renderer |
| Detail sahifalar | Generik `Object.entries()` dump | Har bir tur uchun **qo'lda yozilgan** `DetailList` sxemasi (label, formatter, tone) |
| Filtrlar | ID kiritish | `GET /admin/lookups/` asosida `Select` (kod allaqachon `lib/lookups.tsx` da) |
| Reports | `SimpleBarChart` | `components/charts.tsx` dagi `BarChart` + `LineChart` |
| Settings | Nomi "Sozlamalar", mazmuni "Salomatlik" | `System` guruhiga ko'chirish, `/health` deb nomlash; haqiqiy Settings alohida |
| ChargesPage | Qo'lda hisoblanma yaratish yo'q | `POST /billing/charges/manual/` formasi |

### 6.3. Dashboardda qanday statistikalar bo'lishi kerak

Hozirgi 8 KPI yetarli va to'g'ri tanlangan. Qo'shish tavsiya etiladi:

| Ko'rsatkich | Manba |
|---|---|
| **Bugungi hisoblash holati** (yaratildimi?) | `GET /billing/health/` — hozir faqat Settings'da |
| **Osilib qolgan PENDING to'lovlar** | `GET /admin/payments/health/` |
| **Provayder holati** (Click/Payme ishlayaptimi) | `GET /admin/analytics/finance-control/` javobidagi `providers` (`finance.py:128`) — endpoint bor, UI yo'q |
| **Bildirishnoma navbati** (yetkazilmagan) | `/admin/operations/notification-health/` |
| **Backup yoshi** | Hozir Settings'da, Dashboard'da alert sifatida kerak |
| **Nizolar soni (SLA bilan)** | `GET /admin/disputes/` — eng eski nizo yoshi |

### 6.4. Userlarni boshqarish qanday bo'lishi kerak

1. **Ro'yxat** (bor) → **Detal sahifa** (yo'q) → **Tahrirlash** (yo'q).
2. Detal sahifada bo'lishi kerak:
   - Profil (ism, telefon maskalangan, holat, yaratilgan sana)
   - Rollar + qamrov (bozor/sektor) va **rolni bekor qilish** tugmasi
   - Telegram tarixi (`telegram_events` — backend allaqachon qaytaradi)
   - Sotuvchi bo'lsa: savdo joylari, shartnomalar, qarz, to'lov tarixi
   - Pattachi bo'lsa: biriktirilgan sektorlar, KPI, qo'lidagi naqd
   - Audit izi (shu user bo'yicha)
3. **Bulk amallar** — hozir yo'q, kerak emas (moliyaviy tizimda xavfli).

### 6.5. Transaction monitoring qanday bo'lishi kerak

Hozirgi ro'yxat + tafsilot yaxshi asos. Qo'shish kerak:

- **Real-time emas, lekin avtomatik yangilanadigan navbat:** `useApi` ning
  `refreshMs` imkoniyati bor, operatsion ro'yxatlarda ishlatilmagan.
- **Holat bo'yicha vizual ajratish:** `PENDING` > 30 daq → qizil
  (`PAYMENT_PENDING_ALERT_MINUTES` sozlamasi bor).
- **Provayder / ichki holat mismatch** — `reconciliation()` funksiyasi
  anomaliya ro'yxatini qaytaradi, UI'da faqat 4 ta raqam ko'rsatiladi.
- **Saqlangan filtrlar** (saved views): "Bugungi nizolar", "Osilib qolganlar".

### 6.6. Payment status, audit log, risk/fraud monitoring kerakmi?

| Nima | Kerakmi | Sabab |
|---|---|---|
| **Payment status monitoring** | ✅ **Ha, shart** | Backend `provider_status()` va `payment health` tayyor, UI yo'q. Provayder o'chib qolsa admin bilmaydi. |
| **Audit log** | ✅ **Bor** — append-only, DB darajasida majburlangan | Faqat `before/after` diff UI kerak |
| **Risk/fraud monitoring** | ⚠️ **Qisman kerak** | Bu bozor ijarasi, kartochka fraud'i emas. Lekin **ichki fraud** (pattachi pulni o'zlashtirishi) real xavf. `finance.py:238 attention()` allaqachon quyidagilarni tekshiradi: pattachi qo'lidagi naqd limiti (`collector_cash_limit_tiyin`), uzoq kutayotgan topshirish (`pending_handover_hours`), past undirish darajasi, uzoq tasdiqlanmagan naqd. **Bu ma'lumot Dashboard'da AttentionPanel orqali ko'rinadi, lekin alohida "Risk" sahifasi yo'q.** |

Tavsiya: fraud o'rniga **"Cash chain integrity"** deb nomlash — conservation
tekshiruvi allaqachon bor (`cash_conservation` `payments/health/` javobida).

### 6.7. Admin permissions qanday bo'lishi kerak

Hozirgi model **to'g'ri va yetarli darajada nozik** (`apps/roles/constants.py`).
O'zgartirish shart emas. Lekin kerak:

1. **Rolni UI orqali berish/olib tashlash** — endpoint yaratish:
   `POST /admin/users/{uuid}/roles/` va `DELETE .../roles/{id}/`
   (`Permission.ROLE_ASSIGN` bilan, qamrov tekshiruvi bilan).
2. **Ruxsat matritsasini ko'rsatuvchi sahifa** (read-only) —
   `ROLE_PERMISSIONS` dan generatsiya qilinadi, admin kim nima qila olishini
   ko'radi.
3. **Aniq cheklov:** `SUPER_ADMIN` da `PAYMENT_REVERSE` va `CASHBOX_ADJUST`
   YO'Q (ataylab) — bu faqat `OWNER` va `FINANCE_ADMIN` da. Bu qoida UI'da
   ham tushuntirilishi kerak.

---

## 7. Tavsiya Qilinadigan Admin Panel Bo'limlari

> Har bir bo'lim uchun: backend allaqachon bor-yo'qligi ko'rsatilgan.

### 7.1. Overview Dashboard

- **Maqsadi:** "Hozir nima bo'lyapti?" — bitta ekranda moliyaviy holat.
- **Kerakli funksiyalar:** davr tanlash + taqqoslash, bozor filtri, KPI'lar,
  trend grafigi, qarz yoshi, pul oqimi, e'tibor paneli, sektor heat-map,
  so'nggi to'lovlar, 5 daqiqalik avtoyangilanish.
- **Kerakli ma'lumot:** `DailyCharge`, `Payment`, `PaymentAllocation`,
  `CreditEntry`, `CashHandover`, `CashboxEntry`.
- **API:** `GET /admin/analytics/overview/` · `/timeseries/` · `/attention/` ·
  `/sectors/` · `/collectors/` — ✅ **hammasi tayyor**.
- **UI:** `KpiCard` (sparkline + delta + tooltip), `LineChart`, `Donut`,
  `ProgressBar`, `Section`, `MoneyFlowDiagram`.
- **Validation/Security:** `report.view`; naqd KPI'lari `cashbox.view`siz
  `null`; `cash_chain_available=false` bo'lsa `unavailable` ko'rsatiladi
  (soxta 0 emas).
- **Holat:** ✅ **yozilgan**, ❌ deploy qilinmagan.

### 7.2. Users

- **Maqsadi:** barcha hisoblarni ko'rish, qidirish va holatini boshqarish.
- **Kerakli funksiyalar:** qidiruv (ism/telefon/Telegram/joy kodi), rol/holat/
  Telegram filtri, **detal sahifa**, bloklash/tiklash (sabab bilan), Telegram
  uzish, **rol berish/olib tashlash**, Telegram bog'lanish tarixi.
- **Kerakli jadval:** `User`, `RoleAssignment`, `TelegramLinkEvent`, `Tenant`,
  `RentalContract`, `AuditLog`.
- **API:** `GET /admin/users/` ✅ · `GET /admin/users/{uuid}/` ✅ ·
  `suspend/reactivate/telegram-unlink` ✅ ·
  **`PATCH /admin/users/{uuid}/` ❌ yo'q** ·
  **`POST /admin/users/{uuid}/roles/` ❌ yo'q**.
- **UI:** `Table` + `Pagination` + `SearchInput` + `Select` + `ConfirmModal`
  (sabab majburiy) + `Drawer` yoki alohida detal sahifa + `Timeline`.
- **Security:** `user.view` / `user.create` / `user.suspend` /
  `user.telegram_unlink` / `role.assign`. Telefon `phone_for(access, ...)`
  orqali maskalanadi. **Avtomatik rebind taqiqlangan** — admin aralashuvi shart.

### 7.3. KYC / Verification

- **Maqsadi:** —
- **Xulosa: KERAK EMAS.** Bu platforma pul saqlamaydi va o'tkazmaydi; ijarachi
  identifikatsiyasi **telefon raqami + Telegram bog'lanishi** orqali amalga
  oshiriladi (`TelegramLinkEvent`, `ACCOUNT_REBIND_ATTEMPT` auditi).
  To'lovlar Payme/Click orqali o'tadi — KYC provayder tomonida.
- `Aniqlashtirish kerak:` agar kelajakda pul chiqarish (payout) qo'shilsa,
  KYC majburiy bo'ladi.

### 7.4. Wallets / Balances

- **Maqsadi:** pulning **hozir qayerdaligi**ni ko'rsatish (wallet emas — zanjir).
- **Kerakli funksiyalar:** har bir pattachi qo'lidagi naqd, yo'ldagi
  (PENDING) topshirishlar, har bir bozor kassasi qoldig'i, conservation
  tekshiruvi (hisoblangan = jurnaldan chiqqan).
- **Kerakli ma'lumot:** `Payment(method=CASH, status=CONFIRMED)`,
  `CashHandover`, `CashboxEntry`.
- **API:** `GET /admin/analytics/collectors/` (`cash_in_hand_tiyin`,
  `pending_handover_tiyin`) ✅ · `GET /admin/cashbox/` ✅ ·
  `GET /admin/payments/health/` (`cash_conservation`) ✅.
- **UI:** ikki ustunli jadval (pattachilar / kassalar) + `RankBars` +
  conservation `Metric` (farq bo'lsa qizil).
- **Security:** `cashbox.view`. **Qoldiq maydoni yozilmaydi** — faqat
  hisoblanadi (F-5 invarianti).

### 7.5. Transactions

- **Maqsadi:** har bir pul harakatini topish va isbotlash.
- **Kerakli funksiyalar:** ro'yxat + 10 filtr + saqlangan ko'rinishlar,
  tafsilot (FIFO taqsimot, avans, provayder izi, webhooklar, audit timeline),
  **reversal** (ruxsat + sabab + UUID tasdig'i), CSV eksport.
- **Kerakli jadval:** `Payment`, `PaymentAllocation`, `CreditEntry`,
  `ProviderTransaction`, `PaymentWebhookEvent`, `AuditLog`.
- **API:** `GET /admin/payments/` ✅ · `GET /admin/payments/{uuid}/` ✅ ·
  `POST /admin/payments/{uuid}/reverse/` ✅ · `GET /admin/payments/health/` ✅.
- **UI:** sticky header `Table`, `Badge` (status rangi), `Drawer` yoki detal
  sahifa, `Timeline`, `ActionBox` (tasdiq matni bilan).
- **Security:** `payment.view` / `payment.reverse`.
  **`CONFIRMED` ni qo'lda o'rnatib bo'lmaydi.** Provayder sirlari va
  `Authorization` sarlavhalari javobga chiqmaydi.

### 7.6. Payments (provayder darajasi)

- **Maqsadi:** Click/Payme integratsiyasining sog'ligini kuzatish.
- **Kerakli funksiyalar:** provayder bo'yicha muvaffaqiyat foizi, oxirgi
  callback vaqti, xato kodlari taqsimoti, sandbox/production rejimi,
  fiskal ma'lumot holati (Payme IKPU sozlanganmi).
- **Kerakli jadval:** `ProviderTransaction`, `PaymentWebhookEvent`.
- **API:** ✅ **tayyor** — `GET /admin/analytics/finance-control/` javobining
  `providers` kaliti (`apps/reports/analytics/finance.py:128` →
  `provider_status()`, `:133`). Endpoint mavjud, **frontend uni chaqirmaydi**
  (`FinanceControlPage` — STUB).
- **UI:** provayder kartalari (holat nuqtasi + oxirgi hodisa vaqti),
  `Sparkline`, xato kodlari jadvali.
- **Security:** `payment.view`. Provayder kalitlari **hech qachon** API'ga
  chiqmaydi (`base.py:245-268` — faqat backend `.env`).

### 7.7. Withdrawals

- **Xulosa: bu domenida "withdrawal" = kassadan bankka topshirish.**
- **Maqsadi:** `CashboxEntry(entry_type=DEPOSIT)` — kassadan chiqqan pulni qayd etish.
- **Hozirgi holat:** `CashboxEntryType.DEPOSIT` **modelda mavjud**
  (`apps/cashbox/constants.py:52`), lekin uni yaratadigan **endpoint ham,
  UI ham yo'q**. Faqat `ADJUSTMENT` orqali kiritish mumkin.
- **Kerakli API:** `POST /admin/cashbox/deposits/` — summa, bank hujjati
  raqami, sabab, idempotency_key.
- **UI:** forma + tasdiq + kassa jurnalida alohida turdagi qator.
- **Security:** `cashbox.adjust` yoki yangi `cashbox.deposit` ruxsati;
  append-only, o'chirilmaydi.

### 7.8. Deposits

- **Maqsadi:** kassaga kiruvchi pul — bu **`HANDOVER`** (pattachidan) yoki
  `ADJUSTMENT`.
- **Hozirgi holat:** ✅ to'liq ishlaydi — `/handovers` ro'yxati, tafsiloti,
  nizo yechimi.
- **Kerakli qo'shimcha:** kassir bo'yicha kunlik yopish (day-close) hisoboti —
  pattachida bor (`CollectorDayClose`), kassirda yo'q.
  `Aniqlashtirish kerak:` biznes talab qiladimi?

### 7.9. Commissions / Fees

- **Hozirgi holat:** ❌ **Umuman yo'q.** Modelda komissiya maydoni yo'q.
  Payme/Click komissiyasi hisobga olinmaydi — `Payment.amount_tiyin` to'liq
  summa sifatida taqsimlanadi.
- **`Aniqlashtirish kerak`:**
  - Provayder komissiyasini kim to'laydi — bozor yoki sotuvchi?
  - Agar bozor to'lasa, `Payment` ga `provider_fee_tiyin` maydoni va
    hisobotga "net tushum" ustuni kerak.
  - Hozircha hisobotdagi "Tushum" = brutto.
- **Tavsiya:** bu savol javob topguncha bo'lim qurilmasin, lekin hisobotda
  "Bu summa provayder komissiyasidan oldingi" izohi qo'yilsin.

### 7.10. Reports / Analytics

- **Maqsadi:** kesimlar bo'yicha moliyaviy hisobot va eksport.
- **Kerakli funksiyalar:** davr + bozor + sektor + pattachi + provayder +
  manba filtri; kesimlar: kun/hafta/oy, usul, provayder, pattachi,
  bozor-sektor; CSV eksport (scope bilan cheklangan).
- **Kerakli ma'lumot:** `DailyCharge`, `Payment`, `PaymentAllocation`,
  `CreditEntry`, `CashboxEntry`.
- **API:** `GET /admin/reports/` ✅ · `/admin/reports/export.csv` ✅ ·
  `/admin/analytics/export/{kind}.csv` ✅ (ishlatilmagan).
- **UI:** filtrlar paneli, KPI qatori, `BarChart`/`LineChart`, kesim
  jadvallari, eksport tugmasi.
- **Security:** `report.view`; CSV formula injection himoyasi
  (`csv_safe` — `=`, `+`, `-`, `@`, tab, CR oldiga `'` qo'yiladi).

### 7.11. Admins & Roles

- **Maqsadi:** kim nima qila olishini boshqarish.
- **Kerakli funksiyalar:**
  - Boshqaruv rolidagi foydalanuvchilar ro'yxati
  - Rol berish / bekor qilish (qamrov bilan: organization/market/sector)
  - Ruxsat matritsasi (read-only, `ROLE_PERMISSIONS` dan)
  - Faol admin sessiyalari va ularni majburan yopish
- **Kerakli jadval:** `RoleAssignment`, `AdminSession`, `User`, `AuditLog`.
- **API:** ❌ **YO'Q — yaratish kerak:**
  - `GET /admin/roles/` — matritsa
  - `POST /admin/users/{uuid}/roles/` — `{role, market_id?, sector_id?, note}`
  - `POST /admin/users/{uuid}/roles/{id}/revoke/` — `{reason}`
  - `GET /admin/sessions/` + `POST /admin/sessions/{jti}/revoke/`
- **UI:** matritsa jadvali (rol × ruxsat), rol berish modali, sessiya ro'yxati.
- **Security:** `role.assign`. **Muhim:** admin o'ziga yuqoriroq rol bera
  olmasligi kerak (privilege escalation) — `Aniqlashtirish kerak:` bu qoida
  hozir kodda yo'q, yangi endpointda majburiy.

### 7.12. Notifications

- **Maqsadi:** yetkazilmagan bildirishnomalarni ko'rish va qayta yuborish.
- **Kerakli funksiyalar:** navbat holati (PENDING/RETRYING/DEAD), retry
  hisoblagichi, xato matni, dedupe kaliti bo'yicha qidiruv.
- **Kerakli jadval:** `Notification` (`telegram_status`, `telegram_attempt_count`,
  `telegram_error`, `telegram_available_at`, `dedupe_key`).
- **API:** `GET /admin/notifications/` ✅ (admin uchun o'z bildirishnomasi) ·
  `GET /admin/operations/notification-health/` ✅ (worker holati) ·
  ❌ **yo'q:** navbat ro'yxati va qayta yuborish endpointi.
- **UI:** `Tabs` (Mening bildirishnomalarim / Navbat holati), jadval,
  `Badge` status bilan.
- **Security:** `self.view` (o'ziniki) + `billing.health_view` (navbat).

### 7.13. Support

- **Maqsadi:** sotuvchilar murojaatlarini yopish.
- **Kerakli funksiyalar:** navbat (SLA bo'yicha saralash), yozishma,
  javob (ko'p qatorli), holat o'zgartirish, operatorga biriktirish.
- **Kerakli jadval:** `SupportTicket` (`assigned_to` maydoni bor va API
  javobida qaytariladi, lekin uni **o'rnatadigan endpoint yo'q**),
  `SupportMessage`.
- **API:** `GET /admin/support/` ✅ · `/{uuid}/` ✅ · `/{uuid}/action/` ✅
  (REPLY / STATUS) · ❌ **yo'q:** biriktirish (assign).
- **UI:** ikki panelli ko'rinish (ro'yxat | yozishma), `textarea`,
  tez javob shablonlari.
- **Security:** `report.view` (ko'rish), `user.update` (javob berish).

### 7.14. System Settings

- **Maqsadi:** operatsion chegaralarni UI orqali sozlash.
- **Hozirgi holat:** barcha sozlamalar `.env` da, UI'dan o'zgarmaydi.
  `finance.py:53-75` da `_setting()` funksiyasi bor — u Django settings'dan
  o'qiydi.
- **Tavsiya qilinadigan sozlanadigan qiymatlar:**
  - `PAYMENT_PENDING_ALERT_MINUTES` (hozir 30)
  - pattachi naqd limiti (`collector_cash_limit_tiyin`)
  - topshirish kutish chegarasi (`pending_handover_hours`)
  - past undirish darajasi chegarasi (`low_collection_rate_pct`)
  - naqd e'loni kutish chegarasi (`waiting_cash_hours`)
- **Kerakli jadval:** yangi `SystemSetting` modeli (key, value, updated_by,
  updated_at) yoki mavjud `BillingPolicy` kengaytmasi.
- **API:** ❌ yaratish kerak — `GET/PATCH /admin/settings/`.
- **Security:** faqat `OWNER`/`SUPER_ADMIN`; har o'zgarish auditga
  (`before`/`after` bilan).
- **⚠️ Ehtiyot:** sirlar (`PAYME_*`, `CLICK_*`, `JWT_SIGNING_KEY`) UI'ga
  **hech qachon** chiqmasligi kerak.

### 7.15. Audit Logs

- **Maqsadi:** har bir muhim hodisaning o'zgarmas izi.
- **Kerakli funksiyalar:** filtr (hodisa turi, natija, aktor, sana, obyekt),
  **before/after diff ko'rinishi**, obyektga havola, CSV eksport.
- **Kerakli jadval:** `AuditLog` (`before`, `after`, `metadata`, `request_id`,
  `ip_address`, `user_agent`).
- **API:** `GET /admin/audit/` ✅.
- **UI:** jadval + kengaytiriladigan qator (diff), `Timeline`,
  `Badge` (SUCCESS/FAILURE).
- **Security:** `audit.view`. **Yozuv o'zgartirilmaydi va o'chirilmaydi** —
  `AuditLog.save()` `pk is not None` bo'lsa `RuntimeError` ko'taradi,
  `delete()` doim `RuntimeError`.

### 7.16. Security Monitoring

- **Maqsadi:** hujum va ichki suiiste'mol belgilarini ko'rish.
- **Kerakli funksiyalar:**
  - Muvaffaqiyatsiz login urinishlari (IP, vaqt, maskalangan login)
  - Bloklangan hisobga kirish urinishlari (`ACCESS_DENIED_SUSPENDED`)
  - Telegram rebind urinishlari (`ACCOUNT_REBIND_ATTEMPT`)
  - Faol admin sessiyalari (IP, user-agent, oxirgi ishlatilgan vaqt)
  - Rad etilgan webhook'lar (`PaymentWebhookEvent(processing_status=REJECTED)`)
  - Reversal va cashbox adjustment tarixi (kim, qancha, nega)
- **Kerakli jadval:** `AuditLog`, `AdminSession`, `PaymentWebhookEvent`,
  `TelegramLinkEvent`.
- **API:** ❌ yaratish kerak — `GET /admin/security/overview/`.
  Ma'lumot to'liq mavjud, faqat agregatsiya kerak.
- **UI:** alert kartalari + jadvallar + vaqt bo'yicha grafik.
- **Security:** faqat `OWNER`/`SUPER_ADMIN`/`AUDITOR`. IP manzillar
  maskalanmaydi (bu xavfsizlik ma'lumoti), lekin telefonlar maskalanadi.

---

## 8. Database Tahlili

### 8.1. Mavjud modellar (25 ta, 17 modulda)

#### Identity va ruxsat

| Model | Jadval | Muhim maydonlar |
|---|---|---|
| `User` | `users_user` | `full_name`, `phone_normalized` (USERNAME_FIELD), `email`, `status`, `telegram_user_id`, `telegram_username`, `telegram_link_status`, `telegram_linked_at`, `notes`, `is_staff` |
| `TelegramLinkEvent` | — | `user`, `event_type`, `telegram_user_id`, `performed_by`, `reason` |
| `AdminSession` | — | `user`, `jti` (unique), `expires_at`, `revoked_at`, `last_used_at`, `ip_address`, `user_agent` |
| `RoleAssignment` | — | `user`, `role`, `organization`, `market`, `sector`, `status`, `valid_from`, `valid_to`, `granted_by`, `revoked_by`, `revoked_at`, `note` |

#### Tuzilma

| Model | Muhim maydonlar |
|---|---|
| `Organization` | `name`, `slug`, `is_active` |
| `Market` | `organization`, `name`, `code`, `address`, `timezone`, `is_active` |
| `Sector` | `market`, `name`, `code`, `is_active` |
| `MarketPlace` | `sector`, `code` (`A-024`), `description`, `status`, `collection_order` |
| `Tenant` | `user`, `market`, `display_name`, `status`, `notes` |
| `RentalContract` | `tenant`, `market_place`, `daily_rate`, `start_date`, `end_date`, `status`, `note` |

#### Hisoblash (billing)

| Model | Muhim maydonlar |
|---|---|
| `RentalRate` | `contract`, `amount_tiyin`, `valid_from`, `valid_to`, `reason`, `created_by` |
| `BillingPolicy` | `market` (1:1), `non_billable_weekdays` (JSON), `is_active` |
| `BillingCalendarException` | `market`, `date`, `kind`, `alternate_rate_tiyin`, `reason` |
| `ContractBillingPause` | `contract`, `start_date`, `end_date`, `reason` |
| `BillingRun` | `run_id`, `batch_id`, `billing_date`, `status`, `dry_run`, `contracts_scanned`, `charges_created`, `charges_skipped`, `errors_count`, `skip_breakdown`, `errors`, `triggered_by`, `command_args` |
| `DailyCharge` | `contract`, `tenant`, `market_place`, **`market_place_code_snapshot`**, **`tenant_name_snapshot`**, `billing_date`, `rate_snapshot_tiyin`, `original_amount_tiyin`, `discount_amount_tiyin`, `payable_amount_tiyin`, `status`, `source`, `billing_run`, `created_by`, `manual_reason`, `cancelled_by/at/reason`, `exempted_by`, `exempt_reason`, `replaces` |

#### To'lov

| Model | Muhim maydonlar |
|---|---|
| `Payment` | `tenant`, `market`, `market_place`, `amount_tiyin`, `method`, `provider`, `source`, `status`, `collected_by`, `created_by`, `paid_at`, `business_date`, `checkout_expires_at`, `confirmed_at`, `reversed_at/by/reason`, `failure_reason`, `idempotency_key`, `note` |
| `PaymentAllocation` | `payment`, `daily_charge`, `amount_tiyin`, `billing_date_snapshot` |
| `CreditEntry` | `tenant`, `kind` (OVERPAYMENT/APPLIED/REVERSAL/ADJUSTMENT), `amount_tiyin` (belgili), `payment`, `note`, `created_by` |
| `ProviderTransaction` | `payment`, `provider`, `provider_event_id`, `status`, `amount_tiyin`, `raw_payload`, `provider_state`, `cancel_reason`, `provider_created_ms`, `performed_at`, `cancelled_at`, `provider_reference`, `fiscal_data` |
| `PaymentWebhookEvent` | `provider`, `operation`, `event_identifier`, `payment`, `processing_status`, `response_code`, `request_hash`, `remote_ip`, `note` |
| `PaymentSession` (QR) | **`token_hash`** (SHA-256), `tenant`, `market`, `market_place`, `collector`, `amount_tiyin`, `status`, `expires_at`, `business_date`, `payment`, `paid_at`, `cancelled_at`, `first_opened_at`, `open_count`, `idempotency_key` |

#### Naqd zanjiri

| Model | Muhim maydonlar |
|---|---|
| `CashDeclaration` | `tenant`, `market`, `market_place`, `collector`, `amount_tiyin`, `status`, `source`, `declared_by`, `declared_at`, `business_date`, `resolved_by/at`, `rejection_reason/note`, `payment` (1:1), `idempotency_key` |
| `CashHandover` | **`reference`** (`HO-10293`), `collector`, `market`, `amount_tiyin`, `status`, `business_date`, `payment_count_snapshot`, `balance_snapshot_tiyin`, `cashier`, `confirmed_at`, `counted_amount_tiyin`, `dispute_note`, `disputed_at`, `resolved_by`, `resolution_note`, `cancelled_at/reason`, `note`, `idempotency_key` |
| `CashboxEntry` | `market`, `entry_type`, `amount_tiyin` (**belgili**), `handover`, `created_by`, `business_date`, `note`, `idempotency_key` |

#### Pattachi operatsiyalari

| Model | Muhim maydonlar |
|---|---|
| `CollectorAssignment` | `collector`, `sector`, `status`, `valid_from`, `valid_to`, `assigned_by` |
| `CollectorIssue` | `collector`, `market`, `sector`, `market_place`, `tenant`, `category`, `description`, `status`, `resolved_by/at`, `resolution_note`, `idempotency_key` |
| `CollectionVisit` | `collector`, `market_place`, `sector`, `billing_date`, `result`, `note`, `visited_at` |
| `CollectorDayClose` | `collector`, `business_date`, `closed_at`, `snapshot` (JSON), `note` |

#### Ko'ndalang

| Model | Muhim maydonlar |
|---|---|
| `Notification` | `recipient`, `kind`, `title`, `body`, `link` (JSON), `read_at`, `telegram_status`, `telegram_sent_at`, `telegram_error`, `telegram_attempt_count`, `telegram_available_at`, `telegram_processing_started_at`, `telegram_last_attempt_at`, `telegram_message_id`, `dedupe_key` |
| `SupportTicket` | `reference`, `tenant`, `market_place`, `category`, `subject`, `status`, `created_by`, `assigned_to`, `last_message_at`, `closed_at/by` |
| `SupportMessage` | `ticket`, `author`, `author_role`, `author_label`, `body` |
| `AuditLog` | `created_at`, `action`, `outcome`, `actor_user_id`, `actor_label`, `actor_role`, `telegram_user_id`, `entity_type`, `entity_id`, `before`, `after`, `metadata`, `request_id`, `ip_address`, `user_agent` |

### 8.2. Ma'lumotlar modelidagi muhim qarorlar

1. **Snapshot maydonlari.** `DailyCharge.market_place_code_snapshot`,
   `tenant_name_snapshot`, `rate_snapshot_tiyin` — yozuv o'z-o'zidan
   tushunarli bo'lishi uchun. Joy kodi keyin o'zgarsa ham tarix buzilmaydi.
2. **`on_delete=PROTECT` hamma joyda** — moliyaviy yozuv hech narsani
   o'chirishga yo'l qo'ymaydi.
3. **Audit FK ishlatmaydi** (ataylab) — aktor nomi va roli **matn sifatida
   nusxalanadi**, chunki jurnal o'zgarmas bo'lishi kerak.
4. **DB darajasidagi check constraint'lar** (SQLite'da ham ishlaydi):
   - `payable = original − discount` — arifmetika DB'da majburlangan
   - `discount <= original`
   - bekor qilingan hisoblanmada sabab va vaqt majburiy
   - qo'lda yaratilganida sabab majburiy
   - tasdiqlangan naqd e'lonida `payment` majburiy
   - bitta shartnoma + kun uchun **bitta amaldagi** hisoblanma
     (`CANCELLED` chiqarilgan — `uq_daily_charge_contract_date_active`)
   - bitta shartnomada ochiq (muddatsiz) stavka davri faqat bitta
5. **Idempotency kalitlari:** `CashDeclaration`, `CashHandover`,
   `CashboxEntry`, `CollectorIssue`, `PaymentSession`, `Payment` —
   `UNIQUE(actor, idempotency_key)` shartli constraint bilan.

### 8.3. Yetishmayotgan jadvallar/modellar

| Nima | Nega kerak | Muhimlik |
|---|---|---|
| `SystemSetting` | Operatsion chegaralarni UI'dan sozlash (7.14) | O'rta |
| `AdminInvitation` / admin yaratish oqimi | Hozir admin faqat `createsuperuser` yoki `create_initial_admin` bilan yaratiladi | O'rta |
| `SavedView` (saqlangan filtrlar) | Operatsion navbatlar uchun | Past |
| `ReportSchedule` | Avtomatik hisobot yuborish | Past |
| Komissiya modeli (`provider_fee_tiyin`) | `Aniqlashtirish kerak` — 7.9 ga qarang | `Aniqlashtirish kerak` |

### 8.4. Admin panel uchun kerak bo'ladigan qo'shimcha maydonlar

| Model | Maydon | Sabab |
|---|---|---|
| `SupportTicket` | `assigned_to` — **mavjud va API javobida qaytariladi** (`admin_operations.py:474`), lekin uni **o'rnatadigan amal yo'q** | Operator biriktirish endpointi + UI kerak |
| `SupportTicket` | `priority` (yangi) | SLA bo'yicha saralash |
| `User` | `last_login_ip` (yangi) yoki `AdminSession` dan olish | Security monitoring |
| `CashboxEntry` | `document_reference` (yangi) | Bankka topshirish hujjati raqami (7.7) |
| `RoleAssignment` | — | Maydonlar yetarli, faqat UI kerak |
| `Payment` | `provider_fee_tiyin` | `Aniqlashtirish kerak` (7.9) |

---

## 9. API Tahlili

Barcha API `/api/v1/` ostida. Prefikslar **алоҳида авторизация чегараси**
(`config/api_urls.py`).

### 9.1. Auth API

| Metod | Yo'l | Auth | Izoh |
|---|---|---|---|
| POST | `/auth/telegram/miniapp/` | initData HMAC | throttle `miniapp_auth: 20/min` |
| GET | `/auth/me/` | miniapp JWT | — |
| POST | `/auth/admin/login/` | telefon + parol | throttle `admin_login: 10/min` |
| POST | `/auth/admin/refresh/` | refresh token | `AdminSession` tekshiriladi |
| POST | `/auth/admin/logout/` | refresh token | sessiya bekor qilinadi |
| GET | `/auth/admin/me/` | admin JWT | rol + ruxsat + qamrov |

### 9.2. User (Mini App) API'lar

**Sotuvchi — `/seller/` (18 endpoint):** `me/`, `dashboard/`, `shops/`,
`shops/{uuid}/`, `debt/`, `charges/`, `calendar/`, `notifications/` (+read,
read-all), `cash-declarations/`, `support/` (+meta, detail, messages),
`payments/` (+create, providers, detail).

**Pattachi — `/collector/` (25 endpoint):** `me/`, `assignments/`, `dashboard/`,
`shops/` (+detail, visit), `debtors/`, `route/`, `payment-sessions/` (+detail,
cancel), `cash-payments/`, `cash-confirmations/` (+detail, confirm, reject),
`collections/` (+detail), `cash-balance/`, `handovers/` (+detail),
`issues/` (+meta, detail), `notifications/` (+read, read-all), `performance/`,
`day-close/`.

**Kassir — `/cashier/` (12 endpoint):** `me/`, `dashboard/`, `handovers/`
(+detail, confirm, dispute), `cashbox/` (+entry detail), `history/`,
`notifications/` (+read, read-all).

### 9.3. Payment / provayder API'lar

| Metod | Yo'l | Auth | Izoh |
|---|---|---|---|
| POST | `/payments/payme/` | Basic (Payme) | JSON-RPC, metod tanada. **Throttle YO'Q** (ataylab) |
| POST | `/payments/click/prepare/` | MD5 imzo | faqat `click.nyrosoft.uz` orqali |
| POST | `/payments/click/complete/` | MD5 imzo | — |
| GET | `/payments/public/{uuid}/status/` | ochiq | throttle `payment_status: 120/min` |
| POST | `/webhooks/payments/{provider}/` | `PAYMENT_WEBHOOK_SECRET` imzosi | sir bo'sh bo'lsa **yopiq** |
| GET | `/qr/{token}/` | ochiq (token) | sessiya ma'lumoti |
| POST | `/qr/{token}/intent/` | ochiq (token) | to'lov boshlash |

### 9.4. Admin API'lar

**Analitika (`/admin/analytics/`) — 16 endpoint:** `overview/`, `timeseries/`,
`sectors/`, `markets/`, `attention/`, `finance-control/`, `reconciliation/`,
`debt/`, `payments/`, `sellers/`, `collectors/` (+detail, shops),
`cashiers/` (+detail), `export/{kind}.csv`.

**Qo'shimcha:** `/admin/debtors/`, `/admin/lookups/`, `/admin/search/`,
`/admin/notifications/` (+read).

**Tuzilma (`/admin/structure/`):** `overview/`, `markets/` (POST, PATCH),
`sectors/` (POST, PATCH), `places/` (POST, PATCH).
Ayrim: `/admin/contracts/{uuid}/` (+end, note), `/admin/rates/`,
`/admin/collectors/{uuid}/assignments/` (+revoke), `/admin/cashiers/`.

**Operatsiyalar:** `/admin/dashboard/`, `/admin/structure/`, `/admin/audit/`,
`/admin/operations/summary/`, `/backup-health/`, `/notification-health/`,
`/system-health/`, `/admin/qr/` (+detail), `/admin/cash/` (+detail, resolve),
`/admin/handovers/` (+detail, resolve), `/admin/cashbox/` (+detail,
adjustments), `/admin/support/` (+detail, action), `/admin/issues/`
(+detail, resolve), `/admin/disputes/`, `/admin/reports/` (+export.csv),
`/admin/market-places/`, `/admin/contracts/`.

**Foydalanuvchilar:** `/admin/users/` (+detail, suspend, reactivate,
telegram-unlink), `/admin/sellers/` (POST), `/admin/collectors/` (POST).

**To'lovlar:** `/admin/payments/` (+health, detail, reverse).

**Billing (`/billing/`, admin auth bilan):** `charges/` (+today, unpaid,
manual, cancel, exempt), `tenants/{id}/charges/`,
`market-places/{id}/charges/`, `debt/{id}/`, `debtors/`, `health/`.

### 9.5. Ichki (bot) API'lar

| Yo'l | Auth |
|---|---|
| `/internal/bot/start/`, `/session/`, `/link-contact/` | servis tokeni + loopback |
| `/internal/bot/api/{seller,collector,cashier}/...` | `aud=bot` JWT + servis tokeni + loopback |

nginx tashqaridan `/api/v1/internal/` ga **404** qaytaradi.

### 9.6. Yetishmayotgan API'lar (admin panel uchun)

| Endpoint | Maqsad | Muhimlik |
|---|---|---|
| `PATCH /admin/users/{uuid}/` | Foydalanuvchi ma'lumotini tahrirlash | Yuqori |
| `POST /admin/users/{uuid}/roles/` | Rol berish | Yuqori |
| `POST /admin/users/{uuid}/roles/{id}/revoke/` | Rol bekor qilish | Yuqori |
| `GET /admin/roles/` | Ruxsat matritsasi | O'rta |
| `GET /admin/sessions/` + `revoke/` | Faol admin sessiyalari | O'rta |
| `GET /admin/security/overview/` | Security monitoring agregati | O'rta |
| `POST /admin/cashbox/deposits/` | Kassadan bankka topshirish | O'rta |
| `GET /admin/notifications/queue/` + `retry/` | Bildirishnoma navbati | O'rta |
| `POST /admin/support/{uuid}/assign/` | Operatorga biriktirish | Past |
| `GET/PATCH /admin/settings/` | Operatsion chegaralar | Past |

---

## 10. Security Tahlili

### 10.1. Auth qanday ishlayapti

**Mini App:** Telegram `initData` → HMAC tekshiruvi (`core/telegram.py`) +
muddat (`TELEGRAM_INIT_DATA_MAX_AGE_SECONDS=300`) + **bir martalik** (replay
himoyasi DatabaseCache orqali) → `aud=miniapp` JWT (1 soat).

**Admin:** telefon + parol (Argon2) → holat darvozasi → boshqaruv roli
tekshiruvi → `AdminSession` yaratiladi → access (30 daq) + refresh (24 soat).

**Bot:** servis tokeni (doimiy vaqtli taqqoslash) + loopback manzil +
proxy sarlavhalari **yo'qligi** → `aud=bot` JWT (5 daq) + `tg` claim
hozirgi Telegram ID ga mos bo'lishi shart.

Har so'rovda: token → imzo/audience → **bazadan user** → holat darvozasi →
**rol va ruxsatlarni bazadan qayta hisoblash** → `request.access`.

### 10.2. Role-based access control

✅ **Bor va yaxshi qurilgan.**
- Yagona manba: `apps/roles/constants.py` (`ROLE_PERMISSIONS`).
- `RequirePermission` DRF sinfi — view'da faqat `required_permission`.
- `required_permission` ko'rsatilmasa → `AssertionError` (fail-fast).
- Qamrov: `AdminScope(sector_ids, market_ids, visible_market_ids)` —
  `market_ids` faqat **to'liq ko'rinadigan** bozorlar, `sector_ids` sektorga
  bog'langan yozuvlar uchun. So'rov parametri qamrovni kengaytira olmaydi.

### 10.3. Admin endpointlar himoyalanganmi?

✅ **Ha.** `AdminAPIView` → `authentication_classes = [AdminJWTAuthentication]`.
Global `DEFAULT_AUTHENTICATION_CLASSES` uchala auditoriyani qabul qilsa ham,
admin marshrutlari **faqat `aud=admin`** ni tan oladi. Mini App tokeni bu
yerda `None` qaytaradi → 401. Bu ataylab: Telegram identifikatsiyasi admin
panel uchun yetarli autentifikatsiya emas.

### 10.4. Sensitive data ko'rinib qolmayaptimi?

✅ **Tekshirilgan va yopilgan:**
- QR token **hech qachon** API javobiga chiqmaydi (faqat `token_hash` saqlanadi).
- Provayder sirlari (`PAYME_MERCHANT_KEY`, `CLICK_SECRET_KEY`) faqat backend
  `.env` da; frontend `.env` da faqat `VITE_API_BASE_URL`.
- Bot tokeni: `httpx` logger `WARNING` ga tushirilgan, chunki `httpx` INFO
  logida to'liq URL (ya'ni token) chiqadi (`base.py:392-395`).
- Telefon raqamlari `phone_for(access, phone)` orqali ruxsatga qarab
  maskalanadi (`analytics/common.py:45`).
- Naqd raqamlari `cashbox.view` ruxsati yo'q rolda `null`
  (`analytics_views.py:52`).
- `.env` fayllari `chmod 600`, `.gitignore` da.
- Prod fail-fast: dev qiymatlari (`change-me`, `dev-only`) bilan ishga
  tushmaydi (`prod.py:49-55`).

⚠️ **E'tibor talab qiladigan joy:**
- `OperationDetailPage` dagi `ObjectTable` **`JSON.stringify(r[k])`** qiladi —
  agar backend serializer'i kelajakda maxfiy maydon qo'shsa, u ekranda
  ko'rinadi. Hozir serializerlar tozalangan (`_row()` funksiyalari), lekin
  bu himoya **kelajakka bardoshli emas**.

### 10.5. Audit log kerakmi?

✅ **Bor va to'g'ri qurilgan.** ~90 ta hodisa turi
(`apps/audit/constants.py`). Append-only DB + model darajasida.
`before`/`after` JSON saqlanadi.

⚠️ **Kamchilik:** `before`/`after` **UI'da ko'rsatilmaydi** —
`AuditPage.tsx` faqat ro'yxat.

### 10.6. Rate limit, validation, permission check holati

| Nima | Holat |
|---|---|
| Throttling | ✅ `ScopedRateThrottle` + DatabaseCache (jarayonlar aro). `miniapp_auth 20/min`, `admin_login 10/min`, `payment_write 30/min`, `support_write 12/min`, `payment_status 120/min`, `bot_internal 600/min`, `bot_session 120/min` |
| Provayder callbacklari | ⚠️ **Ataylab throttle qilinmaydi** — sabab kodda izohlangan (`api_providers.py`). Bu to'g'ri qaror (provayder retry qilganda 429 olmasligi kerak), lekin DDoS yuzasi. nginx darajasida limit `Aniqlashtirish kerak`. |
| Validation | ✅ DRF serializer + DB check constraint (ikki qatlam) |
| Permission check | ✅ Har view'da majburiy |
| CSRF | Admin API JWT bilan, cookie ishlatmaydi → CSRF ta'sir qilmaydi |
| CORS | ✅ `CORS_ALLOWED_ORIGINS=https://boyterak.nyrosoft.uz`, `CORS_ALLOW_CREDENTIALS=False` |
| HTTPS | ✅ `SECURE_SSL_REDIRECT`, HSTS 1 yil (preload ataylab o'chiq) |
| Security headers | ✅ `X_FRAME_OPTIONS=DENY`, `nosniff`, `strict-origin-when-cross-origin` + nginx snippet |
| **Akkaunt lockout** | ❌ **Yo'q** — faqat IP throttle |
| **2FA** | ❌ Yo'q (kod tayyor) |
| **IP allowlist (admin)** | ❌ Yo'q |

---

## 11. UI/UX Tahlili

### 11.1. User panel (Mini App) dizayni

✅ **Professional darajada.**
- Alohida dizayn tizimi: `shared/ui/` — `primitives.tsx` (565 q.),
  `shell.tsx` (491 q.), `sheet.tsx`, `states.tsx`, `status.tsx`, `money.tsx`,
  `icons.tsx`.
- Telegram WebApp SDK integratsiyasi: `shared/telegram/webapp.ts`.
- **Maxsus illustratsiya assetlari:** `assets/seller/home/` va
  `assets/seller/joyim/` — WebP + PNG, 2x versiyalari bilan (~50 ta fayl).
  Optimizatsiya skripti bor: `scripts/optimize-seller-home-assets.py`.
- Dizayn hujjati: `miniapp/SELLER_HOME_DESIGN.md`,
  `DocsBoyTerakPay/mobile-design-system.md` (12 KB).
- Responsiv QA bajarilgan: 320/360/375/390/414/430 px screenshotlari
  (`miniapp/artifacts/cashier-visual/`).
- Bottom navigation har panelda; har imkoniyat ko'rinadigan kirish nuqtasiga ega.

⚠️ **Kamchilik:** kassir paneli kodi boshqa ikkitasidan uslub jihatdan
keskin farq qiladi (bir qatorli zich JSX).

### 11.2. Admin panel dizayni

✅ **Asos yaxshi:** `components/ui.tsx` (932 q.) — 30+ komponent, CSS
o'zgaruvchilari, dark sidebar, yig'iladigan menyu, mobil drawer.

❌ **Professional ko'rinmaydigan joylar:**

| Joy | Muammo |
|---|---|
| 15 ta marshrut | `STUB:XPage` matni ko'rsatiladi |
| `OperationDetailPage` | Xom `Object.entries()` dump, "payable amount tiyin" kabi kalitlar |
| `ObjectTable` | `JSON.stringify()`, faqat 8 ustun |
| Filtrlar | "Bozor ID", "Sektor ID", "Pattachi ID" — raqam kiritish |
| `CashboxAdjustment` | Sarlavha qatoridagi inline forma, 6 ustunli grid |
| `ReportsPage` | `SimpleBarChart` — professional `charts.tsx` ishlatilmagan |
| Support javobi | Bir qatorli `Input` (`textarea` emas) |
| Ikki dizayn avlodi | `Stat`/`Card` (eski) va `KpiCard`/`Section`/`Metric` (yangi) aralash |
| `DataTable.tsx` | Yozilgan (123 q.), hech qayerda import qilinmagan |

### 11.3. Admin panel uchun tavsiya qilinadigan layout

Hozirgi layout **to'g'ri tanlangan** va o'zgartirish shart emas:

```
┌──────────┬────────────────────────────────────────────────┐
│ Sidebar  │ Topbar: sarlavha · qidiruv · bozor · davr ·    │
│ (dark,   │         bildirishnoma · profil                 │
│ yig'ila- ├────────────────────────────────────────────────┤
│ digan,   │ PageHeader: title · description · actions      │
│ 7 guruh, ├────────────────────────────────────────────────┤
│ badge)   │ Filtrlar paneli (Card)                         │
│          ├────────────────────────────────────────────────┤
│          │ KPI qatori (Stat/KpiCard grid)                 │
│          ├────────────────────────────────────────────────┤
│          │ Kontent: jadval / grafik / detal                │
└──────────┴────────────────────────────────────────────────┘
```

Qo'shish tavsiya etiladi:
- **Detal sahifalar uchun `Drawer`** (ro'yxatdan chiqmasdan ko'rish) —
  komponent bor (`ui.tsx:800`), ishlatilmagan.
- **`Tabs`** — 360° sahifalarda (Umumiy / To'lovlar / Audit) — bor (`ui.tsx:700`).
- **Sticky table header** — `Table` da `sticky` prop bor, ishlatilmagan.

### 11.4. Jadval, filter, search, pagination, modal, chart, status badge qayerda kerak

| Element | Mavjud komponent | Qayerda kerak (hozir yo'q) |
|---|---|---|
| **Jadval** | `Table`, `Th`, `Td`, `Tr`, `DataTable` | Collector 360, Cashier 360, Rates, Markets, Sectors |
| **Filter (Select)** | `Select`, `Segmented` | Barcha operatsion ro'yxatlarda ID o'rniga — `lookups` bilan |
| **Search** | `SearchInput`, `GlobalSearch` | Rates, Markets, Sectors sahifalarida |
| **Pagination** | `Pagination` | Yangi ro'yxatlarda |
| **Modal** | `ConfirmModal`, `Drawer` | Markets/Sectors/Places CRUD, rol berish |
| **Chart** | `LineChart`, `BarChart`, `Donut`, `Sparkline`, `RankBars` | Analytics, Finance Control, Collector 360, Reports |
| **Status badge** | `Badge` + `statusLabel()` | Barcha yangi sahifalarda |
| **Timeline** | `Timeline` | Audit detal, User 360, Payment detal |
| **Metric/Delta** | `Metric`, `Delta`, `ProgressBar` | Finance Control, 360° sahifalar |
| **Toast** | `useToast` | Barcha mutatsiyalarda (hozir faqat UsersTable va Billing'da) |
| **InfoTip** | `InfoTip` | Har bir KPI ta'rifi uchun (Dashboard'da bor, boshqa joyda yo'q) |

---

## 12. Eng Muhim Kamchiliklar

### 🔴 CRITICAL

#### C-1. Backend servisi eski kod bilan ishlayapti

- **Muammo:** `boyterakpay-api.service` **2026-09-18 04:02** dan beri ishlayapti,
  lekin backend kodi **2026-09-19 13:15–13:51** da o'zgartirilgan
  (`apps/reports/analytics/`, `analytics_views.py`, `metrics.py`,
  `apps/payments/`, `apps/cashbox/`, `apps/collectors/`, Bot 2.0 API'lari).
- **Qayerda:** `systemctl show boyterakpay-api -p ActiveEnterTimestamp`
  vs. fayl vaqtlari.
- **Nima uchun muhim:** `/api/v1/admin/analytics/*` va
  `/api/v1/internal/bot/api/*` **hozir mavjud emas** — 404 qaytaradi.
  Admin 2.0 hech qachon ishlay olmaydi.
- **Qanday tuzatish:**
  ```bash
  cd BackendBoyTerakPay
  ./venv/bin/python manage.py database_backup
  ./venv/bin/python manage.py migrate --plan
  ./venv/bin/python manage.py migrate
  ./venv/bin/python manage.py check --deploy
  systemctl restart boyterakpay-api
  systemctl restart boyterakpay-notification-worker
  systemctl restart boyterakpay-bot
  ```

#### C-2. Qo'llanilmagan migratsiya

- **Muammo:** `[ ] audit.0010_admin_structure_actions` kutmoqda
  (55 qo'llangan, 1 kutmoqda).
- **Qayerda:** `BackendBoyTerakPay/apps/audit/migrations/`
- **Nima uchun muhim:** Yangi audit hodisa turlari (`STRUCTURE_CREATED`,
  `STRUCTURE_UPDATED`, `CASHIER_CREATED`, `COLLECTOR_ASSIGNED`…) DB'da yo'q.
  Kod restart qilinsa, shu hodisalarni yozishga urinish xato berishi mumkin.
- **Qanday tuzatish:** backup → `migrate` (C-1 bilan birga).

#### C-3. Admin panelning 15 ta marshruti STUB

- **Muammo:** `/analytics`, `/collectors`, `/collectors/:id`, `/cashiers`,
  `/cashiers/new`, `/cashiers/:id`, `/markets`, `/sectors`, `/finance`,
  `/reconciliation`, `/debtors`, `/disputes`, `/notifications`,
  `/contracts/:id`, `/rates` — `<p>STUB:XPage</p>`.
- **Qayerda:** `FrontBoyTerakPay/admin/src/features/{analytics,collectors,
  cashiers,finance,structure,service}/`
- **Nima uchun muhim:** Yon menyudagi **27 ta elementdan 11 tasi** STUB
  sahifaga olib boradi (`/analytics`, `/collectors`, `/cashiers`, `/markets`,
  `/sectors`, `/rates`, `/finance`, `/debtors`, `/reconciliation`,
  `/disputes`, `/notifications`). Qolgan 4 ta STUB marshrut menyuda yo'q,
  lekin ichki havolalar orqali ochiladi (`/collectors/:id`, `/cashiers/new`,
  `/cashiers/:id`, `/contracts/:id`). Dashboard KPI havolalari ham
  stub'ga olib boradi.
- **Qanday tuzatish:** 12.2 (H-1) va 13-bo'limdagi roadmap.

#### C-4. Deploydagi admin build eski avlod

- **Muammo:** `admin/dist/` **2026-09-18 03:54** da qurilgan; unda yangi nav
  ("Analitika", "Finance Control") va yangi Dashboard yo'q.
- **Qayerda:** `FrontBoyTerakPay/admin/dist/assets/`
- **Nima uchun muhim:** Productionda Admin 1.0 ishlayapti. Hozirgi kodni
  qurish esa **STUB sahifalarni productionga chiqaradi** — ya'ni
  "build qilish" hozircha holatni **yomonlashtiradi**.
- **Qanday tuzatish:** avval STUB'larni to'ldirish (H-1), keyin `npm run build`.

### 🟠 HIGH

#### H-1. 5 ta ishlaydigan sahifa router'ga ulanmagan

- **Muammo:** `CollectorsPage`, `SectorsPage`, `DisputesPage`,
  `ReconciliationPage`, `DebtorsPage` — to'liq yozilgan, lekin `App.tsx`
  STUB modullardan import qiladi.
- **Qayerda:** `admin/src/app/App.tsx:20-62`
- **Nima uchun muhim:** 5 ta sahifa **bepul qaytariladi** — faqat import
  qatorini o'zgartirish kerak.
- **Qanday tuzatish:**
  ```ts
  const CollectorsPage     = page(people,     "CollectorsPage");
  const SectorsPage        = page(structure,  "SectorsPage");
  const DisputesPage       = page(operations, "DisputesPage");
  const ReconciliationPage = page(operations, "ReconciliationPage");
  const DebtorsPage        = page(billing,    "DebtorsPage");
  ```
  Keyin bo'sh qolgan stub fayllarni o'chirish.

#### H-2. Kassirlarni boshqarish umuman yo'q

- **Muammo:** `/cashiers`, `/cashiers/new`, `/cashiers/:id` — uchalasi STUB.
- **Qayerda:** `admin/src/features/cashiers/CashierPages.tsx`
- **Nima uchun muhim:** Kassir — **naqd zanjirining oxirgi bo'g'ini**.
  Uni admin paneldan yaratib ham, ko'rib ham bo'lmaydi. Faqat Django admin
  orqali. Backend tayyor: `POST /admin/cashiers/`,
  `GET /admin/analytics/cashiers/` (+detail).
- **Qanday tuzatish:** `CashiersPage` (ro'yxat) + `CreateCashierPage` (forma,
  `CreateCollectorPage` nusxasi) + `Cashier360Page`.

#### H-3. Rol boshqaruvi UI va API yo'q

- **Muammo:** `Permission.ROLE_ASSIGN` mavjud, lekin umumiy rol berish
  endpointi ham, UI ham yo'q.
- **Qayerda:** `apps/users/views_admin.py` (yo'q), `apps/reports/urls.py`
- **Nima uchun muhim:** Har qanday rol o'zgarishi Django admin
  (`/django-admin/`) orqali qilinadi — u **RBAC qamrovini hurmat qilmaydi**
  va `MARKET_ADMIN` u yerga kira olmaydi.
- **Qanday tuzatish:** 9.6 dagi endpointlar + 7.11 dagi UI.
  Privilege escalation himoyasi majburiy.

#### H-4. Tuzilma (bozor/sektor/joy) faqat o'qish

- **Muammo:** `POST/PATCH /admin/structure/{markets,sectors,places}/`
  backendda tayyor, UI'da yo'q.
- **Qayerda:** `apps/reports/structure_views.py:96-190` vs.
  `admin/src/features/structure/`
- **Nima uchun muhim:** Yangi savdo joyi qo'shish uchun Django admin kerak.
- **Qanday tuzatish:** `MarketsPage`, `SectorsPage` (CRUD), `PlacesPage`
  ga create/edit modal.

#### H-5. Foydalanuvchi detal sahifasi yo'q

- **Muammo:** `GET /admin/users/{uuid}/` Telegram tarixini qaytaradi,
  UI uni ko'rsatmaydi.
- **Qayerda:** `apps/users/views_admin.py:127` vs.
  `admin/src/features/people/UsersTable.tsx`
- **Nima uchun muhim:** "Bu odam kim, nima qilgan, qaysi joylari bor" degan
  savolga javob yo'q.
- **Qanday tuzatish:** `/users/:id` marshruti + `Tabs` bilan 360° sahifa.

#### H-6. Admin loginda akkaunt lockout yo'q

- **Muammo:** faqat `admin_login: 10/min` throttle (IP/anon bo'yicha).
- **Qayerda:** `config/settings/base.py:178`, `apps/users/views_admin_auth.py:34`
- **Nima uchun muhim:** Taqsimlangan IP'lardan sekin brute-force
  to'xtatilmaydi. Audit yoziladi, lekin hech kim ko'rmaydi (Security
  Monitoring sahifasi ham yo'q).
- **Qanday tuzatish:** `AdminSession`/cache asosida: 5 ta muvaffaqiyatsiz
  urinishdan keyin akkauntni 15 daqiqaga bloklash + `SECURITY_ALERT`
  bildirishnomasi.

### 🟡 MEDIUM

#### M-1. `OperationsPages.tsx` texnik qarz

- **Muammo:** 195 qator, bir qatorli JSX, 9 ta eksport, generik `DetailGrid`.
- **Qayerda:** `admin/src/features/operations/OperationsPages.tsx`
- **Nima uchun muhim:** Bu **eng ko'p ishlatiladigan** bo'lim; uni
  o'zgartirish xavfli va sekin.
- **Qanday tuzatish:** modullarga bo'lish + har tur uchun aniq detal sxemasi.

#### M-2. ID bilan filtrlash

- **Muammo:** "Bozor ID", "Sektor ID", "Pattachi ID", "Kassir ID" —
  raqam kiritish.
- **Qayerda:** `OperationsPages.tsx` filtrlar paneli, `ReportsPage`
- **Nima uchun muhim:** Admin ID'ni bilmaydi → filtr ishlatilmaydi.
- **Qanday tuzatish:** `GET /admin/lookups/` + `lib/lookups.tsx` (allaqachon
  yozilgan) asosida `Select`.

#### M-3. Ishlatilmayotgan backend imkoniyatlari

- **Muammo:** 20+ endpoint chaqirilmaydi (5.3-bo'limga qarang):
  `finance-control`, `reconciliation`, `debt`, `payments`, `sellers`,
  `markets`, `collectors/{uuid}`, `cashiers`, `rates`, `contracts/{uuid}`,
  `charges/manual`, `notification-health`, `system-health`,
  `analytics/export`, tuzilma CRUD…
- **Nima uchun muhim:** Yozilgan va test qilingan kod foydasiz turibdi.
- **Qanday tuzatish:** 13-bo'limdagi roadmap.

#### M-4. Bildirishnoma navbati ko'rinmaydi

- **Muammo:** `Notification` modelida `telegram_status`, `attempt_count`,
  `error` bor; `notification-health` endpointi bor; UI yo'q.
- **Nima uchun muhim:** Worker o'chsa yoki Telegram bloklasa, hech kim bilmaydi.
  `NOTIFICATIONS_TELEGRAM_ENABLED` sukut bo'yicha `False` —
  `Aniqlashtirish kerak:` productionda yoqilganmi?
- **Qanday tuzatish:** Settings sahifasiga kartochka + alohida navbat sahifasi.

#### M-5. Audit `before`/`after` ko'rsatilmaydi

- **Qayerda:** `admin/src/features/audit/AuditPage.tsx`
- **Qanday tuzatish:** kengaytiriladigan qator + diff renderer.

#### M-6. Reports grafiklari primitiv

- **Qayerda:** `OperationsPages.tsx:184` (`SimpleBarChart`)
- **Qanday tuzatish:** `components/charts.tsx` dagi `BarChart`/`LineChart`.

#### M-7. Hujjatlar koddan orqada

| Hujjat | Nima eskirgan |
|---|---|
| `README.md` | "Panel `127.0.0.1` bilan cheklangan" — endi ochiq internetda; `/panel/` yo'li — aslida `/` |
| `DocsBoyTerakPay/08-phases.md` | PHASE 12/15/16/17/18 "⏳" deb turibdi, aslida bajarilgan |
| `DocsBoyTerakPay/admin-panel.md` | Sahifalar jadvali Admin 1.0 ni tasvirlaydi |
| `DocsBoyTerakPay/00-audit.md` | Port ro'yxati eski (CLAUDE.md dagi jadval bilan mos emas) |

### 🟢 LOW

#### L-1. `DataTable.tsx` (123 q.) hech qayerda import qilinmagan
#### L-2. Kassir Mini App kodi uslubi farq qiladi
#### L-3. Admin frontend testlari juda kam — faqat `money.test.ts` va `OperationsPages.test.tsx`
#### L-4. Support javobi `Input` (`textarea` bo'lishi kerak)
#### L-5. `SupportTicket.assigned_to` faqat o'qiladi — biriktirish amali yo'q
#### L-6. `CashboxEntryType.DEPOSIT` modelda bor, yaratish yo'li yo'q
#### L-7. `venv` da `pytest` o'rnatilmagan — `requirements/dev.txt` o'rnatilmagan, testlarni serverda ishga tushirib bo'lmaydi

---

## 13. Keyingi Ish Rejasi

### Bosqich 0 — Deploy holatini tiklash (1 kun) 🔴

> **Bu bosqichsiz boshqa hech narsa ishlamaydi.**

1. `manage.py database_backup` + checksum tekshiruvi
2. `manage.py migrate --plan` → `migrate` (audit.0010)
3. `manage.py check --deploy`
4. `pip install -r requirements/dev.txt` + `pytest -q` (648 test)
5. `systemctl restart boyterakpay-api` (+ worker, bot)
6. Smoke (faqat o'qish): `/api/v1/health/`, admin login,
   `GET /admin/analytics/overview/`, `GET /admin/payments/?page_size=1`
7. **Admin frontend'ni HALI qurmaslik** (stub'lar productionga chiqmasin)

### Bosqich 1 — Tez g'alabalar (1–2 kun) 🟠

1. **H-1:** `App.tsx` importlarini to'g'rilash → 5 ta sahifa qaytadi
2. Bo'sh qolgan stub fayllarni o'chirish
3. `npm run typecheck` + `npm run test`
4. `npm run build` → productionga chiqarish
5. Tekshirish: `/collectors`, `/sectors`, `/disputes`, `/reconciliation`,
   `/debtors` ishlaydimi

**Natija:** 15 ta STUB → 10 ta STUB, Dashboard havolalarining yarmi ishlaydi.

### Bosqich 2 — Odamlar bo'limi (3–5 kun) 🟠

1. `CashiersPage` — `GET /admin/analytics/cashiers/`
2. `CreateCashierPage` — `POST /admin/cashiers/` (`CreateCollectorPage` nusxasi)
3. `Cashier360Page` — `GET /admin/analytics/cashiers/{uuid}/`
4. `Collector360Page` — `GET /admin/analytics/collectors/{uuid}/` +
   `/shops/` + `POST .../assignments/` (+revoke)
5. `/users/:id` — foydalanuvchi 360° (`Tabs` bilan)

**Natija:** Naqd zanjirining barcha ishtirokchilari admin paneldan boshqariladi.

### Bosqich 3 — Moliya bo'limi (3–5 kun) 🟠

1. `FinanceControlPage` — `GET /admin/analytics/finance-control/`
2. `ReconciliationPage` ni yangilash — `GET /admin/analytics/reconciliation/`
   (anomaliya ro'yxati, hozirgi 4 raqam o'rniga)
3. `AnalyticsPage` — `Tabs`: Revenue / Debt / Payments / Sellers
   (`/analytics/timeseries/`, `/debt/`, `/payments/`, `/sellers/`)
4. `DebtorsPage` ni `GET /admin/debtors/` ga o'tkazish (yangi, boyroq)
5. `ReportsPage` grafiklarini `charts.tsx` ga o'tkazish
6. `ChargesPage` ga qo'lda hisoblanma formasi

**Natija:** Moliyaviy nazorat to'liq, 6 ta analitik endpoint ishlaydi.

### Bosqich 4 — Bozor tuzilmasi (2–4 kun) 🟠

1. `MarketsPage` — ro'yxat + CRUD (`/admin/structure/markets/`)
2. `SectorsPage` — CRUD qo'shish
3. `PlacesPage` — create/edit modal
4. `ContractDetailPage` — `GET /admin/contracts/{uuid}/` + end + note
5. `RatesPage` — `GET /admin/rates/`

**Natija:** Django admin kundalik ishda kerak bo'lmaydi.

### Bosqich 5 — Xavfsizlik va boshqaruv (4–6 kun) 🔴🟠

1. **H-6:** Admin login lockout (5 urinish → 15 daq blok + alert)
2. **H-3:** Rol boshqaruvi API + UI (privilege escalation himoyasi bilan)
3. `GET /admin/sessions/` + revoke
4. `GET /admin/security/overview/` + Security Monitoring sahifasi
5. Audit `before`/`after` diff UI
6. 2FA (TOTP) — `authenticate_admin()` ga qo'shish

### Bosqich 6 — Operatsion sifat (3–5 kun) 🟡

1. **M-1:** `OperationsPages.tsx` ni modullarga bo'lish
2. **M-2:** `lookups` asosida `Select` filtrlar
3. Detal sahifalar uchun qo'lda yozilgan sxemalar (`DetailList`)
4. `Drawer` bilan tez ko'rish
5. `NotificationsPage` (admin) + navbat holati
6. Support: `textarea` + operatorga biriktirish

### Bosqich 7 — Polishing va testing (3–5 kun) 🟢

1. Dizayn birlashtirish: `Stat` → `KpiCard`/`Metric`
2. `DataTable` ni ishlatish yoki o'chirish
3. Admin frontend testlari: Dashboard, Analytics, 360° sahifalar
4. Playwright e2e: to'liq admin oqimi (login → dashboard → 360 → reversal)
5. Responsive QA: 1024–1920 (mavjud smoke testni kengaytirish)
6. Accessibility: `aria-label`, klaviatura navigatsiyasi
7. **Hujjatlarni yangilash** (M-7)
8. `requirements/dev.txt` ni serverga o'rnatish, CI da `pytest` + `ruff`

**Umumiy taxminiy muddat: 20–33 ish kuni** (bir dasturchi uchun).

---

## 14. Claude Uchun Keyingi Implementatsiya Tavsiyalari

### 14.1. Qaysi fayllardan boshlash kerak

**Birinchi navbatda o'qish (kontekst uchun):**

```
FrontBoyTerakPay/admin/src/app/App.tsx           marshrutlar + stub bog'lanishi
FrontBoyTerakPay/admin/src/app/nav.ts            menyu tuzilmasi
FrontBoyTerakPay/admin/src/lib/analytics.ts      backend API tiplari (541 q.)
FrontBoyTerakPay/admin/src/lib/filters.ts        global davr/bozor filtrlari
FrontBoyTerakPay/admin/src/components/ui.tsx     dizayn tizimi (932 q.)
FrontBoyTerakPay/admin/src/components/charts.tsx grafiklar (635 q.)
FrontBoyTerakPay/admin/src/features/dashboard/   eng yangi uslub namunasi
BackendBoyTerakPay/apps/reports/analytics_views.py  admin API kontrakti
BackendBoyTerakPay/apps/reports/analytics/people.py collector/cashier ma'lumoti
BackendBoyTerakPay/apps/roles/constants.py       ruxsatlar
```

**Birinchi o'zgartirish (5 daqiqalik ish, katta natija):**

```
FrontBoyTerakPay/admin/src/app/App.tsx:20-62   → H-1 importlarni to'g'rilash
```

**Keyin, ketma-ketlikda:**

```
features/cashiers/CashierPages.tsx     → CreateCollectorPage namunasida
features/collectors/CollectorPages.tsx → Collector360Page
features/finance/FinancePages.tsx      → FinanceControlPage
features/analytics/AnalyticsPage.tsx   → Tabs bilan
features/structure/MarketPages.tsx     → CRUD
```

### 14.2. Qaysi componentlar yaratish kerak

**Mavjud komponentlarni qayta ishlatish (yangi yozmaslik!):**

| Kerak | Ishlatish |
|---|---|
| KPI karta | `components/KpiCard.tsx` (sparkline + delta + tooltip) |
| Bo'lim konteyner | `ui.tsx: Section` (actions + bodyClassName) |
| Jadval | `ui.tsx: Table/Th/Td/Tr` yoki `DataTable` |
| Grafik | `charts.tsx: LineChart/BarChart/Donut/Sparkline/RankBars` |
| Holat | `ui.tsx: Badge` + `statusLabel()` |
| Bo'sh/xato | `ui.tsx: EmptyState/ErrorState/TableSkeleton` |
| Tasdiq | `components/ConfirmModal.tsx` + `useConfirm()` |
| Xabar | `components/Toast.tsx` + `useToast()` |
| Yon panel | `ui.tsx: Drawer` |
| Tab | `ui.tsx: Tabs` / `Segmented` |
| Tarix | `ui.tsx: Timeline` |
| Ma'lumot | `useApi(path, { refreshMs })` + `useMutation()` |
| Filtr | `lib/filters.ts: useGlobalFilters()` + `lib/lookups.tsx` |
| Pul | `lib/money.ts: formatUzs / formatUzsShort / uzsToTiyin` |

**Yangi yaratish kerak bo'lganlar:**

| Komponent | Vazifa |
|---|---|
| `components/LookupSelect.tsx` | `GET /admin/lookups/` asosida bozor/sektor/pattachi tanlash |
| `components/AuditDiff.tsx` | `before`/`after` JSON diff ko'rinishi |
| `components/EntityHeader.tsx` | 360° sahifalar uchun umumiy sarlavha (avatar, holat, tez amallar) |
| `features/people/UserDetailPage.tsx` | Foydalanuvchi 360° |
| `features/structure/StructureForm.tsx` | Market/Sector/Place uchun umumiy CRUD modal |

### 14.3. Qaysi API'lar kerak

**Yangi yozish kerak (backend):**

```python
# apps/users/views_admin.py
PATCH  /admin/users/{uuid}/                    # USER_UPDATE
POST   /admin/users/{uuid}/roles/              # ROLE_ASSIGN
POST   /admin/users/{uuid}/roles/{id}/revoke/  # ROLE_ASSIGN

# apps/reports/ (yangi security_views.py)
GET    /admin/roles/                           # ruxsat matritsasi
GET    /admin/sessions/                        # faol admin sessiyalari
POST   /admin/sessions/{jti}/revoke/
GET    /admin/security/overview/               # AUDIT_VIEW

# apps/cashbox/
POST   /admin/cashbox/deposits/                # CASHBOX_ADJUST

# apps/notifications/
GET    /admin/notifications/queue/             # BILLING_HEALTH_VIEW
POST   /admin/notifications/{uuid}/retry/

# apps/reports/analytics_views.py
```

**Mavjud, faqat ulash kerak:** 5.3-bo'limdagi 20+ endpoint.

### 14.4. Qaysi database o'zgarishlari kerak

**Darhol (Bosqich 0):**
```bash
manage.py migrate   # audit.0010_admin_structure_actions
```

**Bosqich 5 da:**
- `User` yoki cache: login urinishlari hisoblagichi (lockout uchun).
  Tavsiya: **yangi model yaratmasdan**, `DatabaseCache` ishlatish —
  `admin_login_fail:{phone}` kaliti, TTL 15 daq. Bu mavjud arxitekturaga mos.
- 2FA uchun: `User.totp_secret` (shifrlangan) + `User.totp_enabled`.

**Bosqich 6–7 da:**
- `SupportTicket.priority` (CharField, choices)
- `CashboxEntry.document_reference` (CharField, blank)
- `SystemSetting` modeli (agar 7.14 qabul qilinsa)

**Migratsiya qoidalari (loyihada qabul qilingan):**
- Har bir moliyaviy maydon `MoneyField` (tiyin, butun son)
- `on_delete=PROTECT` moliyaviy bog'lanishlarda
- Yangi status qo'shilsa, DB check constraint ham yangilanadi
- Migratsiyadan oldin `manage.py database_backup`

### 14.5. Qanday test qilish kerak

**Backend:**
```bash
cd BackendBoyTerakPay
./venv/bin/pip install -r requirements/dev.txt   # hozir o'rnatilmagan!
./venv/bin/python -m pytest -q                   # 648 test
./venv/bin/python -m pytest apps/reports -q      # faqat admin API
./venv/bin/ruff check .
```

Yangi admin endpoint uchun test shabloni
(`apps/reports/tests/test_admin_api.py` namunasida):
1. Ruxsatsiz → 403
2. Boshqa bozor qamrovi → 404 (403 emas — obyekt borligini oshkor qilmaslik)
3. Mini App tokeni bilan → 401
4. Muvaffaqiyatli → kutilgan sxema
5. Mutatsiya bo'lsa: audit yozuvi yaratilganini tekshirish

**Frontend:**
```bash
cd FrontBoyTerakPay/admin
npm run typecheck     # tsc -b --noEmit
npm run test          # vitest
npm run e2e           # playwright
npm run build
```

**Qo'lda smoke (har deploydan keyin):**
1. Admin login (`+998…` + parol)
2. Dashboard yuklanadimi, KPI'lar `—` emasmi
3. Har bir menyu elementini bosish — STUB qolmaganini tekshirish
4. To'lov ro'yxati → tafsilot → audit timeline
5. Reports → CSV eksport
6. Audit sahifasi → filtr
7. **Real to'lov yubormang** (`payment-production-checklist.md` qoidasi)

**Responsive:**
`admin/e2e/admin-operations.spec.ts` da 1024/1280/1366/1440/1920 uchun
visual smoke bor — yangi sahifalarni shu ro'yxatga qo'shish.

### 14.6. Ish tartibi qoidalari (loyihaga xos)

1. **Rol tekshiruvini frontendga ishonmang.** UI'da `can("x")` faqat UX;
   backendda `required_permission` majburiy.
2. **Pul — faqat tiyin, butun son.** Frontendda `uzsToTiyin()`,
   hech qachon `parseFloat`.
3. **Moliyaviy yozuvni o'zgartirmang.** Faqat cancel + yangi yozuv, yoki
   reversal/adjustment.
4. **Har mutatsiyada sabab majburiy** va audit yoziladi.
5. **Qamrovdan tashqari obyekt → 404** (403 emas).
6. **Yangi ruxsat qo'shsangiz** — `apps/roles/constants.py` dagi
   `ROLE_PERMISSIONS` ni yangilang va `04-roles-permissions.md` ni qayta
   generatsiya qiling.
7. **Yangi audit hodisasi** → `apps/audit/constants.py` + migratsiya.
8. **Hech qachon soxta 0 ko'rsatmang** — ma'lumot yo'q bo'lsa `null` +
   aniq izoh ("Halollik qoidasi", `admin-panel.md`).

---

## Ilova: Aniqlashtirish kerak bo'lgan savollar

| # | Savol | Nega muhim |
|---|---|---|
| A-1 | Provayder komissiyasini kim to'laydi? | 7.9 — hisobotdagi "Tushum" brutto yoki netto ekani |
| A-2 | `NOTIFICATIONS_TELEGRAM_ENABLED` productionda yoqilganmi? | `.env` da ko'rsatilmagan → sukut `False`. Agar `False` bo'lsa, hech qanday Telegram bildirishnoma yuborilmayapti |
| A-3 | `OFFSITE_BACKUP_ENABLED` yoqilganmi? | `.env` da yo'q → sukut `False`, ya'ni backup faqat shu serverda |
| A-4 | Admin panel alohida domenga chiqarilsinmi? | `10-open-questions.md` S-15 tavsiyasi bajarilmagan |
| A-5 | Kassir uchun kun yopish (day-close) kerakmi? | Pattachida bor, kassirda yo'q |
| A-6 | Kassadan bankka topshirish qanday rasmiylashtiriladi? | `CashboxEntryType.DEPOSIT` ishlatilmayapti |
| A-7 | Nechta bozor rejalashtirilgan? | 10+ bo'lsa PostgreSQL'ga o'tish ko'rib chiqiladi (ADR-0003) |
| A-8 | Bot tokeni rotate qilinganmi? | `00-audit.md` S-3 — token suhbat matnida ochiq uzatilgan edi |
| A-9 | Payme fiskal rekvizitlari (IKPU, paket kodi) olindimi? | `README.md`: "Payme production faollashtirish merchant fiskal rekvizitlarini kutadi", lekin `.env` da `PAYME_ENV=production` |
| A-10 | Provayder callbacklari uchun nginx darajasida rate limit bormi? | Django darajasida ataylab yo'q |

---

*Hujjat koddan generatsiya qilindi. Kod o'zgarsa, bu faylni ham yangilash kerak.*
