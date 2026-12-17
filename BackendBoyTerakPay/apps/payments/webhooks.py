"""
Provayder webhook'i — online to'lovning YAGONA tasdiqlash manbai (F-9).

Uchta himoya:

  1. IMZO. Har bir so'rov `X-Signature` sarlavhasidagi HMAC-SHA256 bilan
     tekshiriladi. Sir sozlanmagan bo'lsa endpoint umuman YOPIQ — tasodifan
     ochiq qolgandan ko'ra ishlamagani xavfsizroq.

  2. IDEMPOTENTLIK. `UNIQUE(provider, provider_event_id)` — provayder bir
     hodisani o'n marta yuborsa ham moliyaviy effekt bir marta (F-8).

  3. SUMMA SERVERDAN. Provayder yuborgan summa YOZILMAYDI, faqat
     solishtiriladi. Mos kelmasa to'lov tasdiqlanmaydi.
"""

from __future__ import annotations

import hashlib
import hmac
import logging

from django.conf import settings
from django.db import IntegrityError, transaction
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.audit import services as audit
from apps.audit.constants import AuditAction
from apps.payments import services as payment_services
from apps.payments.constants import (
    PaymentProvider,
    PaymentStatus,
    ProviderTransactionStatus,
)
from apps.payments.models import Payment, ProviderTransaction
from apps.qr_payments import services as qr_services
from apps.qr_payments.models import PaymentSession
from core.exceptions import AuthenticationError, NotFoundError, ValidationError

logger = logging.getLogger("boyterakpay.webhooks")


def verify_signature(raw_body: bytes, signature: str) -> None:
    secret = getattr(settings, "PAYMENT_WEBHOOK_SECRET", "")
    if not secret:
        raise AuthenticationError("Webhook sozlanmagan.")
    expected = hmac.new(
        secret.encode("utf-8"), raw_body, hashlib.sha256
    ).hexdigest()
    if not hmac.compare_digest(expected, (signature or "").strip().lower()):
        raise AuthenticationError("Webhook imzosi noto'g'ri.")


class PaymentWebhookView(APIView):
    """
    POST /api/v1/webhooks/payments/{provider}/

    Kutilgan tana:
        {"event_id": "...", "session": "<public_id>", "status": "SUCCEEDED",
         "amount_tiyin": 5000000}
    """

    authentication_classes = []
    permission_classes = [AllowAny]
    throttle_scope = "payment_write"

    def post(self, request, provider: str):
        provider = (provider or "").upper()
        if provider not in PaymentProvider.values:
            raise NotFoundError("Provayder topilmadi.")

        verify_signature(request.body, request.headers.get("X-Signature", ""))

        data = request.data if isinstance(request.data, dict) else {}
        event_id = str(data.get("event_id") or "").strip()
        if not event_id:
            raise ValidationError("event_id majburiy.")

        session = self._resolve_session(data)
        payment = session.payment
        if payment is None:
            raise ValidationError("Sessiyaga to'lov biriktirilmagan.")

        status_value = str(data.get("status") or "").upper()
        succeeded = status_value in ("SUCCEEDED", "PAID", "CONFIRMED")

        transaction_row, created = self._record_event(
            provider=provider,
            event_id=event_id,
            payment=payment,
            payload=data,
            succeeded=succeeded,
        )
        if not created:
            # Takroriy yetkazish — moliyaviy effekt allaqachon qo'llangan.
            return Response({"status": payment.status, "duplicate": True})

        if not succeeded:
            payment_services.fail_payment(
                payment, reason=f"{provider}: {status_value or 'FAILED'}"
            )
            return Response({"status": PaymentStatus.FAILED})

        self._assert_amount(payment, data)

        payment_services.confirm_payment(
            payment,
            actor=None,
            audit_metadata={"provider": provider, "event_id": event_id},
        )
        payment.refresh_from_db()
        qr_services.mark_paid(session)
        self._notify(session, payment)

        return Response({"status": payment.status})

    # ------------------------------------------------------------------
    @staticmethod
    def _resolve_session(data: dict) -> PaymentSession:
        public_id = data.get("session")
        if not public_id:
            raise ValidationError("session majburiy.")
        session = (
            PaymentSession.objects.with_related().filter(public_id=public_id).first()
        )
        if session is None:
            raise NotFoundError("Sessiya topilmadi.")
        return session

    @staticmethod
    def _assert_amount(payment: Payment, data: dict) -> None:
        """
        Provayder summasi SERVERDAGI summa bilan mos kelishi shart.

        Mos kelmasa to'lov tasdiqlanmaydi va hodisa auditga FAILURE sifatida
        tushadi — bu yo sozlash xatosi, yo hujum.
        """
        reported = data.get("amount_tiyin")
        if reported is None:
            return
        if int(reported) != payment.amount_tiyin:
            audit.record_denied(
                AuditAction.PAYMENT_CONFIRMED,
                entity_type="Payment",
                entity_id=payment.id,
                metadata={
                    "reason": "amount_mismatch",
                    "expected_tiyin": payment.amount_tiyin,
                    "reported_tiyin": int(reported),
                },
            )
            raise ValidationError("To'lov summasi mos kelmadi.")

    @staticmethod
    def _record_event(*, provider, event_id, payment, payload, succeeded):
        """Hodisani yozadi. Takroriy bo'lsa (False) qaytaradi (F-8)."""
        try:
            with transaction.atomic():
                row = ProviderTransaction.objects.create(
                    payment=payment,
                    provider=provider,
                    provider_event_id=event_id,
                    status=(
                        ProviderTransactionStatus.SUCCEEDED
                        if succeeded
                        else ProviderTransactionStatus.FAILED
                    ),
                    amount_tiyin=payment.amount_tiyin,
                    raw_payload=payload,
                )
                return row, True
        except IntegrityError:
            existing = ProviderTransaction.objects.filter(
                provider=provider, provider_event_id=event_id
            ).first()
            logger.info("webhook_duplicate provider=%s event=%s", provider, event_id)
            return existing, False

    @staticmethod
    def _notify(session: PaymentSession, payment: Payment) -> None:
        from apps.notifications import services as notifications
        from apps.notifications.constants import NotificationKind

        notifications.notify(
            recipient=session.collector,
            kind=NotificationKind.PAYMENT,
            title="To'lov qabul qilindi",
            body=f"{session.market_place.code} · {session.tenant.name}",
            link={"screen": "collection", "public_id": str(payment.public_id)},
            dedupe_key=f"qr_paid:{session.public_id}",
        )
        notifications.notify(
            recipient=session.tenant.user,
            kind=NotificationKind.PAYMENT,
            title="To'lovingiz qabul qilindi",
            body=f"{session.market_place.code}",
            link={"screen": "payment", "public_id": str(payment.public_id)},
            dedupe_key=f"qr_paid_seller:{session.public_id}",
        )
