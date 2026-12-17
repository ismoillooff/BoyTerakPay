# Full App QA Report — Boyterak Pay

## Summary

- **Test sanasi:** 2026-09-23
- **Tekshirilgan qismlar:** Backend (`BackendBoyTerakPay`), Admin panel (`FrontBoyTerakPay/admin`,
  `/kassir` paneli bilan), Mini App (`FrontBoyTerakPay/miniapp` — sotuvchi / pattachi / kassir),
  Telegram bot (`BotBoyTerakPay`), hamda bot↔backend jonli E2E.
- **Umumiy holat:** Pul zanjiri (naqd e'loni → pattachi tasdig'i → kassaga topshirish → kassir
  qabuli → bankka topshirish) **to'g'ri ishlaydi** va invariantlari jonli E2E bilan tasdiqlandi.
  **Critical muammo topilmadi.** 3 ta High va 4 ta Medium muammo topildi va **tuzatildi**;
  5 ta Low muammo hisobotga yozildi (tuzatilmadi — sababi bilan).
- Eng muhim natija: ilova ishlayotgan holatda ham **frontend e2e to'plamlari umuman ishga
  tushmayotgan** edi (brauzer o'rnatilmagan + testlar UI'dan orqada qolgan). Ular tiklangach
  darhol **haqiqiy responsive buzilish** va **oq ekran (white screen) xavfi** topildi.

---

## Commands Run

### Backend
```bash
cd BackendBoyTerakPay
./venv/bin/python -m pytest                  # 881 passed
./venv/bin/ruff check .                      # All checks passed
./venv/bin/python manage.py check --deploy                                   # 4 WARNING (dev sozlamalari)
DJANGO_SETTINGS_MODULE=config.settings.prod ./venv/bin/python manage.py check --deploy   # no issues
./venv/bin/python manage.py showmigrations --plan | grep -c "\[ \]"           # 0 qo'llanmagan
./venv/bin/python manage.py makemigrations --check --dry-run                  # No changes detected
```

### Admin
```bash
cd FrontBoyTerakPay/admin
npm run typecheck            # OK
npm run test                 # 9 files, 76 tests passed
npx vite build --outDir <scratchpad>/admin-dist --emptyOutDir   # OK (LIVE dist'ga TEGILMADI)
npx playwright test          # 4 passed  (avval: 3 failed)
```

> `npm run build` ATAYLAB ishlatilmadi: u `admin/dist` ga yozadi va bu nginx
> ko'rsatayotgan **jonli** katalog, ya'ni bevosita deploy bo'ladi.

### Mini App
```bash
cd FrontBoyTerakPay/miniapp
npm run typecheck            # OK
npm run test                 # 11 files, 60 tests passed
npx vite build --outDir <scratchpad>/miniapp-dist --emptyOutDir   # OK
npx playwright test          # 6 passed  (avval: 2 failed)
```

### Bot
```bash
cd BotBoyTerakPay
./venv/bin/pip install -r requirements-dev.txt    # YANGI fayl (pastda, High-4)
./venv/bin/python -m pytest                       # 205 passed, 2 skipped

# Izolyatsiyalangan JONLI E2E (vaqtinchalik SQLite + vaqtinchalik port; productionga tegmaydi)
BE_PY=.../BackendBoyTerakPay/venv/bin/python BOT_PY=.../BotBoyTerakPay/venv/bin/python \
  PORT=8016 scripts/e2e/run.sh                    # 2 passed + DB INVARIANTS: OK
```

### Qo'shimcha (muhit)
```bash
npx playwright install-deps chromium   # libnspr4/libnss3 yetishmagan edi
npx playwright install chromium        # buzilgan yuklab olishni almashtirdi
npx playwright install chrome          # miniapp konfiguratsiyasi `channel: "chrome"` talab qiladi
```

---

## Passed

| Qism | Natija |
|---|---|
| Backend pytest | **881 passed** (boshlang'ich 860 + shu auditda qo'shilgan 21) |
| Backend ruff | All checks passed |
| Backend `check --deploy` (prod) | no issues |
| Migratsiyalar | Hammasi qo'llangan, model drift yo'q |
| Admin typecheck / unit | OK / **76 passed** |
| Admin production build | OK |
| Admin Playwright e2e | **4/4 passed**, 0 ta unhandled runtime xato |
| Mini App typecheck / unit | OK / **60 passed** |
| Mini App production build | OK |
| Mini App Playwright e2e | **6/6 passed** |
| Bot pytest | **205 passed**, 2 skipped (ular jonli E2E runner'da o'tadi) |
| Bot↔backend jonli E2E | **2/2 passed** + DB invariantlari OK |

### Jonli E2E tasdiqlagan moliyaviy invariantlar (haqiqiy backend + haqiqiy bot kodi)

```
declarations:     [('COLLECTOR_CONFIRMED', 5 000 000 tiyin)]
payments:         [('CASH','CONFIRMED',5 000 000,'SELLER_DECLARED_CASH'),
                   ('ONLINE','CONFIRMED',5 000 000,'SELLER_ONLINE')]
allocations_sum:  10 000 000        # ikkala to'lov to'liq taqsimlangan
handovers:        [('CONFIRMED', 5 000 000)]
cashbox_entries:  [('HANDOVER', 5 000 000)]
debt:             payable 50 000 000 · paid 10 000 000 · remaining 40 000 000
DB INVARIANTS: OK
```

### Auth va rol izolyatsiyasi (yangi avtomatik sweep)

`core/tests/test_api_surface.py` URL jadvalidan avtomatik yuradi — yangi endpoint
qo'shilishi bilan darhol shu tekshiruv ostiga tushadi:

- Admin panelining **68** ta parametrsiz yo'li SUPER_ADMIN nomidan tekshirildi:
  **56 × 200**, **10 × 405** (faqat POST qabul qiladigan amallar), **2 × 403**
  (`cashbox/adjustments/`, `cashbox/deposits/` — vazifalar ajratilishi, pastda Info-3).
  **5xx yo'q, 401/404 yo'q.**
- Sotuvchining **12**, pattachining **16**, kassirning **12** endpointi o'z roli bilan ishlaydi.
- Kassir endpointlari **ham** miniapp tokeni, **ham** admin tokeni bilan ishlaydi (`/kassir` paneli).
- sotuvchi → pattachi/kassir/admin = **403**; pattachi → sotuvchi/kassir/admin = **403**;
  kassir → sotuvchi/pattachi/admin = **403**.
- Anonim so'rov: barcha panellarda **401/403**, faqat `/api/v1/health/` ochiq
  (jonli domenda ham tekshirildi: `https://boyterak.nyrosoft.uz`).

### Frontend↔backend API mosligi

Admin panelidagi **176** ta API yo'l literali ajratib olinib, Django URL resolver'i bilan
solishtirildi: **mos kelmaydigan (404 beradigan) bitta ham yo'l topilmadi**. `${action}`
kabi dinamik segmentlar ham qo'lda tekshirildi (`suspend`/`reactivate`/`telegram-unlink`,
`cancel`/`exempt` — barchasi backendda bor).

---

## Findings

### Critical

Topilmadi.

---

### High

#### H-1. Pattachi Mini App'da gorizontal scroll; 320px'da tezkor tugmalar ekrandan chiqib ketadi

- **Qayerda:** `FrontBoyTerakPay/miniapp/src/features/collector/collector.css` (`.col-header`, `.col-quick-grid`)
- **Ta'siri:** `.col-header` da gorizontal otstup **umuman yo'q** edi (kontentda `px-4` = 16px).
  Natijada (a) avatar ekranning chap chetiga yopishgan, (b) bildirishnoma badge'i (`right: -2px`)
  ko'rinish maydonidan chiqib **barcha kengliklarda (360–430px) 1px gorizontal scroll** bergan,
  (c) 320px ekranda `grid-template-columns: 1fr 1fr` ustunlarni min-content'dan pastga
  toraytirmagani uchun tezkor tugmalar (**«QR yaratish»** ham) **35px chiqib ketgan**.
  O'lchov: `width=320 → scrollWidth=355`, `width=360 → scrollWidth=361`.
