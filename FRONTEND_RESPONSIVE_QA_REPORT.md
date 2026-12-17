# Frontend responsive QA hisoboti — Boyterak Pay

**Sana:** 2026-09-23 · **Qamrov:** Mini App (sotuvchi / pattachi / kassir / ochiq QR) + Admin panel (+ `/kassir` web paneli)
**Holat:** Critical — 0 · High — 7 (hammasi tuzatildi) · Medium — 8 (hammasi tuzatildi) · Low — 10 (hammasi tuzatildi)
**Production:** deploy QILINMADI. Jonli `admin/dist` va `miniapp/dist` ga tegilmadi (build faqat scratchpad'ga).

---

## 1. Qanday tekshirildi

- **Breakpointlar:** 320×568, 360×640, 390×844, 414×896, 768×1024, 1024×768, 1366×768, 1440×900 — har bir route va bottom sheet uchun.
- **Ma'lumot:** API to'liq mock (haqiqiy serverga so'rov ketmaydi), ataylab «og'ir»: uzun F.I.Sh. (`Abdurahmonov Muhammadali Shavkatovich`), katta summalar (`48 750 000 so'm`, `987 654 320 000`), 3 ta kutilayotgan naqd so'rov, uzun Telegram username.
- **Umumiy layout auditi** (`e2e/support/layout-audit.ts`, ikkala appda bir xil), har bir ekranda:
  1. hujjatning gorizontal scroll'i (`scrollWidth − clientWidth`);
  2. ekran chetidan chiqqan **yoki `overflow:hidden` ostida jimgina qirqilgan** element (faqat haqiqiy gorizontal scroll-konteynerlar, ellipsis va dekorativ rasmlar istisno);
  3. sahifa oxirigacha aylantirilganda pastki menyu / pastga yopishgan qatlam ostida qolgan tugma (`elementFromPoint`);
  4. dialog/varaq ekrandan chiqishi va uning tugmalariga yetib bo'lishi (animatsiya tugagach o'lchanadi);
  5. touch target < 24px (WCAG 2.2 AA, 2.5.8).
- **CTA hit-test:** asosiy tugmalar ekran o'rtasiga aylantirilib, markazida aynan o'zi turgani tekshiriladi.

> Muhim kuzatuv: mavjud testlardagi `scrollWidth <= clientWidth` tekshiruvi sotuvchi bosh sahifasidagi High xatoni ko'rmagan — kontent `overflow-x: hidden` bilan yashirincha qirqilgan edi. Yangi audit aynan shu holatni ushlaydi.

### Tekshirilgan route'lar

| Panel | Route / holat |
|---|---|
| Sotuvchi | `/seller`, `/seller/payments`, `/payments/debt`, `/payments/calendar`, `/payments/history`, `/payments/history/:id`, `/payments/cash-declarations`, `/seller/shop`, `/seller/support`, `/seller/notifications`, `/seller/profile`; «Naqd berdim» varag'i; «So'rov yuborildi» (pending) varag'i |
| Pattachi | `/collector`, `/shops`, `/shops/:id`, `/debtors`, `/route`, `/collection`, `/collection/history`, `/cash-confirmations`, `/cashbox`, `/issues`, `/notifications`, `/day-close`, `/profile`, `/profile/performance`; «To'lov olish» varag'i; QR varag'i; «Olmadim» va «Qabul qildim» varaqlari |
| Kassir (Mini App) | `/cashier`, `/handovers`, `/handovers/:id`, `/cashbox`, `/cashbox/:id`, `/history`, `/notifications`, `/profile`; tasdiqlash varag'i |
| Ochiq QR | `/pay/<token>` |
| Admin | `/`, `/sellers`, `/collectors`, `/cashiers`, `/cash-chain`, `/cash`, `/handovers`, `/cashbox`, `/reconciliation`, `/disputes`, `/debtors`, `/audit`, `/security`, `/sessions`, `/work-queue`, `/payments`; sidebar (≥1024 doimiy, guruh dropdown) va mobil drawer (<1024) |
| Kassir web (`/kassir`) | role guard (faqat CASHIER → `/` dan `/kassir` ga), `/kassir`, `/handovers`, `/handovers/:id`, `/cashbox`, `/bank-deposits`, `/collectors`, `/disputes`, `/day-close`, `/notifications`, `/profile` |

---

## 2. Topilmalar va tuzatishlar

### High

| # | Muammo | Qayerda / viewport | Tuzatish |
|---|---|---|---|
| H1 | **Sotuvchi bosh sahifasi o'ng tomonda qirqilgan**: kontent ustuni 365px ga cho'zilib, `overflow-x:hidden` uni kesgan — «Click» to'lov tugmasi, KPI kartalar, so'nggi to'lovlar summasi va status chipi ko'rinmaydi. `scrollWidth` toza bo'lgani uchun eski test o'tib ketgan. | `/seller`, 320–390px (kontent kengligi < 365px) | `.seller-home-theme` ga `grid-template-columns: minmax(0, 1fr)` — `seller/home/tokens.css` |
| H2 | **«Naqd berdim» yuborilgach tasdiq ekrani yo'qolib, forma faol tugma bilan qaytadi.** Ota sahifa `onDeclared` da qarzni qayta yuklaydi → yangi `debt` obyekti → `useEffect([open, debt])` `done` ni tozalaydi. Takroriy yuborish xavfi (backend 409 bilan to'sadi, lekin UI yo'l qo'yadi). | Bosh sahifa va `/payments/debt`, barcha viewportlar | Holat faqat oyna ochilganda tiklanadi (`[open]`, `debt` ref orqali); muvaffaqiyatdan keyin oynaning o'z nusxasi ham yangilanadi — `CashDeclareSheet.tsx` |
| H3 | **Qayta ochilganda eski kesh bilan faol «Naqd berdim».** `useResource` eski `pending=0` nusxasini saqlaydi (`loading=false, refreshing=true`), server javobi kelguncha forma va faol tugma ko'rinadi. | «Naqd berdim» varag'i | Server «kutilayotgan yo'q» deb qayta tasdiqlamaguncha skeleton; tugma `verifying` paytida disabled; tekshiruv xato bersa — oldingidek forma (backend 409 himoyasi) — `CashDeclareSheet.tsx` |
| H4 | **Admin dashboard gorizontal scroll** 180–274px (320–414px), 43px (1024px). Sabab: grafiklarning ekran o'quvchi jadvali `<table class="sr-only">` — jadval `width:1px` ni hisobga olmaydi. | `/`, 320–414, 1024 | `sr-only` o'ram `<div>` ga ko'chirildi — `components/charts.tsx` |
| H5 | **Sana filtri sahifani 11–105px kengaytiradi** (ikki `date` input + «Tozalash» bir qatorga sig'maydi). | `/cash-chain`, `/cash`, `/handovers`, `/audit`, `/cashbox`, `/payments`, `/kassir/handovers`, `/kassir/cashbox`; 320–414px | `flex-wrap`, `min-w-0 max-w-full` — `components/DateRangeFilter.tsx` |
| H6 | **Ko'rinmas tooltip sahifani 87px siljitadi.** `InfoTip` tooltip'i `opacity-0` bo'lsa ham layoutda qoladi va o'ng chetdagi kartada ekrandan chiqadi. | `/security` (va InfoTip o'ng chetda turgan har qanday sahifa), 320px | Yashirin holatda `display:none` (hover/focus'da `block`), `max-w-[calc(100vw-2rem)]` — `components/ui.tsx` |
| H7 | **Pattachi savdo joyi tafsiloti 26px gorizontal scroll** — 3 ustunli summa kartasiga «48 750 000» sig'maydi. | `/collector/shops/:id`, 320px | 2 ustun + «Jami» alohida to'liq qatorda — `ShopDetailPage.tsx` |

### Medium

| # | Muammo | Qayerda / viewport | Tuzatish |
|---|---|---|---|
| M1 | Salomlashuv sahnasi: illyustratsiya savdo joyi kodini yopadi («A-024-KI…»), uzun ism so'z o'rtasidan bo'linadi («Abdurah / monov!»), subtitr kartaning ostida qoladi. | `/seller`, 320–390px | Karta illyustratsiyadan yuqori qatlamda; uzun ism bir qatorda moslashuvchan shrift + ellipsis; tor ekranda subtitr bir qatorda — `tokens.css`, `HomePage.tsx` |
| M2 | Bosh sahifadagi «QR yaratish» → `shops?intent=qr` «QR uchun joy tanlang» deydi, lekin varaq umumiy (QR + Naqd) ochiladi — usul ikkinchi marta tanlanadi. | Pattachi, barcha viewportlar | `intent` → `PaymentSheet method` (online ulanmagan bo'lsa QR'ga majburlanmaydi, Naqd qoladi) — `ShopsPage.tsx` |
| M3 | QR varag'ida «QR ni bekor qilish» tugmasi fold ostida. | 320×568 | QR o'lchami `clamp(180px, 34dvh, 232px)` — `QrCanvas.tsx` |
| M4 | Admin KPI summalari «987 654…» bo'lib qirqiladi (2 ustun ~110px ichki kenglik). | `/`, < 480px | < 480px da 1 ustun; to'liq qiymat `title` da — `DashboardPage.tsx`, `KpiCard.tsx` |
| M5 | Kassir «Holat» segment boshqaruvi 29px chiqib ketadi. | `/kassir/handovers`, 320px | `Segmented` (umumiy komponent) tor ekranda gorizontal suriladi, `max-w-full` — `components/ui.tsx` |
| M6 | Kassir Mini App topshirish kartasida `HO-10001` 10px chiqib ketadi. | `/cashier/handovers`, `/cashier/history`, 320px | Summa qatori o'raladi — `HandoverCard.tsx` |
| M7 | Sotuvchi profil stat qatori uzun username bilan kengayib, «Hisob holati» ekrandan chiqadi (`repeat(3, 1fr)` = `minmax(auto, 1fr)`). Pattachi profilida ham xuddi shu naqsh. | `/seller/profile`, 320px | `repeat(3, minmax(0, 1fr))` + `min-width:0` — `profile.css`, `collector.css` |
| M8 | Test infratuzilmasi: admin smoke testi (`/debtors`) oldindan yiqilgan edi — mock `/admin/analytics/debt/` ni bermas edi (kod kontraktga to'g'ri). | `admin-operations.spec.ts` | Mock kontraktga moslab to'ldirildi |

### Low (touch target < 24px — hammasi tuzatildi)

| # | Element | Qayerda | Oldin → keyin |
|---|---|---|---|
| L1 | «Barchasi» / «Barchasini ko'rish» | `/seller` | 20px → 36px (manfiy margin, layout o'zgarmaydi) |
| L2 | Pattachi telefoni havolasi | `/seller/shop` | 16px → 36px |
| L3 | To'lov tafsiloti summa+chip 1px scroll | `/seller/payments/history/:id`, 320px | qator o'raladi |
| L4 | «Barchasi» (bosh sahifa, yig'im) | `/collector`, `/collector/collection` | 20px → 36px |
| L5 | Sotuvchi telefoni / profil telefoni | `/collector/shops/:id`, `/collector/profile` | 20px → 36px |
| L6 | «Izoh» (InfoTip) ikoni | Admin KPI kartalari | 13px → ~25px |
| L7 | Grafik legend tugmalari | Admin dashboard | 16px → 24px |
| L8 | «Barchasi» / «Batafsil» caption havolalari | Admin dashboard, `/kassir` | 16px → 24px |
| L9 | «← Topshirishlar» orqaga havolasi | `/kassir/handovers/:id` | 16px → 24px |
| L10 | «Qarzdorlar» havolasi | `/debtors`, dashboard | 16px → 24px |

### Tekshirildi — muammo topilmadi

- «Naqd berdim» yuborilayotganda tugma `disabled` + «Yuborilmoqda...», ikkinchi bosish e'tiborsiz, idempotency kaliti bitta (`useAction` inFlight ref).
- Pending so'rovlar: bosh sahifa tugmasi «So'rov yuborildi», varaqda ro'yxat, «Naqd to'ladim», «So'rovlarim», «qaytarib olish» — barcha viewportlarda ko'rinadi va bosiladi.
- Pattachi «Qabul qildim» / «Olmadim» (kartada va tasdiq varaqlarida) — barcha viewportlarda bosiladi; tasdiq ikki marta yuborilmaydi.
- Pastki menyu hech bir sahifada oxirgi tugmani yopmaydi (`pb-nav` padding + safe-area yetarli).
- Bottom sheet'lar `max-h: 88dvh`, ichki qism aylanadi, footer tugmalari doim ko'rinadi.
- Admin sidebar: ≥1024 doimiy, guruh dropdown ochiladi/yopiladi; <1024 drawer ekranga sig'adi, ichida aylanadi, havola bosilganda yopiladi.
- `/kassir` role guard: faqat CASHIER roli admin paneliga kira olmaydi.

---

## 3. Testlar

| To'plam | Natija |
|---|---|
| Mini App Playwright (mavjud 7 + yangi 44 responsive/oqim) | **51 / 51 passed** |
| Admin Playwright (mavjud 6 + yangi 24 responsive) | **30 / 30 passed** (oldin 5/6 — smoke yiqilgan edi) |
| Mini App Vitest | **62 / 62 passed** (+2 yangi regressiya testi) |
| Admin Vitest | **84 / 84 passed** |
| `tsc -b --noEmit` (ikkalasi) | toza |
| `vite build` → scratchpad (ikkalasi) | muvaffaqiyatli |

**Yangi testlar:**
- `miniapp/e2e/responsive.spec.ts` — 8 breakpoint × (sotuvchi ekranlari + «Naqd berdim» varag'i, pending varag'i, pattachi ekranlari + to'lov/QR/rad etish varaqlari + kartadagi tugmalar, kassir ekranlari + tasdiq varag'i, ochiq QR) va 4 ta oqim testi: dublikat «Naqd berdim» (sekin POST, ikki bosish → 1 so'rov, pending ekran, bosh sahifada «So'rov yuborildi», qayta ochilganda forma yo'q); dublikat pattachi tasdig'i; «QR yaratish» intent; online ulanmaganda naqd yopilmaydi.
- `admin/e2e/responsive.spec.ts` — 8 breakpoint × (16 admin sahifa, sidebar/drawer, kassir role guard + 10 sahifa).
- `CashRequests.test.tsx` — H2 va H3 uchun regressiya testlari (ikkalasi tuzatishsiz yiqilishi tekshirildi).
- Yordamchilar: `e2e/support/layout-audit.ts`, `e2e/support/mocks.ts` (Mini App), `e2e/support/admin-mocks.ts` (Admin).

Ishga tushirish: `cd FrontBoyTerakPay/<admin|miniapp> && npx playwright test e2e/responsive.spec.ts --workers=2`

---

## 4. Production deploy kerakmi?

**Ha — lekin faqat frontend, va tasdiqingizdan keyin.** Barcha tuzatishlar faqat frontend (CSS/React). Backend, migratsiya, servis restart kerak emas; backend kontrakti o'zgarmagan, shuning uchun deploy tartibi muhim emas.

- Mini App: `cd FrontBoyTerakPay/miniapp && npm run build` (jonli `dist/` ga yozadi = deploy).
- Admin: `cd FrontBoyTerakPay/admin && npm run build` (jonli `dist/` ga yozadi = deploy).
- Deploydan oldin joriy `dist/` ni zaxiralash tavsiya etiladi (oldingi zaxiralar `*-dist-backup-*.tar.gz` naqshida).

H2/H3 (naqd so'rovi) va H1 (sotuvchi bosh sahifasi 320–390px da qirqilgan) foydalanuvchiga bevosita ta'sir qiladi — deployni kechiktirmaslik tavsiya etiladi.

---

## 5. Qolgan risklar

1. **Faqat Chromium + mock.** iOS Telegram WebView (WebKit), haqiqiy safe-area va Android klaviatura ochilgan holati sinalmadi. Safe-area faqat CSS o'zgaruvchisi orqali tekshirildi.
2. **Telegram tema / dark mode** tekshirilmadi.
3. **Admin jadvallari mobilda gorizontal suriladi** (`overflow-x:auto` o'ramda) — bu ataylab qilingan, lekin 320px da ko'p ustunli jadvallar noqulay. Admin asosan desktopda ishlatiladi.
4. **Tooltip hover paytida** o'ng chekkadagi kartada vaqtincha ekrandan chiqishi mumkin (`max-w` bilan cheklangan, faqat hover/focus paytida).
5. **Salomlashuvda `full_name` ning birinchi so'zi** ko'rsatiladi — o'zbekcha tartibda bu ko'pincha familiya bo'ladi (kontent qarori, o'zgartirilmadi).
6. **Server resurslari:** e2e testlar production serverda ishga tushirildi (16 GB, ~12 GB band). `dmesg` da (bu sessiyadan oldingi) OOM yozuvlari bor. E2E ni `--workers=2` dan ko'p bilan bu serverda ishlatmaslik yoki CI/dev mashinaga ko'chirish tavsiya etiladi. Ishlar orasida `reuseExistingServer` dev serverini o'chirib qo'yishi mumkin — parallel ikki Playwright run'ni bir vaqtda boshlamang.
7. **Parallel tahrirlar:** sessiya davomida quyidagi admin fayllari boshqa manba tomonidan o'zgartirilgan (bu ishga tegishli emas, tegilmadi): `features/audit/{AuditPage,UserAuditPanel,channels}.tsx`, `features/cashchain/labels.tsx`, `features/collectors/Collector360.tsx`, `features/payments/PaymentPages.tsx`, `features/people/{UserDetailPage,UsersTable}.tsx`, `lib/types.ts`, `features/__tests__/adminControl.test.tsx`. Yakuniy test run'lari shu o'zgarishlar bilan birga yashil.

---

## 6. O'zgartirilgan fayllar

**Mini App (`FrontBoyTerakPay/miniapp`)**
- `src/features/seller/home/tokens.css` — H1, M1, L1
- `src/features/seller/pages/HomePage.tsx` — M1 (uzun ism klassi)
- `src/features/seller/components/CashDeclareSheet.tsx` — H2, H3
- `src/features/seller/pages/PaymentDetailPage.tsx` — L3
- `src/features/seller/profile/profile.css` — M7
- `src/features/seller/shop/joyim.css` — L2
- `src/features/collector/pages/ShopsPage.tsx` — M2
- `src/features/collector/pages/ShopDetailPage.tsx` — H7, L5
- `src/features/collector/pages/CollectionPage.tsx` — L4
- `src/features/collector/components/QrCanvas.tsx` — M3
- `src/features/collector/collector.css` — L4, L5, M7
- `src/features/cashier/components/HandoverCard.tsx` — M6
- `src/features/seller/__tests__/CashRequests.test.tsx` — +2 test
- `e2e/responsive.spec.ts`, `e2e/support/layout-audit.ts`, `e2e/support/mocks.ts` — yangi

**Admin (`FrontBoyTerakPay/admin`)**
- `src/components/charts.tsx` — H4, L7
- `src/components/DateRangeFilter.tsx` — H5
- `src/components/ui.tsx` — H6, L6, M5
- `src/components/KpiCard.tsx`, `src/features/dashboard/DashboardPage.tsx` — M4
- `src/features/dashboard/widgets.tsx`, `src/features/dashboard/operations.tsx`, `src/features/kassir/DashboardPage.tsx` — L8, L10
- `src/features/kassir/HandoverPages.tsx` — L9
- `e2e/admin-operations.spec.ts` — M8 (mock)
- `e2e/responsive.spec.ts`, `e2e/support/layout-audit.ts`, `e2e/support/admin-mocks.ts` — yangi
