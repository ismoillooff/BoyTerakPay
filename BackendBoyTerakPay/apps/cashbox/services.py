"""
Kassaga topshirish servisi.

Uchta qat'iy qoida:

  1. Pattachi qo'lida BO'LMAGAN pulni topshira olmaydi — summa serverda
     tekshiriladi (F-5 formulasi bo'yicha).
  2. Topshiriq faqat kassir tasdig'idan keyin pattachi qoldig'ini kamaytiradi
     va kassa jurnaliga tushadi (35-bo'lim).
  3. Topshiriq O'CHIRILMAYDI — bekor qilinadi yoki nizoga chiqadi (F-3).
"""

from __future__ import annotations

import logging
import threading
from functools import wraps

from django.db import IntegrityError, transaction
from django.db.models import Max
from django.utils import timezone

from apps.audit import services as audit
from apps.audit.constants import AuditAction, AuditOutcome
from apps.cashbox import selectors
from apps.cashbox.constants import (
    ALLOWED_HANDOVER_TRANSITIONS,
    CashboxEntryType,
    HandoverStatus,
)
from apps.cashbox.models import CashboxEntry, CashHandover
from apps.notifications import services as notifications
from apps.notifications.constants import NotificationKind
from apps.roles.constants import Role
from apps.roles.models import RoleAssignment
from core.dates import business_today
from core.money import format_sum, require_tiyin
from core.exceptions import (
    ConflictError,
    InvalidStateTransition,
    PermissionDeniedError,
    ValidationError,
)

logger = logging.getLogger("boyterakpay.cashbox")

REFERENCE_PREFIX = "HO-"
REFERENCE_START = 10000
_CONFIRMATION_LOCK_STRIPES = tuple(threading.Lock() for _ in range(256))


def _serialize_confirmation(function):
    """Serialize same-handover confirms in-process (notably SQLite tests).

    PostgreSQL still uses ``select_for_update`` below as the cross-process
    authority. SQLite ignores row locks, so this narrow lock prevents a stale
    concurrent write and makes local/single-process operation deterministic.
    """
    @wraps(function)
    def wrapped(handover, *args, **kwargs):
        with _CONFIRMATION_LOCK_STRIPES[handover.pk % len(_CONFIRMATION_LOCK_STRIPES)]:
            return function(handover, *args, **kwargs)
    return wrapped


class HandoverTransitionNotAllowed(InvalidStateTransition):
    code = "handover_transition_not_allowed"
    message = "Topshiriq holatining bu o'tishi ruxsat etilmagan."


class InsufficientCash(ValidationError):
    code = "insufficient_cash"
    message = "Qo'lingizdagi naqddan ko'p summani topshirib bo'lmaydi."


class OwnHandoverNotAllowed(PermissionDeniedError):
    code = "own_handover_not_allowed"
    message = "O'z topshirig'ingizni o'zingiz qabul qila olmaysiz."


def _ensure_not_own_handover(handover: CashHandover, actor, *, operation: str) -> None:
    """
    Vazifalar ajratilishi (segregation of duties).

    Topshiriqni qabul qilish, nizoga chiqarish yoki nizoni hal qilish — bu
    pattachidan MUSTAQIL tekshiruv. Bir odamga COLLECTOR va CASHIER (yoki admin)
    roli berilgan bo'lsa ham, u o'z topshirig'i ustida bu amallarni bajara
    olmaydi: aks holda naqd kassaga «tushgan» deb o'zi yozib qo'yardi.
    """
    if actor is None or actor.id != handover.collector_id:
        return
    # Tranzaksiya rollback bo'ladi — `record_denied` urinish izini saqlab qoladi.
    audit.record_denied(
        AuditAction.HANDOVER_CONFIRMED,
        actor=actor,
        entity_type="CashHandover",
        entity_id=handover.id,
        metadata={"reason": "segregation_of_duties", "operation": operation,
                  "reference": handover.reference},
    )
    raise OwnHandoverNotAllowed()


def _transition(handover: CashHandover, to_status: str) -> None:
    allowed = ALLOWED_HANDOVER_TRANSITIONS.get(handover.status, set())
    if to_status not in allowed:
        raise HandoverTransitionNotAllowed(
            f"Topshiriqni {handover.status} dan {to_status} ga o'tkazib bo'lmaydi."
        )


