"""
QR sessiya servisi.

Uchta qat'iy qoida:

  1. Summani SERVER belgilaydi. Mijoz yuborgan summa faqat «bugungi / jami
     qarz / boshqa» variantlaridan biri sifatida tekshiriladi va qarzdan
     oshib keta olmaydi.
  2. Sessiya bir martalik: PAID bo'lgach qayta ochilmaydi (15-bo'lim).
  3. To'lovni FAQAT provayder tasdiqlaydi (F-9). Bu modul hech qachon
     o'z-o'zidan PAID qilmaydi — u faqat webhook chaqiruvi orqali yopiladi.
"""

from __future__ import annotations

import logging
from datetime import timedelta

from django.db import IntegrityError, transaction
from django.utils import timezone

from apps.audit import services as audit
from apps.audit.constants import AuditAction, AuditOutcome
from apps.payments import services as payment_services
from apps.payments.constants import PaymentMethod, PaymentSource, PaymentStatus
from apps.payments.models import Payment
from apps.qr_payments.constants import (
    ALLOWED_SESSION_TRANSITIONS,
    DEFAULT_SESSION_TTL_SECONDS,
    MAX_SESSION_TTL_SECONDS,
    PaymentSessionStatus,
)
from apps.qr_payments.models import PaymentSession, generate_token, hash_token
from core.dates import business_today
from core.exceptions import (
    ConflictError,
    InvalidStateTransition,
    NotFoundError,
    ValidationError,
)

logger = logging.getLogger("boyterakpay.qr")


class SessionTransitionNotAllowed(InvalidStateTransition):
    code = "session_transition_not_allowed"
    message = "QR sessiya holatining bu o'tishi ruxsat etilmagan."


class SessionNotOpen(ConflictError):
    code = "session_not_open"
    message = "Bu QR endi yaroqli emas."


def _transition(session: PaymentSession, to_status: str) -> None:
    allowed = ALLOWED_SESSION_TRANSITIONS.get(session.status, set())
    if to_status not in allowed:
        raise SessionTransitionNotAllowed(
            f"Sessiyani {session.status} dan {to_status} ga o'tkazib bo'lmaydi."
        )


@transaction.atomic
def create_session(
    *,
    collector,
    tenant,
    market_place,
    amount_tiyin: int,
    ttl_seconds: int = DEFAULT_SESSION_TTL_SECONDS,
    idempotency_key: str = "",
) -> tuple[PaymentSession, str]:
    """
    Yangi QR sessiyasi yaratadi.

    Qaytaradi: (sessiya, XOM TOKEN). Xom token FAQAT shu javobda ko'rinadi
    va bazada saqlanmaydi — keyin uni hech kim, hatto admin ham, tiklay
    olmaydi.
    """
    if amount_tiyin <= 0:
        raise ValidationError("To'lov summasi musbat bo'lishi kerak.")
    ttl_seconds = max(60, min(int(ttl_seconds), MAX_SESSION_TTL_SECONDS))

    if market_place.sector.market_id != tenant.market_id:
        raise ValidationError("Savdo joyi ijarachining bozoriga tegishli emas.")

    if idempotency_key:
        existing = PaymentSession.objects.filter(
            collector=collector, idempotency_key=idempotency_key[:64]
        ).first()
        if existing is not None:
            # Xom token qaytarilmaydi — u bazada saqlanmaydi. Mijoz sessiyani
            # `public_id` bo'yicha kuzatadi.
            return existing, ""

    token = generate_token()
    try:
        with transaction.atomic():
            session = PaymentSession.objects.create(
                token_hash=hash_token(token),
                tenant=tenant,
                market_id=tenant.market_id,
                market_place=market_place,
                collector=collector,
                amount_tiyin=amount_tiyin,
                status=PaymentSessionStatus.PENDING,
                expires_at=timezone.now() + timedelta(seconds=ttl_seconds),
                business_date=business_today(),
                idempotency_key=idempotency_key[:64],
            )
    except IntegrityError as exc:
        existing = PaymentSession.objects.filter(
            collector=collector, idempotency_key=idempotency_key
        ).first()
        if existing is not None:
            # Takroriy so'rov: mavjud sessiya qaytariladi, LEKIN tokenni
            # tiklab bo'lmaydi (u faqat xeshda). Mijoz sessiyani public_id
            # bo'yicha kuzatishi mumkin.
            return existing, ""
        raise ConflictError("QR sessiyasini yaratib bo'lmadi.") from exc

    audit.record(
        AuditAction.QR_SESSION_CREATED,
        actor=collector,
        entity_type="PaymentSession",
        entity_id=session.id,
        after={
            "public_id": str(session.public_id),
            "amount_tiyin": amount_tiyin,
            "market_place": market_place.code,
            "tenant_id": tenant.id,
            "expires_at": session.expires_at.isoformat(),
        },
    )
    logger.info(
        "qr_session_created id=%s collector=%s amount=%s",
        session.id, collector.id, amount_tiyin,
    )
    return session, token


def resolve_token(token: str) -> PaymentSession:
    """
    Tokendan sessiyani topadi va muddatini tekshiradi.

    Topilmagan va muddati tugagan holatlar bir xil xato beradi: mavjudlik
    faktining o'zi ham ma'lumot (06-threat-model.md).
    """
    session = (
        PaymentSession.objects.with_related()
        .filter(token_hash=hash_token(token))
        .first()
    )
    if session is None:
        raise NotFoundError("QR topilmadi yoki muddati tugagan.")
    expire_if_due(session)
    return session


