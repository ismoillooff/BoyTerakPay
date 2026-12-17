"""
Murojaat xizmati.

Holat o'zgarishi FAQAT `transition()` orqali — ixtiyoriy `status = ...`
yozish taqiqlangan (57-bo'lim).
"""

from __future__ import annotations

import logging

from django.db import transaction
from django.db.models import Max
from django.utils import timezone

from apps.audit import services as audit
from apps.audit.constants import AuditAction
from apps.notifications import services as notifications
from apps.notifications.constants import NotificationKind
from apps.support.constants import (
    ALLOWED_TRANSITIONS,
    MessageAuthorRole,
    TicketStatus,
)
from apps.support.models import SupportMessage, SupportTicket
from core.exceptions import ConflictError, InvalidStateTransition, ValidationError

logger = logging.getLogger("boyterakpay.support")

REFERENCE_PREFIX = "REQ"
REFERENCE_START = 1000


def _next_reference() -> str:
    """
    Keyingi murojaat raqami: REQ-1024.

    IMMEDIATE tranzaksiya ichida chaqiriladi, shuning uchun ikkita parallel
    murojaat bir xil raqam olmaydi; qo'shimcha kafolat — `reference` ustidagi
    UNIQUE indeks.
    """
    last = SupportTicket.objects.aggregate(n=Max("id"))["n"] or 0
    return f"{REFERENCE_PREFIX}-{REFERENCE_START + last + 1}"


@transaction.atomic
def create_ticket(
    *,
    tenant,
    author,
    category: str,
    subject: str,
    body: str,
    market_place=None,
) -> SupportTicket:
    """Yangi murojaat va uning birinchi xabarini yaratadi."""
    subject = (subject or "").strip()
    body = (body or "").strip()
    if not subject:
        raise ValidationError("Mavzu bo'sh bo'lmasligi kerak.")
    if not body:
        raise ValidationError("Xabar matni bo'sh bo'lmasligi kerak.")

    # Savdo joyi ko'rsatilgan bo'lsa, u AYNAN shu ijarachiga tegishli
    # bo'lishi shart — aks holda boshqa joyga murojaat yozib bo'lardi.
    if market_place is not None:
        owns = tenant.contracts.filter(market_place=market_place).exists()
        if not owns:
            raise ValidationError("Bu savdo joyi sizga tegishli emas.")

    now = timezone.now()
    ticket = SupportTicket.objects.create(
        reference=_next_reference(),
        tenant=tenant,
        market_place=market_place,
        category=category,
        subject=subject[:160],
        status=TicketStatus.SUBMITTED,
        created_by=author,
        last_message_at=now,
    )
    SupportMessage.objects.create(
        ticket=ticket,
        author=author,
        author_role=MessageAuthorRole.SELLER,
        author_label=author.full_name,
        body=body[:4000],
    )
    audit.record(
        AuditAction.SELLER_SUPPORT_CREATED,
        actor=author,
        entity_type="SupportTicket",
        entity_id=ticket.id,
        after={"reference": ticket.reference, "category": category},
    )
    return ticket


@transaction.atomic
def add_message(*, ticket: SupportTicket, author, body: str, role: str) -> SupportMessage:
    """Murojaatga xabar qo'shadi. Yopilgan murojaatga yozib bo'lmaydi."""
    body = (body or "").strip()
    if not body:
        raise ValidationError("Xabar matni bo'sh bo'lmasligi kerak.")
    if not ticket.is_open:
        raise ConflictError(
            "Murojaat yopilgan. Yangi savol bo'lsa yangi murojaat yarating."
        )

    message = SupportMessage.objects.create(
        ticket=ticket,
        author=author,
        author_role=role,
        author_label=getattr(author, "full_name", ""),
        body=body[:4000],
    )
    ticket.last_message_at = message.created_at
    update_fields = ["last_message_at", "updated_at"]

    # Sotuvchi javob yozsa murojaat qayta ko'rib chiqishga qaytadi.
    if role == MessageAuthorRole.SELLER and ticket.status == TicketStatus.ANSWERED:
        ticket.status = TicketStatus.IN_REVIEW
        update_fields.append("status")
    # Xodim javob yozsa — javob berilgan holatiga o'tadi.
    elif role == MessageAuthorRole.STAFF and ticket.status in (
        TicketStatus.SUBMITTED,
        TicketStatus.IN_REVIEW,
    ):
        ticket.status = TicketStatus.ANSWERED
        update_fields.append("status")

    ticket.save(update_fields=update_fields)

    if role == MessageAuthorRole.SELLER:
        audit.record(
            AuditAction.SELLER_SUPPORT_MESSAGE_SENT,
            actor=author,
            entity_type="SupportTicket",
            entity_id=ticket.id,
            metadata={"reference": ticket.reference},
        )
    else:
        audit.record(
            AuditAction.SUPPORT_STAFF_REPLY_SENT,
            actor=author,
            entity_type="SupportTicket",
            entity_id=ticket.id,
            metadata={"reference": ticket.reference, "message_id": message.id},
        )
        # Xodim javob berdi — sotuvchini xabardor qilamiz.
        notifications.notify(
            recipient=ticket.created_by,
            kind=NotificationKind.SUPPORT,
            title="Murojaatingizga javob berildi",
            body=f"{ticket.reference} · {ticket.subject}",
            link={"screen": "ticket", "public_id": str(ticket.public_id)},
            dedupe_key=f"support:msg:{message.id}",
        )
    return message


@transaction.atomic
def transition(*, ticket: SupportTicket, to_status: str, actor) -> SupportTicket:
    """
    Holatni o'zgartiradi.

    Ruxsat etilmagan o'tish `InvalidStateTransition` beradi — yopilgan
    murojaat qayta ochilmaydi.
    """
    allowed = ALLOWED_TRANSITIONS.get(ticket.status, set())
    if to_status not in allowed:
        raise InvalidStateTransition(
            f"{ticket.status} → {to_status} o'tishi ruxsat etilmagan.",
            details={"from": ticket.status, "to": to_status,
                     "allowed": sorted(allowed)},
        )

    before = ticket.status
    ticket.status = to_status
    update_fields = ["status", "updated_at"]

    if to_status == TicketStatus.CLOSED:
        ticket.closed_at = timezone.now()
        ticket.closed_by = actor
        update_fields += ["closed_at", "closed_by"]

    ticket.save(update_fields=update_fields)
    audit.record(
        AuditAction.SUPPORT_TICKET_STATUS_CHANGED,
        actor=actor,
        entity_type="SupportTicket",
        entity_id=ticket.id,
        before={"status": before},
        after={"status": to_status},
    )
    return ticket