def _next_reference() -> str:
    """
    Ketma-ket odam o'qiy oladigan raqam.

    IMMEDIATE tranzaksiya ichida chaqiriladi, shuning uchun ikkita jarayon
    bir xil raqam olmaydi; qo'shimcha himoya — `reference` ustidagi UNIQUE.
    """
    last = CashHandover.objects.aggregate(last=Max("id"))["last"] or 0
    return f"{REFERENCE_PREFIX}{REFERENCE_START + last + 1}"


# ---------------------------------------------------------------- yaratish
@transaction.atomic
def create_handover(
    *,
    collector,
    market,
    amount_tiyin: int,
    note: str = "",
    idempotency_key: str = "",
) -> CashHandover:
    """
    Pattachi kassaga topshirish yaratadi (PENDING).

    Summa QO'LDAGI naqddan oshmasligi serverda tekshiriladi — frontend
    hisobiga ishonilmaydi.
    """
    amount_tiyin = require_tiyin(amount_tiyin, field="Topshiriladigan summa")

    # Takroriy so'rov (tarmoq uzildi, tugma ikki marta bosildi) MAVJUD
    # topshiriqni qaytaradi. Tekshiruv qoldiq hisobidan OLDIN: aks holda
    # birinchi so'rov qoldiqni band qilgani uchun ikkinchisi «naqd yetarli
    # emas» degan chalg'ituvchi xato berardi.
    if idempotency_key:
        existing = CashHandover.objects.filter(
            collector=collector, idempotency_key=idempotency_key[:64]
        ).first()
        if existing is not None:
            return existing

    balance = selectors.collector_cash_balance(
        collector.id, market_ids=[market.id], today=business_today()
    )
    if amount_tiyin > balance.available_to_hand_over_tiyin:
        raise InsufficientCash(
            "Topshirish uchun mavjud naqd: "
            f"{format_sum(balance.available_to_hand_over_tiyin)}."
        )

    try:
        with transaction.atomic():
            handover = CashHandover.objects.create(
                reference=_next_reference(),
                collector=collector,
                market=market,
                amount_tiyin=amount_tiyin,
                status=HandoverStatus.PENDING,
                business_date=business_today(),
                payment_count_snapshot=balance.unhanded_payment_count,
                balance_snapshot_tiyin=balance.in_hand_tiyin,
                note=note[:300],
                idempotency_key=idempotency_key[:64],
            )
    except IntegrityError as exc:
        existing = CashHandover.objects.filter(
            collector=collector, idempotency_key=idempotency_key
        ).first()
        if existing is not None:
            return existing
        raise ConflictError("Topshiriqni yaratib bo'lmadi.") from exc

    audit.record(
        AuditAction.HANDOVER_CREATED,
        actor=collector,
        entity_type="CashHandover",
        entity_id=handover.id,
        after={
            "reference": handover.reference,
            "amount_tiyin": amount_tiyin,
            "market_id": market.id,
            "in_hand_tiyin": balance.in_hand_tiyin,
        },
    )
    logger.info(
        "handover_created ref=%s collector=%s amount=%s",
        handover.reference, collector.id, amount_tiyin,
    )
    cashier_ids = RoleAssignment.objects.active().filter(
        role=Role.CASHIER, market=market
    ).values_list("user_id", flat=True)
    from apps.users.models import User
    for cashier in User.objects.filter(id__in=cashier_ids):
        notifications.notify(
            recipient=cashier,
            kind=NotificationKind.CASH,
            title="Yangi topshiriq",
            body=f"{handover.reference} · {format_sum(amount_tiyin)}",
            link={"screen": "cashier_handover", "public_id": str(handover.public_id)},
            dedupe_key=f"cashier_handover_created:{handover.public_id}",
        )
    return handover


