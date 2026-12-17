# Boyterak Pay — Admin panel: to'liqlik auditi

Sana: 2026-09-21 · Qamrov: `FrontBoyTerakPay/admin` (React SPA) + `BackendBoyTerakPay` admin API.
Maqsad: admin panel operatsion boshqaruv markazi sifatida 13 ta asosiy savolga javob berishini,
menyuda STUB/mock/ulanmagan bo'lim qolmaganini va moliyaviy qoidalar buzilmaganini tekshirish.

---

## 1. 13 ta savol — javob qayerda

| # | Savol | Sahifa (UI) | Manba endpoint | Holat |
|---|---|---|---|---|
| 1 | Kim qancha qarz? | `/debtors`, Sotuvchi 360 → «Qarz izi», Shartnoma → «Qarz izi» | `admin/debtors/`, `admin/sellers/<uuid>/debt-trace/`, `admin/contracts/<uuid>/debt-trace/` | ✅ FIFO, qarz yoshi (aging), hisoblanmagan kunlar sababi |
| 2 | Kim qachon, qanday to'ladi? | `/payments`, To'lov tafsiloti, Sotuvchi 360 → «To'lovlar», «Kalendar» | `admin/payments/`, `admin/payments/<uuid>/` | ✅ usul, provayder, manba, taqsimot |
| 3 | Qaysi pattachi kimdan naqd oldi? | Pattachi 360 → «Yig'ilgan naqd» | `admin/collectors/<uuid>/cash-collected/` | ✅ har to'lov qaysi qarz kunlariga taqsimlangani bilan |
| 4 | Kassirga qachon topshirildi? | Pattachi 360 → «Kassaga topshirish», `/handovers` | `admin/handovers/?collector=` | ✅ |
| 5 | Kassir qachon qabul qildi? | Kassir 360 → «Qabul qilingan», topshiriq tafsiloti | `admin/handovers/?cashier=&status=CONFIRMED` | ✅ |
| 6 | Pattachi qo'lida qancha? | Pattachi 360 → «Umumiy», «Qoldiq jurnali»; `/cash-chain` → «Pattachilar qo'lida» | `admin/collectors/<uuid>/overview/`, `.../cash-ledger/` | ✅ ledger qoldiqni tiyinma-tiyin tushuntiradi, `consistent` belgisi formula bilan solishtiradi |
| 7 | Kassada qancha? | `/cashbox` (bozor filtri bilan `balance_after`), `/cash-chain` → «Oqim» | `admin/cashbox/`, `admin/cash-chain/board/` | ✅ |
| 8 | Nizo va nomuvofiqliklar | `/disputes` (naqd, topshiriq, to'lov murojaati, to'lov muammosi), `/reconciliation`, `/risk` | `admin/disputes/`, `admin/analytics/reconciliation/`, `admin/risk/overview/` | ✅ |
| 9 | Kim nima qildi? | `/activity`, `/audit`, har 360 → «Audit» | `admin/activity/`, `admin/audit/`, `admin/users/<uuid>/audit/` | ✅ |
| 10 | Tushum joy/sektor/bozor bo'yicha | `/analytics`, `/markets`, `/sectors`, `/reports` | `admin/analytics/*`, `admin/reports/` | ✅ |
| 11 | Admin o'zgarishlari | `/activity?type=admin`, `/audit` (before/after diff) | `admin/activity/`, `admin/audit/` | ✅ |
| 12 | Audit isboti | `/audit` → diff + metadata + request_id + IP, CSV eksport | `admin/audit/export.csv` | ✅ |
| 13 | Hozir nima qilish kerak? | `/work-queue`, Dashboard → «Ish navbati» | `admin/work-queue/` | ✅ |

## 2. Bo'limlar xaritasi (1–27)

