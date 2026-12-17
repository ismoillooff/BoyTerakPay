"""
To'lov servis qatlami.

Qat'iy qoidalar:

  1. `payment.status = "CONFIRMED"` deb to'g'ridan-to'g'ri yozish TAQIQLANGAN.
     Har bir o'tish `transition()` orqali (F-11).
  2. Tasdiqlash HAR DOIM taqsimlashni ishga tushiradi — «tasdiqlangan, lekin
     hech qaysi kunni yopmagan» to'lov holati mavjud emas.
  3. Har bir tasdiqlash va bekor qilish auditga tushadi (F-13).
"""

from __future__ import annotations

import logging

from django.db import IntegrityError, transaction
from django.utils import timezone

from apps.audit import services as audit
from apps.audit.constants import AuditAction, AuditOutcome
from apps.payments import allocation as allocation_service
from apps.payments.constants import (
    ALLOWED_PAYMENT_TRANSITIONS,
    PaymentMethod,
    PaymentSource,
    PaymentStatus,
)
from apps.payments.exceptions import (
    DuplicatePayment,
    PaymentTransitionNotAllowed,
)
from apps.payments.models import Payment
from core.dates import business_date_of, business_today
from core.exceptions import ConflictError, ValidationError
from core.money import require_tiyin

logger = logging.getLogger("boyterakpay.payments")


# ---------------------------------------------------------------- holat mashinasi
def transition(payment: Payment, to_status: str) -> None:
    """
    Holat o'tishini tekshiradi (yozmaydi).

    Ruxsat etilmagan o'tish `InvalidStateTransition` beradi — masalan
    REVERSED dan CONFIRMED ga qaytish mumkin emas.
    """
    allowed = ALLOWED_PAYMENT_TRANSITIONS.get(payment.status, set())
    if to_status not in allowed:
        raise PaymentTransitionNotAllowed(
            f"To'lov holatini {payment.status} dan {to_status} ga o'tkazib bo'lmaydi."
        )


# ---------------------------------------------------------------- yaratish
@transaction.atomic
def create_payment(
    *,
    tenant,
    amount_tiyin: int,
    method: str,
    source: str,
    market_place=None,
    collected_by=None,
    created_by=None,
    idempotency_key: str = "",
    note: str = "",
    business_date=None,
) -> Payment:
    """
    Kutilayotgan (PENDING) to'lov yozuvini yaratadi.

    PENDING to'lov qarzni KAMAYTIRMAYDI. Naqd uchun uni pattachi tasdiqlaydi,
    online uchun esa provayder webhook'i (F-9, F-10).
    """
    amount_tiyin = require_tiyin(amount_tiyin, field="To'lov summasi")

    market_id = tenant.market_id
    if market_place is not None and market_place.sector.market_id != market_id:
        raise ValidationError("Savdo joyi ijarachining bozoriga tegishli emas.")

    try:
        # Ichki atomic — IntegrityError tashqi tranzaksiyani buzmasligi
        # uchun savepoint kerak (Django'da xato ko'targan tranzaksiyada
        # keyingi so'rov bajarilmaydi).
        with transaction.atomic():
            payment = Payment.objects.create(
                tenant=tenant,
                market_id=market_id,
                market_place=market_place,
                amount_tiyin=amount_tiyin,
                method=method,
                source=source,
                status=PaymentStatus.PENDING,
                collected_by=collected_by,
                created_by=created_by,
                business_date=business_date or business_today(),
                idempotency_key=idempotency_key[:64],
                note=note[:300],
            )
    except IntegrityError as exc:
        # Yagona indeks ishladi — bu so'rov allaqachon bajarilgan.
        existing = Payment.objects.filter(
            created_by=created_by, idempotency_key=idempotency_key
        ).first()
        if existing is not None:
            return existing
        raise DuplicatePayment() from exc

    audit.record(
        AuditAction.PAYMENT_CREATED,
        actor=created_by,
        entity_type="Payment",
        entity_id=payment.id,
        after={
            "public_id": str(payment.public_id),
            "amount_tiyin": amount_tiyin,
            "method": method,
            "source": source,
            "tenant_id": tenant.id,
        },
    )
    return payment


# ---------------------------------------------------------------- tasdiqlash
@transaction.atomic
def confirm_payment(
    payment: Payment, *, actor=None, paid_at=None, audit_metadata: dict | None = None
) -> Payment:
    """
    To'lovni tasdiqlaydi va darhol FIFO taqsimlaydi.

    Idempotent: allaqachon CONFIRMED bo'lgan to'lov qayta tasdiqlanmaydi va
    ikkinchi marta taqsimlanmaydi.
    """
    payment = Payment.objects.select_for_update().get(pk=payment.pk)
    if payment.status == PaymentStatus.CONFIRMED:
        return payment

    transition(payment, PaymentStatus.CONFIRMED)

    now = timezone.now()
    payment.status = PaymentStatus.CONFIRMED
    payment.confirmed_at = now
    payment.paid_at = paid_at or now
    payment.business_date = business_date_of(payment.paid_at)
    payment.save(
        update_fields=["status", "confirmed_at", "paid_at", "business_date", "updated_at"]
    )

    result = allocation_service.allocate_payment(payment, actor=actor)

    audit.record(
        AuditAction.PAYMENT_CONFIRMED,
        actor=actor,
        entity_type="Payment",
        entity_id=payment.id,
        before={"status": PaymentStatus.PENDING},
        after={"status": payment.status},
        metadata={
            "amount_tiyin": payment.amount_tiyin,
            "method": payment.method,
            "allocated_tiyin": result.allocated_tiyin,
            "credit_tiyin": result.credit_tiyin,
            "charges_closed": result.charges_closed,
            **(audit_metadata or {}),
        },
    )
    logger.info(
        "payment_confirmed",
        extra={
            "payment_public_id": str(payment.public_id),
            "amount_tiyin": payment.amount_tiyin,
            "allocated_tiyin": result.allocated_tiyin,
            "credit_tiyin": result.credit_tiyin,
            "status_transition": "PENDING->CONFIRMED",
        },
    )
    return payment


