"""
To'lov provayderlari registri.

Yagona kirish nuqtasi: `get_provider(name)` va `available_providers()`.
Boshqa kod adapter sinflarini bevosita import qilmaydi — shunda yangi
provayder qo'shish faqat shu faylni o'zgartiradi.

Provayder «mavjud» hisoblanadi FAQAT ikkala shart bajarilsa:
  1. ENV'da yoqilgan (`*_ENABLED=true`);
  2. barcha majburiy sozlamalari to'ldirilgan.

Yarim sozlangan provayder ro'yxatga TUSHMAYDI: mijozga ishlamaydigan
tugma ko'rsatilgandan ko'ra tugma umuman bo'lmagani yaxshiroq (79-bo'lim).
"""

from __future__ import annotations

from apps.payments.constants import PaymentProvider
from apps.payments.providers.base import (
    PaymentProviderAdapter,
    ProviderCallbackResult,
    ProviderIntent,
    ProviderStatus,
)
from apps.payments.providers.click import ClickAdapter
from apps.payments.providers.mock import MockProvider
from apps.payments.providers.payme import PaymeAdapter
from core.exceptions import ValidationError

#: Ro'yxat tartibi UI'da tugmalar tartibini ham belgilaydi.
_ADAPTERS: dict[str, type[PaymentProviderAdapter]] = {
    PaymentProvider.PAYME: PaymeAdapter,
    PaymentProvider.CLICK: ClickAdapter,
    PaymentProvider.MOCK: MockProvider,
}


def all_adapters() -> list[PaymentProviderAdapter]:
    """Barcha adapterlar — yoqilganidan qat'i nazar (system check uchun)."""
    return [cls() for cls in _ADAPTERS.values()]


def available_providers() -> list[str]:
    """
    Sozlangan va yoqilgan provayderlar.

    Ro'yxat bo'sh bo'lsa — online to'lov hali ULANMAGAN. Mijozga soxta
    tugma ko'rsatilmaydi, aniq xabar beriladi.
    """
    return [name for name, cls in _ADAPTERS.items() if cls().is_enabled()]


def get_provider(name: str) -> PaymentProviderAdapter:
    """
    Nomdan adapter. Yoqilmagan provayder so'ralsa aniq xato beriladi.

    DIQQAT: bu funksiya provayderning YOQILGANLIGINI tekshiradi. Callback
    endpointlari uni `require_enabled=False` bilan chaqirmaydi — o'chirilgan
    provayderdan kelgan callback qabul qilinmaydi.
    """
    key = (name or "").upper()
    adapter_cls = _ADAPTERS.get(key)
    if adapter_cls is None:
        raise ValidationError("Noma'lum to'lov provayderi.")
    adapter = adapter_cls()
    if not adapter.is_enabled():
        raise ValidationError(
            "Bu to'lov provayderi hozircha ulanmagan. Naqd to'lovdan foydalaning."
        )
    return adapter


def describe_providers() -> list[dict]:
    """
    UI uchun provayder tavsifi — SIRSIZ.

    Faqat «yoqilganmi / sozlanganmi» qaytariladi, hech qanday kalit yoki
    ID emas (§48).
    """
    rows = []
    for name, cls in _ADAPTERS.items():
        adapter = cls()
        if name == PaymentProvider.MOCK and not adapter.is_enabled():
            continue
        rows.append(
            {
                "provider": name,
                "label": PaymentProvider(name).label,
                "enabled": adapter.is_enabled(),
                "environment": adapter.environment,
                "configured": not adapter.configuration_errors(),
            }
        )
    return rows


__all__ = [
    "PaymentProviderAdapter",
    "ProviderCallbackResult",
    "ProviderIntent",
    "ProviderStatus",
    "all_adapters",
    "available_providers",
    "describe_providers",
    "get_provider",
]