- **Tuzatildimi:** **Ha.** `.col-header` ga kontent bilan bir xil `max-width: 520px` +
  `padding-inline: 16px` berildi; grid `repeat(2, minmax(0, 1fr))` ga o'tdi; yorliqqa
  `overflow-wrap: anywhere` qo'shildi. Endi 320/360/375/390/414/430 da `scrollWidth == clientWidth`.
- **Fayllar:** `miniapp/src/features/collector/collector.css`
- **Qanday test qilindi:** `miniapp/e2e/seller-collector.spec.ts` — bosh ekran uchun
  mavjud tekshiruv endi o'tadi; **pattachining 10 ta ichki sahifasi uchun ham** overflow
  tekshiruvi qo'shildi (avval yo'q edi).

#### H-2. Render xatosi oq ekran beradi — na admin, na Mini App'da ErrorBoundary yo'q

- **Qayerda:** `FrontBoyTerakPay/admin/src/app/App.tsx`, `FrontBoyTerakPay/miniapp/src/app/App.tsx`
- **Ta'siri:** React'da render vaqtidagi bitta istisno butun daraxtni yechadi. Loyihada
  hech qanday `ErrorBoundary` yo'q edi, ya'ni backend javobining shakli kutilganidan
  farq qilsa (masalan `data.conservation`, `data.summary`, `data.payment_mix` yo'q bo'lsa)
  admin **oq ekran** ko'radi va nima bo'lganini bilmaydi. Bu nazariy xavf emas: xuddi shu
  holat **2026-09-21 da yuz bergan** (yangi frontend eski backend bilan ishlab qolgan).
  Pattachi/sotuvchi uchun bu ish to'xtashi degani.
  E2E jurnali bu yo'lni amalda ko'rsatdi: `PaymentDetailPage` → `Cannot read properties of
  undefined (reading 'amount_tiyin')`, `WorkQueueCard` → `Cannot convert undefined or null to object`.
- **Tuzatildimi:** **Ha.** Admin'da to'siq har bir bo'limni o'raydigan `Deferred` ichiga
  qo'yildi — qobiq (yon menyu, sarlavha) tirik qoladi, admin boshqa bo'limga o'tib
  ishlashda davom etadi. Mini App'da to'siq `PanelGuard` ichida. Ikkalasida `resetKey`
  (`location.pathname`) — boshqa yo'lga o'tilganda xato o'zi tozalanadi.
- **Fayllar:**
  `admin/src/components/ErrorBoundary.tsx` (yangi), `admin/src/app/App.tsx`,
  `miniapp/src/shared/ui/ErrorBoundary.tsx` (yangi), `miniapp/src/app/App.tsx`
