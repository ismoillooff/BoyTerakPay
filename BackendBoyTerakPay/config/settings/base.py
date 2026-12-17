"""
BoyTerakPay — umumiy Django sozlamalari.

Muhit qarorlari (ADR-0001..0004 ga qarang):
  * Ma'lumotlar bazasi : SQLite (WAL + IMMEDIATE tranzaksiya rejimi)
  * Kesh / throttling  : Django DatabaseCache (Redis ishlatilmaydi)
  * Fon vazifalari     : idempotent management buyruqlari (Celery ishlatilmaydi)
  * Pul                : butun son, tiyin (1 UZS = 100 tiyin) — float YO'Q
"""

from pathlib import Path

import environ

BASE_DIR = Path(__file__).resolve().parent.parent.parent

env = environ.Env()
environ.Env.read_env(BASE_DIR / ".env")

# ---------------------------------------------------------------- yadro
SECRET_KEY = env("DJANGO_SECRET_KEY")
DEBUG = env.bool("DJANGO_DEBUG", default=False)
ALLOWED_HOSTS = env.list("DJANGO_ALLOWED_HOSTS", default=[])

# ---------------------------------------------------------------- ilovalar
DJANGO_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
]

THIRD_PARTY_APPS = [
    "rest_framework",
    "corsheaders",
    "django_filters",
]

# Domen modullari. Tartib migratsiya bog'liqliklarini aks ettiradi:
# identity -> tuzilma -> ijara -> pul -> ko'ndalang kesim.
LOCAL_APPS = [
    "apps.audit",
    "apps.users",
    "apps.roles",
    "apps.markets",
    "apps.sectors",
    "apps.shops",
    "apps.tenants",
    "apps.contracts",
    "apps.billing",
    "apps.payments",
    "apps.collectors",
    "apps.cash",
    "apps.cashbox",
    "apps.qr_payments",
    "apps.notifications",
    "apps.support",
    "apps.reports",
]

INSTALLED_APPS = DJANGO_APPS + THIRD_PARTY_APPS + LOCAL_APPS

# ---------------------------------------------------------------- middleware
MIDDLEWARE = [
    "core.middleware.RequestIDMiddleware",
    "corsheaders.middleware.CorsMiddleware",
    "django.middleware.security.SecurityMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

ROOT_URLCONF = "config.urls"
WSGI_APPLICATION = "config.wsgi.application"
ASGI_APPLICATION = "config.asgi.application"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [BASE_DIR / "templates"],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
            ],
        },
    },
]

# ---------------------------------------------------------------- baza
# SQLite bitta yozuvchiga ruxsat beradi. Moliyaviy to'g'rilik uchun:
#   journal_mode=WAL   -> o'qish yozishni bloklamaydi
#   busy_timeout       -> "database is locked" o'rniga kutish
#   foreign_keys=ON    -> FK majburlanadi (SQLite'da sukut bo'yicha o'chiq)
#   transaction_mode=IMMEDIATE -> atomic blok darhol yozuv qulfini oladi,
#       ya'ni yo'qolgan yangilanish (lost update) yuz bermaydi. Bu SQLite'da
#       SELECT ... FOR UPDATE ning YO'Qligini qoplaydi (u yerda no-op).
DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.sqlite3",
        "NAME": BASE_DIR / env("SQLITE_PATH", default="db.sqlite3"),
        "ATOMIC_REQUESTS": False,
        "OPTIONS": {
            "init_command": (
                "PRAGMA journal_mode=WAL;"
                "PRAGMA synchronous=NORMAL;"
                "PRAGMA busy_timeout=15000;"
                "PRAGMA foreign_keys=ON;"
                "PRAGMA temp_store=MEMORY;"
            ),
            "transaction_mode": "IMMEDIATE",
        },
    }
}

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"
AUTH_USER_MODEL = "users.User"

# ---------------------------------------------------------------- kesh
# Redis yo'q. DatabaseCache jarayonlar aro (web + bot + worker) bo'lishiladi,
# LocMemCache esa bo'lishilmaydi — throttling va replay himoyasi uchun muhim.
CACHES = {
    "default": {
        "BACKEND": "django.core.cache.backends.db.DatabaseCache",
        "LOCATION": "boyterakpay_cache",
        "TIMEOUT": 300,
        "OPTIONS": {"MAX_ENTRIES": 50_000, "CULL_FREQUENCY": 3},
    }
}

