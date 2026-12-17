"""
Naqd zanjiri servisi.

F-10: naqdni FAQAT qabul qiluvchi tasdiqlaydi. Sotuvchining e'loni to'lov
emas; pattachi tasdiqlagunicha hech qanday qarz kamaymaydi.

F-11: holat ixtiyoriy yangilanmaydi — har bir o'tish
`ALLOWED_DECLARATION_TRANSITIONS` jadvalidan o'tadi.
"""

from __future__ import annotations

import logging

from django.db import IntegrityError, transaction
from django.utils import timezone

from apps.audit import services as audit
from apps.audit.constants import AuditAction, AuditOutcome
from apps.cash.constants import (
    ALLOWED_DECLARATION_TRANSITIONS,
    CashDeclarationSource,
    CashDeclarationStatus,
)
from apps.cash.models import CashDeclaration
from apps.notifications import services as notifications
from apps.notifications.constants import NotificationKind
from apps.payments import services as payment_services
from apps.payments.constants import PaymentSource
from core.dates import business_today
from core.money import format_sum, require_tiyin
from core.exceptions import ConflictError, InvalidStateTransition, ValidationError

logger = logging.getLogger("boyterakpay.cash")


def _status_label(status: str) -> str:
    """Holatning O'ZBEKCHA nomi (xom `COLLECTOR_CONFIRMED` emas)."""
    return CashDeclarationStatus(status).label


class DeclarationTransitionNotAllowed(InvalidStateTransition):
    code = "cash_transition_not_allowed"
    message = "Naqd e'loni holatining bu o'tishi ruxsat etilmagan."


class DuplicateDeclaration(ConflictError):
    code = "duplicate_declaration"
    message = "Bu naqd e'loni allaqachon yuborilgan."


def _transition(declaration: CashDeclaration, to_status: str) -> None:
    allowed = ALLOWED_DECLARATION_TRANSITIONS.get(declaration.status, set())
    if to_status not in allowed:
        raise DeclarationTransitionNotAllowed(
            f"Naqd e'lonini {declaration.status} dan {to_status} ga "
            "o'tkazib bo'lmaydi."
        )


# ---------------------------------------------------------------- yaratish
@transaction.atomic
def declare_cash(
    *,
    tenant,
    collector,
    amount_tiyin: int,
    declared_by,
    source: str,
    market_place=None,
    idempotency_key: str = "",
) -> CashDeclaration:
    """
    Naqd e'lonini yaratadi (WAITING_COLLECTOR_CONFIRMATION).

    Sotuvchi oqimida ham, pattachi oqimida ham shu funksiya ishlatiladi —
    farq faqat `source` da. Bitta yo'l bo'lgani uchun audit va holat mashinasi
    ikkala oqimda ham bir xil ishlaydi.
    """
    amount_tiyin = require_tiyin(amount_tiyin, field="Naqd summasi")

    if idempotency_key:
        existing = CashDeclaration.objects.filter(
            declared_by=declared_by, idempotency_key=idempotency_key[:64]
        ).first()
        if existing is not None:
            return existing

    try:
        with transaction.atomic():
            declaration = CashDeclaration.objects.create(
                tenant=tenant,
                market_id=tenant.market_id,
                market_place=market_place,
                collector=collector,
                amount_tiyin=amount_tiyin,
                status=CashDeclarationStatus.WAITING_COLLECTOR_CONFIRMATION,
                source=source,
                declared_by=declared_by,
                declared_at=timezone.now(),
                business_date=business_today(),
                idempotency_key=idempotency_key[:64],
            )
    except IntegrityError as exc:
        existing = CashDeclaration.objects.filter(
            declared_by=declared_by, idempotency_key=idempotency_key
        ).first()
        if existing is not None:
            return existing
        raise DuplicateDeclaration() from exc

    audit.record(
        AuditAction.CASH_DECLARED,
        actor=declared_by,
        entity_type="CashDeclaration",
        entity_id=declaration.id,
        after={
            "public_id": str(declaration.public_id),
            "amount_tiyin": amount_tiyin,
            "collector_id": collector.id,
            "tenant_id": tenant.id,
            "source": source,
        },
    )
    return declaration


