"""
Click SHOP API adapteri (Prepare / Complete).

Spetsifikatsiya: DocsBoyTerakPay/click-integration.md
Manba: docs.click.uz — shop-api/requests, shop-api/errors, click-button.

Protokol xususiyatlari:
  * so'rov `application/x-www-form-urlencoded`, javob `application/json`;
  * summa SO'MDA (`N.NN`) keladi — ichki tiyinga konvertatsiya FAQAT shu
    faylda, faqat `Decimal` bilan (§29, float YO'Q);
  * imzo — MD5 konkatenatsiyasi, tartibi rasmiy hujjatdan olingan.

INVARIANT: `Complete` (action=1, error=0) — to'lovni CONFIRMED qiladigan
YAGONA Click yo'li. `Prepare` moliyaviy holatni o'zgartirmaydi.
"""

from __future__ import annotations

import hashlib
import hmac
import logging
from datetime import date
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation

from django.conf import settings
from django.db import IntegrityError, transaction
from django.utils import timezone

from apps.audit import services as audit
from apps.audit.constants import AuditAction, AuditOutcome
from apps.payments import services as payment_services
from apps.payments.constants import (
    PaymentProvider,
    PaymentStatus,
    ProviderTransactionStatus,
    WebhookProcessingStatus,
)
from apps.payments.models import Payment, ProviderTransaction
from apps.payments.providers.base import (
    PaymentProviderAdapter,
    ProviderCallbackResult,
    ProviderIntent,
    ProviderStatus,
    tenant_can_receive_payment,
)

logger = logging.getLogger("boyterakpay.click")

MINOR_UNITS = Decimal(100)


class ClickError:
    """Rasmiy Click SHOP API xato kodlari (docs.click.uz → shop-api/errors)."""

    SUCCESS = 0
    SIGN_CHECK_FAILED = -1
    INCORRECT_AMOUNT = -2
    ACTION_NOT_FOUND = -3
    ALREADY_PAID = -4
    USER_NOT_FOUND = -5
    TRANSACTION_NOT_FOUND = -6
    FAILED_TO_UPDATE = -7
    ERROR_IN_REQUEST = -8
    TRANSACTION_CANCELLED = -9


#: Rasmiy `error_note` matnlari — Click ularni aynan shu ko'rinishda kutadi.
CLICK_ERROR_NOTES = {
    ClickError.SUCCESS: "Success",
    ClickError.SIGN_CHECK_FAILED: "SIGN CHECK FAILED!",
    ClickError.INCORRECT_AMOUNT: "Incorrect parameter amount",
    ClickError.ACTION_NOT_FOUND: "Action not found",
    ClickError.ALREADY_PAID: "Already paid",
    ClickError.USER_NOT_FOUND: "User does not exist",
    ClickError.TRANSACTION_NOT_FOUND: "Transaction does not exist",
    ClickError.FAILED_TO_UPDATE: "Failed to update user",
    ClickError.ERROR_IN_REQUEST: "Error in request from click",
    ClickError.TRANSACTION_CANCELLED: "Transaction cancelled",
}


class ClickAction:
    PREPARE = 0
    COMPLETE = 1


class ClickRejection(Exception):
    """Click protokolidagi rad javobi (HTTP 200 + JSON tana)."""

    def __init__(self, code: int, note: str = ""):
        self.code = code
        self.note = note or CLICK_ERROR_NOTES.get(code, "Error")
        super().__init__(self.note)