- **Qanday test qilindi:** `admin/src/components/__tests__/ErrorBoundary.test.tsx` (3 test:
  tutadi / xato bo'lmasa tegmaydi / `resetKey` bilan tozalanadi),
  `miniapp/src/shared/ui/__tests__/ErrorBoundary.test.tsx` (2 test).

#### H-3. E2E to'plamlari ishga tushmaydigan va UI'dan orqada qolgan holatda edi

- **Qayerda:** `admin/e2e/admin-operations.spec.ts`, `miniapp/e2e/seller-collector.spec.ts`
- **Ta'siri:** Ikki sabab bilan **bitta ham** e2e test ishlamagan:
  1. Playwright brauzeri o'rnatilmagan (`libnspr4.so` yo'q; keyin buzilgan
     `chrome-headless-shell` → `Invalid file descriptor to ICU data`; miniapp esa
     `channel: "chrome"` orqali tizim Google Chrome'ini talab qiladi).
  2. Ishga tushirilgach **admin 3/4, miniapp 2/6 yiqildi** — testlar redizayndan
     keyingi UI'dan orqada qolgan: `/cash` sarlavhasi «Naqd operatsiyalar» → **«Naqd e'lonlari»**;
     «Naqd nizosini hal qilish» → **«Nizoni hal qilish»**; reversal tugmasi
     «Amalni tasdiqlash» → **«Reversal qilish»**; kassa tuzatish formasi «Bozor ID»
     matn maydonidan **bozor tanlagichi**ga o'tgan; holatlar xom enum (`REVERSED`)
     o'rniga o'zbekcha (**«Bekor qilingan»**) ko'rsatiladi; sotuvchi varag'ining
     yuborish tugmasi «Yuborish» emas, **«Naqd berdim»**.
  Ya'ni pul zanjiri bo'yicha regressiyalarni ushlaydigan yagona avtomatik to'siq
  **ishlamayotgan** edi.
- **Tuzatildimi:** **Ha.** Brauzer va tizim kutubxonalari o'rnatildi; spetsifikatsiyalar
  joriy UI'ga moslandi; qat'iy rejim (strict mode) buzadigan lokatorlar aniqlashtirildi.
  Muhim: admin mocklari **backend kontraktini to'liq** takrorlaydigan qilib qayta yozildi
  (`analytics/overview/`, `analytics/timeseries/`, `operations/system-health/`, `lookups/`,
  to'lov tafsilotida `conservation`/`financial_timeline`) — avvalgi «bo'sh ro'yxat»
  mocklari sahifalarni yiqitar va bu haqiqiy xatolarni yashirar edi.
  Natija: **admin 4/4, miniapp 6/6, 0 ta unhandled runtime xato.**
- **Fayllar:** `admin/e2e/admin-operations.spec.ts`, `miniapp/e2e/seller-collector.spec.ts`

---

### Medium

#### M-1. Bot testlari toza muhitda umuman ishga tushmaydi

- **Qayerda:** `BotBoyTerakPay/requirements.txt`
- **Ta'siri:** `pytest.ini` bor, 207 ta test bor, lekin `pytest`/`pytest-asyncio`
  **hech qanday requirements faylida yozilmagan** va bot venv'ida ham yo'q edi
  (`No module named pytest`). Ya'ni CI'da yoki yangi serverda bot testlari
  jimgina o'tkazib yuboriladi.
- **Tuzatildimi:** **Ha.** `BotBoyTerakPay/requirements-dev.txt` yaratildi
  (`-r requirements.txt` + `pytest==9.1.1`, `pytest-asyncio==1.4.0`). Productionga
  o'rnatiladigan `requirements.txt` toza qoldi.
- **Qanday test qilindi:** `./venv/bin/python -m pytest` → 205 passed, 2 skipped.

#### M-2. Naqd nizo yechimi haqidagi xabarda sotuvchiga XOM status yuborilgan

- **Qayerda:** `BackendBoyTerakPay/apps/cash/services.py` → `resolve_dispute()`
- **Ta'siri:** Sotuvchi Telegram'da `«... bo'yicha yechim: COLLECTOR_CONFIRMED»` matnini
  olgan. Pul bo'yicha nizo yechimi — foydalanuvchi eng diqqat bilan o'qiydigan xabar.
- **Tuzatildimi:** **Ha.** `CashDeclarationStatus(...).label` orqali o'zbekcha nom:
  «Pattachi tasdiqladi» / «Rad etildi».
- **Fayllar:** `apps/cash/services.py`

#### M-3. Telegram xabarlarida summa mingliklar ajratgichisiz

- **Qayerda:** `apps/cash/services.py`, `apps/cashbox/services.py` (5 joy: topshiriq
  yaratildi/tasdiqlandi/nizo xabarlari va «mavjud naqd» xato matni)
- **Ta'siri:** `«1000000 so'm»` — kassir/pattachi nollarni sanashga majbur bo'ladi.
  `apps/cash/notifications.py` da to'g'ri formatlovchi bor edi, lekin qolgan joylarda
  xom `tiyin // 100` ishlatilgan (ya'ni bir tizimda ikki xil ko'rinish).
- **Tuzatildimi:** **Ha.** `core/money.py` ga yagona `format_sum()` qo'shildi
  (`1 000 000 so'm`), uchta joydagi takrorlangan lokal formatlovchilar shunga birlashtirildi.
  Hisobot/ko'chirma uchun mavjud `format_uzs()` («UZS») o'zgarmadi.
- **Fayllar:** `core/money.py`, `apps/cash/services.py`, `apps/cash/notifications.py`,
  `apps/cashbox/services.py`

#### M-4. Admin dashboard vidjetlari javob shakli o'zgarsa yiqiladi

- **Qayerda:** `admin/src/features/dashboard/operations.tsx` (`WorkQueueCard`),
  `admin/src/features/dashboard/DashboardPage.tsx`, `admin/src/features/dashboard/widgets.tsx`
- **Ta'siri:** `Object.values(state.data.summary)`, `data?.payment_mix.channels`,
  `series.data?.period.granularity` — `?.` birinchi qadamda to'xtaydi, keyingisi qattiq
  murojaat. Backend hozir bu maydonlarni **doim** qaytaradi (tekshirildi), shuning uchun bu
  jonli xato emas; lekin qismiy deploy paytida aynan shu yo'l H-2 dagi oq ekranga olib boradi.
- **Tuzatildimi:** **Ha** (4 joy himoyalandi) + H-2 to'sig'i bilan qoplandi.
- **Fayllar:** yuqoridagi 3 fayl

---

### Low (tuzatilmadi — sababi bilan)

#### L-1. `MarketSelect` dagi `aria-label` ko'rinadigan yorliqni ustidan bosadi (WCAG 2.5.3)

- **Qayerda:** `admin/src/components/LookupSelect.tsx` → `aria-label="Bozor"`
- **Nima:** Kassa tuzatish formasida ko'rinadigan yorliq — «Bozor kassasi», lekin ekran
  o'quvchi «Bozor» eshitadi. Xuddi shu naqsh `SectorSelect` va boshqa tanlagichlarda ham.
  «Label in Name» buzilishi ovozli boshqaruvni ham buzadi.
- **Nega hozir tuzatilmadi:** Bu **umumiy (shared) komponent** va u ikki xil kontekstda
  ishlatiladi — filtr panelida (u yerda `aria-label` **zarur**, ko'rinadigan yorliq yo'q)
  va `Field` ichida (u yerda esa xalaqit beradi). To'g'ri yechim — komponentga
  `aria-label` ni tashqaridan boshqarish imkonini berish va barcha chaqiruv joylarini
  ko'rib chiqish. Bu QA doirasidan kengroq va bir nechta sahifaga tegadi.
- **Tavsiya:** `LookupSelect` larga `aria-label?: string` propi qo'shib, `Field` ichida
  `undefined` berish (yoki `Field` beradigan `id`/`htmlFor` ga tayanish).

#### L-2. Sotuvchining «Naqd berdim» tugmasida ham xuddi shu muammo bor edi — bu tuzatildi

- **Qayerda:** `miniapp/src/features/seller/pages/HomePage.tsx`
- **Nima:** `aria-label="Naqd to'lov deklaratsiyasi"` ko'rinadigan «Naqd berdim» matnini
  butunlay almashtirib qo'ygan edi.
- **Tuzatildimi:** **Ha** — `aria-label="Naqd berdim — naqd to'lov deklaratsiyasi"`
  (ko'rinadigan matn bilan boshlanadi). Bu bir vaqtda e2e lokatorini ham tikladi.
  L-1 dan farqi: bu bitta tugma, umumiy komponent emas.

#### L-3. `/finance` sahifasi sarlavhasi inglizcha

- **Qayerda:** `admin/src/features/finance/FinancePages.tsx:76` → `title="Finance Control"`
- **Nima:** Butun UI o'zbekcha, yon menyuda bu bo'lim «Moliyaviy nazorat» deb ataladi,
  sahifa sarlavhasi esa «Finance Control».
- **Nega hozir tuzatilmadi:** Matn o'zgarishi e2e va unit testlardagi kutilmalarga
  ta'sir qiladi; nomni **egasi** tanlashi kerak (menyudagi «Moliyaviy nazorat» bilan
  bir xil bo'lsinmi?). Bu funksional xato emas.
- **Tavsiya:** Yon menyudagi nom bilan birxillashtirish: `title="Moliyaviy nazorat"`.

#### L-4. Admin kirishi uchun hisob darajasidagi lockout yo'q

- **Qayerda:** `apps/users/views_admin_auth.py` (`throttle_scope = "admin_login"`),
  `config/settings/base.py` → `"admin_login": "10/min"`
- **Nima:** Talab ro'yxatida «login lockout ishlaydi» deb yozilgan. Amalda **hisob
  qulflanmaydi** — cheklov manba IP bo'yicha chelak (10/min). Bu ko'pincha **ataylab
  qilingan to'g'ri tanlov**: hisobni qulflash imkoni begona odamga adminni bilib turib
  «bloklab» qo'yish yo'lini beradi.
- **Nega hozir tuzatilmadi:** Bu xatti-harakat xato emas, **xavfsizlik siyosati tanlovi**.
  O'zgartirish tizim egasining qarori.
- **Nima qilindi:** Mavjud himoya **test bilan qotirildi** — ilgari umuman testi yo'q edi
  (`apps/users/tests/test_admin_auth.py::test_repeated_wrong_passwords_are_rate_limited`).
- **Tavsiya:** Agar haqiqiy lockout kerak bo'lsa — vaqtinchalik (masalan 15 daqiqa) va
  **login+IP** juftligi bo'yicha, toza IP'dan kirishni bloklamaydigan qilib.

#### L-5. Vidjet darajasida izolyatsiya yo'q

- **Nima:** H-2 dan keyin bitta vidjetning yiqilishi endi oq ekran bermaydi, lekin
  **butun sahifa** xato holatiga o'tadi (masalan dashboard'dagi bitta karta sabab
  qolgan KPI'lar ham ko'rinmaydi).
- **Nega hozir tuzatilmadi:** Har bir vidjetni alohida o'rash — dizayn qarori
  (har bir `Section` alohida xato holatini ko'rsatadimi yoki sahifa yaxlitmi).
- **Tavsiya:** Dashboard'ning mustaqil so'rov yuboradigan kartalarini (`WorkQueueCard`,
  `SystemHealthStrip`, `MoneyFlowDiagram`, grafiklar) alohida `ErrorBoundary` ga o'rash.

#### L-6. 8015 portida qarovsiz qolgan test serveri

- **Nima:** `PID 303031` — 4 kundan beri ishlayotgan
  `manage.py runserver 127.0.0.1:8015 --noreload`, oldingi sessiyaning
  scratchpad venv'idan (`/tmp/claude-0/.../46925ee4-.../testvenv/`).
- **Ta'siri:** Port ajratish ro'yxatidagi navbatdagi bo'sh port (8015) band turadi;
  jonli bot E2E shu sababli 8016 da ishga tushirildi.
- **Nega o'chirilmadi:** Jarayonni to'xtatish qaytarilmaydigan amal va u mening
  sessiyamga tegishli emas.
- **Tavsiya:** Tekshirib, `kill 303031`. Keyin 8015 yana bo'sh port sifatida ishlatiladi.

---

### Info — xato emas, lekin bilib qo'yish kerak

1. **`manage.py check --deploy` ogohlantirishlari yolg'on signal.** Buyruq `manage.py` dagi
   standart `config.settings.dev` bilan ishlaydi va 4 ta ogohlantirish beradi
   (HSTS, SSL redirect, cookie secure). **Prod sozlamalari bilan — «no issues»**:
   `DJANGO_SETTINGS_MODULE=config.settings.prod ./venv/bin/python manage.py check --deploy`.
   Servis ham `config.settings.prod` bilan ishlaydi.
2. **MOCK provayder productionda o'chirilgan** (`PAYMENT_MOCK_PROVIDER_ENABLED=false`),
   `PAYME_ENV=production`. Admin panelida yoqilgan holat uchun qizil ogohlantirish bor —
   to'g'ri qurilgan.
3. **SUPER_ADMIN da `cashbox.adjust` va `payment.reverse` ATAYLAB yo'q**
   (`apps/roles/constants.py:100`) — vazifalar ajratilishi. Shuning uchun sweep'da
   bu ikki endpoint 403 qaytaradi va bu **to'g'ri**. Admin UI ham tugmalarni
   `PermissionGate` bilan yashiradi (testi bor).
4. **Topshirilgan naqd to'lovni bekor qilish (reversal) pattachi qoldig'ini MANFIYGA
   tushiradi** (`in_hand = -400 000`). Bu yashirilmaydi va xato emas: pul jismonan
   kassada, lekin to'lov endi hisoblanmaydi. Risk monitoringi buni
   `COLLECTOR_BALANCE_NEGATIVE` (high) sifatida ko'rsatadi
   (`apps/reports/operations_center.py:214`). Bu xatti-harakat endi test bilan qotirilgan.
5. **Soxta (mock) ma'lumot qolmagan.** Admin va Mini App manbalari bo'yicha qidirildi:
   faqat haqiqiy MOCK **provayder** funksiyasi (ogohlantirishlari bilan) topildi,
   qattiq yozilgan soxta raqam yo'q.
6. **Hech qanday route yoki sahifa yo'qolmagan.** Yon menyudagi **39** ta element
   `App.tsx` dagi route'lar bilan avtomatik solishtirildi (`OpsKind` sikli bilan
   yaratiladigan 6 ta marshrut ham hisobga olindi) — **route'siz element 0 ta**,
   `planned` holatda qolgan bo'lim yo'q.

---

### Tekshirilmagan (bloklangan)

**Production bazasidan o'qish taqiqlandi** (muhit siyosati: «Production Reads»).
Shu sababli quyidagilar **tekshirilmadi**:

- Bildirishnoma outbox navbatining jonli holati (navbatda qotib qolgan xabar bormi).
- Jonli to'lovlar / e'lonlar / topshiriqlar statistikasi va ularda anomaliya bormi.
- Jonli ma'lumotda manfiy qoldiq yoki manfiy kassa bor-yo'qligi.

Buning o'rniga bu yo'llar **izolyatsiyalangan test bazasida** (881 backend testi + jonli
bot E2E) tekshirildi. Agar jonli ma'lumot bo'yicha ham tekshiruv kerak bo'lsa — ruxsat
bering, admin panelidagi «Xavfsizlik monitoringi» / «Risk monitoringi» / «Solishtirish»
sahifalarini yoki `manage.py` orqali hisobotni ishga tushiraman.

---

## Fixed Issues

| # | Nima tuzatildi | Fayllar | Qanday test qilindi |
|---|---|---|---|
| H-1 | Pattachi Mini App: sarlavha gutteri va 320px'dagi grid overflow'i | `miniapp/src/features/collector/collector.css` | `miniapp/e2e` — bosh ekran + 10 ta ichki sahifa uchun overflow tekshiruvi |
| H-2 | Admin va Mini App uchun `ErrorBoundary` | `admin/src/components/ErrorBoundary.tsx`, `admin/src/app/App.tsx`, `miniapp/src/shared/ui/ErrorBoundary.tsx`, `miniapp/src/app/App.tsx` | 5 ta yangi unit test (admin 3 + miniapp 2) |
| H-3 | E2E to'plamlarini tiklash + mocklarni backend kontraktiga moslash | `admin/e2e/admin-operations.spec.ts`, `miniapp/e2e/seller-collector.spec.ts` | admin 4/4, miniapp 6/6, 0 unhandled xato |
| M-1 | Bot test bog'liqliklari e'lon qilindi | `BotBoyTerakPay/requirements-dev.txt` (yangi) | `pytest` → 205 passed |
| M-2 | Nizo yechimi xabarida o'zbekcha holat nomi | `apps/cash/services.py` | Backend suite (881) |
| M-3 | Yagona summa formatlovchisi (`1 000 000 so'm`) | `core/money.py`, `apps/cash/services.py`, `apps/cash/notifications.py`, `apps/cashbox/services.py` | Backend suite (881) |
| M-4 | Dashboard vidjetlarida javob shakli himoyasi | `admin/src/features/dashboard/{operations,DashboardPage,widgets}.tsx` | admin e2e + unit |
| L-2 | Sotuvchi «Naqd berdim» tugmasining ochiq nomi (WCAG 2.5.3) | `miniapp/src/features/seller/pages/HomePage.tsx` | `miniapp/e2e` seller cash flow |

### Yangi qo'shilgan testlar (21 ta backend + 5 ta frontend unit)

- `BackendBoyTerakPay/core/tests/test_api_surface.py` — **14 test.** URL jadvalidan
  avtomatik yuradigan panel/rol izolyatsiyasi sweep'i (har bir panel o'z endpointlarini
  ko'radi, begonasini ko'rmaydi; anonim — hech nimani).
- `BackendBoyTerakPay/apps/cashbox/tests/test_cash_chain_invariants.py` — **6 test.**
  Naqd zanjirining uchdan-uchgacha invariantlari: e'lon to'lov emas; takroriy tasdiq
  ikkinchi to'lov yaratmaydi; qo'ldagidan ko'p topshirib bo'lmaydi; PENDING/DISPUTED summa
  band turadi; kassadan ko'p bank depoziti bloklanadi; reversal manfiy qoldiq sifatida
  ko'rinadi; sotuvchi faqat kutilayotgan e'lonni qaytarib oladi.
- `BackendBoyTerakPay/apps/users/tests/test_admin_auth.py` — **+1 test:** admin kirishida
  parolni ko'r-ko'rona sinash cheklanadi (429).
- `admin/src/components/__tests__/ErrorBoundary.test.tsx` — **3 test.**
- `miniapp/src/shared/ui/__tests__/ErrorBoundary.test.tsx` — **2 test.**

---

## Remaining Issues

| # | Nima qoldi | Nega hozir tuzatilmadi | Tavsiya |
|---|---|---|---|
| L-1 | `MarketSelect`/`SectorSelect` `aria-label` ko'rinadigan yorliqni bosadi | Umumiy komponent, ikki xil kontekstda ishlatiladi — barcha chaqiruv joylarini ko'rib chiqish kerak | `aria-label?` propi qo'shib, `Field` ichida uzatmaslik |
| L-3 | `/finance` sarlavhasi inglizcha («Finance Control») | Nomni egasi tanlashi kerak; test kutilmalariga tegadi | Yon menyu bilan birxillashtirish: «Moliyaviy nazorat» |
| L-4 | Hisob darajasidagi login lockout yo'q (faqat IP 10/min) | Xato emas — xavfsizlik siyosati tanlovi | Kerak bo'lsa: login+IP juftligi bo'yicha vaqtinchalik lockout |
| L-5 | Vidjet darajasida izolyatsiya yo'q | Dizayn qarori | Dashboard kartalarini alohida `ErrorBoundary` ga o'rash |
| L-6 | 8015 portida qarovsiz test serveri (PID 303031) | Begona jarayonni to'xtatish — qaytarilmaydigan amal | Tekshirib `kill 303031` |
| — | Jonli baza bo'yicha tekshiruv | Muhit siyosati bilan bloklandi | Ruxsat berilsa alohida o'tkaziladi |

---

## Section-by-section QA

### Seller panel (Mini App)

| Bo'lim | Holat | Izoh |
|---|---|---|
| Dashboard / Bugungi to'lov | OK | e2e: hero, qarz, tezkor amallar |
| To'lovlar / provayder tanlash | OK | Click oqimi e2e da; `providers/` endpointi 200 |
| **«Naqd berdim» oqimi** | OK | e2e: tugma → varaq → POST `cash-declarations/` → «Pattachi tasdig'i kutilmoqda» |
| Takroriy so'rov bloki | OK | Backend: bir savdo joyida bitta `WAITING` e'lon; `additional: true` ONGLI qo'shimcha so'rov uchun; `idempotency_key` bilan takroriy bosish mavjud e'lonni qaytaradi (409 emas) |
| «So'rov yuborildi» holati | OK | Tugma holati **serverdan** (`summary` → `_pending_summary`) olinadi, lokal holatdan emas |
| Yuborilgan so'rovlarni ko'rish | OK | `PendingRequestsSheet`; unit test: kutilayotgan va tasdiqlangan adashmaydi |
| Qarz / Kalendar / Tarix / Savdo joyim / Support / Bildirishnomalar / Profil | OK | Barcha 12 endpoint 200; e2e sahifalarni ochadi |
| **Pattachiga Telegram xabari** | OK | `notify_collector_declared` → outbox → worker; jonli E2E da pattachi xabarni **oldi va tasdiqladi** |

### Collector panel (Mini App)

| Bo'lim | Holat | Izoh |
|---|---|---|
| Dashboard / Sotuvchilar / Qarzdorlar / Route / Yig'im | OK | 16 endpoint 200; e2e 10 ta sahifani ochadi |
| QR payment | OK | `payment-sessions/` 200; QR tugmasi bosiladigan |
| **Naqd e'lonini tasdiqlash / bekor qilish** | OK | Idempotent: takroriy tasdiq ikkinchi to'lov yaratmaydi (test); rad etish **sababi majburiy**; sotuvchining e'loni rad etilsa → `DISPUTED` (admin hal qiladi), pattachining o'zi yaratgani → `REJECTED` |
| Kassa / topshirish | OK | Qo'ldagidan ko'p topshirish bloklanadi (server hisobi, frontendga ishonilmaydi) |
| Kun yopish / Issues / Notifications / Profile | OK | Barchasi 200 |
| **QR tugmasi menyu ostida qolishi** | **TUZATILDI** | H-1: 320px'da 35px chiqib ketgan edi |
| **Sticky/safe-area overlap** | OK | `layers.test.ts` qatlam tartibini va safe-area formulasini qotiradi; `Page` har doim `pb-nav` beradi |

### Cashier panel

| Bo'lim | Holat | Izoh |
|---|---|---|
| `/kassir` (admin panel ichida) | OK | 12 endpoint **admin tokeni bilan ham** ishlaydi |
| Mini App kassir paneli | OK | 12 endpoint miniapp tokeni bilan; e2e 3 test |
| **Handover accept → kassa yozuvi** | OK | Test: tasdiqdan keyin `cashbox_balance == 500 000`, pattachi qoldig'i 0 |
| **Pattachi balansi kamayishi** | OK | Test: `in_hand` 1 000 000 → 0; PENDING holatda esa kamaymaydi (ikki marta sanalmasin) |
| **Dispute sababi majburiy** | OK | Test: bo'sh izoh → `ValidationError`; nizoli summa band turadi (`available == 0`) |
| **Balansdan ko'p bank depoziti** | OK | Test: 600 000 > 500 000 → `ConflictError` |
| **Confirmed handover qayta accept** | OK | Idempotent: ikkinchi kassa yozuvi YARATILMAYDI (test) |
| Day close / Notifications / Profile | OK | 200 |

### Admin panel — 40 bo'lim

Barcha **39** ta yon menyu elementi route bilan ta'minlangan, admin API'ning 68 ta
parametrsiz yo'li tekshirildi (56 × 200, 10 × 405, 2 × 403 — yuqoriga qarang).
Alohida e'tibor so'ralgan punktlar:

| Talab | Holat |
|---|---|
| Menyu tartibli, dropdown/collapsible ishlaydi | OK — `pinned` (Asosiy 6 + Odamlar 3) doim ko'rinadi, 7 guruh «Qo'shimcha» ostida |
| Active route to'g'ri ko'rinadi | OK — `navItemFor` eng uzun mos prefiks bo'yicha |
| Active child bo'lsa parent guruh o'zi ochiladi | OK — `Layout.tsx:469-473`, testi bor |
| Badge parent guruhda jamlanadi | OK — `SectionGroup` `total` hisoblaydi, testi bor |
| `aria-expanded` / klaviatura | OK — guruh sarlavhasi `<button aria-expanded aria-controls>` |
| Permission filtering | OK — ruxsatsiz element ko'rinmaydi; **ko'rinadigan child qolmasa guruh ham ko'rinmaydi** (testi bor) |
| Har sahifada loading / error / empty | OK — `ListState`, `ApiErrorState`, `EmptyState`, `TableSkeleton` |
| Jadval / filtr / pagination | OK — `DataTable`, `Pagination`, `qs()` filtrlari; e2e 12 marshrutni ochadi |
| Detail / 360 sahifalar | OK — Seller360 / Collector360 / Cashier360 / Payment / Contract / User detail |
| Exportlar | OK — `audit/export.csv`, `reports/export.csv`, `analytics/export/{kind}.csv`, `cash-chain/ledger/?export=csv` → 200 |
| Ruxsatsiz amal tugmalari yashiriladi | OK — `cashbox.adjust` / `payment.reverse` uchun `PermissionGate`, unit testi bor |
| Mock ma'lumot qolmagan | OK |
| 1024 / 1280 / 1366 / 1440 / 1920 px | OK — `admin responsive visual smoke` o'tdi, skrinshotlar olindi |

### Backend API

- 881 test, ruff toza, prod `check --deploy` toza, migratsiya drift yo'q.
- Endpointlar soni: admin 119, sotuvchi 21, pattachi 29, kassir 19 (parametrlilar bilan).
- Panel izolyatsiyasi avtomatik sweep bilan qotirildi (yuqoriga qarang).
- Provayder callbacklari (Payme/Click) **ataylab throttle qilinmaydi** — sababi kodda
  izohlangan (`apps/payments/api_providers.py`).

### Bot

205 test + jonli E2E. Tekshirildi: `/start` va rol paneli, sotuvchi «naqd berdim»
xabari pattachiga **inline tugmalar bilan** yetib boradi, `confirm` callback pulni
to'lovga aylantiradi, **ikki marta bosish ikkinchi to'lov yaratmaydi**, `reject`
callback nizo ochadi, app deep link ishlaydi.

### Payments / Cash chain / Billing

- FIFO taqsimot: jonli E2E'da 2 ta to'lov → `allocations_sum` to'liq mos.
- Naqd zanjiri: 6 ta yangi invariant testi (yuqoriga qarang).
- Billing: 10 kunlik hisoblanma generatsiyasi jonli E2E seed'ida
  `skanerlandi 10 · yaratildi 10 · xato 0`; qarz qayta hisoblanishi tasdiqlandi.

---

## Production Readiness

### Deploy qilish mumkinmi?

**Ha**, lekin tartibini buzmaslik shart. Hozirgi holat:

| Qism | Holat |
|---|---|
| Backend kodi | Jonli servis **manba bilan mos** (servis start vaqtidan keyin o'zgargan `.py` fayl yo'q edi) |
| **Backend — shu auditdagi o'zgarishlar** | **Deploy qilinmagan.** `apps/cash`, `apps/cashbox`, `core/money.py` o'zgardi → **restart kerak** |
| **Admin `dist/`** | **ESKIRGAN.** Jonli `admin/dist` manbadan orqada — yon menyu qayta tartiblanishi va shu auditdagi tuzatishlar hali productionda **yo'q** |
| **Mini App `dist/`** | Audit boshida mos edi; mening CSS/aria/ErrorBoundary o'zgarishlarim sababli **endi eskirgan** |

### Migration kerakmi?

**Yo'q.** `showmigrations` da qo'llanmagan migratsiya 0 ta, `makemigrations --check`
→ «No changes detected». Shu auditda model o'zgarmadi.

### Service restart kerakmi?

**Ha** — backend o'zgargani uchun:

```bash
systemctl restart boyterakpay-api          # xabar matnlari + core/money.py
systemctl restart boyterakpay-notification-worker
# bot kodi o'zgarmadi, lekin xabar matnlarini backend yuboradi — restart shart emas
```

### Frontend build live dist'ga ta'sir qiladimi?

**Ha, bevosita.** `FrontBoyTerakPay/admin/dist` va `miniapp/dist` — nginx **jonli**
ko'rsatayotgan kataloglar, ya'ni `npm run build` = deploy. Shu sababli bu auditda
barcha buildlar `--outDir <scratchpad>` bilan qilindi va **jonli dist'ga tegilmadi**.

### Deploy tartibi (2026-09-21 hodisasini takrorlamaslik uchun)

```bash
# 1) Backend AVVAL
cd BackendBoyTerakPay
./venv/bin/python manage.py check --deploy   # DJANGO_SETTINGS_MODULE=config.settings.prod
systemctl restart boyterakpay-api boyterakpay-notification-worker
curl -sf https://boyterak.nyrosoft.uz/api/v1/health/

# 2) Faqat backend 200 bergandan KEYIN frontend
cd ../FrontBoyTerakPay/admin   && npm run build     # → admin/dist (JONLI)
cd ../miniapp                  && npm run build     # → miniapp/dist (JONLI)
```

> Backendni oldin ko'tarish tartibi majburiy: teskarisi 2026-09-21 da yangi
> frontendni eski backend bilan qoldirgan va sahifalar 404 bergan.

### Smoke checklist (deploydan keyin)

- [ ] `https://boyterak.nyrosoft.uz/api/v1/health/` → 200
- [ ] Admin panelga kirish → Dashboard ochiladi, KPI raqamlari bor
- [ ] Yon menyu: «Asosiy» va «Odamlar» doim ko'rinadi; «Qo'shimcha» guruhlari ochilib-yopiladi
- [ ] Solishtirish / Nizolar badge'lari ko'rinadi, «Naqd nazorati» parentida jamlanadi
- [ ] «Naqd e'lonlari», «Topshirishlar», «Kassa jurnali» ro'yxatlari yuklanadi
- [ ] `/kassir` paneli kassir hisobida ochiladi, pending handover ko'rinadi
- [ ] Mini App (sotuvchi): «Naqd berdim» → so'rov yuboriladi, tugma «So'rov yuborildi» ga o'tadi
- [ ] Pattachi Telegram'da xabarni oladi va tasdiqlaydi → sotuvchining qarzi kamayadi
- [ ] Mini App (pattachi) 320px va 390px kenglikda: **gorizontal siljish yo'q**, QR tugmasi to'liq ko'rinadi
- [ ] Kassir: handover accept → kassa qoldig'i oshadi, pattachi qoldig'i kamayadi
- [ ] Telegram xabarida summa `1 000 000 so'm` ko'rinishida (ajratgich bilan)

---

# Deploy Log — 2026-09-23

Foydalanuvchi ruxsati bilan production deploy bajarildi. Tartib: **backend → health →
backup → tekshiruv → frontend build**.

## 1. Deploydan oldingi holat

```
pwd:        /root/MiniAppTelegram/BoyTerakProect/BoyTerakPay
git log -1: 330a374 fix(miniapp): hero tasmasida valyuta takrori olib tashlandi
git status: 379 ta o'zgarish (auditgacha mavjud commit qilinmagan ish + shu auditdagilar)
```

## 2. Backend restart

| Servis | Eski PID | Yangi PID | Holat |
|---|---|---|---|
| `boyterakpay-api` | 625229 (2026-09-21 11:48) | **795561** (2026-09-23 15:10:08) | `active (running)`, "Gunicorn arbiter booted", 3 worker |
| `boyterakpay-notification-worker` | 613761 (2026-09-21 10:39) | **795565** (2026-09-23 15:10:08) | `active (running)` |

**Yangi kod haqiqatan yuklanganligi tasdiqlandi:** o'zgartirilgan fayllar `14:46`,
servis starti `15:10:08` → startdan keyin o'zgargan `.py` fayl **0 ta**.
`core.money.format_sum(100000000)` → `1 000 000 so'm`.

## 3. Health

```
GET https://boyterak.nyrosoft.uz/api/v1/health/
→ 200  {"status":"ok","database":true,...}
```

Auth darvozalari restartdan keyin ham to'g'ri: `/admin/users/`, `/seller/dashboard/`,
`/collector/dashboard/`, `/cashier/dashboard/` → **401**.

Restartdan keyingi API jurnali: **0 ta traceback, 0 ta exception, 0 ta 5xx**
(faqat 200 va 401). Notification worker jurnalida ham xato yo'q.

## 4. Backup fayllari

| Nima | Fayl | Hajm |
|---|---|---|
| Admin dist | `FrontBoyTerakPay/admin/admin-dist-backup-20260923-151054.tar.gz` | 444 376 bayt (61 yozuv) |
| Mini App dist | `FrontBoyTerakPay/miniapp/miniapp-dist-backup-20260923-151207.tar.gz` | 1 849 575 bayt (52 yozuv) |

## 5. Frontend tekshiruv va build

| Qism | typecheck | unit test | build |
|---|---|---|---|
| Admin | OK | **76 passed** (9 fayl) | OK — `✓ built in 886ms`, 59 fayl |
| Mini App | OK | **60 passed** (11 fayl) | OK — `✓ built in 3.97s`, 50 fayl |

Jonli domen yangi buildni ko'rsatmoqda (`index.html` dagi asset nomlari `dist` bilan
bir xil): admin `index-wI8q-4v9.js`, Mini App `index-DlvAkmN-.js`.

