"""
Test provayderi — FAQAT dev/test uchun.

Nima uchun soxta «ishlayotgan» Click/Payme qo'shilmagan: soxta provayder
haqiqiy pul kelmasdan to'lovni tasdiqlardi. Moliyaviy tizimda bu eng xavfli
soxtalashtirish bo'lardi (79-bo'lim).

MOCK ham to'lovni O'ZI tasdiqlamaydi: tasdiq baribir webhook orqali keladi
(`apps/payments/webhooks.py`), ya'ni test haqiqiy kod yo'lini sinaydi.
"""

from __future__ import annotations

from django.conf import settings

from apps.payments.constants import PaymentProvider
from apps.payments.providers.base import (
    PaymentProviderAdapter,
    ProviderCallbackResult,
    ProviderIntent,
)


class MockProvider(PaymentProviderAdapter):
    name = PaymentProvider.MOCK

    def is_enabled(self) -> bool:
        return bool(getattr(settings, "PAYMENT_MOCK_PROVIDER_ENABLED", False))

    def configuration_errors(self) -> list[str]:
        return []

    def create_intent(self, *, payment, session=None) -> ProviderIntent:
        return ProviderIntent(
            provider=self.name,
            checkout_url=f"mock://checkout/{payment.public_id}",
            reference=str(payment.public_id),
        )

    def verify_callback(self, request) -> None:
        # MOCK callback'i umumiy `apps/payments/webhooks.py` orqali keladi va
        # u yerda HMAC bilan tekshiriladi.
        return None

    def handle_callback(self, request, *, operation: str = "") -> ProviderCallbackResult:
        raise NotImplementedError(
            "MOCK provayderi umumiy webhook endpointidan foydalanadi: "
            "/api/v1/webhooks/payments/MOCK/"
        )