class ClickAdapter(PaymentProviderAdapter):
    name = PaymentProvider.CLICK

    CHECKOUT_URL = "https://my.click.uz/services/pay/"

    # ------------------------------------------------------------ sozlama
    @property
    def environment(self) -> str:
        value = (getattr(settings, "CLICK_ENV", "test") or "test").lower()
        return value

    def is_enabled(self) -> bool:
        return bool(
            getattr(settings, "CLICK_ENABLED", False)
            and not self.configuration_errors()
        )

    def configuration_errors(self) -> list[str]:
        """Yetishmayotgan o'zgaruvchi NOMLARI. Qiymat qaytarilmaydi (§55)."""
        missing = []
        if self.environment not in ("test", "production"):
            missing.append("CLICK_ENV")
        for name in ("CLICK_SERVICE_ID", "CLICK_MERCHANT_ID", "CLICK_SECRET_KEY"):
            if not getattr(settings, name, ""):
                missing.append(name)
        return missing

    @property
    def service_id(self) -> str:
        return str(getattr(settings, "CLICK_SERVICE_ID", "") or "")

    @property
    def secret_key(self) -> str:
        return getattr(settings, "CLICK_SECRET_KEY", "") or ""

    # ------------------------------------------------------------ summa
    @staticmethod
    def tiyin_to_soum(amount_tiyin: int) -> str:
        """
        Ichki tiyin → Click kutgan `N.NN` so'm satri.

        FAQAT Decimal — float yaxlitlash siljishi moliyaviy tizimda
        qabul qilinmaydi (§29).
        """
        return str(
            (Decimal(amount_tiyin) / MINOR_UNITS).quantize(Decimal("0.01"))
        )

    @staticmethod
    def soum_to_tiyin(raw) -> int:
        """
        Click yuborgan so'm qiymatini butun tiyinga aylantiradi.

        Talqin qilib bo'lmasa `-2` (Incorrect parameter amount).
        """
        try:
            value = Decimal(str(raw).strip().replace(" ", "").replace(",", "."))
            if not value.is_finite() or value <= 0:
                raise InvalidOperation
            return int(
                (value * MINOR_UNITS).quantize(
                    Decimal("1"), rounding=ROUND_HALF_UP
                )
            )
        except (InvalidOperation, AttributeError, TypeError, ValueError, OverflowError):
            raise ClickRejection(ClickError.INCORRECT_AMOUNT) from None

    # ------------------------------------------------------------ checkout
    def create_intent(self, *, payment, session=None) -> ProviderIntent:
        """
        Rasmiy `my.click.uz` to'lov havolasi.

        `transaction_param` = SHOP API dagi `merchant_trans_id`
        = `Payment.public_id`. Frontend na `CLICK_SECRET_KEY` ni, na undan
        hosil bo'lgan imzoni olmaydi (§30).
        """
        from urllib.parse import urlencode

        return_url = (
            f"{getattr(settings, 'PAYMENT_RETURN_URL', '')}"
            f"?payment={payment.public_id}"
        )
        params = {
            "service_id": self.service_id,
            "merchant_id": str(getattr(settings, "CLICK_MERCHANT_ID", "") or ""),
            "amount": self.tiyin_to_soum(payment.amount_tiyin),
            "transaction_param": str(payment.public_id),
            "return_url": return_url,
        }
        user_id = getattr(settings, "CLICK_MERCHANT_USER_ID", "") or ""
        if user_id:
            params["merchant_user_id"] = str(user_id)

        return ProviderIntent(
            provider=self.name,
            checkout_url=f"{self.CHECKOUT_URL}?{urlencode(params)}",
            reference=str(payment.public_id),
        )

    # ------------------------------------------------------------ imzo
    def verify_callback(self, request) -> None:
        """
        `sign_string` MD5 tekshiruvi.

        Rasmiy formulalar (docs.click.uz), AJRATUVCHISIZ konkatenatsiya:

          Prepare:  md5(click_trans_id + service_id + SECRET_KEY
                        + merchant_trans_id + amount + action + sign_time)
          Complete: md5(click_trans_id + service_id + SECRET_KEY
                        + merchant_trans_id + merchant_prepare_id
                        + amount + action + sign_time)

        Qiymatlar XOM holda ishlatiladi: `amount` "50000.00" bo'lib kelsa
        imzoga aynan shu satr kiradi. Taqqoslash doimiy vaqtli.
        """
        data = request.POST
        action = (data.get("action") or "").strip()

        parts = [
            (data.get("click_trans_id") or "").strip(),
            (data.get("service_id") or "").strip(),
            self.secret_key,
            (data.get("merchant_trans_id") or "").strip(),
        ]
        if action == str(ClickAction.COMPLETE):
            parts.append((data.get("merchant_prepare_id") or "").strip())
        parts += [
            (data.get("amount") or "").strip(),
            action,
            (data.get("sign_time") or "").strip(),
        ]

        if not self.secret_key:
            # Sozlanmagan bo'lsa endpoint YOPIQ.
            raise ClickRejection(ClickError.SIGN_CHECK_FAILED)

        expected = hashlib.md5("".join(parts).encode("utf-8")).hexdigest()  # noqa: S324
        received = (data.get("sign_string") or "").strip().lower()
        if not hmac.compare_digest(expected, received):
            raise ClickRejection(ClickError.SIGN_CHECK_FAILED)

    # ------------------------------------------------------------ dispatch
    @audit.persist_denials
    def handle_callback(self, request, *, operation: str = "") -> ProviderCallbackResult:
        data = request.POST
        click_trans_id = (data.get("click_trans_id") or "").strip()
        merchant_trans_id = (data.get("merchant_trans_id") or "").strip()
        payment_id = None

        try:
            self.verify_callback(request)
            self._assert_service(data)
            self._assert_action(data, operation)

            if operation == "prepare":
                body, payment_id = self._prepare(data)
            elif operation == "complete":
                body, payment_id = self._complete(data)
            else:
                raise ClickRejection(ClickError.ACTION_NOT_FOUND)

            return ProviderCallbackResult(
                body=body,
                operation=operation,
                event_identifier=click_trans_id,
                payment_id=payment_id,
                processing_status=(
                    WebhookProcessingStatus.DUPLICATE
                    if body.get("error") == ClickError.ALREADY_PAID
                    else WebhookProcessingStatus.ACCEPTED
                ),
                response_code=int(body.get("error", 0)),
            )

        except ClickRejection as exc:
            logger.info(
                "click_rejected",
                extra={"click_operation": operation, "click_error": exc.code},
            )
            return ProviderCallbackResult(
                body=self._error_body(click_trans_id, merchant_trans_id, exc.code, exc.note),
                operation=operation,
                event_identifier=click_trans_id,
                processing_status=WebhookProcessingStatus.REJECTED,
                response_code=exc.code,
                note=CLICK_ERROR_NOTES.get(exc.code, "error").lower().replace(" ", "_"),
            )
        except Exception:  # noqa: BLE001
            logger.exception("click_internal_error operation=%s", operation)
            return ProviderCallbackResult(
                body=self._error_body(
                    click_trans_id, merchant_trans_id,
                    ClickError.FAILED_TO_UPDATE,
                    CLICK_ERROR_NOTES[ClickError.FAILED_TO_UPDATE],
                ),
                operation=operation,
                event_identifier=click_trans_id,
                processing_status=WebhookProcessingStatus.FAILED,
                response_code=ClickError.FAILED_TO_UPDATE,
                note="internal_error",
            )

    # ------------------------------------------------------------ Prepare
    def _prepare(self, data) -> tuple[dict, int | None]:
        """
        Prepare (action=0) — moliyaviy holatni O'ZGARTIRMAYDI.

        `merchant_prepare_id` sifatida `ProviderTransaction.id` qaytariladi.
        Takroriy Prepare o'sha ID ni beradi (§26).
        """
        click_trans_id = (data.get("click_trans_id") or "").strip()
        merchant_trans_id = (data.get("merchant_trans_id") or "").strip()
        if not click_trans_id:
            raise ClickRejection(ClickError.ERROR_IN_REQUEST)

        self._assert_request_error(data, merchant_trans_id=merchant_trans_id)

        with transaction.atomic():
            existing = (
                ProviderTransaction.objects.select_for_update()
                .filter(provider=self.name, provider_event_id=click_trans_id)
                .first()
            )
            if existing is not None:
                # Takroriy Prepare — yangi yozuv YO'Q, o'sha ID.
                if existing.status == ProviderTransactionStatus.SUCCEEDED:
                    raise ClickRejection(ClickError.ALREADY_PAID)
                if existing.status == ProviderTransactionStatus.CANCELLED:
                    raise ClickRejection(ClickError.TRANSACTION_CANCELLED)
                return (
                    self._ok_body(
                        click_trans_id, merchant_trans_id,
                        merchant_prepare_id=existing.id,
                    ),
                    existing.payment_id,
                )

            payment = self._resolve_payment(merchant_trans_id)
            payment = Payment.objects.select_for_update().get(pk=payment.pk)
            self._assert_amount(payment, data)
            self._assert_payable(payment)

            try:
                # Ichki savepoint IntegrityError'dan keyin tashqi atomik
                # blokni foydalanib bo'lmaydigan holatda qoldirmaydi.
                with transaction.atomic():
                    row = ProviderTransaction.objects.create(
                        payment=payment,
                        provider=self.name,
                        provider_event_id=click_trans_id,
                        status=ProviderTransactionStatus.CREATED,
                        amount_tiyin=payment.amount_tiyin,
                        provider_state=ClickAction.PREPARE,
                        provider_created_ms=int(timezone.now().timestamp() * 1000),
                        provider_reference=(
                            data.get("click_paydoc_id") or ""
                        ).strip()[:64],
                        raw_payload=self._safe_payload(data),
                    )
            except IntegrityError:
                row = ProviderTransaction.objects.get(
                    provider=self.name, provider_event_id=click_trans_id
                )
                return (
                    self._ok_body(
                        click_trans_id, merchant_trans_id, merchant_prepare_id=row.id
                    ),
                    row.payment_id,
                )

            if payment.provider != self.name:
                payment.provider = self.name
                payment.save(update_fields=["provider", "updated_at"])

        audit.record(
            AuditAction.CLICK_PREPARED,
            entity_type="Payment",
            entity_id=row.payment_id,
            metadata={
                "click_trans_id": click_trans_id,
                "merchant_prepare_id": row.id,
                "amount_tiyin": row.amount_tiyin,
            },
        )
        return (
            self._ok_body(click_trans_id, merchant_trans_id, merchant_prepare_id=row.id),
            row.payment_id,
        )

    # ------------------------------------------------------------ Complete
    def _complete(self, data) -> tuple[dict, int | None]:
        """
        Complete (action=1) — to'lovni CONFIRMED qiladigan YAGONA Click yo'li.

        Rasmiy qoida: muvaffaqiyatli Prepare va kartadan pul yechilgandan
        keyin javob xato bo'lolmaydi — faqat `-4` (oldin tasdiqlangan) yoki
        `-9` (oldin bekor qilingan).

        DIQQAT: bekor qilish va «allaqachon to'langan» belgilash ATOMIC
        BLOKDAN TASHQARIDA bajariladi. Blok ichidagi `raise` tranzaksiyani
        orqaga qaytarardi va bu yozuvlar YO'QOLARDI.
        """
        click_trans_id = (data.get("click_trans_id") or "").strip()
        merchant_trans_id = (data.get("merchant_trans_id") or "").strip()
        prepare_id = (data.get("merchant_prepare_id") or "").strip()

        try:
            prepare_pk = int(prepare_id)
        except (TypeError, ValueError):
            raise ClickRejection(ClickError.TRANSACTION_NOT_FOUND) from None

        deferred: tuple[str, int, int, str] | None = None

        with transaction.atomic():
            row = (
                ProviderTransaction.objects.select_for_update()
                .filter(provider=self.name, pk=prepare_pk)
                .first()
            )
            if row is None:
                raise ClickRejection(ClickError.TRANSACTION_NOT_FOUND)
            # Tranzaksiya AYNAN shu Click to'loviga tegishli bo'lishi shart.
            if row.provider_event_id != click_trans_id:
                raise ClickRejection(ClickError.TRANSACTION_NOT_FOUND)

            payment = Payment.objects.select_for_update().get(pk=row.payment_id)
            if str(payment.public_id) != merchant_trans_id:
                raise ClickRejection(ClickError.TRANSACTION_NOT_FOUND)

            self._assert_amount(payment, data)

            request_error = self._request_error(data)
            if request_error < 0:
                # Click manfiy `error` yubordi — bekor qilib `-9` qaytaramiz.
                deferred = ("cancel", row.pk, payment.pk, f"Click error={request_error}")
            elif row.status == ProviderTransactionStatus.SUCCEEDED:
                raise ClickRejection(ClickError.ALREADY_PAID)
            elif row.status == ProviderTransactionStatus.CANCELLED:
                raise ClickRejection(ClickError.TRANSACTION_CANCELLED)
            elif payment.status == PaymentStatus.CONFIRMED:
                # Boshqa yo'l bilan tasdiqlangan — QAYTA taqsimlamaymiz,
                # faqat provayder yozuvini moslashtiramiz.
                deferred = ("already_paid", row.pk, payment.pk, "")
            elif payment.status == PaymentStatus.REVERSED:
                raise ClickRejection(ClickError.TRANSACTION_CANCELLED)
            elif payment.status != PaymentStatus.PENDING:
                raise ClickRejection(ClickError.TRANSACTION_CANCELLED)
            else:
                performed_at = timezone.now()
                self._mark_succeeded(row, performed_at)
                payment_services.confirm_payment(
                    payment,
                    actor=None,
                    paid_at=performed_at,
                    audit_metadata={
                        "provider": self.name,
                        "click_trans_id": click_trans_id,
                        "merchant_prepare_id": row.id,
                    },
                )

        # Rad javobini tranzaksiyadan tashqarida ko'taramiz, lekin unga
        # olib kelgan holat o'zgarishi bitta atomik blokda saqlanadi.
        if deferred is not None:
            kind, row_pk, payment_pk, reason = deferred
            with transaction.atomic():
                row = ProviderTransaction.objects.select_for_update().get(pk=row_pk)
                payment = Payment.objects.select_for_update().get(pk=payment_pk)
                if kind == "cancel":
                    self._cancel(row, payment, reason=reason)
                else:
                    self._mark_succeeded(row, payment.paid_at or timezone.now())
            raise ClickRejection(
                ClickError.TRANSACTION_CANCELLED
                if kind == "cancel" else ClickError.ALREADY_PAID
            )

        self._close_session(row)
        self._notify(row)
        audit.record(
            AuditAction.CLICK_COMPLETED,
            entity_type="Payment",
            entity_id=row.payment_id,
            metadata={
                "click_trans_id": click_trans_id,
                "merchant_confirm_id": row.id,
                "amount_tiyin": row.amount_tiyin,
            },
        )
        logger.info(
            "click_completed",
            extra={
                "payment_public_id": str(payment.public_id),
                "provider_transaction_id": row.id,
                "provider_event_id": click_trans_id,
                "provider": self.name,
                "status_transition": "PENDING->CONFIRMED",
            },
        )
        return (
            self._ok_body(
                click_trans_id, merchant_trans_id, merchant_confirm_id=row.id
            ),
            row.payment_id,
        )

    # ------------------------------------------------------------ yordamchi
    def _assert_service(self, data) -> None:
        received = (data.get("service_id") or "").strip()
        if not self.service_id or received != self.service_id:
            raise ClickRejection(ClickError.ERROR_IN_REQUEST)

    @staticmethod
    def _assert_action(data, operation: str) -> None:
        expected = (
            ClickAction.PREPARE if operation == "prepare" else ClickAction.COMPLETE
        )
        try:
            action = int((data.get("action") or "").strip())
        except (TypeError, ValueError):
            raise ClickRejection(ClickError.ACTION_NOT_FOUND) from None
        if action != expected:
            raise ClickRejection(ClickError.ACTION_NOT_FOUND)

    @staticmethod
    def _request_error(data) -> int:
        try:
            return int((data.get("error") or "0").strip())
        except (TypeError, ValueError):
            return 0

    def _assert_request_error(self, data, *, merchant_trans_id: str) -> None:
        """Prepare bosqichida Click manfiy `error` yuborsa — `-9`."""
        if self._request_error(data) < 0:
            payment = Payment.objects.filter(
                public_id=self._safe_uuid(merchant_trans_id)
            ).first()
            if payment is not None and payment.status == PaymentStatus.PENDING:
                payment_services.fail_payment(
                    payment, reason="Click prepare error"
                )
            raise ClickRejection(ClickError.TRANSACTION_CANCELLED)

    def _resolve_payment(self, merchant_trans_id: str) -> Payment:
        public_id = self._safe_uuid(merchant_trans_id)
        if public_id is None:
            raise ClickRejection(ClickError.USER_NOT_FOUND)
        payment = (
            Payment.objects.select_related("tenant", "tenant__user")
            .filter(public_id=public_id)
            .first()
        )
        if payment is None:
            raise ClickRejection(ClickError.USER_NOT_FOUND)
        return payment

    @staticmethod
    def _safe_uuid(value: str):
        import uuid as _uuid

        text = (value or "").strip()
        if text.upper().startswith("PAY-"):
            text = text[4:]
        try:
            return _uuid.UUID(text)
        except (ValueError, AttributeError, TypeError):
            return None

    def _assert_amount(self, payment: Payment, data) -> None:
        """Summa AYNAN mos kelishi shart. Kelgan qiymat yozilmaydi (§29)."""
        reported = self.soum_to_tiyin(data.get("amount"))
        if reported != payment.amount_tiyin:
            # Atomic ichida: rollbackdan keyin ham qolishi uchun `record_denied`.
            audit.record_denied(
                AuditAction.PAYMENT_RECONCILIATION_MISMATCH,
                entity_type="Payment",
                entity_id=payment.id,
                metadata={
                    "provider": self.name,
                    "reason": "amount_mismatch",
                    "expected_tiyin": payment.amount_tiyin,
                    "reported_tiyin": reported,
                },
            )
            raise ClickRejection(ClickError.INCORRECT_AMOUNT)

    def _assert_payable(self, payment: Payment) -> None:
        if payment.status == PaymentStatus.CONFIRMED:
            raise ClickRejection(ClickError.ALREADY_PAID)
        if payment.status != PaymentStatus.PENDING:
            raise ClickRejection(ClickError.TRANSACTION_CANCELLED)

        if payment.is_checkout_expired:
            raise ClickRejection(ClickError.USER_NOT_FOUND)

        session = getattr(payment, "payment_session", None)
        if session is not None and session.is_expired:
            raise ClickRejection(ClickError.USER_NOT_FOUND)

        if not tenant_can_receive_payment(payment.tenant):
            raise ClickRejection(ClickError.USER_NOT_FOUND)

    @staticmethod
    def _mark_succeeded(row: ProviderTransaction, performed_at) -> None:
        row.status = ProviderTransactionStatus.SUCCEEDED
        row.provider_state = ClickAction.COMPLETE
        row.performed_at = performed_at
        row.save(
            update_fields=["status", "provider_state", "performed_at", "updated_at"]
        )

    @staticmethod
    def _cancel(row: ProviderTransaction, payment: Payment, *, reason: str) -> None:
        row.status = ProviderTransactionStatus.CANCELLED
        row.cancelled_at = timezone.now()
        row.save(update_fields=["status", "cancelled_at", "updated_at"])
        if payment.status == PaymentStatus.PENDING:
            payment_services.fail_payment(payment, reason=reason[:300])
        elif payment.status == PaymentStatus.CONFIRMED:
            payment_services.reverse_payment(payment, actor=None, reason=reason[:300])
        audit.record(
            AuditAction.CLICK_FAILED,
            outcome=AuditOutcome.FAILURE,
            entity_type="Payment",
            entity_id=payment.id,
            metadata={"reason": reason[:200], "provider_transaction_id": row.id},
        )

    @staticmethod
    def _notify(row: ProviderTransaction) -> None:
        """
        Bildirishnoma — moliyaviy tranzaksiyadan TASHQARIDA.

        Xabar yuborilmagani to'lovni bekor qilmaydi (62-bo'lim).
        `dedupe_key` takroriy callback'da ikkinchi xabarni to'sadi.
        """
        from apps.payments.notifications import notify_payment_confirmed

        payment = Payment.objects.select_related(
            "tenant", "tenant__user", "market_place"
        ).filter(pk=row.payment_id).first()
        if payment is None:
            return
        try:
            notify_payment_confirmed(payment)
        except Exception:  # noqa: BLE001
            logger.exception("payment_notify_failed payment_id=%s", row.payment_id)

    @staticmethod
    def _close_session(row: ProviderTransaction) -> None:
        from apps.qr_payments import services as qr_services

        payment = Payment.objects.filter(pk=row.payment_id).first()
        session = getattr(payment, "payment_session", None)
        if session is None:
            return
        try:
            qr_services.mark_paid(session)
        except Exception:  # noqa: BLE001
            logger.exception("click_session_close_failed payment_id=%s", row.payment_id)

    @staticmethod
    def _safe_payload(data) -> dict:
        """
        Kuzatuv uchun payload — SIRLARDAN TOZALANGAN.

        `sign_string` ATAYLAB saqlanmaydi: u sirdan hosil bo'lgan qiymat.
        """
        return {
            "click_trans_id": data.get("click_trans_id"),
            "click_paydoc_id": data.get("click_paydoc_id"),
            "merchant_trans_id": data.get("merchant_trans_id"),
            "amount": data.get("amount"),
            "action": data.get("action"),
            "sign_time": data.get("sign_time"),
            "error": data.get("error"),
        }

    @staticmethod
    def _ok_body(click_trans_id, merchant_trans_id, **extra) -> dict:
        body = {
            "click_trans_id": click_trans_id,
            "merchant_trans_id": merchant_trans_id,
            "error": ClickError.SUCCESS,
            "error_note": CLICK_ERROR_NOTES[ClickError.SUCCESS],
        }
        body.update(extra)
        return body

    @staticmethod
    def _error_body(click_trans_id, merchant_trans_id, code: int, note: str) -> dict:
        return {
            "click_trans_id": click_trans_id,
            "merchant_trans_id": merchant_trans_id,
            "error": code,
            "error_note": note,
        }

    # ------------------------------------------------------------ solishtirish
    def get_payment_status(self, payment) -> ProviderStatus:
        row = (
            ProviderTransaction.objects.filter(provider=self.name, payment=payment)
            .order_by("-received_at")
            .first()
        )
        if row is None:
            return ProviderStatus(provider=self.name, checked=True, found=False)
        return ProviderStatus(
            provider=self.name,
            checked=True,
            found=True,
            state=row.provider_state,
            paid=row.status == ProviderTransactionStatus.SUCCEEDED,
            cancelled=row.status == ProviderTransactionStatus.CANCELLED,
            amount_tiyin=row.amount_tiyin,
        )

    def reconcile(self, *, date_from: date, date_to: date) -> list[ProviderStatus]:
        rows = ProviderTransaction.objects.filter(
            provider=self.name,
            received_at__date__gte=date_from,
            received_at__date__lte=date_to,
        ).order_by("id")
        return [
            ProviderStatus(
                provider=self.name,
                checked=True,
                found=True,
                state=r.provider_state,
                paid=r.status == ProviderTransactionStatus.SUCCEEDED,
                cancelled=r.status == ProviderTransactionStatus.CANCELLED,
                amount_tiyin=r.amount_tiyin,
                raw={"provider_transaction_id": r.id, "payment_id": r.payment_id},
            )
            for r in rows
        ]
