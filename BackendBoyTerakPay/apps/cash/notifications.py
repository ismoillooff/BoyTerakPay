"""
Naqd e'loni bildirishnomalari.

Pattachiga — «harakatli» xabar: Telegram'da uchta tugma bilan yetkaziladi
(`notifications.delivery._cash_decision_keyboard`). Tugmalar faqat bot
ekranlarini ochadi; tasdiqlash/rad etish backendda, bosgan foydalanuvchi
nomidan, egalik tekshiruvi bilan bajariladi.

Bildirishnoma yuborilmasligi moliyaviy amalni BEKOR QILMAYDI — `notify()`
hech qachon istisno ko'tarmaydi.
"""

from __future__ import annotations

from django.utils import timezone

from apps.notifications import services as notifications
from apps.notifications.constants import NotificationKind
from core.exceptions import ValidationError
from core.money import format_sum


class CollectorNotAssigned(ValidationError):
    """Sotuvchining joyiga (va sektoriga) pattachi biriktirilmagan — e'lon yaratilmaydi."""

    code = "collector_not_assigned"


#: `link.actions` qiymati — delivery shu bo'yicha tugmalarni quradi.
CASH_DECISION_ACTIONS = "cash_decision"


def notify_collector_declared(declaration, *, dedupe_suffix: str = "") -> None:
    """Sotuvchi «naqd berdim» dedi — mas'ul pattachiga harakatli xabar."""
    place = declaration.market_place
    seller = declaration.declared_by
    when = timezone.localtime(declaration.declared_at)
    body = (
        f"Sotuvchi: {seller.full_name if seller else declaration.tenant.name}\n"
        f"Joy: {place.code if place else '—'}\n"
        f"Sektor: {place.sector.name if place else '—'}\n"
        f"Summa: {format_sum(declaration.amount_tiyin)}\n"
        f"Vaqt: {when:%d.%m.%Y %H:%M}\n\n"
        "Iltimos, pulni haqiqatda olgan bo'lsangiz tasdiqlang yoki bekor qiling."
    )
    notifications.notify(
        recipient=declaration.collector,
        kind=NotificationKind.CASH,
        title="Sotuvchi naqd pul berganini bildirdi.",
        body=body,
        link={
            "screen": "cash_confirmation",
            "public_id": str(declaration.public_id),
            "actions": CASH_DECISION_ACTIONS,
        },
        dedupe_key=f"cash_decl:{declaration.public_id}{dedupe_suffix}",
    )


def notify_missing_collector(*, contract, seller) -> None:
    """
    Sotuvchi e'lon qilmoqchi, lekin joyga pattachi biriktirilmagan — bozor
    adminlariga signal (kuniga bir marta, joy bo'yicha).
    """
    from apps.cashbox.services import _dispute_resolvers
    from core.dates import business_today

    place = contract.market_place
    for admin in _dispute_resolvers(contract.tenant.market):
        notifications.notify(
            recipient=admin,
            kind=NotificationKind.SYSTEM,
            title="Savdo joyiga pattachi biriktirilmagan",
            body=(f"{place.code} ({place.sector.name}) — {seller.full_name} naqd to'lovni "
                  "e'lon qila olmadi. Joyga yoki sektorga pattachi biriktiring."),
            link={"screen": "place", "public_id": str(place.public_id)},
            dedupe_key=f"no_collector:{place.public_id}:{business_today().isoformat()}:{admin.id}",
        )