# ---------------------------------------------------------------- parol
AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator",
     "OPTIONS": {"min_length": 10}},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]

PASSWORD_HASHERS = [
    "django.contrib.auth.hashers.Argon2PasswordHasher",
    "django.contrib.auth.hashers.PBKDF2PasswordHasher",
]

# ---------------------------------------------------------------- til / vaqt
LANGUAGE_CODE = "uz"
TIME_ZONE = "Asia/Tashkent"
USE_I18N = True
USE_TZ = True

STATIC_URL = "static/"
STATIC_ROOT = BASE_DIR / "staticfiles"
MEDIA_URL = "media/"
MEDIA_ROOT = BASE_DIR / "media"

# ---------------------------------------------------------------- DRF
REST_FRAMEWORK = {
    "DEFAULT_AUTHENTICATION_CLASSES": (
        "core.authentication.MiniAppJWTAuthentication",
        "core.authentication.AdminJWTAuthentication",
        "core.authentication.BotDelegatedJWTAuthentication",
    ),
    "DEFAULT_PERMISSION_CLASSES": ("rest_framework.permissions.IsAuthenticated",),
    "DEFAULT_FILTER_BACKENDS": ("django_filters.rest_framework.DjangoFilterBackend",),
    "DEFAULT_PAGINATION_CLASS": "core.pagination.DefaultPagination",
    "PAGE_SIZE": 25,
    "EXCEPTION_HANDLER": "core.errors.api_exception_handler",
    "DEFAULT_THROTTLE_CLASSES": (
        "rest_framework.throttling.ScopedRateThrottle",
    ),
    "DEFAULT_THROTTLE_RATES": {
        "miniapp_auth": "20/min",
        "admin_login": "10/min",
        "payment_write": "30/min",
        "support_write": "12/min",
        # Natija sahifasi tasdiq kutganda 2 soniyada bir so'raydi — bir
        # daqiqada 30 ta. Yozuv limiti bilan bir xil chelakka solinsa
        # oxirgi so'rovlar 429 olardi. Bu faqat o'qish.
        # DIQQAT: provayder callbacklari (Payme/Click) UMUMAN
        # throttle qilinmaydi — sabablari apps/payments/api_providers.py da.
        "payment_status": "120/min",
        "bot_internal": "600/min",
        # Bot 2.0: har callback'da session — Telegram foydalanuvchisi bo'yicha.
        "bot_session": "120/min",
    },
    "UNAUTHENTICATED_USER": None,
}

# ---------------------------------------------------------------- JWT
# Ikki alohida auditoriya: Mini App (Telegram) va Admin (parol).
# Bir auditoriya tokeni ikkinchisida ishlamaydi — core/authentication.py ga qarang.
JWT_SIGNING_KEY = env("JWT_SIGNING_KEY")
JWT_ALGORITHM = "HS256"
JWT_MINIAPP_ACCESS_TTL_SECONDS = env.int("JWT_MINIAPP_ACCESS_TTL_SECONDS", default=3600)
JWT_ADMIN_ACCESS_TTL_SECONDS = env.int("JWT_ADMIN_ACCESS_TTL_SECONDS", default=1800)
JWT_ADMIN_REFRESH_TTL_SECONDS = env.int("JWT_ADMIN_REFRESH_TTL_SECONDS", default=86400)
# Bot 2.0: bot foydalanuvchi nomidan ishlatadigan token. Bot uni HAR callbackda
# yangidan oladi (identity + holat + rol qayta tekshiruvi), shuning uchun qisqa.
JWT_BOT_ACCESS_TTL_SECONDS = env.int("JWT_BOT_ACCESS_TTL_SECONDS", default=300)

# ---------------------------------------------------------------- Telegram
TELEGRAM_BOT_TOKEN = env("TELEGRAM_BOT_TOKEN", default="")
TELEGRAM_BOT_USERNAME = env("TELEGRAM_BOT_USERNAME", default="")
TELEGRAM_MINI_APP_URL = env("TELEGRAM_MINI_APP_URL", default="")
TELEGRAM_INIT_DATA_MAX_AGE_SECONDS = env.int(
    "TELEGRAM_INIT_DATA_MAX_AGE_SECONDS", default=300
)
BOT_INTERNAL_API_TOKEN = env("BOT_INTERNAL_API_TOKEN", default="")