# ---------------------------------------------------------------- tasdiqlash
@audit.persist_denials
@_serialize_confirmation
@transaction.atomic
def confirm_handover(
    handover: CashHandover, *, cashier, counted_amount_tiyin: int | None = None,
    cashier_note: str = "",
) -> CashHandover:
    """
    Kassir topshiriqni tasdiqlaydi.

    Shu lahzada kassa jurnaliga kirim yoziladi va pattachining qo'lidagi
    naqd kamayadi (chunki F-5 formulasi endi tasdiqlangan topshiriqni
    ayiradi).
    """
    handover = CashHandover.objects.select_for_update().get(pk=handover.pk)
    _ensure_not_own_handover(handover, cashier, operation="confirm")
    if handover.status == HandoverStatus.CONFIRMED:
        return handover  # idempotent

    _transition(handover, HandoverStatus.CONFIRMED)

    counted = handover.amount_tiyin if counted_amount_tiyin is None else counted_amount_tiyin
    if counted != handover.amount_tiyin:
        raise ValidationError(
            "Sanalgan summa e'lon qilingandan farq qiladi — nizo ochish kerak."
        )

    before = {"status": handover.status}
    handover.status = HandoverStatus.CONFIRMED
    handover.cashier = cashier
    handover.confirmed_at = timezone.now()
    handover.counted_amount_tiyin = counted
    handover.cashier_note = (cashier_note or "").strip()[:300]
    handover.save(
        update_fields=["status", "cashier", "confirmed_at", "counted_amount_tiyin",
                       "cashier_note", "updated_at"]
    )

    CashboxEntry.objects.create(
        market=handover.market,
        entry_type=CashboxEntryType.HANDOVER,
        amount_tiyin=handover.amount_tiyin,
        handover=handover,
        created_by=cashier,
        business_date=business_today(),
        note=f"{handover.reference} — {handover.collector.full_name}",
    )

    audit.record(
        AuditAction.HANDOVER_CONFIRMED,
        actor=cashier,
        entity_type="CashHandover",
        entity_id=handover.id,
        before=before,
        after={"status": handover.status, "counted_amount_tiyin": counted},
        metadata={
            "reference": handover.reference,
            "collector_id": handover.collector_id,
            "amount_tiyin": handover.amount_tiyin,
            **({"cashier_note": handover.cashier_note} if handover.cashier_note else {}),
        },
    )
    notifications.notify(
        recipient=handover.collector,
        kind=NotificationKind.CASH,
        title="Kassaga topshirildi",
        body=f"{handover.reference} · {format_sum(handover.amount_tiyin)}",
        link={"screen": "handover", "public_id": str(handover.public_id)},
        dedupe_key=f"handover_confirmed:{handover.public_id}",
    )
    return handover


@audit.persist_denials
@transaction.atomic
def dispute_handover(
    handover: CashHandover, *, cashier, counted_amount_tiyin: int, note: str
) -> CashHandover:
    """
    Kassir sanagan summa mos kelmadi — nizo (37-bo'lim).

    Pattachi qoldig'i O'ZGARMAYDI: pul kassaga tushmadi, lekin uni qayta
    topshirib ham bo'lmaydi (nizo yopilmaguncha band turadi). Yechim
    admin zimmasida.
    """
    handover = CashHandover.objects.select_for_update().get(pk=handover.pk)
    _ensure_not_own_handover(handover, cashier, operation="dispute")
    _transition(handover, HandoverStatus.DISPUTED)

    note = (note or "").strip()
    if not note:
        raise ValidationError("Nizo uchun izoh majburiy.")

    before = {"status": handover.status}
    handover.status = HandoverStatus.DISPUTED
    handover.cashier = cashier
    handover.counted_amount_tiyin = counted_amount_tiyin
    handover.dispute_note = note[:300]
    handover.disputed_at = timezone.now()
    handover.save(
        update_fields=["status", "cashier", "counted_amount_tiyin", "dispute_note",
                       "disputed_at", "updated_at"]
    )

    audit.record(
        AuditAction.HANDOVER_DISPUTED,
        actor=cashier,
        outcome=AuditOutcome.FAILURE,
        entity_type="CashHandover",
        entity_id=handover.id,
        before=before,
        after={"status": handover.status},
        metadata={
            "reference": handover.reference,
            "expected_tiyin": handover.amount_tiyin,
            "counted_tiyin": counted_amount_tiyin,
            "note": handover.dispute_note,
        },
    )
    notifications.notify(
        recipient=handover.collector,
        kind=NotificationKind.CASH,
        title="Kassa topshirishda nizo",
        body=f"{handover.reference} · kassir {format_sum(counted_amount_tiyin)} sanadi",
        link={"screen": "handover", "public_id": str(handover.public_id)},
        dedupe_key=f"handover_disputed:{handover.public_id}",
    )
    # Nizoni admin yopadi — bozor admin/moliya adminlariga ham xabar.
    for admin in _dispute_resolvers(handover.market):
        notifications.notify(
            recipient=admin,
            kind=NotificationKind.CASH,
            title="Kassada yangi nizo",
            body=(f"{handover.reference} · {handover.collector.full_name}: e'lon "
                  f"{format_sum(handover.amount_tiyin)}, sanaldi {format_sum(counted_amount_tiyin)}"),
            link={"screen": "handover", "public_id": str(handover.public_id)},
            dedupe_key=f"handover_disputed_admin:{handover.public_id}:{admin.id}",
        )
    return handover


