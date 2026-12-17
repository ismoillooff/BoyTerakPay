# BoyTerak Pay — domain migratsiyasi (2026-09-24) — YAKUNIY

**Holat: serverdagi barcha ishlar bajarildi.** Yangi domenlar jonli va smoke testlardan o'tdi.
Faqat tashqi kabinetlarda qo'lda bajariladigan ishlar qoldi (6-bo'lim, **external manual only**).

> Topshiriqda eski domen `nyrosoft.boyterak.uz` deb yozilgan, lekin haqiqiy eski domenlar —
> **`boyterak.nyrosoft.uz`** (admin, Mini App `/app/`, API, Payme) va **`click.nyrosoft.uz`**
> (Click Prepare/Complete). Ikkalasi ham orqaga moslik uchun ishlashda davom etadi.

---

## 1. Yakuniy URL'lar

| Maqsad | URL |
|---|---|
| **MINI APP URL** (`TELEGRAM_MINI_APP_URL`) | `https://app.boyterak.uz/app` (brauzerda `https://app.boyterak.uz/app/`; `https://app.boyterak.uz/` → 302 `/app/`) |
| **PREPARE URL** (Click SHOP API) | `https://payment.boyterak.uz/api/v1/payments/click/prepare/` |
| **COMPLETE URL** (Click SHOP API) | `https://payment.boyterak.uz/api/v1/payments/click/complete/` |
| **CALLBACK/WEBHOOK URL** (Payme Merchant API — CheckPerform/Create/Perform/Cancel/Check/GetStatement bitta JSON-RPC endpoint) | `https://payment.boyterak.uz/api/v1/payments/payme/` |
| **PAYMENT START/ENTRY URL** (QR sahifasi, `QR_PUBLIC_BASE_URL`) | `https://payment.boyterak.uz/pay/<token>` |
| **RETURN URL** (`PAYMENT_RETURN_URL`; Payme `c=` va Click `return_url` ga backend avtomatik qo'shadi) | `https://payment.boyterak.uz/payment/result?payment=<public_id>` |
| To'lov holati (natija sahifasi API) | `https://payment.boyterak.uz/api/v1/payments/public/<uuid>/status/` |
| API / health | `https://api.boyterak.uz/api/v1/` · `https://api.boyterak.uz/api/v1/health/` |
| Admin paneli (o'zgarmadi) | `https://boyterak.nyrosoft.uz/` |

Provayderlar (koddan): **Payme** (Merchant API, Basic auth) va **Click** (SHOP API, MD5 `sign_string`).
Uzcard/Humo alohida integratsiya yo'q. Generic `/api/v1/webhooks/payments/<provider>/` (mock, HMAC)
yangi to'lov hostida ataylab **ochilmagan**.

## 2. DNS — ✅ tuzatildi

| Yozuv | Qiymat | Holat |
|---|---|---|
| `app.boyterak.uz` A | 132.243.242.210, Proxied (foydalanuvchi 2026-09-24 da tuzatdi; oldin 188.245.121.141 — begona server) | ✅ 1.1.1.1 va 8.8.8.8 da CF IP'lari; so'rov origin'ga yetib keladi |
| `payment.boyterak.uz` A | 132.243.242.210, **DNS only** | ✅ shunday qolsin |
| `api.boyterak.uz` A | 132.243.242.210, Proxied | ✅ |
| `boyterak.uz` A | 132.243.242.210, Proxied | vhost yo'q (catch-all), tegilmadi |

## 3. Sertifikatlar — ✅

| Host | Origin sertifikati | Muddati | Yangilanish |
|---|---|---|---|
| `app.boyterak.uz` | Let's Encrypt (YE1), CN=app.boyterak.uz — self-signed'dan almashtirildi | 2026-12-23 | `certbot renew --dry-run` ✅ |
| `payment.boyterak.uz` | Let's Encrypt | 2026-12-23 | webroot, avto |
| `api.boyterak.uz` | Let's Encrypt | 2026-12-23 | webroot, avto |

Webroot: `/var/www/boyterakpay-acme`. Public brauzer tekshiruvi qat'iy TLS bilan o'tdi (`ssl_verify=0`).

## 4. O'zgarishlar

**nginx** (`/etc/nginx/sites-available/`, nusxalari `DocsBoyTerakPay/deploy/nginx/`):
- `app.boyterak.uz.conf` — Mini App `/app/`, same-origin `/api/` proksi, `/pay`/`/payment` → payment hostiga 301,
  click va `/api/v1/internal/` 404.
- `payment.boyterak.uz.conf` — faqat payme, click prepare/complete, public status, qr, health, `/pay`,
  `/payment`, `/app/assets/`; qolgani 404. Mijoz IP = `$remote_addr` (DNS only).
- `api.boyterak.uz.conf` — `/api/` proksi, click va internal 404.
- Eski `boyterak.nyrosoft.uz.conf`, `click.nyrosoft.uz.conf` — **o'zgarmagan**.

**Backend `.env`** (faqat URL/host qatorlari):
- `DJANGO_ALLOWED_HOSTS` += `app.boyterak.uz,payment.boyterak.uz,api.boyterak.uz`
- `CORS_ALLOWED_ORIGINS` += `https://app.boyterak.uz,https://payment.boyterak.uz`
- `CSRF_TRUSTED_ORIGINS` += `https://app.boyterak.uz,https://payment.boyterak.uz,https://api.boyterak.uz`
- `PAYMENT_RETURN_URL=https://payment.boyterak.uz/payment/result`
- `QR_PUBLIC_BASE_URL=https://payment.boyterak.uz/pay`
- `TELEGRAM_MINI_APP_URL=https://app.boyterak.uz/app`

**Bot `.env`:** `TELEGRAM_MINI_APP_URL=https://app.boyterak.uz/app`.

Oxirida slash yo'q: bu koddagi formatga mos keladi. Bot `rstrip("/")` qilib, `/{route}` ni o'zi qo'shadi.
Backend ham `/collector/cash-confirmations/<id>` ni qo'shadi. Tekshirilgan natijalar:
- `https://app.boyterak.uz/app/seller`
- `https://app.boyterak.uz/app/seller/payments`
- `https://app.boyterak.uz/app/collector/cash-confirmations/<uuid>`

**Mini App bundle:** `VITE_API_BASE_URL=/api/v1` (nisbiy) → `index-CQ8ruOeH.js` / `index-BN_kull8.css`.
Candidate build o'zgarishsiz build bilan solishtirildi (JS matnidagi yagona farq API URL qatori), keyin
`mv -T --exchange` bilan atomik almashtirildi. Eski hashli aktivlar ham saqlab qolindi.

**Tegilmagan:** DB (qo'llanmagan migratsiya 0 ta, `makemigrations --check` → "No changes detected"),
`.py` kod, admin build/dist.

**Shablon/hujjatlar:** backend/bot/miniapp `.env.example`, `vite.config.ts` izohi.

## 5. Restartlar va smoke

**Restartdan oldin:** har bir servis oxirgi marta ishga tushgandan (07:36) beri faqat `.env` o'zgargan,
`.py`/requirements o'zgarmagan, ya'ni half-deploy xavfi yo'q. `manage.py check --deploy` → issue yo'q.

| Vaqt (UTC) | Servis | Natija |
|---|---|---|
| 07:57 | `boyterakpay-api` | 1-bosqich env (host/CORS/return/QR) → active, health 200 |
| 08:07 | `boyterakpay-api` | `TELEGRAM_MINI_APP_URL` → active, health 200 (1 s) |
| 08:07 | `boyterakpay-notification-worker` | active |
| 08:07 | `boyterakpay-bot` | active, "Bot ishga tushdi: @BoyterakPayBot", polling |

| Smoke | Natija |
|---|---|
| `https://app.boyterak.uz/app/` public, haqiqiy sertifikat (qat'iy TLS) | ✅ 200 |
| `app.` `/app/seller`, `/app/collector/cash-confirmations/<uuid>`, JS/CSS aktivlari | ✅ 200 |
| `app.` `/` → 302 `/app/`; `/pay/x` → 301 payment; internal/click → 404 | ✅ |
| Mini App ichida API (Chromium + Telegram stub): `POST https://app.boyterak.uz/api/v1/auth/telegram/miniapp/` same-origin → 401 "initData imzosi mos kelmadi" (soxta initData uchun kutilgan) | ✅ CORS xatosi 0 ta |
| Oddiy brauzerda `app.` → "Telegram orqali oching" ekrani, console xatosi yo'q | ✅ |
| `payment.` `/pay/<24 belgili soxta token>` → 200 sahifa, "QR yaroqsiz"; API `qr/<token>/` → JSON 404 | ✅ kutilgan |
| `payment.` `/payment/result?payment=<nol uuid>` → "To'lov topilmadi" (status API JSON 404) | ✅ kutilgan |
| Payme `{}` va soxta Basic auth → `-32504` (HTTP 200) — eski endpoint bilan **aynan bir xil** | ✅ |
| Click prepare / complete → `SIGN CHECK FAILED!` `error:-1` (HTTP 200) — `click.nyrosoft.uz` bilan **aynan bir xil** | ✅ |
| `https://api.boyterak.uz/api/v1/health/` · payment health · eski domen health | ✅ 200 |
| Eski domen `/app/`, admin `/` | ✅ 200 (orqaga moslik) |
| API/worker/bot loglari restartdan keyin: traceback/ERROR | ✅ yo'q |
| nginx access log 5xx (08:07 dan keyin, boyterak hostlari) | ✅ 0 ta |

**O'tmagan smoke yo'q.** Soxta token/ID bilan yuborilgan probe'lar `payment_webhook_event` jadvaliga
bir nechta "rejected" kuzatuv yozuvi qo'shgan bo'lishi mumkin. Ularning moliyaviy ta'siri yo'q.

## 6. Qolgan ishlar — EXTERNAL MANUAL ONLY

Bu kabinetlarda ochiq API yo'q (yoki server tomonidan xavfsiz avtomatlashtirib bo'lmaydi), ularni faqat egasi qo'lda o'zgartiradi:

1. **Payme Business kabinet** → veb-kassa → Endpoint URL:
   `https://payment.boyterak.uz/api/v1/payments/payme/`
2. **Click merchant kabinet** → servis sozlamalari:
   - Prepare URL: `https://payment.boyterak.uz/api/v1/payments/click/prepare/`
   - Complete URL: `https://payment.boyterak.uz/api/v1/payments/click/complete/`
   - Server IP o'zgarmagan (132.243.242.210), shuning uchun IP whitelist mos keladi.
3. **Telegram / BotFather** — **hozir hech narsa talab qilinmaydi.** Bot API orqali tekshirildi:
   - `getChatMenuButton` → `{"type":"commands"}`, `has_main_web_app=false`. Menyu tugmasi va Main Mini App
     sozlanmagan, BotFather'da eski URL saqlanmagan.
   - Mini App faqat bot yuboradigan inline WebApp tugmalari orqali ochiladi. Ular `.env` dan olinadi va yangilandi.
   - Agar keyinroq menyu tugmasi yoki Main Mini App qo'shilsa, URL `https://app.boyterak.uz/app/` bo'ladi.
   - Chatdagi eski xabarlardagi tugmalar eski URL bilan qoladi. Eski domen `/app/` ni berishda davom etgani uchun ular ishlayveradi.

**Provayderlar tasdiqlagandan keyin (ixtiyoriy, serverda):**
- Eski `boyterak.nyrosoft.uz/app/`, `/pay`, `/payment` va `click.nyrosoft.uz` → yangi domenlarga 301.
  Provayder kabinetlari yangilanmaguncha eski callback yo'llari **o'chirilmasin**.
- `config/settings/base.py` dagi `PAYMENT_RETURN_URL` default qiymati eski domenda. Env berilgani uchun
  amalda ishlatilmaydi. `.py` tahririni keyingi rejali deployda qilish kerak.
- `DocsBoyTerakPay/*` provayder hujjatlari va `deploy/scripts/external-monitor.py` default'lari yangi URL'larga o'tkazilsin.

## 7. Zaxira va rollback

Snapshot: `/var/backups/boyterakpay/domain-migration-20260924T0751Z/`
- `nginx-etc.tgz`, `backend.env` (asl), `backend.env.phase1`, `bot.env` (asl), `bot.env.phase1`
- `miniapp.env.production`, `miniapp-dist.tgz`, `app.boyterak.uz.conf.selfsigned`

Oldingi miniapp dist: `FrontBoyTerakPay/miniapp/dist.prev-domainmigr-20260924/`.

```bash
B=/var/backups/boyterakpay/domain-migration-20260924T0751Z
cd /root/MiniAppTelegram/BoyTerakProect/BoyTerakPay
# Mini App URL'ni eski domenga qaytarish (1-bosqich holati):
cp -a $B/backend.env.phase1 BackendBoyTerakPay/.env; cp -a $B/bot.env.phase1 BotBoyTerakPay/.env
systemctl restart boyterakpay-api boyterakpay-notification-worker boyterakpay-bot
# To'liq qaytarish: asl env + bundle + yangi vhostlarni o'chirish
cp -a $B/backend.env BackendBoyTerakPay/.env; cp -a $B/bot.env BotBoyTerakPay/.env
(cd FrontBoyTerakPay/miniapp && mv -T --exchange dist.prev-domainmigr-20260924 dist)
rm /etc/nginx/sites-enabled/{app,payment,api}.boyterak.uz.conf && nginx -t && systemctl reload nginx
systemctl restart boyterakpay-api boyterakpay-notification-worker boyterakpay-bot
```