# ---------------------------------------------------------------- boshlang'ich admin
# `create_initial_admin` buyrug'i uchun. Parol MANBA KODIDA saqlanmaydi.
INITIAL_ADMIN_LOGIN = env("INITIAL_ADMIN_LOGIN", default="")
INITIAL_ADMIN_PASSWORD = env("INITIAL_ADMIN_PASSWORD", default="")
INITIAL_ADMIN_FULL_NAME = env("INITIAL_ADMIN_FULL_NAME", default="Administrator")
INITIAL_ADMIN_EMAIL = env("INITIAL_ADMIN_EMAIL", default="")

# ---------------------------------------------------------------- pul
CURRENCY_CODE = "UZS"
CURRENCY_MINOR_UNITS = 100  # 1 UZS = 100 tiyin

# ---------------------------------------------------------------- billing
# Biznes mintaqasi — billing_date shu mintaqadagi kalendar kunidir.
# core/dates.py: business_today() yagona manba.
BILLING_TIMEZONE = TIME_ZONE

# To'lov taqsimoti manbai. Billing moduli to'lovlar haqida hech narsa
# bilmaydi — u faqat shu interfeys orqali «qancha to'langan?» deb so'raydi.
# Bo'sh qiymat NullAllocationSource ni beradi (hech narsa to'lanmagan).
BILLING_ALLOCATION_SOURCE = env(
    "BILLING_ALLOCATION_SOURCE",
    default="apps.payments.allocation.PaymentAllocationSource",
)

# ---------------------------------------------------------------- QR / to'lov
# QR sessiyasi ochiladigan public URL asosi. QR ichida FAQAT token bo'ladi.
QR_PUBLIC_BASE_URL = env("QR_PUBLIC_BASE_URL", default="")

# Provayder webhook imzosi uchun umumiy sir. Bo'sh bo'lsa webhook YOPIQ —
# tasodifan ochiq qolishidan ko'ra ishlamagani xavfsizroq.
PAYMENT_WEBHOOK_SECRET = env("PAYMENT_WEBHOOK_SECRET", default="")

# MOCK provayderi — faqat dev/test uchun. Productionda HECH QACHON yoqilmaydi:
# u haqiqiy pul kelmasdan to'lovni tasdiqlash imkonini berardi.
PAYMENT_MOCK_PROVIDER_ENABLED = env.bool("PAYMENT_MOCK_PROVIDER_ENABLED", default=False)

# ---------------------------------------------------------------- Payme
# Merchant API (JSON-RPC). Sirlar FAQAT shu yerda — frontendga hech qachon
# yuborilmaydi. To'liq tavsif: DocsBoyTerakPay/payme-integration.md
PAYME_ENABLED = env.bool("PAYME_ENABLED", default=False)
PAYME_ENV = env("PAYME_ENV", default="test")  # test | production
PAYME_MERCHANT_ID = env("PAYME_MERCHANT_ID", default="")
PAYME_MERCHANT_KEY = env("PAYME_MERCHANT_KEY", default="")   # production kaliti
PAYME_TEST_KEY = env("PAYME_TEST_KEY", default="")           # песочница kaliti
# Basic auth'ning login qismi. Payme uni doim "Paycom" deb yuboradi, lekin
# qiymat sozlanadigan qilib qoldirildi — kabinet sozlamasi o'zgarsa kod
# o'zgartirilmasin.
PAYME_MERCHANT_LOGIN = env("PAYME_MERCHANT_LOGIN", default="Paycom")
# Kassa sozlamalaridagi `account` maydoni nomi. Qiymat sifatida
# Payment.public_id ishlatiladi — telefon yoki user ID EMAS (enumeration).
PAYME_ACCOUNT_FIELD = env("PAYME_ACCOUNT_FIELD", default="payment_id")
PAYME_CHECKOUT_LANG = env("PAYME_CHECKOUT_LANG", default="uz")
# Tasdiqlangan tranzaksiyani bekor qilishga ruxsat. Ijara xizmati
# qaytarilishi mumkin, shuning uchun sukut bo'yicha YOQILGAN. O'chirilsa
# CancelTransaction state=2 uchun -31007 qaytaradi.
PAYME_ALLOW_CANCEL_AFTER_PERFORM = env.bool(
    "PAYME_ALLOW_CANCEL_AFTER_PERFORM", default=True
)
# Payme tranzaksiyani 12 soatdan keyin taymaut bo'yicha bekor qiladi.
PAYME_TRANSACTION_TIMEOUT_MS = 43_200_000

