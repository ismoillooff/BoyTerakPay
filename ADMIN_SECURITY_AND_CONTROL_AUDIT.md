# Boyterak Pay — Admin nazorati va backend xavfsizlik auditi

Sana: 2026-09-23 · Qamrov: `BackendBoyTerakPay` (Django/DRF admin, Mini App, bot API) + `FrontBoyTerakPay/admin`.
Production'ga **tegilmadi**: deploy, servis restart, migratsiya va production DB yozuvi bo'lmadi. Admin build faqat
scratchpad'ga qilindi, jonli `admin/dist` o'zgarmagan. nginx/firewall faqat o'qildi.

---

## 1. Qisqa xulosa

| Daraja | Topildi | Tuzatildi | Ochiq |
|---|---|---|---|
| Critical | 0 | — | — |
| High | 5 | 5 | 0 |
| Medium | 12 | 9 | 3 (infra / arxitektura, §4) |
| Low | 15 | 9 | 6 (§4) |

Testlar: **backend 964 passed, 0 xfail** (auditdan oldin ~900 ta test va 1 ta strict xfail bor edi; bundan tashqari sessiya
davomida qo'shilgan 2-release-gate testi ham endi o'tadi). **Frontend: tsc toza, vitest 84/84, build muvaffaqiyatli.**

**Productionga chiqarish kerak** — 5 ta High tuzatish faqat deploydan keyin kuchga kiradi. Migratsiya **kerak emas**. Tartib §6 da.

---

## 2. Nima tekshirildi

- **Autentifikatsiya va sessiya:** JWT auditoriyalari, access/refresh TTL, `AdminSession`, logout va majburiy chiqarish,
  login throttle va hisob qulfi, `/django-admin/`, CORS/CSRF, xavfsizlik sarlavhalari (nginx), frontendda token saqlash.
- **Avtorizatsiya:** `ROLE_PERMISSIONS`, rol berish (privilege escalation), qamrov (`build_admin_scope`,
  `_visible_users`). Har bir admin endpoint IDOR/BOLA bo'yicha ko'rib chiqildi: obyektni olishdan oldin qamrov
  filtri bormi, POST tanasidagi ID'lar tekshiriladimi, query parametrlar qamrovni kengaytirmaydimi.
- **Kirish validatsiyasi:** telefon normalizatsiyasi, summalar (manfiy, nol, float, bool, toshish), `int()` → 500 holatlari,
  CSV formula injection, eksport hajmi.
- **To'lov va naqd yaxlitligi:** «Naqd berdim» holat mashinasi va poyga holatlari, idempotentlik, reversal, kassaga
  topshirish, pattachi qoldig'i invarianti, vazifalar ajratilishi (SoD), audit append-only.
- **Sirlar va loglar:** `.env` (ruxsat 600), JSON log formatteri, telefon niqoblash, xato javobida stack trace yo'qligi.
- **Admin UI:** Sotuvchi 360, Pattachi 360, global qidiruv, filtrlar, risk qoidalari, eksport, loading/empty/error/403 holatlari.