## 6. Bot

**Restart qilinmadi — kerak emas edi.** Sabab:

- Bot kodi servis startidan (2026-09-21 10:40:03) keyin **o'zgarmagan** (eng yangi bot
  fayli 2026-09-21 10:26). Shu auditda bot'ga faqat `requirements-dev.txt` qo'shilgan —
  u **faqat test** fayli, ishlayotgan kodga ta'sir qilmaydi.
- Bot sog'lom: `active (running)`, Telegram bilan **ESTAB ulanish**
  (`149.154.166.110:443`), oxirgi 1 kunda **0 ta xato**.
- Keraksiz restart uzoq polling ulanishini uzib, qisqa vaqt xabar yo'qotish xavfini beradi.

> Eslatma: 2026-09-22 03:05–03:17 oralig'ida Telegram tarmog'i bilan vaqtinchalik uzilish
> bo'lgan (`TelegramNetworkError: Request timeout`), aiogram o'zi qayta ulangan
> (`Connection established (tryings = 10)`). Shundan beri toza.

## 7. Smoke test natijalari

### Bajarildi (avtomatik)

| Tekshiruv | Natija |
|---|---|
| **Jonli bundle ichida yangi kod** | Admin: 7 ta yon menyu guruh nomi + `«Bo'limni ko'rsatib bo'lmadi»` (ErrorBoundary) topildi. Mini App: yangi `aria-label`, `«Ekranni ko'rsatib bo'lmadi»`, `minmax(0,1fr)`, `.col-header{...padding:4px 16px 6px}` — **hammasi bor** |
| **Admin e2e jonli BUILD ustidan** (`vite preview` → `dist`) | **4/4 passed** — to'lov trace + reversal, 12 ta marshrut, nizo yechimi + kassa tuzatish, 1024/1280/1366/1440/1920 responsive smoke |
| **Admin 40 ta SPA marshruti jonli domenda** | **hammasi 200** (nginx fallback ishlaydi) |
| **Mini App marshrutlari** | `/app/`, `/app/seller`, `/app/collector`, `/app/cashier` → **200** |
| **Barcha asset fayllar jonli domenda** | admin **58/58** → 200, Mini App **49/49** → 200 — **stale chunk 404 yo'q** (2026-09-21 hodisasining belgisi yo'q) |
| **Jonli admin brauzerda yuklanishi** | `/` va `/cash-chain` — login ekrani chiqadi, **0 ta page error**, **0 ta ≥400 javob** |
| **Mini App production bundle brauzerda** | «Telegram orqali oching» ekrani, **0 ta page error** — brauzerda to'g'ri xatti-harakat |
| Servislar | `boyterakpay-api`, `-notification-worker`, `-bot` → uchalasi `active` |

