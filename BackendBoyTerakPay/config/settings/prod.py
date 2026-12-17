"""
Production sozlamalari.

Fail-fast: majburiy sirlar yo'q bo'lsa jarayon KO'TARILMAYDI. Sir yo'qligini
ishga tushgandan keyin bilish — moliyaviy tizimda qabul qilinmas holat.
"""

from django.core.exceptions import ImproperlyConfigured

from .base import *  # noqa: F401,F403
from .base import env

DEBUG = False
ALLOWED_HOSTS = env.list("DJANGO_ALLOWED_HOSTS")

_REQUIRED = (
    "DJANGO_SECRET_KEY",
    "JWT_SIGNING_KEY",
    "TELEGRAM_BOT_TOKEN",
    "BOT_INTERNAL_API_TOKEN",
    "TELEGRAM_MINI_APP_URL",
)

_missing = [name for name in _REQUIRED if not env(name, default="")]
if _missing:
    raise ImproperlyConfigured(
        "Production uchun majburiy environment o'zgaruvchilari yo'q: "
        + ", ".join(_missing)
    )

if OFFSITE_BACKUP_ENABLED:  # noqa: F405
    _offsite_missing = [
        name for name in ("BACKUP_OFFSITE_DIR", "BACKUP_AGE_RECIPIENT")
        if not env(name, default="")
    ]
    if _offsite_missing:
        raise ImproperlyConfigured(
            "Off-host backup uchun majburiy environment o'zgaruvchilari yo'q: "
            + ", ".join(_offsite_missing)
        )
    if BACKUP_OFFSITE_ENCRYPTION != "age":  # noqa: F405
        raise ImproperlyConfigured(
            "Off-host backup uchun BACKUP_OFFSITE_ENCRYPTION=age majburiy."
        )

if NOTIFICATIONS_TELEGRAM_ENABLED and NOTIFICATION_MAX_ATTEMPTS < 1:  # noqa: F405
    raise ImproperlyConfigured("NOTIFICATION_MAX_ATTEMPTS kamida 1 bo'lishi kerak.")

# Zaif dev qiymatlari productionga o'tib ketmasin.
for _name in ("DJANGO_SECRET_KEY", "JWT_SIGNING_KEY", "BOT_INTERNAL_API_TOKEN"):
    if "change-me" in env(_name, default="") or "dev-only" in env(_name, default=""):
        raise ImproperlyConfigured(
            f"{_name} hali dev qiymatida turibdi — productionda almashtiring."
        )

CORS_ALLOWED_ORIGINS = env.list("CORS_ALLOWED_ORIGINS")

# ---------------------------------------------------------------- xavfsizlik
SECURE_SSL_REDIRECT = True
SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")

# Bot jarayoni backendga LOOPBACK orqali, oddiy HTTP bilan murojaat qiladi
# (http://127.0.0.1:8102). SSL yo'naltirishi bu so'rovni https://127.0.0.1
# ga burib yuboradi, gunicorn esa HTTPS bermaydi — natijada bot backendni
# umuman ko'rmay qoladi va /start oqimi butunlay ishlamaydi.
#
# Bu yo'lni istisno qilish XAVFSIZ, chunki u uch qatlam bilan yopilgan:
#   1. core/internal_auth.py — faqat loopback manzillarni qabul qiladi;
#   2. nginx — /api/v1/internal/ ga tashqaridan 404 qaytaradi;
#   3. servis tokeni (doimiy vaqtli taqqoslash).
# Ya'ni bu so'rov hech qachon ochiq tarmoqqa chiqmaydi.
SECURE_REDIRECT_EXEMPT = [r"^api/v1/internal/"]
SECURE_HSTS_SECONDS = 31_536_000
SECURE_HSTS_INCLUDE_SUBDOMAINS = True
# `preload` ATAYLAB o'chiq: bu direktiva brauzerlarning oldindan yuklangan
# HSTS ro'yxatiga qo'shilish DA'VOSI bo'lib, ro'yxatdan chiqish oylab davom
# etadi. Uni faqat domen haqiqatan submit qilinganda yoqish kerak.
SECURE_HSTS_PRELOAD = False
SECURE_CONTENT_TYPE_NOSNIFF = True
SECURE_REFERRER_POLICY = "strict-origin-when-cross-origin"
SESSION_COOKIE_SECURE = True
SESSION_COOKIE_HTTPONLY = True
SESSION_COOKIE_SAMESITE = "Lax"
CSRF_COOKIE_SECURE = True
CSRF_TRUSTED_ORIGINS = env.list("CSRF_TRUSTED_ORIGINS", default=[])

# W021 — HSTS preload. Ataylab o'chirilgan (yuqoridagi izohga qarang):
# preload ro'yxatiga qo'shilish deyarli qaytarib bo'lmaydigan qadam va uni
# faqat domen haqiqatan submit qilinganda yoqish kerak. Tekshiruv
# ro'yxatida ma'nosiz ogohlantirish qolib ketmasligi uchun jimlantiramiz.
SILENCED_SYSTEM_CHECKS = ["security.W021"]
X_FRAME_OPTIONS = "DENY"
