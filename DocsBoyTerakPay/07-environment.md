# Environment o'zgaruvchilari

Hech qanday real sir bu faylda yoki `.env.example` da saqlanmaydi.

## Backend — `BackendBoyTerakPay/.env`

| O'zgaruvchi | Majburiy | Izoh |
|---|---|---|
| `DJANGO_ENV` | — | `development` / `production` |
| `DJANGO_DEBUG` | — | productionda `0` |
| `DJANGO_SECRET_KEY` | **prod: ha** | |
| `DJANGO_ALLOWED_HOSTS` | **prod: ha** | vergul bilan |
| `SQLITE_PATH` | — | sukut: `db.sqlite3` |
| `JWT_SIGNING_KEY` | **prod: ha** | `DJANGO_SECRET_KEY` dan **alohida** |
| `JWT_MINIAPP_ACCESS_TTL_SECONDS` | — | sukut 3600 |
| `JWT_ADMIN_ACCESS_TTL_SECONDS` | — | sukut 1800 |
| `TELEGRAM_BOT_TOKEN` | **prod: ha** | initData imzosini tekshirish uchun |
| `TELEGRAM_BOT_USERNAME` | — | |
| `TELEGRAM_MINI_APP_URL` | **prod: ha** | **HTTPS majburiy** |
| `TELEGRAM_INIT_DATA_MAX_AGE_SECONDS` | — | sukut 300 |
| `BOT_INTERNAL_API_TOKEN` | **prod: ha** | bot ↔ backend servis tokeni |
| `CORS_ALLOWED_ORIGINS` | **prod: ha** | Mini App va Admin manzillari |
| `CLICK_*` / `PAYME_*` | ⏳ | PHASE 12 |
| `SENTRY_DSN` | — | ixtiyoriy |

`config/settings/prod.py` ishga tushishda majburiy qiymatlarni tekshiradi va
`change-me` / `dev-only` qoldiqlarini **rad etadi** (fail-fast).

## Bot — `BotBoyTerakPay/.env`

| O'zgaruvchi | Majburiy | Izoh |
|---|---|---|
| `TELEGRAM_BOT_TOKEN` | **ha** | `SecretStr` sifatida yuklanadi |
| `TELEGRAM_BOT_USERNAME` | — | |
| `BACKEND_INTERNAL_API_URL` | **ha** | `http://127.0.0.1:8002/api/v1/internal/bot` |
| `BOT_INTERNAL_API_TOKEN` | **ha** | backenddagi qiymat bilan **bir xil** |
| `TELEGRAM_MINI_APP_URL` | — | HTTPS bo'lmasa WebApp tugmasi yuborilmaydi |
| `BOT_MODE` | — | `polling` (prod uchun `webhook` — PHASE 18) |
| `BOT_START_RATE_LIMIT` | — | sukut 1.5s |
| `BOT_CONTACT_RATE_LIMIT` | — | sukut 3.0s |

## Frontend — `FrontBoyTerakPay/*/.env`

| O'zgaruvchi | Izoh |
|---|---|
| `VITE_API_BASE_URL` | Backend API manzili |

> ⚠️ `VITE_` prefiksli qiymatlar **brauzer bundle'iga tushadi**. Bot tokeni,
> JWT kaliti yoki provayder siri bu yerga hech qachon yozilmaydi.

## Sirlarni almashtirish (rotation)

**Bot tokeni:** BotFather → `/revoke` → yangi token ikkala `.env` ga →
backend va botni qayta ishga tushirish. Kodga tegilmaydi.

**`JWT_SIGNING_KEY`:** almashtirilganda barcha joriy sessiyalar bekor bo'ladi.
Mini App foydalanuvchilari uchun bu sezilmaydi — ular `initData` orqali
avtomatik qayta kiradi.