# ---------------------------------------------------------------- tasdiqlash
@audit.persist_denials
@transaction.atomic
def confirm_declaration(
    declaration: CashDeclaration, *, collector, note: str = ""
) -> CashDeclaration:
    """
    Pattachi naqdni qabul qilganini tasdiqlaydi.

    Shu lahzada — va faqat shu lahzada — `Payment(CASH, CONFIRMED)` yaratiladi,
    FIFO taqsimlanadi va pattachining qo'lidagi naqd oshadi (F-5, hisoblanadi).
    """
    declaration = CashDeclaration.objects.select_for_update().get(pk=declaration.pk)

    if declaration.status == CashDeclarationStatus.COLLECTOR_CONFIRMED:
        return declaration  # idempotent: ikki marta bosilgan

    if declaration.collector_id != collector.id:
        # Boshqa pattachining e'lonini tasdiqlash urinishlari auditda qoladi —
        # `record_denied` rollbackdan keyin ham saqlaydi.
        audit.record_denied(
            AuditAction.CASH_CONFIRMED,
            actor=collector,
            entity_type="CashDeclaration",
            entity_id=declaration.id,
            metadata={"reason": "not_assigned_collector"},
        )
        raise ConflictError("Bu naqd e'loni sizga yo'naltirilmagan.")

    # Pattachi faqat KUTILAYOTGAN e'lonni tasdiqlaydi. Nizoli e'lonni (u o'zi
    # «olmadim» degan) keyin o'zi tasdiqlab yubora olmaydi — uni faqat admin
    # `resolve_dispute` orqali hal qiladi. Holat mashinasi DISPUTED→CONFIRMED
    # o'tishiga admin uchun ruxsat beradi, shuning uchun cheklov shu yerda.
    if declaration.status != CashDeclarationStatus.WAITING_COLLECTOR_CONFIRMATION:
        raise DeclarationTransitionNotAllowed(
            "E'lon allaqachon hal qilingan — qayta o'zgartirib bo'lmaydi."
        )

    _transition(declaration, CashDeclarationStatus.COLLECTOR_CONFIRMED)

    payment = payment_services.create_confirmed_cash_payment(
        tenant=declaration.tenant,
        amount_tiyin=declaration.amount_tiyin,
        collector=collector,
        market_place=declaration.market_place,
        source=(
            PaymentSource.SELLER_DECLARED_CASH
            if declaration.source == CashDeclarationSource.SELLER
            else PaymentSource.COLLECTOR_CASH
        ),
        idempotency_key=f"decl:{declaration.public_id}",
        note=note,
        audit_metadata={"cash_declaration_id": declaration.id},
    )

    before = {"status": declaration.status}
    declaration.status = CashDeclarationStatus.COLLECTOR_CONFIRMED
    declaration.resolved_by = collector
    declaration.resolved_at = timezone.now()
    declaration.payment = payment
    declaration.save(
        update_fields=["status", "resolved_by", "resolved_at", "payment", "updated_at"]
    )

    audit.record(
        AuditAction.CASH_CONFIRMED,
        actor=collector,
        entity_type="CashDeclaration",
        entity_id=declaration.id,
        before=before,
        after={"status": declaration.status, "payment_id": payment.id},
        metadata={"amount_tiyin": declaration.amount_tiyin},
    )
    logger.info(
        "cash_confirmed declaration=%s payment=%s amount=%s",
        declaration.id, payment.id, declaration.amount_tiyin,
    )
    _notify_seller(
        declaration,
        title="Naqd to'lovingiz tasdiqlandi",
        body=f"{format_sum(declaration.amount_tiyin)} qabul qilindi.",
        screen="payment",
        public_id=str(payment.public_id),
        suffix="confirmed",
    )
    return declaration


