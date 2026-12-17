"""
/api/v1/ marshrutlari.

Har bir prefiks alohida authorization chegarasi:
  auth/      — autentifikatsiya (ochiq, throttling bilan)
  seller/    — SELLER roli, faqat o'z ijarachisi doirasida
  collector/ — COLLECTOR roli, faqat biriktirilgan sektorlar doirasida
  cashier/   — CASHIER roli
  admin/     — admin web (parol asosidagi alohida token auditoriyasi)
  payments/  — Payme/Click callbacklari va ochiq to'lov holati (JWT yo'q)
  webhooks/  — provayder callbacklari (imzo bilan tekshiriladi, JWT yo'q)
  internal/  — bot jarayoni (service token, faqat localhost)
  internal/bot/api/ — Bot 2.0: seller/collector/cashier view'larining AYNAN
                      o'zi, bot delegatsiya tokeni (aud=bot) uchun. nginx bu
                      prefiksga tashqaridan 404 beradi, prod SSL redirect'dan
                      istisno — bot backendga 127.0.0.1 orqali HTTP bilan boradi.
"""

from django.urls import include, path

# Bot 2.0 — Mini App bilan BIR XIL view'lar (alohida biznes mantiq yo'q).
# Namespace nomlar to'qnashuvining oldini oladi: reverse("seller-me") avvalgidek
# ommaviy marshrutni qaytaradi.
_bot_role_patterns = [
    path("seller/payments/", include("apps.payments.urls_seller")),
    path("seller/", include("apps.tenants.urls_seller")),
    path("collector/", include("apps.collectors.urls")),
    path("cashier/", include("apps.cashbox.urls")),
]

urlpatterns = [
    path("auth/", include("apps.users.urls_auth")),
    path("internal/bot/", include("apps.users.urls_internal")),
    path("internal/bot/api/", include((_bot_role_patterns, "botapi"), namespace="botapi")),
    path("seller/payments/", include("apps.payments.urls_seller")),
    path("seller/", include("apps.tenants.urls_seller")),
    path("collector/", include("apps.collectors.urls")),
    path("cashier/", include("apps.cashbox.urls")),
    path("qr/", include("apps.qr_payments.urls")),
    path("payments/", include("apps.payments.urls_providers")),
    path("webhooks/", include("apps.payments.urls_webhooks")),
    path("billing/", include("apps.billing.urls")),
    path("admin/payments/", include("apps.payments.urls_admin")),
    path("admin/", include("apps.reports.urls")),
]
