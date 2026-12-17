"""
Pattachi operatsion servisi.

Bu yerdagi amallar MOLIYAVIY EMAS: muammo bildirish, tashrif belgilash,
kunni yakunlash. Ular qarzni, to'lovni yoki kassani o'zgartirmaydi.

Moliyaviy amallar boshqa modullarda: `apps.payments`, `apps.cash`,
`apps.cashbox`, `apps.qr_payments`. Bu ajratish ataylab — pattachi tugma
bosib qarzni «to'langan» qilib qo'ya olmasligi kerak (25, 63-bo'limlar).
"""

from __future__ import annotations

import logging

from django.db import IntegrityError, transaction
from django.utils import timezone

from apps.audit import services as audit
from apps.audit.constants import AuditAction
from apps.collectors.constants import (
    ALLOWED_ISSUE_TRANSITIONS,
    IssueStatus,
)
from apps.collectors.models import CollectionVisit, CollectorDayClose, CollectorIssue
from apps.notifications import services as notifications
from apps.notifications.constants import NotificationKind
from core.dates import business_today
from core.exceptions import InvalidStateTransition, ValidationError
from core.money import require_tiyin

logger = logging.getLogger("boyterakpay.collectors")


class IssueTransitionNotAllowed(InvalidStateTransition):
    code = "issue_transition_not_allowed"
    message = "Muammo holatining bu o'tishi ruxsat etilmagan."


# ---------------------------------------------------------------- muammo
@transaction.atomic
def review_issue(issue: CollectorIssue, *, actor, note: str = "") -> CollectorIssue:
    """Muammoni ko'rib chiqishga oladi; operator izohi auditda saqlanadi."""
    issue = CollectorIssue.objects.select_for_update().get(pk=issue.pk)
    if issue.status == IssueStatus.IN_REVIEW:
        return issue
    if IssueStatus.IN_REVIEW not in ALLOWED_ISSUE_TRANSITIONS.get(issue.status, set()):
        raise IssueTransitionNotAllowed(
            f"Muammoni {issue.status} holatidan ko'rib chiqishga olib bo'lmaydi."
        )
    before = {"status": issue.status}
    issue.status = IssueStatus.IN_REVIEW
    issue.save(update_fields=["status", "updated_at"])
    audit.record(
        AuditAction.COLLECTOR_ISSUE_REVIEWED,
        actor=actor,
        entity_type="CollectorIssue",
        entity_id=issue.id,
        before=before,
        after={"status": issue.status},
        metadata={"note": (note or "").strip()[:500]},
    )
    notifications.notify(
        recipient=issue.collector,
        kind=NotificationKind.SYSTEM,
        title="Muammo ko'rib chiqilmoqda",
        body=(note or "Operator muammoni ko'rib chiqishga oldi.")[:300],
        link={"screen": "issue", "public_id": str(issue.public_id)},
        dedupe_key=f"issue-reviewed:{issue.public_id}",
    )
    return issue


@transaction.atomic
def create_issue(
    *,
    collector,
    sector,
    category: str,
    description: str = "",
    market_place=None,
    tenant=None,
    idempotency_key: str = "",
) -> CollectorIssue:
    """Pattachi maydonda ko'rgan muammoni qayd etadi (26-bo'lim)."""
    try:
        with transaction.atomic():
            issue = CollectorIssue.objects.create(
                collector=collector,
                market=sector.market,
                sector=sector,
                market_place=market_place,
                tenant=tenant,
                category=category,
                description=(description or "")[:1000],
                status=IssueStatus.OPEN,
                idempotency_key=idempotency_key[:64],
            )
    except IntegrityError:
        existing = CollectorIssue.objects.filter(
            collector=collector, idempotency_key=idempotency_key
        ).first()
        if existing is not None:
            return existing
        raise

    audit.record(
        AuditAction.COLLECTOR_ISSUE_CREATED,
        actor=collector,
        entity_type="CollectorIssue",
        entity_id=issue.id,
        after={
            "public_id": str(issue.public_id),
            "category": category,
            "market_place": market_place.code if market_place else None,
            "sector_id": sector.id,
        },
    )
    return issue