@transaction.atomic
def cancel_declaration(declaration: CashDeclaration, *, seller) -> CashDeclaration:
    """
    Sotuvchi O'Z kutilayotgan «naqd berdim» so'rovini qaytarib oladi.

    Faqat WAITING holatda: pattachi hali hech narsa demagan, to'lov yo'q —
    moliyaviy ta'sir nol. Tasdiqlangan/nizoli e'lonni sotuvchi o'zgartira
    olmaydi. Takroriy bosish (allaqachon CANCELLED) — idempotent.
    """
    declaration = CashDeclaration.objects.select_for_update().get(pk=declaration.pk)
    if declaration.status == CashDeclarationStatus.CANCELLED:
        return declaration
    if declaration.status != CashDeclarationStatus.WAITING_COLLECTOR_CONFIRMATION:
        raise DeclarationTransitionNotAllowed(
            "So'rov allaqachon pattachi tomonidan ko'rib chiqilgan — bekor qilib bo'lmaydi."
        )
    _transition(declaration, CashDeclarationStatus.CANCELLED)

    before = {"status": declaration.status}
    declaration.status = CashDeclarationStatus.CANCELLED
    declaration.resolved_by = seller
    declaration.resolved_at = timezone.now()
    declaration.save(update_fields=["status", "resolved_by", "resolved_at", "updated_at"])
    audit.record(
        AuditAction.CASH_DECLARATION_CANCELLED,
        actor=seller,
        entity_type="CashDeclaration",
        entity_id=declaration.id,
        before=before,
        after={"status": declaration.status},
        metadata={"amount_tiyin": declaration.amount_tiyin,
                  "collector_id": declaration.collector_id},
    )
    logger.info("cash_cancelled declaration=%s by=%s", declaration.id, seller.id)
    return declaration


@transaction.atomic
def reject_declaration(
    declaration: CashDeclaration, *, collector, reason: str, note: str = ""
) -> CashDeclaration:
    """
    Pattachi «olmadim» deydi.

    Sotuvchi e'loni DISPUTED bo'ladi (admin hal qiladi), pattachining o'zi
    yaratgan e'loni esa REJECTED. Sabab MAJBURIY va tarix o'chirilmaydi.
    """
    declaration = CashDeclaration.objects.select_for_update().get(pk=declaration.pk)

    if declaration.collector_id != collector.id:
        raise ConflictError("Bu naqd e'loni sizga yo'naltirilmagan.")
    if not reason:
        raise ValidationError("Rad etish sababi majburiy.")

    # Sotuvchi «berdim» degan, pattachi «olmadim» degan — bu NIZO, oddiy
    # rad etish emas. Ikki tomonning da'vosi qarama-qarshi bo'lgani uchun
    # yechim admin zimmasida (20-bo'lim).
    target = (
        CashDeclarationStatus.DISPUTED
        if declaration.source == CashDeclarationSource.SELLER
        else CashDeclarationStatus.REJECTED
    )
    _transition(declaration, target)

    before = {"status": declaration.status}
    declaration.status = target
    declaration.resolved_by = collector
    declaration.resolved_at = timezone.now()
    declaration.rejection_reason = reason
    declaration.rejection_note = (note or "")[:300]
    declaration.save(
        update_fields=["status", "resolved_by", "resolved_at", "rejection_reason",
                       "rejection_note", "updated_at"]
    )

    audit.record(
        AuditAction.CASH_DISPUTED
        if target == CashDeclarationStatus.DISPUTED
        else AuditAction.CASH_CONFIRMED,
        actor=collector,
        outcome=AuditOutcome.FAILURE,
        entity_type="CashDeclaration",
        entity_id=declaration.id,
        before=before,
        after={"status": declaration.status},
        metadata={
            "reason": reason,
            "note": declaration.rejection_note,
            "amount_tiyin": declaration.amount_tiyin,
        },
    )
    _notify_seller(
        declaration,
        title="Naqd to'lovingiz pattachi tomonidan tasdiqlanmadi",
        body=(f"{format_sum(declaration.amount_tiyin)} — pattachi pulni olmaganini bildirdi. "
              "Holat ma'muriyat tomonidan ko'rib chiqiladi; qarzingiz o'zgarmadi."),
        screen="cash_declaration",
        public_id=str(declaration.public_id),
        suffix="rejected",
    )
    return declaration


