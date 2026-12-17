"""
Kutilayotgan naqd e'lonlarini mas'ul pattachiga qayta yo'naltirish.

Muammo: e'lon yaratilgan paytdagi pattachiga bog'lanadi. Keyin joy yoki
sektor boshqa pattachiga o'tsa (yoki eski pattachi chiqarilsa), e'lon eski
odamda qolib ketadi — uni endi hech kim ko'rmaydi va tasdiqlamaydi.

Qoida: faqat KUTILAYOTGAN (WAITING_COLLECTOR_CONFIRMATION) e'lon ko'chadi.
Tasdiqlangan, nizoli yoki bekor qilingan e'lon tarixiy yozuv — tegilmaydi.
Yangi egasi `collector_for_place` bilan aniqlanadi (joy sektordan ustun).
Egasiz joy bo'lsa e'lon joyida qoladi (ko'chiradigan odam yo'q).
Har bir ko'chirish auditda before/after bilan qoladi; yangi pattachiga
Telegram xabari boradi (ko'p bo'lsa — bitta umumiy xabar, spam emas).
"""

from __future__ import annotations

from collections import defaultdict

from django.db import transaction

from apps.audit import services as audit
from apps.audit.constants import AuditAction
from apps.cash.constants import CashDeclarationStatus
from apps.cash.models import CashDeclaration
from apps.collectors.scoping import collector_for_place
from apps.notifications import services as notifications
from apps.notifications.constants import NotificationKind

#: Shundan ko'p e'lon ko'chsa — har biriga emas, bitta umumiy xabar.
INDIVIDUAL_NOTIFY_LIMIT = 3


@transaction.atomic
def reroute_open_declarations(*, places=None, actor=None, reason: str = "", dry_run: bool = False) -> dict:
    """
    `places` — MarketPlace querysetı/ro'yxati (None — barcha joylar).
    Qaytaradi: {"moved": n, "unchanged": n, "orphan": n, "by_collector": {name: n}}.
    """
    from apps.cash.notifications import notify_collector_declared

    queryset = (
        CashDeclaration.objects.select_for_update()
        .filter(status=CashDeclarationStatus.WAITING_COLLECTOR_CONFIRMATION, market_place__isnull=False)
        .select_related("market_place__sector", "collector", "declared_by", "tenant")
        .order_by("declared_at")
    )
    if places is not None:
        queryset = queryset.filter(market_place__in=places)

    owners: dict[int, object] = {}
    moved: dict[int, list] = defaultdict(list)
    unchanged = orphan = 0
    for declaration in queryset:
        place = declaration.market_place
        if place.id not in owners:
            owners[place.id] = collector_for_place(place)
        target = owners[place.id]
        if target is None:
            orphan += 1
            continue
        if target.id == declaration.collector_id:
            unchanged += 1
            continue
        moved[target.id].append((declaration, declaration.collector))

    if not dry_run:
        for target_id, items in moved.items():
            target = owners_by_id(owners)[target_id]
            for declaration, previous in items:
                declaration.collector = target
                declaration.save(update_fields=["collector", "updated_at"])
                audit.record(
                    AuditAction.CASH_DECLARATION_REROUTED,
                    actor=actor,
                    entity_type="CashDeclaration",
                    entity_id=declaration.id,
                    before={"collector_id": previous.id, "collector": previous.full_name},
                    after={"collector_id": target.id, "collector": target.full_name},
                    metadata={"place": declaration.market_place.code, "amount_tiyin": declaration.amount_tiyin,
                              **({"reason": reason[:200]} if reason else {})},
                )
            if len(items) <= INDIVIDUAL_NOTIFY_LIMIT:
                for declaration, _ in items:
                    notify_collector_declared(declaration, dedupe_suffix=f":to{target.id}")
            else:
                total = sum(d.amount_tiyin for d, _ in items)
                notifications.notify(
                    recipient=target,
                    kind=NotificationKind.CASH,
                    title=f"Sizga {len(items)} ta naqd e'loni o'tkazildi",
                    body=(f"Jami {total // 100:,} so'm".replace(",", " ")
                          + " — sotuvchilar naqd berganini bildirgan, tasdiq kutilmoqda. "
                          "Har birini tasdiqlang yoki bekor qiling."),
                    link={"screen": "cash_confirmations"},
                    dedupe_key=f"cash_rerouted:{target.id}:{items[-1][0].public_id}",
                )

    return {
        "moved": sum(len(v) for v in moved.values()),
        "unchanged": unchanged,
        "orphan": orphan,
        "by_collector": {owners_by_id(owners)[k].full_name: len(v) for k, v in moved.items()},
    }


def owners_by_id(owners: dict[int, object]) -> dict[int, object]:
    return {o.id: o for o in owners.values() if o is not None}