def _dispute_resolvers(market) -> list:
    """Bozor bo'yicha nizoni yecha oladigan faol adminlar (bozor yoki tashkilot darajasi)."""
    from django.db.models import Q

    from apps.roles.constants import ROLE_PERMISSIONS, Permission
    from apps.roles.models import RoleAssignment
    from apps.users.constants import UserStatus

    roles = [r for r, perms in ROLE_PERMISSIONS.items() if Permission.CASH_DISPUTE_RESOLVE in perms]
    assignments = (
        RoleAssignment.objects.active()
        .filter(role__in=roles, user__status=UserStatus.ACTIVE)
        .filter(Q(market=market) | Q(organization_id=market.organization_id))
        .select_related("user")
    )
    return list({a.user_id: a.user for a in assignments}.values())


@transaction.atomic
def cancel_handover(handover: CashHandover, *, actor, reason: str) -> CashHandover:
    """
    Topshiriqni bekor qilish — faqat kassir hali tasdiqlamagan bo'lsa.

    Yozuv bazada qoladi (F-3): status CANCELLED bo'ladi, tarix yo'qolmaydi.
    """
    reason = (reason or "").strip()
    if not reason:
        raise ValidationError("Bekor qilish uchun sabab majburiy.")

    handover = CashHandover.objects.select_for_update().get(pk=handover.pk)
    _transition(handover, HandoverStatus.CANCELLED)

    before = {"status": handover.status}
    handover.status = HandoverStatus.CANCELLED
    handover.cancelled_at = timezone.now()
    handover.cancel_reason = reason[:300]
    handover.save(
        update_fields=["status", "cancelled_at", "cancel_reason", "updated_at"]
    )
    audit.record(
        AuditAction.HANDOVER_CREATED,
        actor=actor,
        outcome=AuditOutcome.FAILURE,
        entity_type="CashHandover",
        entity_id=handover.id,
        before=before,
        after={"status": handover.status},
        metadata={"reason": handover.cancel_reason},
    )
    return handover


@transaction.atomic
def create_adjustment(
    *, market, actor, amount_tiyin: int, reason: str, idempotency_key: str
) -> CashboxEntry:
    """Kassa qoldig'ini *belgili* append-only yozuv bilan tuzatadi.

    Qoldiq qiymati hech qachon bevosita o'rnatilmaydi. Idempotency kaliti
    note ichida emas, barqaror audit metama'lumotida saqlanadi; amaldagi
    sxemani xavfli migratsiyasiz takroriy yuborishni ham bloklaymiz.
    """
    reason = (reason or "").strip()
    key = (idempotency_key or "").strip()[:64]
    amount = require_tiyin(amount_tiyin, field="Tuzatish summasi", allow_negative=True)
    if not reason:
        raise ValidationError("Tuzatish sababi majburiy.")
    if not key:
        raise ValidationError("Idempotency kaliti majburiy.")

    existing = CashboxEntry.objects.filter(market=market, idempotency_key=key).first()
    if existing:
        return existing
    try:
        with transaction.atomic():
            entry = CashboxEntry.objects.create(
                market=market,
                entry_type=CashboxEntryType.ADJUSTMENT,
                amount_tiyin=amount,
                created_by=actor,
                business_date=business_today(),
                note=reason[:300],
                idempotency_key=key,
            )
    except IntegrityError:
        return CashboxEntry.objects.get(market=market, idempotency_key=key)
    audit.record(
        AuditAction.CASHBOX_ADJUSTED,
        actor=actor,
        entity_type="CashboxEntry",
        entity_id=entry.id,
        after={"amount_tiyin": amount, "market_id": market.id},
        metadata={"reason": reason[:300], "idempotency_key": key, "market_id": market.id},
    )
    return entry


