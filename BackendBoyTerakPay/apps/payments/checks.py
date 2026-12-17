"""
Django system check'lari — to'lov provayderlari sozlamasi (§55).

Maqsad: «provayder YOQILGAN, lekin sozlanmagan» holatini ISHGA TUSHISHDAN
OLDIN aniqlash. Bunday holatni ishlab turgan tizimda bilish — moliyaviy
tizimda qabul qilinmas kechikish.

SIR QIYMATI HECH QACHON CHIQMAYDI — faqat yetishmayotgan o'zgaruvchi NOMI.
"""

from __future__ import annotations

from django.conf import settings
from django.core.checks import Error, Warning as CheckWarning

from apps.payments.constants import PaymentProvider, ProviderEnvironment

PAYME_CONFIG_ERROR = "payments.E001"
CLICK_CONFIG_ERROR = "payments.E002"
MOCK_IN_PRODUCTION = "payments.E003"
ENV_INVALID = "payments.E004"
PRODUCTION_ENV_MISMATCH = "payments.E005"
RETURN_URL_INSECURE = "payments.W001"


def check_payment_providers(app_configs, **kwargs):
    from apps.payments import providers as registry

    issues = []
    enabled_flags = {
        PaymentProvider.PAYME: bool(getattr(settings, "PAYME_ENABLED", False)),
        PaymentProvider.CLICK: bool(getattr(settings, "CLICK_ENABLED", False)),
    }
    error_ids = {
        PaymentProvider.PAYME: PAYME_CONFIG_ERROR,
        PaymentProvider.CLICK: CLICK_CONFIG_ERROR,
    }

    for adapter in registry.all_adapters():
        name = adapter.name
        if name not in enabled_flags:
            continue
        if not enabled_flags[name]:
            continue

        missing = adapter.configuration_errors()
        if missing:
            issues.append(
                Error(
                    f"{name} yoqilgan, lekin sozlamasi to'liq emas.",
                    hint=(
                        "BackendBoyTerakPay/.env da quyidagilarni to'ldiring: "
                        + ", ".join(missing)
                        + ". Qiymatlar provayder kabinetidan olinadi."
                    ),
                    id=error_ids[name],
                )
            )

        if adapter.environment not in ProviderEnvironment.values:
            issues.append(
                Error(
                    f"{name} uchun muhit qiymati noto'g'ri.",
                    hint="Ruxsat etilgan qiymatlar: test | production.",
                    id=ENV_INVALID,
                )
            )

        # Shop API uchun CLICK alohida public sandbox checkout hostini
        # hujjatlashtirmaydi; `CLICK_ENV` callback protokolini o'zgartirmaydi.
        # Shunga qaramay bu qiymat operatsion muhit markeridir: production
        # settingsda test deb qolishi monitoring/release driftini yashiradi.
        if _is_production_settings() and adapter.environment != "production":
            issues.append(
                Error(
                    f"{name} production settingsda test muhitida qolgan.",
                    hint=f"{name}_ENV=production qilib sozlang.",
                    id=PRODUCTION_ENV_MISMATCH,
                )
            )

    # MOCK provayderi productionda YOQILMAYDI: u haqiqiy pul kelmasdan
    # to'lovni tasdiqlash yo'lini ochardi.
    if getattr(settings, "PAYMENT_MOCK_PROVIDER_ENABLED", False) and not settings.DEBUG:
        if _is_production_settings():
            issues.append(
                Error(
                    "PAYMENT_MOCK_PROVIDER_ENABLED productionda yoqilgan.",
                    hint=(
                        "MOCK provayderi haqiqiy pul kelmasdan to'lovni "
                        "tasdiqlash imkonini beradi. .env da uni o'chiring."
                    ),
                    id=MOCK_IN_PRODUCTION,
                )
            )

    return_url = getattr(settings, "PAYMENT_RETURN_URL", "") or ""
    if return_url and not return_url.startswith("https://"):
        issues.append(
            CheckWarning(
                "PAYMENT_RETURN_URL HTTPS emas.",
                hint="To'lov oqimida HTTPS majburiy.",
                id=RETURN_URL_INSECURE,
            )
        )

    return issues


def _is_production_settings() -> bool:
    """`config.settings.prod` ishlatilayotganini aniqlaydi."""
    module = getattr(settings, "SETTINGS_MODULE", "") or ""
    return module.endswith(".prod")