# ---- Fiskalizatsiya (soliq cheki) ----
# Payme chekni soliqda ro'yxatdan o'tkazishi uchun `CheckPerformTransaction`
# javobida `detail` qaytariladi. Ichidagi IKPU va paket kodi SOLIQ
# MA'LUMOTI — ular kodga yozilmaydi, chunki tashkilotning ro'yxatdan
# o'tgan faoliyatiga bog'liq va noto'g'risi jarima keltiradi.
#
# IKPU bo'sh bo'lsa `detail` UMUMAN yuborilmaydi — ya'ni sozlanmaguncha
# hozirgi xatti-harakat o'zgarmaydi.
#
# DIQQAT: koddan tashqari my.soliq.uz da Payme (STIR 302050181)
# komissioner sifatida ro'yxatdan o'tkazilishi ham SHART.
PAYME_IKPU_CODE = env("PAYME_IKPU_CODE", default="")
PAYME_PACKAGE_CODE = env("PAYME_PACKAGE_CODE", default="")
PAYME_VAT_PERCENT = env.int("PAYME_VAT_PERCENT", default=0)
PAYME_FISCAL_TITLE = env(
    "PAYME_FISCAL_TITLE", default="Bozor savdo joyi ijarasi"
)
# O'lchov birligi kodi (ixtiyoriy). Bo'sh bo'lsa yuborilmaydi.
PAYME_FISCAL_UNITS = env.int("PAYME_FISCAL_UNITS", default=0)

# ---------------------------------------------------------------- Click
# SHOP API (Prepare/Complete). To'liq tavsif:
# DocsBoyTerakPay/click-integration.md
CLICK_ENABLED = env.bool("CLICK_ENABLED", default=False)
CLICK_ENV = env("CLICK_ENV", default="test")  # test | production
CLICK_SERVICE_ID = env("CLICK_SERVICE_ID", default="")
CLICK_MERCHANT_ID = env("CLICK_MERCHANT_ID", default="")
CLICK_SECRET_KEY = env("CLICK_SECRET_KEY", default="")
CLICK_MERCHANT_USER_ID = env("CLICK_MERCHANT_USER_ID", default="")

# ---------------------------------------------------------------- backup
# SQLite snapshotlar repository tashqarisida saqlanadi. Bo'sh BACKUP_DIR
# backup commandini fail-fast qiladi; production operatori aniq manzil
# berishi shart. OFFSITE_DIR mount qilingan/remote-synced katalog bo'lishi
# mumkin, lekin credential va transportni ilova boshqarmaydi.
BACKUP_DIR = env("BACKUP_DIR", default="")
BACKUP_RETENTION_DAYS = env.int("BACKUP_RETENTION_DAYS", default=30)
BACKUP_OFFSITE_DIR = env("BACKUP_OFFSITE_DIR", default="")
BACKUP_MAX_AGE_HOURS = env.int("BACKUP_MAX_AGE_HOURS", default=36)
OFFSITE_BACKUP_ENABLED = env.bool("OFFSITE_BACKUP_ENABLED", default=False)
BACKUP_OFFSITE_ENCRYPTION = env("BACKUP_OFFSITE_ENCRYPTION", default="age")
BACKUP_AGE_RECIPIENT = env("BACKUP_AGE_RECIPIENT", default="")
BACKUP_AGE_BINARY = env("BACKUP_AGE_BINARY", default="age")