@audit.persist_denials
@transaction.atomic
def resolve_handover_dispute(
    handover: CashHandover, *, actor, outcome: str, reason: str
) -> CashHandover:
    """Nizoli topshiriqni tasdiqlaydi yoki bekor qiladi, tarixni saqlaydi."""
    reason = (reason or "").strip()
    if not reason:
        raise ValidationError("Yechim izohi majburiy.")
    locked = CashHandover.objects.select_for_update().get(pk=handover.pk)
    _ensure_not_own_handover(locked, actor, operation="resolve_dispute")
    if locked.status in {HandoverStatus.CONFIRMED, HandoverStatus.CANCELLED}:
        return locked
    if locked.status != HandoverStatus.DISPUTED:
        raise HandoverTransitionNotAllowed("Faqat nizoli topshiriq hal qilinadi.")

    before = {"status": locked.status, "counted_amount_tiyin": locked.counted_amount_tiyin}
    if outcome == "CONFIRM_DECLARED":
        # confirm_handover ichidagi qo'shimcha lock/atomic va ledger UNIQUE
        # bir xil topshiriqni ikki marta kassaga kirita olmaydi.
        locked.resolution_note = reason[:300]
        locked.save(update_fields=["resolution_note", "updated_at"])
        resolved = confirm_handover(
            locked, cashier=actor, counted_amount_tiyin=locked.amount_tiyin
        )
    elif outcome == "CANCEL":
        resolved = cancel_handover(locked, actor=actor, reason=reason)
        resolved.resolved_by = actor
        resolved.resolution_note = reason[:300]
        resolved.save(update_fields=["resolved_by", "resolution_note", "updated_at"])
    else:
        raise ValidationError("Noma'lum yechim turi.")

    audit.record(
        AuditAction.HANDOVER_RESOLVED,
        actor=actor,
        entity_type="CashHandover",
        entity_id=resolved.id,
        before=before,
        after={"status": resolved.status},
        metadata={"outcome": outcome, "reason": reason[:300]},
    )
    return resolved


@transaction.atomic
def create_deposit(
    *, market, actor, amount_tiyin: int, document_reference: str, reason: str, idempotency_key: str,
    deposited_on=None, recipient: str = "",
) -> CashboxEntry:
    """
    Kassadan bankka (inkassatsiya) topshirish — kassadan CHIQIM.

    Tuzatishdan farqi: bu oddiy operatsion harakat, xato tuzatish emas.
    Shuning uchun alohida tur (`DEPOSIT`) va bank hujjati raqami majburiy —
    keyin bank ko'chirmasi bilan solishtirish uchun.

    Kassada bor puldan ko'p topshirib bo'lmaydi: qoldiq jurnaldan
    hisoblanadi (F-5) va manfiyga tushishi jismoniy imkonsiz holatni
    anglatardi.
    """
    from django.db.models import Sum

    reason = (reason or "").strip()
    document = (document_reference or "").strip()
    key = (idempotency_key or "").strip()[:64]
    amount = require_tiyin(amount_tiyin, field="Topshirish summasi")
    if len(document) < 2:
        raise ValidationError("Bank hujjati raqami majburiy.")
    if not key:
        raise ValidationError("Idempotency kaliti majburiy.")

    existing = CashboxEntry.objects.filter(market=market, idempotency_key=key).first()
    if existing:
        return existing

    balance = CashboxEntry.objects.filter(market=market).aggregate(t=Sum("amount_tiyin"))["t"] or 0
    if amount > balance:
        raise ConflictError("Kassada buncha pul yo'q — topshirish summasi qoldiqdan oshmasligi kerak.")

    recipient = (recipient or "").strip()
    if deposited_on is not None and deposited_on > business_today():
        raise ValidationError("Topshirish sanasi kelajakda bo'lishi mumkin emas.")
    note = f"Bank hujjati: {document}"
    if recipient:
        note = f"{note} · Qabul qildi: {recipient}"
    if deposited_on is not None and deposited_on != business_today():
        note = f"{note} · Sana: {deposited_on.isoformat()}"
    if reason:
        note = f"{note} · {reason}"
    entry = CashboxEntry.objects.create(
        market=market,
        entry_type=CashboxEntryType.DEPOSIT,
        amount_tiyin=-amount,
        created_by=actor,
        business_date=business_today(),
        note=note[:300],
        idempotency_key=key,
    )
    audit.record(
        AuditAction.CASHBOX_DEPOSITED,
        actor=actor,
        entity_type="CashboxEntry",
        entity_id=entry.id,
        after={"amount_tiyin": -amount, "market_id": market.id, "balance_before_tiyin": balance},
        metadata={
            "document_reference": document[:100], "reason": reason[:200], "idempotency_key": key,
            **({"recipient": recipient[:100]} if recipient else {}),
            **({"deposited_on": deposited_on.isoformat()} if deposited_on is not None else {}),
        },
    )
    return entry


