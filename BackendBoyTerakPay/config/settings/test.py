"""Test sozlamalari — tez va izolyatsiyalangan."""

from .base import *  # noqa: F401,F403

DEBUG = False
ALLOWED_HOSTS = ["testserver", "localhost"]

DATABASES["default"]["NAME"] = ":memory:"  # noqa: F405
DATABASES["default"]["TEST"] = {"NAME": ":memory:"}  # noqa: F405

# Testlarda keshni jarayon ichida saqlaymiz (migratsiya jadvali talab qilinmasin).
CACHES = {
    "default": {
        "BACKEND": "django.core.cache.backends.locmem.LocMemCache",
        "LOCATION": "boyterakpay-test",
    }
}

PASSWORD_HASHERS = ["django.contrib.auth.hashers.MD5PasswordHasher"]

# Testlar uchun barqaror soxta sirlar (hech qanday real sir emas).
SECRET_KEY = "test-secret-key-not-used-anywhere-else"
JWT_SIGNING_KEY = "test-jwt-signing-key-not-used-anywhere-else"
TELEGRAM_BOT_TOKEN = "123456:TEST-BOT-TOKEN-FOR-UNIT-TESTS-ONLY"
BOT_INTERNAL_API_TOKEN = "test-internal-bot-token"
TELEGRAM_MINI_APP_URL = "https://miniapp.test"
NOTIFICATIONS_TELEGRAM_ENABLED = True
NOTIFICATION_SEND_TIMEOUT_SECONDS = 1
NOTIFICATION_MAX_ATTEMPTS = 3
NOTIFICATION_RETRY_BASE_SECONDS = 1
NOTIFICATION_RETRY_MAX_SECONDS = 30
NOTIFICATION_STUCK_MINUTES = 1
NOTIFICATION_PENDING_ALERT_MINUTES = 1
NOTIFICATION_BATCH_SIZE = 10
NOTIFICATION_MAX_DELIVERY_AGE_HOURS = 24
OFFSITE_BACKUP_ENABLED = False
BACKUP_OFFSITE_ENCRYPTION = "age"
BACKUP_AGE_RECIPIENT = ""
BACKUP_AGE_BINARY = "age"

# Provider sozlamalari ham to'liq override qilinadi. `base.py` repository
# yonidagi `.env` ni o'qiydi; shu sabab faqat asosiy sirlarni almashtirish
# yetarli emas — developer yoki production `.env` dagi muhit/credential
# test natijasini o'zgartirmasligi kerak.
PAYME_ENABLED = True
PAYME_ENV = "test"
PAYME_MERCHANT_ID = "6100000000000000000000aa"
PAYME_MERCHANT_LOGIN = "Paycom"
PAYME_MERCHANT_KEY = ""
PAYME_TEST_KEY = "test-payme-key-not-a-real-secret"
PAYME_ACCOUNT_FIELD = "payment_id"
PAYME_CHECKOUT_LANG = "uz"
PAYME_IKPU_CODE = ""
PAYME_PACKAGE_CODE = ""
PAYME_VAT_PERCENT = 0
PAYME_FISCAL_TITLE = "Test rental service"
PAYME_FISCAL_UNITS = 0

CLICK_ENABLED = True
CLICK_ENV = "test"
CLICK_SERVICE_ID = "12345"
CLICK_MERCHANT_ID = "6789"
CLICK_MERCHANT_USER_ID = "111"
CLICK_SECRET_KEY = "test-click-secret-not-a-real-secret"

PAYMENT_RETURN_URL = "https://boyterak.test/payment/result"

LOGGING = {"version": 1, "disable_existing_loggers": True, "root": {"handlers": []}}

# Testlarda MOCK provayder yoqilgan — webhook zanjirini haqiqiy kod yo'li
# bilan sinash uchun. Productionda bu bayroq HECH QACHON yoqilmaydi.
PAYMENT_MOCK_PROVIDER_ENABLED = True
PAYMENT_WEBHOOK_SECRET = "test-webhook-secret"
QR_PUBLIC_BASE_URL = "https://boyterak.test/qr"
