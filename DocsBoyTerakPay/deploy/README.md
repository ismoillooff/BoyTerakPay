# Deploy holati

## Manzillar

| Manzil | Nima | Holat |
|---|---|---|
| `https://boyterak.nyrosoft.uz/` | **Admin paneli** | ✅ jonli |
| `https://boyterak.nyrosoft.uz/login` | Admin kirish | ✅ jonli |
| `https://boyterak.nyrosoft.uz/app/` | Telegram Mini App | ✅ jonli |
| `https://boyterak.nyrosoft.uz/django-admin/` | Django admin | ✅ jonli |
| `https://boyterak.nyrosoft.uz/api/v1/` | Backend API | ✅ jonli |
| `https://boyterak.nyrosoft.uz/api/v1/payments/payme/` | Payme callback | ✅ jonli |
| `https://click.nyrosoft.uz/api/v1/payments/click/prepare/` | Click Prepare | ✅ jonli |
| `https://click.nyrosoft.uz/api/v1/payments/click/complete/` | Click Complete | ✅ jonli |

## Domen arxitekturasi

Frontend, Mini App, admin panel, odatiy API va Payme callback
`boyterak.nyrosoft.uz` hostida. Click whitelist talabi sabab uning faqat
Prepare/Complete callbacklari `click.nyrosoft.uz` vhostiga ajratilgan.
Click vhostidagi boshqa yo‘llar 404 qaytaradi.

Origin uchun alohida Let’s Encrypt sertifikati mavjud:

```text
subject=CN = boyterak.nyrosoft.uz
notAfter=Dec 11 2026 GMT

subject=CN = click.nyrosoft.uz
notAfter=Dec 11 2026 GMT
```

## Deploy tartibi

Frontend va backend ALOHIDA deploy bo'ladi va ular bir-birini kutmaydi —
shuning uchun tartib muhim:

```bash
cd /root/MiniAppTelegram/BoyTerakProect/BoyTerakPay

# 1. Backend: migratsiya AVVAL (yangi kod eski sxemada ishlamaydi)
cd BackendBoyTerakPay
DJANGO_SETTINGS_MODULE=config.settings.prod ./venv/bin/python \
  manage.py backup_database
DJANGO_SETTINGS_MODULE=config.settings.prod ./venv/bin/python manage.py migrate
DJANGO_SETTINGS_MODULE=config.settings.prod ./venv/bin/python manage.py check
systemctl restart boyterakpay-api          # ← eng ko'p unutiladigan qadam

# 2. Frontend: nginx `dist/` ni TO'G'RIDAN-TO'G'RI beradi, ya'ni build = deploy
cd ../FrontBoyTerakPay/miniapp && npm run build   # .env.production dan API URL

# 3. Tekshiruv
curl -s -o /dev/null -w "%{http_code}\n" https://boyterak.nyrosoft.uz/api/v1/health/
curl -s https://boyterak.nyrosoft.uz/app/ | grep -o 'index-[A-Za-z0-9_-]*\.js'
```

Bot faqat `BotBoyTerakPay/` o'zgarganda qayta ishga tushiriladi:
`systemctl restart boyterakpay-bot`.

## Ishlayotgan xizmatlar

```bash
systemctl status boyterakpay-api        # gunicorn, 3 ishchi, 127.0.0.1:8002
systemctl status boyterakpay-bot        # aiogram polling
systemctl list-timers 'boyterakpay-*'   # billing, reconcile va backup
```

## Boshlang'ich administrator

```bash
cd BackendBoyTerakPay
# INITIAL_ADMIN_LOGIN va INITIAL_ADMIN_PASSWORD .env da
./venv/bin/python manage.py create_initial_admin
./venv/bin/python manage.py create_initial_admin --reset-password  # parolni yangilash
```

Buyruq idempotent: admin mavjud bo'lsa dublikat yaratmaydi va parolni
`--reset-password` siz **o'zgartirmaydi**.

## Sertifikatlar

| Domen | Amal qiladi |
|---|---|
| `boyterak.nyrosoft.uz` | 2026-12-11 |
| `click.nyrosoft.uz` | 2026-12-11 |

`certbot.timer` faol. ACME webroot: `/var/www/boyterakpay-acme`;
`/.well-known/acme-challenge/` shu yerdan beriladi.

## Deploy tuzoqlari — hammasi jonli tekshirilgan

**1. `SECURE_REDIRECT_EXEMPT` majburiy.** Bot backendga loopback HTTP orqali
murojaat qiladi. `SECURE_SSL_REDIRECT` uni https ga burib yuboradi,
gunicorn esa HTTPS bermaydi — `/start` oqimi butunlay o'ladi.

**2. nginx `add_header` meros qoldirmaydi.** Location o'z `add_header` iga
ega bo'lsa, server darajasidagilar o'sha blok uchun bekor bo'ladi. Shuning
uchun `snippets/boyterakpay-security-headers.conf` har bir blokka
`include` qilinadi.

**3. Server darajasidagi `add_header` proksi javoblarga ham tushadi** va
Django o'z sarlavhalarini qo'ygani uchun dublikat chiqadi. Statik bloklarni
nginx, API'ni Django boshqaradi.

**4. Kod o'zgargach `systemctl restart boyterakpay-api` SHART** — gunicorn
eski kodni xotirada ushlab turadi va yangi marshrutlar 404 beradi.

> **Jonli hodisa (2026-08-31).** Mini App yangi versiyaga yangilandi,
> backend esa qayta ishga tushirilmadi. Natija: `/api/v1/health/` 200
> qaytardi (eski marshrut), `/api/v1/collector/*` va `/api/v1/seller/*`
> esa **HTML 404** — Django'ning oddiy xato sahifasi, JSON konvertisiz.
> Foydalanuvchi «Ma'lumotni yuklab bo'lmadi. Xatolik yuz berdi» ekranini
> ko'rdi va sababni aniqlab bo'lmadi.
>
> **Tashxis buyrug'i** — deploydan keyin HAR DOIM ishlating:
>
> ```bash
> for p in collector/me/ seller/me/ cashier/me/; do
>   curl -s -o /dev/null -w "$p %{http_code} %{content_type}\n" \
>     https://boyterak.nyrosoft.uz/api/v1/$p
> done
> # Kutilgan: 401 application/json  (tokensiz)
> # 404 text/html  →  gunicorn eski kodda, restart kerak
> ```
>
> **Mijoz tomonida tuzatildi:** konvertsiz javob endi HTTP holatidan aniq
> sabab chiqaradi va ekranda `endpoint_not_found · HTTP 404` ko'rinadi
> (`shared/api/client.ts`). Ekran rasmining o'zi muammoni aniqlaydi.

**5. Cloudflare bot himoyasi** standart `python-urllib` User-Agent ini
**error 1010** bilan bloklaydi. API skriptlarida aniq User-Agent bering.

**6. `X-Frame-Options`:** admin panelda `DENY`, Mini App'da **YO'Q**
(Telegram uni iframe ichida ochadi).