# ---------------------------------------------------------------- bekor qilingan naqd qaytishi
class CashInTransit(ConflictError):
    code = "cash_in_transit"
    message = "Pattachining topshirig'i hali kassir tomonidan hal qilinmagan."


class CashboxInsufficientForReturn(ConflictError):
    code = "cashbox_insufficient_for_return"
    message = "Kassada qaytarish uchun yetarli naqd yo'q."


def record_reversed_cash_return(*, payment, actor, amount_tiyin: int) -> CashboxEntry:
    """
    Kassaga topshirib bo'lingan naqd to'lov bekor qilindi — pul kassadan qaytadi.

    Append-only `REVERSAL` yozuvi (manfiy summa) pattachining oxirgi tasdiqlangan
    topshirig'iga bog'lanadi. Pattachi qoldig'i formulasi bu yozuvni
    «topshirilgan» dan ayiradi, shuning uchun reversal pattachini MANFIY
    qoldiqda qoldirmaydi va uning keyingi haqiqiy naqdini topshirishga
    to'sqinlik qilmaydi. Kassa qoldig'i esa shu summaga kamayadi (pul
    sotuvchiga/pattachiga qaytariladi).

    Chaqiruvchi tranzaksiya ichida chaqirishi shart (`PaymentReverseView`).
    """
    amount = require_tiyin(amount_tiyin, field="Qaytariladigan summa")
    handover = (
        CashHandover.objects.filter(
            collector_id=payment.collected_by_id, market_id=payment.market_id,
            status=HandoverStatus.CONFIRMED,
        )
        .order_by("-confirmed_at", "-id")
        .first()
    )
    if handover is None:
        raise CashInTransit(
            "Pattachining tasdiqlangan topshirig'i topilmadi — qaytarishni bog'lab bo'lmaydi."
        )
    key = f"rev:{payment.public_id}"[:64]
    existing = CashboxEntry.objects.filter(market_id=payment.market_id, idempotency_key=key).first()
    if existing is not None:
        return existing
    # `create_deposit` bilan bir xil qoida: kassada yo'q pulni qaytarib bo'lmaydi.
    # Pul allaqachon bankka topshirilgan bo'lsa, qoldiq manfiy bo'lardi — 409;
    # chaqiruvchining tranzaksiyasi reversal'ni ham orqaga qaytaradi.
    balance = selectors.cashbox_balance(payment.market_id)
    if amount > balance:
        raise CashboxInsufficientForReturn(
            "Kassada qaytarish uchun yetarli naqd yo'q (pul bankka topshirilgan bo'lishi "
            "mumkin). Avval kassa holatini tekshiring.",
            details={"cashbox_balance_tiyin": balance, "return_tiyin": amount},
        )
    try:
        with transaction.atomic():
            entry = CashboxEntry.objects.create(
                market_id=payment.market_id,
                entry_type=CashboxEntryType.REVERSAL,
                amount_tiyin=-amount,
                handover=handover,
                created_by=actor,
                business_date=business_today(),
                note=f"To'lov {str(payment.public_id)[:8]} bekor qilindi — naqd kassadan qaytarildi",
                idempotency_key=key,
            )
    except IntegrityError:
        # Parallel so'rov xuddi shu kalit bilan yozib ulgurdi — o'sha yozuv qaytadi.
        return CashboxEntry.objects.get(market_id=payment.market_id, idempotency_key=key)
    audit.record(
        AuditAction.CASHBOX_ADJUSTED,
        actor=actor,
        entity_type="CashboxEntry",
        entity_id=entry.id,
        after={"amount_tiyin": -amount, "market_id": payment.market_id, "entry_type": "REVERSAL"},
        metadata={
            "reason": "reversed_cash_return",
            "payment_public_id": str(payment.public_id),
            "handover_reference": handover.reference,
            "collector_id": payment.collected_by_id,
        },
    )
    return entry