@transaction.atomic
def register_open(session: PaymentSession) -> PaymentSession:
    """Sessiya ochilganini qayd etadi — «sotuvchi skanerladimi?» savoliga javob."""
    session.open_count += 1
    fields = ["open_count", "updated_at"]
    if session.first_opened_at is None:
        session.first_opened_at = timezone.now()
        fields.append("first_opened_at")
    session.save(update_fields=fields)
    return session


def expire_if_due(session: PaymentSession) -> PaymentSession:
    """Muddati o'tgan PENDING sessiyani EXPIRED ga o'tkazadi (lazy)."""
    if session.status != PaymentSessionStatus.PENDING or not session.is_expired:
        return session
    session.status = PaymentSessionStatus.EXPIRED
    session.save(update_fields=["status", "updated_at"])
    return session


@transaction.atomic
def cancel_session(session: PaymentSession, *, actor) -> PaymentSession:
    """Pattachi QRni bekor qiladi (masalan noto'g'ri summa kiritgan)."""
    session = PaymentSession.objects.select_for_update().get(pk=session.pk)
    if session.status == PaymentSessionStatus.CANCELLED:
        return session
    _transition(session, PaymentSessionStatus.CANCELLED)
    session.status = PaymentSessionStatus.CANCELLED
    session.cancelled_at = timezone.now()
    session.save(update_fields=["status", "cancelled_at", "updated_at"])
    audit.record(
        AuditAction.QR_SESSION_USED,
        actor=actor,
        outcome=AuditOutcome.FAILURE,
        entity_type="PaymentSession",
        entity_id=session.id,
        after={"status": session.status},
        metadata={"reason": "cancelled_by_collector"},
    )
    return session


@transaction.atomic
def attach_pending_payment(session: PaymentSession, *, provider: str) -> Payment:
    """
    Sessiya uchun kutilayotgan to'lov yozuvini yaratadi (yoki mavjudini qaytaradi).

    Bu yozuv qarzni KAMAYTIRMAYDI — u faqat provayder javobini kutayotgan
    joy. Tasdiqlash `mark_paid()` da, faqat webhook orqali (F-9).
    """
    if session.payment_id:
        return session.payment
    if not session.is_open:
        raise SessionNotOpen()

    payment = payment_services.create_payment(
        tenant=session.tenant,
        amount_tiyin=session.amount_tiyin,
        method=PaymentMethod.ONLINE,
        source=PaymentSource.QR_SESSION,
        market_place=session.market_place,
        collected_by=session.collector,
        created_by=None,
        idempotency_key="",
        note=f"QR {session.public_id} · {provider}",
    )
    session.payment = payment
    session.save(update_fields=["payment", "updated_at"])
    return payment


@transaction.atomic
def mark_paid(session: PaymentSession, *, paid_at=None) -> PaymentSession:
    """
    Sessiyani to'langan deb yopadi.

    DIQQAT: bu funksiya FAQAT provayder tasdig'i qayta ishlanayotganda
    chaqiriladi (apps/payments/webhooks.py). Mijoz so'rovi, brauzer
    redirect'i yoki pattachi bosishi bu yerga OLIB KELMAYDI (F-9).
    """
    session = PaymentSession.objects.select_for_update().get(pk=session.pk)
    if session.status == PaymentSessionStatus.PAID:
        return session

    if session.status != PaymentSessionStatus.PENDING:
        # Muddati tugagan sessiyaga kech kelgan tasdiq: pulni rad etmaymiz,
        # chunki u HAQIQATDA to'langan. Sessiya baribir yopiladi va bu
        # holat auditda alohida ko'rinadi.
        audit.record(
            AuditAction.QR_SESSION_USED,
            entity_type="PaymentSession",
            entity_id=session.id,
            metadata={"late_confirmation_from_status": session.status},
        )

    payment = session.payment
    if payment is None:
        raise ConflictError("Sessiyaga to'lov biriktirilmagan.")
    if payment.status != PaymentStatus.CONFIRMED:
        raise ConflictError("To'lov hali tasdiqlanmagan.")

    session.status = PaymentSessionStatus.PAID
    session.paid_at = paid_at or timezone.now()
    session.save(update_fields=["status", "paid_at", "updated_at"])

    audit.record(
        AuditAction.QR_SESSION_USED,
        entity_type="PaymentSession",
        entity_id=session.id,
        after={"status": session.status, "payment_id": payment.id},
        metadata={"amount_tiyin": session.amount_tiyin},
    )
    return session


def expire_stale_sessions(*, limit: int = 500) -> int:
    """Muddati o'tgan sessiyalarni yopadi. Rejalashtirilgan buyruq uchun."""
    stale = PaymentSession.objects.filter(
        status=PaymentSessionStatus.PENDING, expires_at__lte=timezone.now()
    )[:limit]
    ids = list(stale.values_list("id", flat=True))
    if not ids:
        return 0
    return PaymentSession.objects.filter(id__in=ids).update(
        status=PaymentSessionStatus.EXPIRED, updated_at=timezone.now()
    )