| # | Bo'lim | Marshrut | Holat |
|---|---|---|---|
| 1 | Dashboard | `/` | ✅ + ish navbati, naqd zanjiri (bugun), faollik vidjetlari |
| 2 | Foydalanuvchilar | `/users`, `/users/:id` | ✅ |
| 3 | Sotuvchilar + 360 | `/sellers`, `/sellers/:id` | ✅ Umumiy, Rollar, Qarz izi, Kalendar, To'lovlar, Naqd e'lonlari, Murojaatlar, Bildirishnomalar, Telegram, Audit |
| 4 | Pattachilar + 360 | `/collectors`, `/collectors/:id` | ✅ Umumiy, Yig'ilgan naqd, Naqd e'lonlari, Kassaga topshirish, Qoldiq jurnali, Biriktirmalar, Marshrut va tashrif, Muammolar, Samaradorlik, Audit |
| 5 | Kassirlar + 360 | `/cashiers`, `/cashiers/:id` | ✅ Dinamika, Kutilayotgan topshiriqlar (Qabul/Nizo), Qabul qilingan, Kassa yozuvlari, Bankka topshirish, Nizolar, Hodisalar, Audit |
| 6 | Adminlar va rollar | `/roles` | ✅ |
| 7 | Bozorlar / Sektorlar / Joylar | `/markets`, `/sectors`, `/places` | ✅ |
| 8 | Shartnomalar | `/contracts`, `/contracts/:id` | ✅ + Qarz izi, Kalendar tablari |
| 9 | Tariflar | `/rates` | ✅ + ommaviy o'zgarish (preview → qo'llash) |
| 10 | Hisoblash kalendari | `/calendar` | ✅ yangi |
| 11 | Hisoblash yugurishlari | `/billing` | ✅ |
| 12 | Hisoblanmalar | `/charges` | ✅ CSV |
| 13 | To'lovlar | `/payments` | ✅ CSV |
| 14 | QR to'lovlar | `/qr` | ✅ |
| 15 | Provayder operatsiyalari | `/providers`, `/provider-transactions` | ✅ yangi; tranzaksiya drawer'ida niqoblangan xom so'rov |
| 16 | Naqd zanjiri | `/cash-chain` | ✅ yangi: oqim, umumiy jurnal, qo'ldagi naqd, topshiriqlar |
| 17 | Naqd e'lonlari | `/cash` | ✅ |
| 18 | Topshirishlar | `/handovers` | ✅ Qabul / Nizo / Bekor qilish amallari, CSV |
| 19 | Kassa jurnali | `/cashbox` | ✅ tuzatish, bankka topshirish, CSV |
| 20 | Solishtirish | `/reconciliation` | ✅ |
| 21 | Nizolar | `/disputes` | ✅ 4 tur |
| 22 | Moliya / Analitika / Hisobotlar / Qarzdorlar | `/finance`, `/analytics`, `/reports`, `/debtors` | ✅ |
| 23 | Murojaatlar / Muammolar / Bildirishnomalar | `/support`, `/issues`, `/notifications` | ✅ + muhimlik, «biriktirilmagan» filtri, CSV |
| 24 | Audit / Xavfsizlik / Sessiyalar | `/audit`, `/security`, `/sessions` | ✅ |
| 25 | Risk monitoringi | `/risk` | ✅ yangi: daraja, holat, qaror (izoh bilan), qayta ochilish |
| 26 | Ish navbati | `/work-queue` | ✅ yangi |
| 27 | Faollik markazi, Zaxira va texnik xizmat, Sozlamalar | `/activity`, `/maintenance`, `/settings` | ✅ yangi (`/activity`, `/maintenance`) |

Menyudagi har bir element haqiqiy marshrutga ulangan; `planned` bayrog'i birorta elementda yo'q
(`PlannedPage` mexanizmi kodda qoldi, lekin ishlatilmaydi).

## 3. Qoidalar bo'yicha tekshiruv

| Qoida | Tekshiruv | Natija |
|---|---|---|
| Pul faqat butun tiyinda | Barcha yangi endpointlar `amount_tiyin` (int); UI so'mni `uzsToTiyin` bilan tiyinga o'giradi; testlar tanani tekshiradi (`9 500 000`, `2 500 000`) | ✅ |
| Moliyaviy yozuv to'g'ridan-to'g'ri tahrirlanmaydi | Topshiriq: accept/dispute/cancel domen servislari orqali; kassa: append-only tuzatish/depozit; tarif: yangi stavka davri; kalendar: faqat hisoblanmagan kun | ✅ |
| Har muhim mutatsiya auditda (actor, vaqt, obyekt, before/after, sabab) | Yangi amallar: `RISK_REVIEWED`, `MANUAL_BACKUP_CREATED`, `MAINTENANCE_NOTE_ADDED`, `CALENDAR_EXCEPTION_CREATED/REMOVED`, `SUPPORT_TICKET_PRIORITY_CHANGED`, `RENTAL_RATE_*` | ✅ |
| Backend ruxsati majburiy | Har view `required_permission`; UI `can()` faqat UX | ✅ |
| Qamrovdan tashqari → 404 | pattachi, topshiriq, sotuvchi, shartnoma, bozor, sektor, risk kaliti, tranzaksiya | ✅ testlangan |
| Mock/STUB yo'q | `grep` — faqat `mock_provider_enabled` sozlama bayrog'i (haqiqiy muhit ma'lumoti) | ✅ |
| Loading / empty / error / no-permission holatlari | Har yangi sahifa va tab: `TableSkeleton`/`Skeleton`, `EmptyState`/`NoResults`, `ApiErrorState`, `NoPermission` | ✅ |
| `any` yo'q | `grep ": any|as any"` — natija yo'q | ✅ |

## 4. Ma'lum cheklovlar

- **GPS/joylashuv saqlanmaydi** — backendda bunday ma'lumot yo'q; «Marshrut va tashrif» buni ochiq aytadi.
- Pattachi ledgeri va global jurnal Python'da hisoblanadi (bitta pattachi / ≤93 kun) — hozirgi hajm uchun yetarli.
- «Pattachilar qo'lida» tabi analitika ro'yxatining birinchi 100 pattachisini oladi.
- Admin paneldan topshiriqni qabul qilgan foydalanuvchi o'zi kassir sifatida yoziladi (modalda aytiladi).
- Risk va ish navbati saqlanmaydi — har so'rovda hisoblanadi; faqat risk qarori (`RiskReview`) saqlanadi.