@transaction.atomic
def fail_payment(payment: Payment, *, reason: str, actor=None) -> Payment:
    """Kutilayotgan to'lovni muvaffaqiyatsiz deb belgilaydi."""
    transition(payment, PaymentStatus.FAILED)
    payment.status = PaymentStatus.FAILED
    payment.failure_reason = (reason or "")[:300]
    payment.save(update_fields=["status", "failure_reason", "updated_at"])
    audit.record(
        AuditAction.PAYMENT_CREATED,
        actor=actor,
        outcome=AuditOutcome.FAILURE,
        entity_type="Payment",
        entity_id=payment.id,
        after={"status": payment.status},
        metadata={"reason": payment.failure_reason},
    )
    return payment


class CashAlreadyHandedOver(ConflictError):
    code = "cash_already_handed_over"
    message = "Bu naqd allaqachon kassaga topshirilgan."


def cash_reversal_shortfall(payment: Payment) -> int:
    """
    Naqd to'lov bekor qilinsa pattachi qoldig'i qanchaga manfiy bo'ladi (0 — bo'lmaydi).

    Pattachi qo'lidagi naqd = Σ(tasdiqlangan naqd) − Σ(tasdiqlangan topshiriq).
    Pul allaqachon kassaga topshirilgan (yoki PENDING/DISPUTED topshiriqda)
    bo'lsa, reversal qoldiqni manfiy qiladi, kassada esa pul qoladi. Bu
    DIZAYN bo'yicha ruxsat etilgan (risk: COLLECTOR_BALANCE_NEGATIVE), lekin
    admin buni ONGLI tasdiqlashi kerak — `PaymentReverseView` ga qarang.
    """
    if payment.method != PaymentMethod.CASH or not payment.collected_by_id:
        return 0
    if payment.status != PaymentStatus.CONFIRMED:
        return 0
    from apps.cashbox.selectors import collector_cash_balance

    balance = collector_cash_balance(payment.collected_by_id, market_ids=[payment.market_id])
    return max(payment.amount_tiyin - balance.available_to_hand_over_tiyin, 0)


@transaction.atomic
def reverse_payment(
    payment: Payment, *, actor, reason: str, audit_metadata: dict | None = None
) -> Payment:
    """
    Tasdiqlangan to'lovni bekor qiladi.

    Yozuv O'CHIRILMAYDI: holati REVERSED bo'ladi, taqsimotlar bazada qoladi,
    lekin ular endi «to'langan» deb sanalmaydi va hisoblanmalar qarzga
    qaytadi (F-3).
    """
    reason = (reason or "").strip()
    if not reason:
        raise ValidationError("Bekor qilish uchun sabab majburiy.")

    # Stale model nusxasiga ishonmaymiz. Ikki operator bir vaqtda bosganda
    # faqat bittasi moliyaviy taqsimotni yechadi; ikkinchisi blokdan keyin
    # yakunlangan natijani idempotent tarzda oladi.
    payment = Payment.objects.select_for_update().get(pk=payment.pk)
    if payment.status == PaymentStatus.REVERSED:
        return payment

    transition(payment, PaymentStatus.REVERSED)

    before = {"status": payment.status}
    payment.status = PaymentStatus.REVERSED
    payment.reversed_at = timezone.now()
    payment.reversed_by = actor
    payment.reversal_reason = reason[:300]
    payment.save(
        update_fields=["status", "reversed_at", "reversed_by", "reversal_reason",
                       "updated_at"]
    )

    touched = allocation_service.unwind_allocations(payment, actor=actor)

    audit.record(
        AuditAction.PAYMENT_REVERSED,
        actor=actor,
        entity_type="Payment",
        entity_id=payment.id,
        before=before,
        after={"status": payment.status},
        metadata={"reason": reason[:300], "charges_reopened": touched, **(audit_metadata or {})},
    )
    return payment


# ---------------------------------------------------------------- qulaylik
def create_confirmed_cash_payment(
    *,
    tenant,
    amount_tiyin: int,
    collector,
    market_place=None,
    source: str = PaymentSource.COLLECTOR_CASH,
    idempotency_key: str = "",
    note: str = "",
    audit_metadata: dict | None = None,
) -> Payment:
    """
    Naqd to'lovni bir amalda yaratadi va tasdiqlaydi.

    Bu qisqartma FAQAT naqdni HAQIQATDA qabul qilgan pattachi uchun: pul
    allaqachon qo'lida, ya'ni tasdiqlash zanjirida kutadigan tomon yo'q (F-10).
    """
    payment = create_payment(
        tenant=tenant,
        amount_tiyin=amount_tiyin,
        method=PaymentMethod.CASH,
        source=source,
        market_place=market_place,
        collected_by=collector,
        created_by=collector,
        idempotency_key=idempotency_key,
        note=note,
    )
    if payment.status == PaymentStatus.CONFIRMED:
        return payment  # idempotentlik: takroriy so'rov
    return confirm_payment(payment, actor=collector, audit_metadata=audit_metadata)