@transaction.atomic
def resolve_dispute(
    declaration: CashDeclaration, *, actor, outcome: str, reason: str
) -> CashDeclaration:
    """Admin naqd nizosini domen qoidalari bilan hal qiladi.

    CONFIRM e'lonning asl summasiga immutable CASH payment yaratadi;
    REJECT moliyaviy yozuv yaratmaydi. Ikkalasi ham eski da'vo va nizo
    tafsilotlarini saqlaydi.
    """
    reason = (reason or "").strip()
    if not reason:
        raise ValidationError("Yechim izohi majburiy.")
    declaration = CashDeclaration.objects.select_for_update().get(pk=declaration.pk)
    if declaration.status in CashDeclarationStatus.terminal():
        return declaration
    if declaration.status != CashDeclarationStatus.DISPUTED:
        raise DeclarationTransitionNotAllowed("Faqat nizoli naqd e'loni hal qilinadi.")

    before = {"status": declaration.status}
    if outcome == "CONFIRM":
        payment = payment_services.create_confirmed_cash_payment(
            tenant=declaration.tenant,
            amount_tiyin=declaration.amount_tiyin,
            collector=declaration.collector,
            market_place=declaration.market_place,
            source=PaymentSource.SELLER_DECLARED_CASH,
            idempotency_key=f"admin-dispute:{declaration.public_id}",
            note=reason,
            audit_metadata={"cash_declaration_id": declaration.id, "admin_actor_id": actor.id},
        )
        declaration.status = CashDeclarationStatus.COLLECTOR_CONFIRMED
        declaration.payment = payment
    elif outcome == "REJECT":
        declaration.status = CashDeclarationStatus.REJECTED
        declaration.rejection_reason = "OTHER"
        declaration.rejection_note = reason[:300]
    else:
        raise ValidationError("Noma'lum yechim turi.")
    declaration.resolved_by = actor
    declaration.resolved_at = timezone.now()
    declaration.save(update_fields=[
        "status", "payment", "rejection_reason", "rejection_note",
        "resolved_by", "resolved_at", "updated_at",
    ])
    audit.record(
        AuditAction.CASH_DISPUTE_RESOLVED,
        actor=actor,
        entity_type="CashDeclaration",
        entity_id=declaration.id,
        before=before,
        after={"status": declaration.status, "payment_id": declaration.payment_id},
        metadata={"outcome": outcome, "reason": reason[:300]},
    )
    _notify_seller(
        declaration,
        title="Naqd nizo hal qilindi",
        body=(f"{format_sum(declaration.amount_tiyin)} bo'yicha yechim: "
              f"{_status_label(declaration.status)}"),
        screen="cash_declaration",
        public_id=str(declaration.public_id),
        suffix="dispute_resolved",
    )
    return declaration


# ---------------------------------------------------------------- pattachi qabul qilishi
@audit.persist_denials
def collect_cash(
    *,
    tenant,
    collector,
    amount_tiyin: int,
    market_place=None,
    idempotency_key: str = "",
    note: str = "",
) -> CashDeclaration:
    """
    Pattachi sotuvchidan naqd oldi — e'lon va tasdiq bir amalda.

    Nima uchun baribir `CashDeclaration` yaratiladi: naqdning har bir
    qo'lma-qo'l o'tishi bir xil shaklda qayd etilishi kerak. Aks holda
    «pattachi olgan naqd» va «sotuvchi bergan naqd» ikki xil jadvalda
    yashab, kassa solishtiruvi ikki manbadan yig'ilardi.
    """
    with transaction.atomic():
        declaration = declare_cash(
            tenant=tenant,
            collector=collector,
            amount_tiyin=amount_tiyin,
            declared_by=collector,
            source=CashDeclarationSource.COLLECTOR,
            market_place=market_place,
            idempotency_key=idempotency_key,
        )
        if declaration.status == CashDeclarationStatus.COLLECTOR_CONFIRMED:
            return declaration  # takroriy so'rov
        return confirm_declaration(declaration, collector=collector, note=note)


def _notify_seller(declaration, *, title, body, screen, public_id, suffix) -> None:
    """
    Sotuvchini xabardor qiladi.

    Bildirishnoma yuborilmasligi moliyaviy amalni BEKOR QILMAYDI —
    `notify()` hech qachon istisno ko'tarmaydi (62-bo'lim).
    """
    recipient = declaration.declared_by
    if recipient is None or recipient.id == declaration.collector_id:
        return  # pattachining o'zi yaratgan e'lon — xabar kerak emas
    notifications.notify(
        recipient=recipient,
        kind=NotificationKind.CASH,
        title=title,
        body=body,
        link={"screen": screen, "public_id": public_id},
        dedupe_key=f"cash_{suffix}:{declaration.public_id}",
    )