### Bajarilmadi (sabab bilan)

- **Qo'lda klik qilib tekshirish** (admin panelga kirish, sidebar dropdownlarini bosish,
  Mini App'da «Naqd berdim», botda tugmalarni bosish) — **menda admin login parollari
  yoki Telegram hisobi yo'q**. Buning o'rniga xuddi shu oqimlar **chiqarilgan
  bundle'ning o'zi** ustidan avtomatik e2e bilan tekshirildi (admin 4/4).
- **Mini App e2e jonli build ustidan ishlamadi** — bu **deploy nuqsoni emas**:
  `qa_init_data` QA kalitini `src/shared/telegram/webapp.ts` ataylab
  `import.meta.env.DEV` ostiga qo'ygan, ya'ni production bundle'ga tushmaydi
  (tekshirildi: `dist/assets/*.js` da `qa_init_data` **yo'q**). Bu to'g'ri xavfsizlik
  xususiyati. Mini App e2e dev build ustida **6/6 o'tgan** (manba bir xil).

## 8. Rollback

**Kerak bo'lmadi.** Hech qanday critical muammo chiqmadi.

Agar keyinroq kerak bo'lsa:

```bash
cd FrontBoyTerakPay/admin
rm -rf dist && tar -xzf admin-dist-backup-20260923-151054.tar.gz

cd ../miniapp
rm -rf dist && tar -xzf miniapp-dist-backup-20260923-151207.tar.gz
```

Backend rollback uchun alohida qadam kerak emas — model/migratsiya o'zgarmagan,
faqat xabar matnlari o'zgargan.

## 9. 8015 portidagi qarovsiz jarayon — to'xtatildi

Tekshiruv natijasi (to'xtatishdan **oldin**):

| Savol | Javob |
|---|---|
| systemd unit'ga tegishlimi? | **Yo'q** — `/etc/systemd/system` da 8015 yo'q |
| nginx unga proxy qiladimi? | **Yo'q** — `/etc/nginx` da 8015 yo'q |
| Ota-jarayoni bormi? | **Yo'q** — `PPID=1` (yetim), 2026-09-19 14:17 dan beri |
| Qanday jarayon? | Django **dev server** (`runserver --noreload`), eski Claude sessiyasining vaqtinchalik `scratchpad/testvenv` idan |
| **Qanday sozlama bilan?** | **`DJANGO_SETTINGS_MODULE=config.settings.dev`** (ya'ni `DEBUG=True`), `cwd` esa **production backend katalogi** |

Ya'ni bu 4 kundan beri **production katalogida DEBUG rejimida** turgan dev server edi.
nginx orqali tashqariga chiqarilmagan (faqat `127.0.0.1`), lekin baribir keraksiz xavf:
DEBUG traceback'lari, throttling yo'q, production bazasiga yozish huquqi.

```
kill 303031   →  jarayon to'xtadi, port 8015 BO'SH
```

To'xtatishdan keyin production servislar qayta tekshirildi: uchalasi `active`,
health **200**. Endi **8015 yana bo'sh port** (port ajratish qonuni bo'yicha navbatdagi),
va bot E2E skripti (`scripts/e2e/run.sh`) standart porti bilan ishlaydi.

## 10. Qolgan muammolar

Deploy natijasida **yangi muammo chiqmadi**. QA hisobotidagi Low muammolar o'z holida:

| # | Qoldi |
|---|---|
| L-1 | `MarketSelect`/`SectorSelect` `aria-label` ko'rinadigan yorliqni bosadi (WCAG 2.5.3) |
| L-3 | `/finance` sarlavhasi inglizcha — «Finance Control» |
| L-4 | Hisob darajasidagi login lockout yo'q (faqat IP 10/min) — siyosat tanlovi |
| L-5 | Vidjet darajasida izolyatsiya yo'q (sahifa darajasidagisi endi bor) |
| ~~L-6~~ | ~~8015 portidagi qarovsiz server~~ — **hal qilindi** |
| — | Jonli baza bo'yicha tekshiruv — muhit siyosati bilan bloklangan |

### Deploy paytidagi bitta amaliy eslatma

Build paytida **jonli sessiya ochiq edi** (15:05–15:12 oralig'ida haqiqiy Chrome
brauzeridan 56 ta so'rov). Yangi build eski chunk fayllarini almashtirgani uchun
(tasdiqlandi: eski `assets/index-uAP3oWEm.js` endi **404**), o'sha ochiq tab hali
**eski bundle**da ishlayapti va yangi bo'limga o'tganda chunk yuklanmasligi mumkin.

**Kerakli harakat:** o'sha paytda panelda ishlagan xodim brauzerni **qattiq yangilasin**
(`Ctrl+Shift+R`). Yangi ochilgan barcha sessiyalarga bu tegishli emas.

---

# Deploydan keyingi smoke — avtomatlashtirildi (2026-09-23)

Smoke checklistdagi bandlar imkon qadar **avtomatik testga aylantirildi**, chunki
qo'lda bosib tekshirish uchun admin paroli va Telegram hisobi kerak.

## Bot real flow (checklist 4-band) — to'liq qoplandi

`BotBoyTerakPay/tests/test_live_e2e.py` ga **yangi test** qo'shildi:
`test_cash_declaration_reject_flow_end_to_end` — haqiqiy bot kodi + haqiqiy backend.

Avval faqat **TASDIQLASH** oqimi qoplangan edi; endi **BEKOR QILISH** ham alohida test:

1. Sotuvchi bot orqali «Naqd berdim» bosadi → qarz **o'zgarmaydi**.
2. Pattachiga ketgan bildirishnoma **harakatli** ekani tekshiriladi:
   `link.screen == "cash_confirmation"`, `link.actions == "cash_decision"` —
   `delivery.cash_decision_keyboard` shu ma'lumotdan uchta tugmani quradi:
   `📱 ILOVADA KO'RISH` / `❌ BEKOR QILISH` / `✅ TASDIQLASH`.
3. Test aynan **xabardagi tugmaning callback'ini** bosadi (`v1:c.cfr:<hex>:0:`) —
   menyudan emas.
4. Sabab tanlanadi («Pulni olmadim») → tasdiq bosqichi → **ikki marta parallel bosish**.
5. Natija: e'lon **DISPUTED**, `rejection_reason == NOT_RECEIVED`,
   **to'lov yaratilmagan**, qarz **o'zgarmagan**, pattachi qo'lidagi naqd **0**.
6. Shundan keyin **TASDIQLASH ham ishlamaydi** — nizoni faqat admin hal qiladi.

`scripts/e2e/verify.py` (bot hisobotidan mustaqil BAZA dalili) yangi holatga moslandi
va endi muhimrog'ini qotiradi: e'lonlar `1 × COLLECTOR_CONFIRMED + 1 × DISPUTED`,
lekin **CASH to'lov baribir 1 ta** — ya'ni *nizoli e'lon hech qanday pul yozuvi
yaratmagan*.

```
3 passed
declarations:    [('DISPUTED', 5 000 000), ('COLLECTOR_CONFIRMED', 5 000 000)]
payments:        [('CASH','CONFIRMED',5 000 000,'SELLER_DECLARED_CASH'),
                  ('ONLINE','CONFIRMED',5 000 000,'SELLER_ONLINE')]
cashbox_entries: [('HANDOVER', 5 000 000)]
debt:            total_paid 10 000 000 (nizo tufayli OSHMAGAN)
DB INVARIANTS: OK
```

## Admin panel (checklist 2-band) — jonli BUILD ustidan

`admin/e2e/admin-operations.spec.ts` ga **ikkita yangi test**:

- **`sidebar: doimiy bo'limlar, dropdownlar, badge jamlanishi`**
  - `ASOSIY` / `ODAMLAR` / `QO'SHIMCHA` sarlavhalari bor;
  - 9 ta kundalik bo'lim **hech narsa bosmasdan** ko'rinadi (Dashboard, Ish navbati,
    Naqd zanjiri, Solishtirish, Qarzdorlar, To'lovlar, Sotuvchilar, Pattachilar, Kassirlar);
  - 7 ta guruh boshida **yopiq** (`aria-expanded="false"`);
  - **badge jamlanishi**: «Naqd nazorati» = Topshirishlar 2 + Nizolar 1 = **3**,
    «Xizmat» = Murojaatlar 3 + Muammolar 2 = **5**, «Solishtirish» = **4**;
  - guruh ochiladi (`aria-expanded="true"`, 4 ta bola ko'rinadi) va yopiladi;
  - `/disputes` ga o'tilganda «Naqd nazorati» **o'zi ochiladi**.
- **`smoke: checklistdagi kundalik bo'limlar ochiladi`** — 9 ta bo'lim ochiladi va
  **`pageerror` 0 ta** bo'lishi tekshiriladi.

Natija: **admin e2e 6/6**, `vite preview` orqali **jonli `dist`ning o'zi** ustidan.

## Mini App (checklist 3-band)

`miniapp/e2e/seller-collector.spec.ts` ga qo'shildi:

- **`seller: kutilayotgan so'rov bo'lsa tugma «So'rov yuborildi» ko'rsatadi`** —
  mock backend `summary.pending_count = 1` qaytaradi, tugma «Naqd berdim» emas,
  **«So'rov yuborildi»** bo'ladi va bosilganda **yuborilgan so'rovlar ro'yxati**
  ochiladi (yangi so'rov formasi emas).
- **QR tugmasi HAQIQATAN bosiladimi** — `toBeVisible()` yetarli emas, chunki element
  ko'rinib turib ustida boshqa qatlam bo'lishi mumkin. Endi tugma markazida
  `document.elementFromPoint(...)` aynan o'sha tugmani qaytarishi tekshiriladi —
  **6 ta kenglikda** (320/360/375/390/414/430).

Natija: **Mini App e2e 7/7**.

## Bu o'zgarishlar jonli dist'ga ta'sir qildimi?

**Yo'q.** Faqat test fayllari o'zgardi (`e2e/*.spec.ts`, bot testlari, `verify.py`).
Isbot: manbadan qayta build qilinib, fayl nomlari (content-hash) jonli `dist` bilan
**bayt-bayt bir xil** chiqdi — ya'ni **qayta deploy kerak emas**.

```
ADMIN:   jonli dist vs yangi build → farq yo'q
MINIAPP: jonli dist vs yangi build → farq yo'q
src/ da 15:12 dan keyin o'zgargan fayl: 0 ta
```

## Yakuniy test holati

| To'plam | Natija |
|---|---|
| Backend pytest | **881 passed** |
| Backend ruff | All checks passed |
| Bot pytest | **205 passed**, 3 skipped (jonli E2E runner'da o'tadi) |
| **Bot↔backend jonli E2E** | **3/3 passed** + `DB INVARIANTS: OK` |
| Admin unit | **76 passed** |
| **Admin e2e (jonli build)** | **6/6 passed** |
| Mini App unit | **60 passed** |
| **Mini App e2e** | **7/7 passed** |

Production holati: `boyterakpay-api`, `-notification-worker`, `-bot` → **active**,
health **200**, port 8015 **bo'sh**.

## Faqat inson bajara oladigan bandlar

Quyidagilar avtomatlashtirilmadi — **login/Telegram talab qiladi**:

- [ ] Ochiq admin tabini **`Ctrl+Shift+R`** bilan yangilash (deploy paytida ochiq sessiya bor edi).
- [ ] Haqiqiy admin hisobi bilan kirib, yon menyu va bo'limlarni ko'z bilan tasdiqlash.
- [ ] Telegram'da haqiqiy sotuvchi/pattachi hisobi bilan «Naqd berdim» → xabar → tugmalar oqimi.

Bu bandlarning **mantiqi** yuqoridagi avtomatik testlar bilan qoplangan; qolgani —
haqiqiy ma'lumot va haqiqiy Telegram yetkazib berishini ko'z bilan tasdiqlash.

---

# Productionda xavfsiz smoke test — tayyorlandi (2026-09-23)

«Naqd berdim» oqimini jonli tizimda **haqiqiy sotuvchilar qarziga tegmasdan**
tekshirish uchun ajratilgan test ma'lumotlari va runbook tayyorlandi.

- **Runbook:** [`DocsBoyTerakPay/production-smoke-test.md`](DocsBoyTerakPay/production-smoke-test.md)
- **Buyruq:** `apps/markets/management/commands/smoke_test_fixtures.py`
  (`--status` / `--create` / `--generate-charge` / `--teardown`)
- **Testlar:** `apps/markets/tests/test_smoke_test_fixtures.py` — **13 test**

`--generate-charge` ataylab `generate_daily_charges --market-id NN` o'rniga
qo'shildi: raqamni xato tersa oxirgisi **haqiqiy bozorga** hisoblanma
yaratadi. Yangi flagda bozor smoke-test tashkilotidan olinadi, ya'ni xato
bozorni ko'rsatish imkoni yo'q (`test_generate_charge_only_touches_the_test_market`).

**Izolyatsiya:** test ma'lumotlari alohida **tashkilotda** (alohida bozorda emas),
chunki admin hisobotlarining qamrovi rol biriktirmasidan chiqadi — real
tashkilotga biriktirilgan admin test yozuvlarini hisobotlarida **ko'rmaydi**.
Bu test bilan qotirilgan. Productionda tekshirildi: **global qamrovli admin roli
yo'q**, ya'ni izolyatsiya to'liq.

**Holat (2026-09-23):** productionda `SMOKE_TEST` tashkiloti **hali yaratilmagan** —
yaratish operatorning ikkita test telefon raqamini talab qiladi.

---

## Qo'shimcha topilma — H-4 (smoke test tayyorlash paytida topildi)

### H-4. `normalize_phone` harflarni jimgina raqamga aylantiradi

- **Qayerda:** `core/phone.py::normalize_phone`
- **Qanday topildi:** smoke test buyrug'iga hujjatdagi shablon qiymat
  (`+998XXXXXXXXX`) berildi. Buyruq uni rad etdi, lekin **noto'g'ri sabab**
  bilan: «sotuvchi va pattachi telefoni bir xil». Sabab shu edi —
  `libphonenumber` "vanity" raqamlarni qo'llab-quvvatlaydi va harflarni
  telefon klaviaturasi bo'yicha raqamga o'giradi:

  ```
  '+998XXXXXXXXX' -> '+998999999999'
  '+998YYYYYYYYY' -> '+998999999999'      # ikkalasi BIR XIL bo'lib qoldi
  ```

- **Ta'siri:** telefon bu tizimda **identity faktori** — hisob, Telegram
  ulanishi va admin kirishi shunga bog'lanadi (`core/phone.py` ning o'z
  izohida ham shunday yozilgan). Harfli kiritma **yaroqsiz deb rad etilmaydi**,
  balki **yaroqli, lekin butunlay boshqa raqamga** aylanadi. Xato yozuv
  yaratiladi va bu jim o'tadi. Ta'sir doirasi:

  | Joy | Xavf |
  |---|---|
  | `apps/contracts/importer.py:114` — sotuvchilarni **fayldan ommaviy import** | Eng yuqori: jadval katakchasidagi tasodifiy harf (masalan `0` o'rniga `O`) boshqa raqamga aylanadi |
  | `apps/users/services_admin.py:36`, `apps/users/models.py:33` | Admin sotuvchi/pattachi/kassir yaratganda terish xatosi |
  | `apps/users/services_admin_auth.py:133` | Kirish identifikatori (faqat izlash — zarari kamroq) |
  | `apps/users/services.py:194` — Telegram contact | Xavf yo'q (Telegram raqamlarni yuboradi) |

  Natijada haqiqiy sotuvchi o'z hisobiga Telegram'ni ulay olmaydi, ayni
  raqamning haqiqiy egasi esa o'sha hisobga ulanishi mumkin.

- **Tuzatildimi:** **Ha.** `normalize_phone` endi kiritmada **harf bo'lsa
  rad etadi** (`PhoneError: "Telefon raqamida harf bo'lmasligi kerak"`).
  Vanity-raqam mantig'i O'zbek mobil raqamlari uchun keraksiz, Telegram va
  admin formalari esa faqat raqam yuboradi — ya'ni haqiqiy oqimlarga ta'siri yo'q.
- **Fayllar:** `core/phone.py`, `core/tests/test_phone.py` (**+4 test**:
  shablon qiymatlar, `0` o'rniga `O`, harfli oraliq)
- **Tekshiruv:** backend **895 passed**, ruff toza. Buyruq endi to'g'ri xabar
  beradi: `--seller-phone: Telefon raqamida harf bo'lmasligi kerak`.
