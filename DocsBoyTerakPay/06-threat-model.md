# Xavfsizlik tahdid modeli

| # | Tahdid | Ta'sir | Qarshi chora | Holat |
|---|---|---|---|---|
| T-1 | Begona kontakt yuborib hisobni egallash | to'liq hisob o'g'irlanishi | `contact.user_id == from_user.id` — **botda ham, backendda ham** | ✅ test bilan |
| T-2 | Mini App'da soxta `telegram_user_id` yuborish | boshqa sotuvchi sifatida kirish | faqat imzosi tekshirilgan `initData`; mijoz ID'si qabul qilinmaydi | ✅ test bilan |
| T-3 | O'g'irlangan `initData` ni qayta ishlatish | sessiya o'g'irlash | HMAC + `auth_date` ≤ 300s + **bir martalik** (DatabaseCache) | ✅ test bilan |
| T-4 | Rol bekor qilingandan keyin eski tugma | vakolatsiz kirish | rol har so'rovda bazadan qayta hisoblanadi | ✅ test bilan |
| T-5 | Boshqa Telegram profilga avtomatik ko'chirish | hisob o'g'irlash | avtomatik rebind **taqiqlangan**, admin aralashuvi shart | ✅ test bilan |
| T-6 | Telefon raqamlarini bot orqali sanab chiqish | ma'lumot sizishi | neytral xabar + bot va backend darajasidagi throttling | ✅ |
| T-7 | Bot tokenining sizishi | botni to'liq egallash | `.env` (600) + `.gitignore` + `SecretStr` + log redaksiyasi | ✅ |
| T-8 | Ichki bot API'ga tashqaridan murojaat | biznes amallarini bajarish | servis tokeni (doimiy vaqtli) **va** faqat loopback | ✅ |
| T-9 | Takroriy webhook → ikki marta to'lov | moliyaviy zarar | `UNIQUE(provider_event_id)` + `BEGIN IMMEDIATE` | ⏳ PHASE 12 |
| T-10 | QR mazmunini o'zgartirib summani kamaytirish | moliyaviy zarar | QR faqat **opaque token**; summa serverdan | ⏳ PHASE 11 |
| T-11 | Bir QRni ikki marta ishlatish | ikki marta hisobga olish | `PaymentSession.status` holat mashinasi | ⏳ PHASE 11 |
| T-12 | Pattachining begona sektorni ko'rishi | ma'lumot sizishi | `CollectorAssignment` orqali qamrov; URL parametri e'tiborga olinmaydi | ✅ model + selektor |
| T-13 | Parallel to'lov / ikki marta tasdiqlash | qoldiq buzilishi | `transaction_mode=IMMEDIATE` + DB constraint | ✅ konfiguratsiya |
| T-14 | Admin panelga Telegram orqali kirish | vakolat oshirish | ajratilgan token auditoriyasi (`aud=admin`) | ✅ |
| T-15 | Traceback orqali ichki tuzilma sizishi | razvedka | yagona xato konverti, traceback faqat serverda | ✅ |
| T-16 | Logda maxfiy ma'lumot | maxfiylik buzilishi | telefon niqoblanadi, token redaksiya qilinadi, `initData` xom holda logga tushmaydi | ✅ |
| T-17 | Bloklangan foydalanuvchining eski tokeni | vakolatsiz kirish | holat darvozasi har so'rovda | ✅ |

## Hali qoplanmagan (ochiq)

* **T-9 · T-10 · T-11** — to'lov fazalarida (11–12) yopiladi.
* **Admin 2FA** — arxitektura tayyor (`aud=admin`, qisqa TTL), amalga
  oshirish PHASE 15/17 da.
* **Zaxira nusxa** — SQLite fayli uchun `VACUUM INTO` asosidagi jadval
  PHASE 18 da.
