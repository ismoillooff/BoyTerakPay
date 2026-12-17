from django.apps import AppConfig


class PaymentsConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "apps.payments"
    verbose_name = "To'lovlar"

    def ready(self):
        """Provayder sozlamasi tekshiruvlarini ro'yxatga oladi (§55)."""
        from django.core.checks import register

        from apps.payments.checks import check_payment_providers

        register(check_payment_providers)
