<div align="center">

# BOYTERAK PAY

### Bozor ijarasi · Qarzdorlik · Naqd yig‘im · Moliyaviy audit

**Django API, Telegram bot, Mini App va alohida boshqaruv paneli**

![Django](https://img.shields.io/badge/Django-5.2-092E20?logo=django&logoColor=white)
![React](https://img.shields.io/badge/React-18-61DAFB?logo=react&logoColor=black)
![aiogram](https://img.shields.io/badge/aiogram-3.15-26A5E4?logo=telegram&logoColor=white)
![SQLite](https://img.shields.io/badge/SQLite-WAL-003B57?logo=sqlite&logoColor=white)
![TypeScript](https://img.shields.io/badge/TypeScript-3178C6?logo=typescript&logoColor=white)

[Mini App](https://app.boyterak.uz/app/) · [Marketing sayti](https://boyterak.uz) · [Dasturchi](https://t.me/ismoillooff)

</div>

---

## 📖 Loyiha haqida

BoyTerakPay bozor joylari, ijara shartnomalari, kunlik hisoblanmalar, to‘lovlar va kassaga topshirishni yagona tizimda boshqaradi. Sotuvchi, pattachi, kassir va boshqaruv xodimlari uchun alohida imkoniyatlar bor. Vakolat va moliyaviy qoidalar backendda tekshiriladi.

Repo dastur manbasini saqlaydi. Amaldagi ijara shartnomalari, telefonlar, to‘lovlar, foydalanuvchi bazasi va tarixiy import datasetlari kiritilmagan.

## 🧭 Mundarija

- [Imkoniyatlar](#-imkoniyatlar)
- [Arxitektura](#-arxitektura)
- [Tuzilma](#-tuzilma)
- [O‘rnatish](#-lokal-ornatish)
- [Muhit va rollar](#️-muhit-va-rollar)
- [Moliyaviy qoidalar](#-moliyaviy-qoidalar)
- [Deploy](#-production-deploy)
- [Testlar](#-testlar)
- [Hujjatlar va aloqa](#-hujjatlar-va-aloqa)

## ✨ Imkoniyatlar

| Qism | Vazifa |
|---|---|
| Tashkilot va bozor | Bozor, sektor, joy, ijarachi va shartnoma |
| Hisoblash | Kunlik ijara, qarzdorlik, taqsimlash va reconciliation |
| Sotuvchi | Qarz, hisoblanma, to‘lov va murojaatlar |
| Pattachi | Joylar, yig‘im, tashrif, muammo va kun yopish |
| Kassir | Naqd topshirish, kassa va kun yakuni |
| Admin | Foydalanuvchilar, rollar, moliya, QR, hisobot va audit |
| Integratsiyalar | Telegram kirishi, bildirishnoma navbati, Payme va Click adapterlari |

## 🏗 Arxitektura

```text
Telegram ──> aiogram bot ──> Django ichki API
    └─ Mini App ──HTTPS──> Nginx ──> Django / DRF ──> SQLite
Admin SPA ───────────────>   │             │
                            │             └─ notification outbox worker
                            └─ payment callback marshrutlari
```

SQLite WAL rejimida ishlatiladi. Bir vaqtda yozuvchi soni cheklangan; worker sonini oshirish o‘z-o‘zidan yozish o‘tkazuvchanligini oshirmaydi. Docker, Redis va Celery joriy arxitekturaning majburiy qismi emas.

## 📁 Tuzilma

```text
BackendBoyTerakPay/       Django + DRF, biznes qoidalar, migratsiyalar va testlar
BotBoyTerakPay/           aiogram polling boti
FrontBoyTerakPay/
  miniapp/               Sotuvchi, pattachi va kassir interfeysi
  admin/                 Boshqaruv paneli
DocsBoyTerakPay/          Arxitektura, ERD, rollar, deploy va to‘lov hujjatlari
```

## 🚀 Lokal o‘rnatish

Python 3.12+, Node.js 22 va npm kerak. Har bir komponent alohida terminalda ishlaydi.

### Backend

```bash
git clone https://github.com/ismoillooff/BoyTerakPay.git
cd BoyTerakPay/BackendBoyTerakPay
python3 -m venv venv
./venv/bin/pip install -r requirements/dev.txt
cp .env.example .env
# Lokal DEBUG va yangi maxfiy kalitlarni sozlang
./venv/bin/python manage.py migrate
./venv/bin/python manage.py createcachetable
./venv/bin/python manage.py createsuperuser
./venv/bin/python manage.py runserver 127.0.0.1:8102
```

Admin login identifikatori telefon raqamiga asoslangan. Haqiqiy admin paroli repoda saqlanmaydi.

### Telegram bot

```bash
cd BotBoyTerakPay
python3 -m venv venv
./venv/bin/pip install -r requirements.txt
cp .env.example .env
# BACKEND_INTERNAL_API_URL va backend bilan bir xil BOT_INTERNAL_API_TOKEN ni sozlang
./venv/bin/python -m bot.main
```

### Mini App va admin

```bash
cd FrontBoyTerakPay/miniapp
npm ci
cp .env.example .env
npm run dev

# Alohida terminal
cd FrontBoyTerakPay/admin
npm ci
cp .env.example .env
npm run dev
```

| Komponent | Lokal port | Production domen |
|---|---|---|
| API | `8102` | `api.boyterak.uz` |
| Mini App dev | `3120` | `app.boyterak.uz/app/` |
| Admin dev | `3121` | Deploymentdagi admin hosti |
| Callback | Nginx orqali | `payment.boyterak.uz` |

## ⚙️ Muhit va rollar

| Guruh | Muhim sozlamalar |
|---|---|
| Django | `DJANGO_ENV`, `DJANGO_DEBUG`, `DJANGO_SECRET_KEY`, `DJANGO_ALLOWED_HOSTS` |
| Baza | `SQLITE_PATH`, backup kataloglari va retention |
| Tokenlar | `JWT_SIGNING_KEY`, `BOT_INTERNAL_API_TOKEN` |
| Telegram | `TELEGRAM_BOT_TOKEN`, `TELEGRAM_MINI_APP_URL` |
| Frontend | `VITE_API_BASE_URL` |
| To‘lov | `PAYME_*`, `CLICK_*`, `PAYMENT_*` |
| Bildirishnoma | `NOTIFICATIONS_TELEGRAM_ENABLED`, navbat va retry sozlamalari |

Batafsil namunalar komponentlarning `.env.example` fayllarida. Production kalitlari uchun yangi qiymat yarating; frontend o‘zgaruvchilariga kalit qo‘ymang. Bir bot tokeni bilan bir vaqtning o‘zida ikkita polling jarayonini ishlatmang.

## 💳 Moliyaviy qoidalar

- Pul butun son, tiyinda saqlanadi; moliyaviy hisobda float ishlatilmaydi.
- Qarzdorlik va pattachi qoldig‘i tegishli yozuvlardan hisoblanadi.
- Online to‘lov provayder webhook’i bilan tekshiriladi.
- Takroriy moliyaviy so‘rovlar idempotency qoidalariga bo‘ysunadi.
- Tasdiqlangan operatsiyalar uchun audit va reversal/adjustment oqimlari mavjud.
- Telegram `initData`, muddati va foydalanuvchi vakolati serverda tekshiriladi.

Haqiqiy to‘lov sozlamalarini sinash uchun avval provayder sandbox muhitidan foydalaning. Repo joylanganining o‘zi merchant hisoblari ulanganini bildirmaydi.

## 🌍 Production deploy

Frontendlarda `npm ci && npm run build`, backendda `requirements/base.txt` ishlatiladi. `DJANGO_SETTINGS_MODULE=config.settings.prod` va `.env` production muhitga mos bo‘lishi kerak.

Amaldagi yangi serverda quyidagi servislar bor:

```text
hostman-boyterakpay-api.service
hostman-boyterakpay-bot.service
hostman-boyterakpay-notification-worker.service
```

Backup, billing, reconciliation va provider reconciliation timerlari ham alohida. Nginx/systemd namunalari [deploy hujjatlarida](DocsBoyTerakPay/deploy/README.md). Yangi serverda katalog, port, backup manzili, DNS va TLS qiymatlarini moslang.

## 🧪 Testlar

```bash
cd BackendBoyTerakPay
./venv/bin/python -m pytest -q

cd ../FrontBoyTerakPay/miniapp
npm run typecheck
npm test
npm run build

cd ../admin
npm run typecheck
npm test
npm run build
```

Brauzer testlari uchun `npm run e2e` va Playwright brauzerlari kerak. Barcha testlar uchun alohida test baza va test tokenlardan foydalaning.

## 📚 Hujjatlar va aloqa

- [Arxitektura](DocsBoyTerakPay/01-architecture.md)
- [Ma’lumotlar modeli](DocsBoyTerakPay/02-erd.md)
- [Rollar va ruxsatlar](DocsBoyTerakPay/04-roles-permissions.md)
- [Moliyaviy invariantlar](DocsBoyTerakPay/05-financial-invariants.md)
- [Environment](DocsBoyTerakPay/07-environment.md)
- [Backup va tiklash](DocsBoyTerakPay/backup-restore.md)

**Hayotbek Ismoilov — Ismoillooff** · [Portfolio](https://ismoillooff.uz/uz) · [Telegram](https://t.me/ismoillooff) · [GitHub](https://github.com/ismoillooff)

Brend va loyiha materiallari tegishli egalariga tegishli. Koddan boshqa loyihalarda foydalanish shartlarini muallif bilan kelishing.