@transaction.atomic
def resolve_issue(issue: CollectorIssue, *, actor, note: str = "") -> CollectorIssue:
    """Admin muammoni hal qilingan deb belgilaydi."""
    issue = CollectorIssue.objects.select_for_update().get(pk=issue.pk)
    if issue.status == IssueStatus.RESOLVED:
        return issue
    if IssueStatus.RESOLVED not in ALLOWED_ISSUE_TRANSITIONS.get(issue.status, set()):
        raise IssueTransitionNotAllowed(
            f"Muammoni {issue.status} holatidan hal qilib bo'lmaydi."
        )
    before = {"status": issue.status}
    issue.status = IssueStatus.RESOLVED
    issue.resolved_by = actor
    issue.resolved_at = timezone.now()
    issue.resolution_note = (note or "")[:500]
    issue.save(
        update_fields=["status", "resolved_by", "resolved_at", "resolution_note",
                       "updated_at"]
    )
    audit.record(
        AuditAction.COLLECTOR_ISSUE_RESOLVED,
        actor=actor,
        entity_type="CollectorIssue",
        entity_id=issue.id,
        before=before,
        after={"status": issue.status},
        metadata={"note": issue.resolution_note},
    )
    notifications.notify(
        recipient=issue.collector,
        kind=NotificationKind.SYSTEM,
        title="Muammo hal qilindi",
        body=issue.resolution_note or "Muammo hal qilindi.",
        link={"screen": "issue", "public_id": str(issue.public_id)},
        dedupe_key=f"issue-resolved:{issue.public_id}",
    )
    return issue


# ---------------------------------------------------------------- tashrif
@transaction.atomic
def record_visit(
    *, collector, market_place, result: str, note: str = "", day=None
) -> CollectionVisit:
    """
    Marshrutdagi tashrif natijasini yozadi.

    DIQQAT: bu OPERATSION holat. `result=PAID` hech qanday to'lov
    yaratmaydi va qarzni kamaytirmaydi (25-bo'lim). Pul faqat
    `apps.payments` orqali harakatlanadi.

    Bir kun ichida qayta tashrif yangi qator yaratmaydi — natija yangilanadi.
    """
    day = day or business_today()
    visit, _ = CollectionVisit.objects.update_or_create(
        collector=collector,
        market_place=market_place,
        billing_date=day,
        defaults={
            "sector": market_place.sector,
            "result": result,
            "note": (note or "")[:300],
            "visited_at": timezone.now(),
        },
    )
    # Tashrif auditga YOZILMAYDI: kuniga yuzlab qator jurnalning ma'nosini
    # yo'qotardi (64-bo'lim). Operatsion tahlil uchun jadvalning o'zi yetarli.
    return visit


# ---------------------------------------------------------------- kun yakuni
@transaction.atomic
def close_day(*, collector, snapshot: dict, note: str = "", day=None) -> CollectorDayClose:
    """
    Kunni yakunlaydi — OPERATSION tasdiq (67-bo'lim).

    Moliyaviy yozuvlarni o'zgartirmaydi. Qayta chaqirilsa mavjud yozuv
    qaytariladi (idempotent).
    """
    day = day or business_today()
    close, created = CollectorDayClose.objects.get_or_create(
        collector=collector,
        business_date=day,
        defaults={"snapshot": snapshot, "note": (note or "")[:300]},
    )
    if created:
        logger.info("collector_day_closed collector=%s date=%s", collector.id, day)
    return close


def day_close_for(collector_id: int, day) -> CollectorDayClose | None:
    return CollectorDayClose.objects.filter(
        collector_id=collector_id, business_date=day
    ).first()


def validate_amount(amount_tiyin, *, maximum: int | None = None) -> int:
    """
    Foydalanuvchi kiritgan summani tekshiradi.

    Yuqori chegara SERVERDA tekshiriladi: mijoz yuborgan «jami qarz»
    qiymatiga ishonilmaydi (53-bo'lim).
    """
    amount = require_tiyin(amount_tiyin, field="Summa")
    if maximum is not None and amount > maximum:
        raise ValidationError(
            "Summa qarzdan oshib ketdi. Qayta hisoblang yoki sahifani yangilang."
        )
    return amount