Mavjud va yaxshi ishlayotgan himoyalar (o'zgartirilmadi): rol har so'rovda bazadan qayta hisoblanadi; admin va Mini App
tokenlari bir-birining o'rnida ishlamaydi; bot tokeni loopback, servis tokeni va proxy sarlavhasi tekshiruvi bilan
cheklangan; naqd e'loni va topshiriq holat mashinalari `select_for_update` va SQLite `IMMEDIATE` bilan ishlaydi;
reversal idempotent; audit `save()`/`delete()` bloklangan; xato konverti traceback bermaydi; `DEBUG=0`; CORS bitta origin.

---

## 3. Topilmalar va tuzatishlar

### High — hammasi tuzatildi

| # | Muammo | Ssenariy | Tuzatish | Test |
|---|---|---|---|---|
| H-1 | Admin access token sessiyaga bog'lanmagan | Majburiy chiqarish yoki logoutdan keyin o'g'irlangan access token yana 30 daqiqagacha ishlaydi | Access tokenga `sid` claim qo'shildi. `AdminJWTAuthentication` har so'rovda `AdminSession` faolligini tekshiradi. `sid` siz eski token 401 oladi, frontend esa refresh orqali jim tiklanadi | `core/tests/test_authentication.py` (+4) |
| H-2 | `/django-admin/login/` da throttle ham, qulf ham yo'q (nginx orqali ochiq) | API'dagi 5 urinish / 15 daqiqa qulfini chetlab o'tib, superuser parolini cheksiz terish mumkin | `core/django_admin_guard.py`: API bilan umumiy hisoblagich, qulf (429) va audit (`channel=django_admin`) | `core/tests/test_django_admin_guard.py` (4) |
| H-3 | Sotuvchi va pattachi yaratishda qamrov tekshirilmaydi | A bozor admini `market_place_id` / `market_id` sifatida B bozor ID'sini yuboradi, B da shartnoma ochadi yoki pattachi tayinlaydi. ID'lar ketma-ket bo'lgani uchun oson taxmin qilinadi | `create_seller` / `create_collector` / `create_cashier` endi `access` qabul qiladi: joy va sektorlar qamrovda bo'lishi shart, aks holda 404 | `apps/users/tests/test_admin_object_guards.py` |
| H-4 | Telefon raqami orqali begona hisobni «tortib olish» va keyin bloklash | Bozor admini kassir yaratishda OWNER'ning telefonini kiritadi. Hisob uning qamroviga tushadi, keyin uni bloklaydi yoki sessiyasini yopadi | `apps/users/guards.py` (quyida). Ikkala tekshiruv suspend, reactivate, telegram-unlink, sessiyani majburiy yopish, rol berish va rol bekor qilishga ulandi | shu fayl (13 test) |
| H-5 | SoD yo'q: pattachi o'z topshirig'ini o'zi qabul qila oladi (release gate) | Foydalanuvchiga COLLECTOR va CASHIER roli berilgan. U naqdni kassaga mustaqil tekshiruvsiz «tushgan» deb yozadi | `cashbox.services._ensure_not_own_handover`: confirm, dispute va resolve'da o'z topshirig'i bo'lsa 403, audit FAILURE bilan | `apps/cashbox/tests/test_release_gate_sod.py` (xfail olib tashlandi, +2 test) |

`apps/users/guards.py` ikki tekshiruvni qo'shadi:
- **Qatiy ierarxiya.** Aktorning rol darajasi nishonnikidan baland bo'lishi shart; tengdosh ham bir-birini bloklay olmaydi.
- **Attachable tekshiruvi.** Mavjud hisob faqat shu hollarda qayta ishlatiladi: u admin'ga allaqachon ko'rinadi yoki hech qanday roli va ijarasi yo'q. Aks holda 409 qaytadi va javobda hisob haqida hech qanday ma'lumot bo'lmaydi.

### Medium

| # | Muammo | Holat |
|---|---|---|
| M-1 | `revoke_role` biriktirmaning **o'z** qamrovini tekshirmaydi: A admini ko'rinadigan odamning B bozordagi rolini bekor qila oladi | ✅ `assignment_in_scope` → 404. Rollar ro'yxati ham qamrovdan tashqari biriktirmalarni ko'rsatmaydi |
| M-2 | Kassaga topshirilgan naqd to'lov reversal qilinsa, pattachi qoldig'i manfiy bo'ladi va keyingi **haqiqiy** naqdi topshirib bo'lmaydigan bo'lib qoladi (release gate) | ✅ Admin endpointida: (1) ongli tasdiq (`acknowledge_handed_over_cash: true`) talab qilinadi. (2) Pul yo'lda bo'lsa (PENDING/DISPUTED topshiriq) — 409 `cash_in_transit`. (3) Reversal bilan **bitta tranzaksiyada** kassadan `REVERSAL` yozuvi (manfiy summa) kiritiladi. Pattachi formulasi, bulk formula va qoldiq jurnali buni hisobga oladi, shuning uchun qoldiq izchil qoladi (`consistent=true`). Jurnalda yangi «Kassadan qaytarildi» hodisasi ko'rinadi. UI'da checkbox bor. Test: `apps/cashbox/tests/test_release_gate_reversal_jam.py` (xfail olib tashlandi) va `apps/payments/tests/test_cash_reversal_invariant.py` |
| M-3 | `billing/health/` boshqa bozorlarning yetishmayotgan hisoblanmalarini (ijarachi ismi, joy kodi) ko'rsatadi | ✅ Sektor qamrovi qo'shildi |
| M-4 | `billing/debt/<id>/`: sektor boshqaruvchisi butun bozorning qarzini ko'radi, int ID'lar bo'yicha terib chiqish mumkin | ✅ To'liq bozor qamrovi yoki o'z sektoridagi shartnoma talab qilinadi |
| M-5 | Security overview va risk: bozor admini tashkilot bo'yicha muvaffaqiyatsiz loginlar, IP'lar, webhook manzillari va boshqa bozorlardagi reversal aktorlarini ko'radi | ✅ Tashkilot darajasidan past rollar uchun `_scoped_audit` qo'llanadi, login/IP va webhook bloklari yopiq |
| M-6 | Bildirishnoma navbati qamrovsiz. «Qayta yuborish» (mutatsiya) faqat `billing.health_view` bilan ochiladi, bu ruxsat AUDITOR'da ham bor | ✅ Qabul qiluvchi qamrovi qo'shildi. Retry uchun `user.update` va qamrov talab qilinadi |
| M-7 | Foydalanuvchi 360, uning auditi va pattachi e'lonlari soni: odam boshqa bozorda ham ishlasa, o'sha bozor ma'lumoti sizib chiqadi | ✅ Ijara, shartnoma, qarz, rollar, audit va e'lon KPI qamrov bilan cheklandi (`apps/users/seller_control.py`) |
| M-8 | Admin sessiya qulfi va throttle faqat hisob darajasida ishlaydi; lekin audit IP'lari va per-IP throttle `CF-Connecting-IP` ga tayanadi. Origin ochiq (`ufw inactive`), ya'ni Cloudflare'ni chetlab sarlavhani soxtalashtirish mumkin | ⛔ **Blocked — infra.** Ruxsat bilan: nginx'da `set_real_ip_from <Cloudflare diapazonlari>` + `real_ip_header CF-Connecting-IP`, yoki 443-portni faqat Cloudflare IP'lariga ochish. Hisob qulfi baribir ishlaydi |
| M-9 | Admin SPA'da CSP yo'q, refresh token (24 soat) esa `localStorage` da. XSS bo'lsa token o'g'irlanadi | ⛔ **Blocked — infra.** Tavsiya: `snippets/boyterakpay-security-headers.conf` ga `Content-Security-Policy: default-src 'self'; connect-src 'self'; frame-ancestors 'none'; object-src 'none'; base-uri 'self'`. `sid` bog'lash (H-1) va server tomonda bekor qilish zararni kamaytiradi |
| M-10 | Ruxsatlar grant'lar bo'yicha birlashtiriladi. Masalan, A da MARKET_ADMIN va B da COLLECTOR bo'lgan odam `role.assign` ni B sektoriga ham qo'llay oladi | ⚠️ **Ochiq — arxitektura.** To'g'ri yechim: ruxsatni har grant qamrovi bilan baholash (`has_permission(perm, scope_obj)`). Hozircha amaliy xavf past (bunday aralash rollar kam), rol berishda aralash rollardan qochish tavsiya etiladi |
| M-11 | Topshirilgan naqd reversalida (M-2) avval UI yo'q edi. Servisning o'zi (`reverse_payment`, `apply_payment_correction` buyrug'i) hali ham qoldiqni manfiy qiladi | ℹ️ Ataylab qoldirildi: bu server konsoli yo'li. U risk monitoringida `COLLECTOR_BALANCE_NEGATIVE` sifatida ko'rinadi (mavjud test dizayni) |
| M-12 | Qo'lda hisoblanmada `replaces_public_id` qamrovsiz: begona bozor hisoblanmasi bog'lanadi, 404/201 farqi esa uning mavjudligini oshkor qiladi | ✅ Qamrov va o'sha shartnoma talab qilinadi |

### Low

| # | Muammo | Holat |
|---|---|---|
| L-1 | Summalar: yuqori chegara yo'q (`10^20` → OverflowError → 500). `12.9` jimgina `12` ga aylanadi, `True` esa `1` bo'ladi | ✅ `core.money.require_tiyin` + `MAX_AMOUNT_TIYIN` (10 mlrd so'm). Naqd, topshiriq, to'lov, kassa tuzatishi, bankka topshirish va tarif servislariga, shuningdek serializer'lardagi `max_value` ga qo'llandi |
| L-2 | `filter(pk="abc")` va `int()` → 500 (≈25 joy) | ✅ Global handler: `ValueError`/`OverflowError` → 400, texnik matnsiz, serverda warning logi bilan. Rol berish va billing'da aniq parser |
| L-3 | CSV helper manfiy summalarni matnga aylantiradi (`'-50000`), `reports/export.csv` qisman tozalanadi va qator chegarasi yo'q | ✅ Sonlar o'zgarmaydi, faqat matn neytrallanadi. Bitta helper qoldi, 50 000 qator chegarasi qo'yildi |
| L-4 | `AuditLog.objects.update()/delete()` model himoyasini chetlab o'tadi | ✅ Append-only `QuerySet`. DB darajasidagi trigger — tavsiya (migratsiya kerak) |
| L-5 | Shartnomalar katalogi `tenant_phone` ni `user.view` siz rollarga (kassir) to'liq beradi | ✅ `phone_for` bilan niqoblanadi |
| L-6 | To'lov tafsilotida `fiscal_data` niqoblanmagan | ✅ `_redact` |
| L-7 | Refresh token rotatsiya qilinmaydi (24 soat) | ⚠️ Ochiq: bir nechta tab bilan to'qnashuv xavfi bor. H-1 va server tomondagi bekor qilish zararni kamaytiradi |
| L-8 | `boyterakpay-api.service` `User=root` bilan ishlaydi | ⚠️ Infra: alohida tizim foydalanuvchisi tavsiya etiladi |
| L-9 | Tizim salomatligi va texnik xizmat sahifalari bozor adminlariga tashkilot bo'yicha ma'lumot (backup nomlari, systemd holati) ko'rsatadi | ⚠️ Ochiq: faqat OWNER/SUPER_ADMIN ga cheklash tavsiya etiladi |
| L-10 | Pattachi tashriflari tarixi (`collector_visits`) qamrov bilan cheklanmagan | ⚠️ Ochiq (ma'lumot sezgirligi past) |
| L-11 | Tashkilot darajasidagi rollar tashkilotga bog'lanmagan (bir nechta organization bo'lsa, cross-tenant) | ⚠️ Hozir bitta tashkilot — amaliy xavf yo'q |
| L-12 | Login qulfi identifikator bo'yicha ishlaydi, ya'ni begona odam adminni 15 daqiqaga qulflab qo'yishi mumkin | ℹ️ Qabul qilingan savdo (brute-force himoyasi ustun) |
| L-13 | `RateListView` sahifalashdan oldin hamma faol shartnomani yuklaydi | ⚠️ Performance, ochiq |
| L-14 | Global qidiruv sotuvchini `/debtors?q=` ga, shartnomani ro'yxatga olib borardi; shartnoma egasining ismi bo'yicha topilmasdi | ✅ `/sellers/:id`, `/contracts/:id`. Ism va `public_id` bo'yicha qidiruv qo'shildi |
| L-15 | Dashboard vidjetlarida 403 xatosi «ruxsat yo'q» holatini emas, oddiy xato holatini ko'rsatardi | ✅ `ApiErrorState` |

---

## 4. Admin boshqaruv imkoniyatlari (Vazifa A)

| Talab | Natija |
|---|---|
| **Sotuvchi 360** | Yangi «Nazorat» bloki: bugungi hisoblanma; har savdo joyining mas'ul pattachisi (havola bilan; biriktirilmagan joy ogohlantirish bilan ko'rinadi); savdo turi; patta summasi; to'lovlar kanal bo'yicha (naqd / QR / online), reversal va kutilayotganlar; «Naqd berdim» so'rovlari holat bo'yicha (kutilmoqda / tasdiqlandi / nizoli / rad etildi / bekor qilindi — har biri filtrlangan tabga havola). «To'lovlar» tabida usul va holat filtri, «Naqd e'lonlari» tabida holat filtri (URL'da saqlanadi). Qamrov: boshqa bozordagi ijara ko'rinmaydi |
| **Pattachi 360** | Bugungi yig'im rejasi (portfel hisoblanmalari), bugun yig'ilgan naqd, rejadan qoldiq, portfel qarzi. E'lonlar: tasdiqlagan / sotuvchi bekor qilgan / nizoli (har biri filtrlangan tabga olib boradi). Qoldiq jurnalida «Kassadan qaytarildi» hodisasi |
| **Faoliyat timeline (kanal)** | Har audit yozuviga avtomatik `metadata.channel` yoziladi: `admin`, `miniapp`, `telegram_bot`, `provider`, `system`, `django_admin`. `/audit` va foydalanuvchi audit panelida kanal filtri va nishoni bor. Eski yozuvlar uchun kanal `metadata.audience` dan taxmin qilinadi |
| **Global qidiruv** | Sotuvchi, pattachi, kassir, telefon, joy kodi, shartnoma (ism yoki `public_id`), to'lov ID, topshiriq raqami. Natijalar 360 sahifalarga olib boradi |
| **Filtrlar** (`/sellers`) | Global bozor/sektor, savdo turi, pattachi, qarz (bor / yo'q), holat, Telegram. Hammasi backendda qamrov ichida ishlaydi |
| **Risk** | Yangi qoidalar: `DEBT_SPIKE` (7 kunda ≥200 000 so'm yangi to'lanmagan qarz va kamida 2× o'sish), `RATE_OUTLIER` (patta summasi sektor medianasidan ≥3× farq, sektorda ≥4 shartnoma), `HIGH_CANCELLATION_RATE` (pattachiga yuborilgan so'rovlarning ≥40% i sotuvchi tomonidan bekor qilingan). Mavjud qoidalar: yuqori rad etish ulushi, qoldiq, topshiriq, provayder, reversal, login |
| **Takroriy telefon / joy konflikti** | DB darajasida imkonsiz: `phone_normalized UNIQUE` va `uq_active_contract_per_place`. Shuning uchun alohida risk qoidasi qo'shilmadi |
| **Eksport** | Sotuvchilar CSV (`/admin/users/?export=csv`, joriy filtrlar bilan, formula injectiondan himoyalangan, telefon ruxsatga qarab niqoblanadi) |
| **UI holatlari** | Yangi bloklar mavjud `ApiErrorState` / `TableSkeleton` / `EmptyState` / `NoPermission` naqshini ishlatadi. Sidebar'ga yangi bo'lim qo'shilmadi — hammasi mavjud sahifa va tablar ichida |

---

## 5. Testlar

Backend: `./venv/bin/pytest` → **964 passed** (0 failed, 0 xfail). Yangi test fayllari:

- `apps/users/tests/test_admin_object_guards.py` — 13 (H-3, H-4, M-1)
- `core/tests/test_django_admin_guard.py` — 4 (H-2)
- `core/tests/test_authentication.py` — +4 (H-1)
- `apps/payments/tests/test_cash_reversal_invariant.py` — 6 (M-2)
- `apps/cashbox/tests/test_release_gate_sod.py` — xfail olib tashlandi, +2 (H-5)
- `apps/cashbox/tests/test_release_gate_reversal_jam.py` — xfail olib tashlandi (M-2)
- `apps/reports/tests/test_security_hardening.py` — 20 (M-3…M-7, M-12, L-1…L-5)
- `apps/reports/tests/test_admin_control.py` — 17 (Vazifa A: 360, filtrlar, eksport, qidiruv, risk, kanal)

`makemigrations --check` → o'zgarish yo'q. `manage.py check` → 0 muammo.

Frontend (`FrontBoyTerakPay/admin`): `tsc --noEmit` toza; `vitest run` → **84/84** (yangi fayl:
`src/features/__tests__/adminControl.test.tsx`, 8 test); `vite build --outDir <scratchpad>` muvaffaqiyatli.
Playwright e2e ishga tushirilmadi — u jonli backend va brauzer muhitini talab qiladi.

---

## 6. Productionga chiqarish

**Kerak.** Migratsiya **yo'q**. Faqat alohida ruxsat bilan, quyidagi tartibda:

1. Backend: kodni joylashtirish → `systemctl restart boyterakpay-api` (va bot/worker, chunki ular umumiy kodni import qiladi).
   Restartdan keyin: ochiq admin sessiyalari **qayta login qilmaydi** — eski `sid` siz access token 401 oladi va
   frontend refresh orqali yangisini jim oladi (refresh sessiyasi faol bo'lsa).
2. Faqat backend ishlagandan keyin admin SPA: `npm run build` (bu jonli `dist` ni almashtiradi). Frontend backend'dan
   oldin chiqsa, yangi maydonlar bo'sh ko'rinadi, lekin sahifa buzilmaydi.
3. Smoke-tekshiruv: login → 360 sahifalar → `/audit?channel=admin` → `/django-admin/login/` ga noto'g'ri parol 5 marta
   kiritilganda 429 qaytishi.
4. Infra (alohida ruxsat bilan): M-8 (Cloudflare real IP yoki firewall) va M-9 (CSP sarlavhasi).

---

## 7. Qolgan risklar

- **M-8, M-9** — infra, ruxsat kutilmoqda. Ular yopilmaguncha IP'ga asoslangan throttle va audit IP'lari ishonchsiz, XSS esa refresh tokenni o'g'irlashi mumkin.
- **M-10** — ruxsat va qamrov birlashtiriladi, bu arxitektura o'zgarishi. Hozircha aralash rollarni bermaslik kerak.
- L-7…L-13 — past xavf, backlog.
- Global `ValueError` → 400 handler'i kutilmagan dasturiy xatoni ham «noto'g'ri kiritish» deb ko'rsatishi mumkin. U serverda `invalid_input_value` warning bilan loglanadi — monitoringda shu logni kuzatish tavsiya etiladi.
- Rolsiz Django superuser (`createsuperuser` bilan qo'lda yaratilgan) admin panelda bo'sh ruxsatlar bilan qoladi. `create_initial_admin` OWNER rolini birga beradi, shuning uchun hozir bu holatga tushib bo'lmaydi.
- `DEBT_SPIKE` va `RATE_OUTLIER` chegaralari (`operations_center.py` konstantalari) real ma'lumot bilan kalibrlanishi kerak.
- «Rejadan qoldiq» faqat shu pattachi olgan **naqd** bo'yicha hisoblanadi; online va QR to'lovlar «Portfel qarzi» da aks etadi.
