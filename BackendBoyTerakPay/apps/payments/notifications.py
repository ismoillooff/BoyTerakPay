"""
To'lov bildirishnomalari (§43).

IDEMPOTENT: har bir xabar `dedupe_key` bilan yuboriladi va u to'lovning
`public_id` siga bog'langan. Provayder callback'i o'n marta kelsa ham
ikkinchi xabar CHIQMAYDI (§32).

Yetkazilmagan bildirishnoma moliyaviy tranzaksiyani BEKOR QILMAYDI —
`notifications.notify()` hech qachon istisno ko'tarmaydi.
"""

from __future__ import annotations

import logging

from apps.notifications import services as notifications
from apps.notifications.constants import NotificationKind
from core.money import format_uzs

logger = logging.getLogger("boyterakpay.payments")


def notify_payment_confirmed(payment) -> None:
    """
    Online to'lov tasdiqlangach ikkala tomonni xabardor qiladi.

    Sotuvchi — har doim. Pattachi — faqat to'lov uning QR sessiyasi
    orqali kelgan bo'lsa (aks holda uning ishiga aloqasi yo'q).
    """
    amount = format_uzs(payment.amount_tiyin)
    place = payment.market_place.code if payment.market_place_id else ""
    link = {"screen": "payment", "public_id": str(payment.public_id)}

    tenant = payment.tenant
    recipient = getattr(tenant, "user", None)
    if recipient is not None:
        notifications.notify(
            recipient=recipient,
            kind=NotificationKind.PAYMENT,
            title="To'lov qabul qilindi",
            body=f"{amount} to'lovingiz qabul qilindi.",
            link=link,
            dedupe_key=f"payment_paid:{payment.public_id}",
        )

    session = getattr(payment, "payment_session", None)
    collector = getattr(session, "collector", None) if session else None
    if collector is not None:
        notifications.notify(
            recipient=collector,
            kind=NotificationKind.PAYMENT,
            title="Online to'lov",
            body=(
                f"{place} uchun {amount} online to'lov amalga oshirildi."
                if place
                else f"{amount} online to'lov amalga oshirildi."
            ),
            link={"screen": "collection", "public_id": str(payment.public_id)},
            dedupe_key=f"payment_paid_collector:{payment.public_id}",
        )