# ---------------------------------------------------------------- notifications
# Biznes tranzaksiyasi faqat outbox yozuvini yaratadi. Alohida worker Telegram
# API'ga yuboradi; token URL yoki loglarga hech qachon chiqarilmaydi.
NOTIFICATIONS_TELEGRAM_ENABLED = env.bool(
    "NOTIFICATIONS_TELEGRAM_ENABLED", default=False
)
NOTIFICATION_SEND_TIMEOUT_SECONDS = env.int(
    "NOTIFICATION_SEND_TIMEOUT_SECONDS", default=10
)
NOTIFICATION_MAX_ATTEMPTS = env.int("NOTIFICATION_MAX_ATTEMPTS", default=6)
NOTIFICATION_RETRY_BASE_SECONDS = env.int(
    "NOTIFICATION_RETRY_BASE_SECONDS", default=30
)
NOTIFICATION_RETRY_MAX_SECONDS = env.int(
    "NOTIFICATION_RETRY_MAX_SECONDS", default=3600
)
NOTIFICATION_STUCK_MINUTES = env.int("NOTIFICATION_STUCK_MINUTES", default=10)
NOTIFICATION_PENDING_ALERT_MINUTES = env.int(
    "NOTIFICATION_PENDING_ALERT_MINUTES", default=10
)
NOTIFICATION_BATCH_SIZE = env.int("NOTIFICATION_BATCH_SIZE", default=50)
NOTIFICATION_MAX_DELIVERY_AGE_HOURS = env.int(
    "NOTIFICATION_MAX_DELIVERY_AGE_HOURS", default=24
)

# Ko'rsatish uchun versiya (masalan git commit). Deploy skripti o'rnatadi.
APP_VERSION = env("APP_VERSION", default="")

# ---------------------------------------------------------------- operations monitoring
DISK_WARNING_PERCENT = env.int("DISK_WARNING_PERCENT", default=85)
DISK_CRITICAL_PERCENT = env.int("DISK_CRITICAL_PERCENT", default=95)

# ---------------------------------------------------------------- to'lov UX
# Provayderdan qaytish sahifasi. Bu sahifa STATUS MANBAI EMAS — u statusni
# backenddan so'raydi (F-9).
PAYMENT_RETURN_URL = env(
    "PAYMENT_RETURN_URL", default="https://boyterak.nyrosoft.uz/payment/result"
)
# Sotuvchi o'zi kiritadigan summa chegaralari (tiyin).
PAYMENT_MIN_AMOUNT_TIYIN = env.int("PAYMENT_MIN_AMOUNT_TIYIN", default=100_000)
PAYMENT_MAX_AMOUNT_TIYIN = env.int("PAYMENT_MAX_AMOUNT_TIYIN", default=5_000_000_00)
# Online to'lov sessiyasining amal qilish muddati (soniya).
PAYMENT_SESSION_TTL_SECONDS = env.int("PAYMENT_SESSION_TTL_SECONDS", default=600)
# Salomatlik ko'rsatkichi: shu daqiqadan uzoq PENDING turgan to'lov
# «osilib qolgan» deb belgilanadi.
PAYMENT_PENDING_ALERT_MINUTES = env.int("PAYMENT_PENDING_ALERT_MINUTES", default=30)

# Rutin o'tkazishlarni auditga yozish. Sukut bo'yicha O'CHIQ: tugagan
# shartnoma har kuni bir qator yozsa, jurnal ma'nosiz yozuvlar bilan to'lib
# haqiqiy hodisalarni ko'mib yuboradi. To'liq taqsimot BillingRun'da.
BILLING_AUDIT_SKIPS = env.bool("BILLING_AUDIT_SKIPS", default=False)

# ---------------------------------------------------------------- CORS
CORS_ALLOWED_ORIGINS = env.list("CORS_ALLOWED_ORIGINS", default=[])
CORS_ALLOW_CREDENTIALS = False

# ---------------------------------------------------------------- log
LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "filters": {
        "request_id": {"()": "core.logging.RequestIDFilter"},
    },
    "formatters": {
        "json": {"()": "core.logging.JsonFormatter"},
    },
    "handlers": {
        "console": {
            "class": "logging.StreamHandler",
            "formatter": "json",
            "filters": ["request_id"],
        },
    },
    "root": {"handlers": ["console"], "level": "INFO"},
    "loggers": {
        "django.db.backends": {"level": "WARNING", "propagate": True},
        # httpx includes the full request URL in its INFO request log. The
        # Telegram Bot API URL contains the bot token, so transport request
        # logging must stay disabled in every Django process (API and worker).
        "httpx": {"level": "WARNING", "propagate": True},
        "httpcore": {"level": "WARNING", "propagate": True},
        "boyterakpay": {"level": "INFO", "propagate": True},
    },
}
