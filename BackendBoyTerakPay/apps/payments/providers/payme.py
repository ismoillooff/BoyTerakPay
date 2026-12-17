"""
Payme Merchant API adapteri (JSON-RPC 2.0).

Spetsifikatsiya: DocsBoyTerakPay/payme-integration.md
Manba: developer.help.paycom.uz — protokol, metodlar, xatolar, tiplar.

Protokolning bironta ham raqami bu fayldan tashqariga chiqmaydi: yadro
`-31008` yoki `state=2` haqida hech narsa bilmaydi.

INVARIANT: `PerformTransaction` — to'lovni CONFIRMED qiladigan YAGONA
Payme yo'li. `CheckPerformTransaction`, `CheckTransaction` va
`GetStatement` moliyaviy holatni O'ZGARTIRMAYDI.
"""

from __future__ import annotations

import base64
import binascii
import hmac
import json
import logging
import uuid
from datetime import date

from django.conf import settings
from django.db import IntegrityError, transaction
from django.utils import timezone

from apps.audit import services as audit
from apps.audit.constants import AuditAction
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

logger = logging.getLogger("boyterakpay.payme")


# ---------------------------------------------------------------- xato kodlari
class PaymeErrorCode:
    """Rasmiy Payme xato kodlari (developer.help.paycom.uz → Ошибки)."""

    # umumiy
    METHOD_NOT_POST = -32300
    JSON_PARSE = -32700
    INVALID_RPC = -32600
    INVALID_PARAMS = -32602
    METHOD_NOT_FOUND = -32601
    INSUFFICIENT_PRIVILEGE = -32504   # noto'g'ri avtorizatsiya
    SYSTEM_ERROR = -32400

    # merchant javoblari
    INVALID_AMOUNT = -31001
    TRANSACTION_NOT_FOUND = -31003
    CANNOT_CANCEL = -31007
    OPERATION_NOT_ALLOWED = -31008
    # -31050 … -31099 — `account` bo'yicha xatolar.
    #
    # DIQQAT: hisob HOLATI bilan bog'liq har qanday muammo shu oraliqda
    # bo'lishi SHART. `-31008` faqat TRANZAKSIYA holati uchun (Perform/
    # Cancel). Песочница «Состояние счета "Заблокирован"» testi aynan
    # shuni tekshiradi va `-31008` ni rad etadi.
    ACCOUNT_NOT_FOUND = -31050      # topilmadi / format noto'g'ri / bloklangan
    ACCOUNT_NOT_PAYABLE = -31051    # allaqachon to'langan yoki bekor qilingan
    ACCOUNT_EXPIRED = -31052        # checkout yoki QR sessiya muddati tugagan
    ACCOUNT_BUSY = -31053           # hisobda tugallanmagan tranzaksiya bor
    # SetFiscalData uchun rasmiy kod: «Чек с таким id не найден».
    RECEIPT_NOT_FOUND = -32001


class PaymeState:
    """Rasmiy tranzaksiya holatlari."""

    CREATED = 1
    PERFORMED = 2
    CANCELLED = -1              # 1 dan bekor qilindi
    CANCELLED_AFTER_PERFORM = -2  # 2 dan bekor qilindi


class PaymeCancelReason:
    """Rasmiy bekor qilish sabablari."""

    RECEIVER_NOT_FOUND = 1
    DEBIT_ERROR = 2
    EXECUTION_ERROR = 3
    TIMEOUT = 4
    REFUND = 5
    UNKNOWN = 10


class PaymeError(Exception):
    """
    JSON-RPC xatosi.

    `message` UCH TILDA majburiy: account xatolarida u foydalanuvchiga
    ko'rsatiladi (rasmiy talab).
    """

    def __init__(self, code: int, uz: str, ru: str = "", en: str = "", data=None):
        self.code = code
        self.message = {"uz": uz, "ru": ru or uz, "en": en or uz}
        self.data = data
        super().__init__(f"{code}: {uz}")

    def as_error(self) -> dict:
        payload = {"code": self.code, "message": self.message}
        if self.data is not None:
            payload["data"] = self.data
        return payload


class _TimedOut(Exception):
    """
    Ichki signal: tranzaksiya 12 soatlik taymautdan oshgan.

    U ATAYLAB `PaymeError` emas — bekor qilishni atomic blokdan tashqarida
    bajarish uchun avval blokdan chiqish kerak, aks holda `raise`
    bekor qilishni ham orqaga qaytarardi.
    """

    def __init__(self, row):
        self.row = row
        super().__init__("payme transaction timed out")


def _account_error(field: str) -> PaymeError:
    return PaymeError(
        PaymeErrorCode.ACCOUNT_NOT_FOUND,
        uz="To'lov topilmadi yoki muddati tugagan.",
        ru="Платёж не найден или истёк.",
        en="Payment not found or expired.",
        data=field,
    )


def _not_payable_error(field: str) -> PaymeError:
    """
    Hisob mavjud, lekin endi to'lovni QABUL QILMAYDI.

    `message` foydalanuvchiga ko'rsatiladi, shuning uchun sabab aniq
    aytiladi: «topilmadi» degan xabar allaqachon to'lagan odamni
    chalg'itardi.
    """
    return PaymeError(
        PaymeErrorCode.ACCOUNT_NOT_PAYABLE,
        uz="Bu to'lov allaqachon amalga oshirilgan yoki bekor qilingan.",
        ru="Этот платёж уже выполнен или отменён.",
        en="This payment has already been completed or cancelled.",
        data=field,
    )


def _expired_error(field: str) -> PaymeError:
    """Checkout yoki QR sessiya muddati tugagan — yangi havola kerak."""
    return PaymeError(
        PaymeErrorCode.ACCOUNT_EXPIRED,
        uz="To'lov havolasining muddati tugagan. Yangisini oling.",
        ru="Срок действия ссылки на оплату истёк. Получите новую.",
        en="The payment link has expired. Please request a new one.",
        data=field,
    )


def _busy_error(field: str) -> PaymeError:
    """Hisobda tugallanmagan tranzaksiya bor — yangisini boshlab bo'lmaydi."""
    return PaymeError(
        PaymeErrorCode.ACCOUNT_BUSY,
        uz="Bu to'lov bo'yicha boshqa amal bajarilmoqda. Biroz kuting.",
        ru="По этому платежу уже выполняется другая операция. Подождите.",
        en="Another operation is already in progress for this payment.",
        data=field,
    )


_NOT_ALLOWED = lambda: PaymeError(  # noqa: E731
    PaymeErrorCode.OPERATION_NOT_ALLOWED,
    uz="Bu amalni bajarib bo'lmaydi.",
    ru="Невозможно выполнить операцию.",
    en="Operation cannot be performed.",
)

_NOT_FOUND = lambda: PaymeError(  # noqa: E731
    PaymeErrorCode.TRANSACTION_NOT_FOUND,
    uz="Tranzaksiya topilmadi.",
    ru="Транзакция не найдена.",
    en="Transaction not found.",
)


# ---------------------------------------------------------------- adapter
class PaymeAdapter(PaymentProviderAdapter):
    name = PaymentProvider.PAYME

    CHECKOUT_BASE = {
        "test": "https://test.paycom.uz",
        "production": "https://checkout.paycom.uz",
    }

    # ------------------------------------------------------------ sozlama
    @property
    def environment(self) -> str:
        value = (getattr(settings, "PAYME_ENV", "test") or "test").lower()
        return value

    @property
    def merchant_key(self) -> str:
        """
        Muhitga MOS kalit.

        Test kaliti productionda, production kaliti sandboxda ishlatilmaydi
        (§54) — kalit tanlash shu yagona joyda.
        """
        if self.environment == "production":
            return getattr(settings, "PAYME_MERCHANT_KEY", "") or ""
        return getattr(settings, "PAYME_TEST_KEY", "") or ""

    def is_enabled(self) -> bool:
        return bool(
            getattr(settings, "PAYME_ENABLED", False)
            and not self.configuration_errors()
        )

    def configuration_errors(self) -> list[str]:
        """Yetishmayotgan o'zgaruvchi NOMLARI. Qiymat hech qachon qaytarilmaydi."""
        missing: list[str] = []
        if self.environment not in self.CHECKOUT_BASE:
            missing.append("PAYME_ENV")
        if not getattr(settings, "PAYME_MERCHANT_ID", ""):
            missing.append("PAYME_MERCHANT_ID")
        if not self.merchant_key:
            missing.append(
                "PAYME_MERCHANT_KEY" if self.environment == "production"
                else "PAYME_TEST_KEY"
            )
        if not getattr(settings, "PAYME_ACCOUNT_FIELD", ""):
            missing.append("PAYME_ACCOUNT_FIELD")
        return missing

    @property
    def account_field(self) -> str:
        return getattr(settings, "PAYME_ACCOUNT_FIELD", "payment_id") or "payment_id"

    # ------------------------------------------------------------ checkout
    def create_intent(self, *, payment, session=None) -> ProviderIntent:
        """
        Rasmiy GET formatidagi chek URL'i:

            <base>/base64("m=<id>;ac.<field>=<value>;a=<tiyin>;l=<lang>;c=<return>")

        Ajratuvchi — nuqtali vergul. Summa TIYINDA (Payme ichki formati bilan
        bir xil, konvertatsiya yo'q).
        """
        return_url = (
            f"{getattr(settings, 'PAYMENT_RETURN_URL', '')}"
            f"?payment={payment.public_id}"
        )
        params = [
            f"m={settings.PAYME_MERCHANT_ID}",
            f"ac.{self.account_field}={payment.public_id}",
            f"a={payment.amount_tiyin}",
            f"l={getattr(settings, 'PAYME_CHECKOUT_LANG', 'uz')}",
            f"c={return_url}",
        ]
        encoded = base64.b64encode(";".join(params).encode("utf-8")).decode("ascii")
        base = self.CHECKOUT_BASE[self.environment]
        return ProviderIntent(
            provider=self.name,
            checkout_url=f"{base}/{encoded}",
            reference=str(payment.public_id),
        )

    # ------------------------------------------------------------ auth
    def verify_callback(self, request) -> None:
        """
        `Authorization: Basic base64("Paycom:<KEY>")`.

        Muvaffaqiyatsiz bo'lsa -32504 (rasmiy песочница testi). Sarlavha
        yoki kalit LOGGA YOZILMAYDI.
        """
        header = request.META.get("HTTP_AUTHORIZATION", "") or ""
        scheme, _, raw = header.partition(" ")
        if scheme.lower() != "basic" or not raw:
            raise self._auth_error()
        try:
            decoded = base64.b64decode(raw.strip(), validate=True).decode("utf-8")
        except (binascii.Error, UnicodeDecodeError, ValueError):
            raise self._auth_error() from None

        # Kalitning o'zida ham `:` bo'lishi mumkin — faqat BIRINCHI bo'yicha bo'lamiz.
        login, sep, key = decoded.partition(":")
        if not sep:
            raise self._auth_error()

        expected_login = getattr(settings, "PAYME_MERCHANT_LOGIN", "Paycom") or "Paycom"
        expected_key = self.merchant_key
        if not expected_key:
            # Sozlanmagan bo'lsa endpoint YOPIQ — tasodifan ochiq qolgandan
            # ko'ra ishlamagani xavfsizroq.
            raise self._auth_error()

        login_ok = hmac.compare_digest(login, expected_login)
        key_ok = hmac.compare_digest(key, expected_key)
        if not (login_ok and key_ok):
            raise self._auth_error()

    @staticmethod
    def _auth_error() -> PaymeError:
        return PaymeError(
            PaymeErrorCode.INSUFFICIENT_PRIVILEGE,
            uz="Metodni bajarish uchun vakolat yetarli emas.",
            ru="Недостаточно привилегий для выполнения метода.",
            en="Insufficient privilege to perform the method.",
        )

    # ------------------------------------------------------------ dispatch
    @audit.persist_denials
    def handle_callback(self, request, *, operation: str = "") -> ProviderCallbackResult:
        """
        RPC so'rovini qayta ishlaydi.

        HTTP status HAR DOIM 200: Payme 200 dan farqli statusni -32400 deb
        qabul qiladi (rasmiy protokol talabi).
        """
        rpc_id = None
        method = ""
        try:
            if request.method != "POST":
                raise PaymeError(
                    PaymeErrorCode.METHOD_NOT_POST,
                    uz="So'rov POST bo'lishi kerak.",
                    ru="Запрос должен быть POST.",
                    en="Request must be POST.",
                )

            # Tana AVVAL o'qiladi — `id` ni auth xatosida ham qaytarish
            # uchun. Rasmiy talab: javob `id` si so'rov `id` siga mos
            # bo'lishi kerak. Bu bosqichda hech qanday nojo'ya ta'sir yo'q:
            # faqat JSON tahlil qilinadi.
            try:
                envelope = json.loads(request.body.decode("utf-8"))
            except (ValueError, UnicodeDecodeError):
                raise PaymeError(
                    PaymeErrorCode.JSON_PARSE,
                    uz="JSON tahlil qilinmadi.",
                    ru="Ошибка парсинга JSON.",
                    en="JSON parse error.",
                ) from None

            if not isinstance(envelope, dict):
                raise self._invalid_rpc()
            rpc_id = envelope.get("id")

            # Autentifikatsiya — HAR QANDAY biznes mantiqidan OLDIN.
            self.verify_callback(request)

            method = envelope.get("method")
            params = envelope.get("params")
            if not isinstance(method, str) or not method:
                raise self._invalid_rpc()
            if params is None:
                params = {}
            if not isinstance(params, dict):
                raise self._invalid_rpc()

            handler = self._HANDLERS.get(method)
            if handler is None:
                raise PaymeError(
                    PaymeErrorCode.METHOD_NOT_FOUND,
                    uz="Metod topilmadi.",
                    ru="Запрашиваемый метод не найден.",
                    en="Method not found.",
                    data=method,
                )

            try:
                result, payment_id, event_id = handler(self, params)
            except _TimedOut as timeout:
                # Endi tranzaksiya yopilgan — bekor qilish saqlanadi.
                self._cancel_by_timeout(timeout.row)
                raise _NOT_ALLOWED() from None
            return ProviderCallbackResult(
                body={"result": result, "id": rpc_id},
                operation=method,
                event_identifier=event_id,
                payment_id=payment_id,
                processing_status=WebhookProcessingStatus.ACCEPTED,
                response_code=0,
            )

        except PaymeError as exc:
            logger.info(
                "payme_rpc_error",
                extra={"payme_method": method, "payme_code": exc.code},
            )
            return ProviderCallbackResult(
                body={"error": exc.as_error(), "id": rpc_id},
                operation=method,
                processing_status=(
                    WebhookProcessingStatus.REJECTED
                    if exc.code == PaymeErrorCode.INSUFFICIENT_PRIVILEGE
                    else WebhookProcessingStatus.FAILED
                ),
                response_code=exc.code,
                note=_note_for(exc.code),
            )
        except Exception:  # noqa: BLE001
            # Ichki xato: traceback FAQAT serverda qoladi, Payme -32400 oladi.
            logger.exception("payme_internal_error method=%s", method)
            return ProviderCallbackResult(
                body={
                    "error": {
                        "code": PaymeErrorCode.SYSTEM_ERROR,
                        "message": {
                            "uz": "Tizim xatosi.",
                            "ru": "Системная ошибка.",
                            "en": "System error.",
                        },
                    },
                    "id": rpc_id,
                },
                operation=method,
                processing_status=WebhookProcessingStatus.FAILED,
                response_code=PaymeErrorCode.SYSTEM_ERROR,
                note="internal_error",
            )

    @staticmethod
    def _invalid_rpc() -> PaymeError:
        return PaymeError(
            PaymeErrorCode.INVALID_RPC,
            uz="RPC so'rovi noto'g'ri.",
            ru="Отсутствуют обязательные поля в RPC-запросе.",
            en="Invalid RPC request.",
        )

    # ------------------------------------------------------------ metodlar
    def _check_perform(self, params: dict):
        """
        CheckPerformTransaction — moliyaviy holatni O'ZGARTIRMAYDI.

        Fiskalizatsiya sozlangan bo'lsa javobga `detail` qo'shiladi —
        Payme chekni shu ma'lumot bilan soliqda ro'yxatdan o'tkazadi.
        """
        payment = self._resolve_account(params)
        self._assert_amount(payment, params)
        self._assert_payable(payment)

        result = {"allow": True}
        detail = self._fiscal_detail(payment)
        if detail is not None:
            result["detail"] = detail
        return result, payment.id, ""

    @staticmethod
    def _fiscal_detail(payment) -> dict | None:
        """
        Soliq cheki uchun `detail` (rasmiy struktura).

        IKPU sozlanmagan bo'lsa `None` — `detail` umuman yuborilmaydi.
        Yarim to'ldirilgan chek yuborishdan ko'ra umuman yubormagan
        yaxshiroq: noto'g'ri IKPU soliq jarimasi keltiradi.

        `price` TIYINDA va `count=1` — ijara bitta bo'linmas xizmat,
        shuning uchun `price * count` to'lov summasiga aynan teng bo'ladi.
        """
        code = getattr(settings, "PAYME_IKPU_CODE", "") or ""
        package_code = getattr(settings, "PAYME_PACKAGE_CODE", "") or ""
        if not code or not package_code:
            return None

        item = {
            "title": getattr(settings, "PAYME_FISCAL_TITLE", "") or "Ijara",
            "price": payment.amount_tiyin,
            "count": 1,
            "code": code,
            "package_code": package_code,
            "vat_percent": int(getattr(settings, "PAYME_VAT_PERCENT", 0) or 0),
        }
        units = int(getattr(settings, "PAYME_FISCAL_UNITS", 0) or 0)
        if units:
            item["units"] = units
        return {"receipt_type": 0, "items": [item]}

    @transaction.atomic
    def _set_fiscal_data(self, params: dict):
        """
        SetFiscalData — Payme chekni soliqda ro'yxatdan o'tkazgach chaqiradi.

        Rasmiy hujjat bo'yicha bu metod MAJBURIY EMAS, lekin uni qabul
        qilish foydali: fiskal chek havolasi (`qr_code_url`) va fiskal
        belgi saqlanadi — ular keyinchalik nizoli holatda dalil bo'ladi.

        MOLIYAVIY HOLATNI O'ZGARTIRMAYDI. Chek ma'lumoti to'lovni
        tasdiqlamaydi ham, bekor qilmaydi ham.
        """
        receipt_id = self._require_id(params)
        row = ProviderTransaction.objects.select_for_update().filter(
            provider=self.name, provider_event_id=receipt_id
        ).first()
        if row is None:
            raise PaymeError(
                PaymeErrorCode.RECEIPT_NOT_FOUND,
                uz="Bunday id bilan chek topilmadi.",
                ru="Чек с таким id не найден.",
                en="Receipt with this id was not found.",
            )

        receipt_type = params.get("type")
        if receipt_type not in {"PERFORM", "CANCEL"}:
            raise PaymeError(
                PaymeErrorCode.INVALID_PARAMS,
                uz="Fiskal chek turi noto'g'ri.",
                ru="Неверный тип фискального чека.",
                en="Invalid fiscal receipt type.",
                data="type",
            )
        fiscal = params.get("fiscal_data")
        if not isinstance(fiscal, dict):
            raise PaymeError(
                PaymeErrorCode.INVALID_PARAMS,
                uz="Fiskal ma'lumot noto'g'ri.",
                ru="Неверные фискальные данные.",
                en="Invalid fiscal data.",
                data="fiscal_data",
            )
        receipt = {
            "receipt_id": fiscal.get("receipt_id"),
            "status_code": fiscal.get("status_code"),
            "message": fiscal.get("message"),
            "terminal_id": fiscal.get("terminal_id"),
            "fiscal_sign": fiscal.get("fiscal_sign"),
            "qr_code_url": fiscal.get("qr_code_url"),
            "date": fiscal.get("date"),
        }
        # Payme to'lov va qaytarish uchun IKKI ALOHIDA chek yuboradi.
        # Ikkinchisi birinchisini bosib ketmasligi kerak.
        stored = dict(row.fiscal_data or {})
        row.fiscal_data = {
            "perform_data": stored.get("perform_data"),
            "cancel_data": stored.get("cancel_data"),
        }
        row.fiscal_data[
            "perform_data" if receipt_type == "PERFORM" else "cancel_data"
        ] = receipt
        row.save(update_fields=["fiscal_data", "updated_at"])

        audit.record(
            AuditAction.PAYME_FISCAL_DATA_RECEIVED,
            entity_type="Payment",
            entity_id=row.payment_id,
            metadata={
                "payme_transaction_id": receipt_id,
                "type": receipt_type,
                "status_code": fiscal.get("status_code"),
            },
        )
        return {"success": True}, row.payment_id, receipt_id

    def _create_transaction(self, params: dict):
        """
        CreateTransaction — idempotent va konkurentlikka chidamli.

        Bir xil `id` qayta kelsa YANGI yozuv yaratilmaydi, o'sha javob
        qaytariladi (§17).
        """
        payme_id = self._require_id(params)
        created_ms = params.get("time")

        with transaction.atomic():
            existing = (
                ProviderTransaction.objects.select_for_update()
                .filter(provider=self.name, provider_event_id=payme_id)
                .first()
            )
            if existing is not None:
                if existing.provider_state != PaymeState.CREATED:
                    raise _NOT_ALLOWED()
                if self._is_timed_out(existing):
                    # Bekor qilish ATOMIC BLOKDAN TASHQARIDA bajarilishi
                    # kerak: bu yerdagi `raise` tranzaksiyani orqaga
                    # qaytarardi va bekor qilish YO'QOLARDI.
                    raise _TimedOut(existing)
                return (
                    {
                        "create_time": self._datetime_to_ms(existing.created_at),
                        "transaction": str(existing.id),
                        "state": existing.provider_state,
                    },
                    existing.payment_id,
                    payme_id,
                )

            payment = self._resolve_account(params)
            payment = Payment.objects.select_for_update().get(pk=payment.pk)
            self._assert_amount(payment, params)
            self._assert_payable(payment)

            # «Hisob band» tekshiruvi `_assert_payable` ichida — u
            # `CheckPerformTransaction` bilan BIR XIL manba. Bu yerda
            # takrorlanmaydi: ikki nusxa vaqt o'tib bir-biridan uzoqlashadi.

            try:
                # Ichki savepoint IntegrityError'dan keyin tashqi atomik
                # blokni foydalanib bo'lmaydigan holatda qoldirmaydi.
                with transaction.atomic():
                    row = ProviderTransaction.objects.create(
                        payment=payment,
                        provider=self.name,
                        provider_event_id=payme_id,
                        status=ProviderTransactionStatus.CREATED,
                        amount_tiyin=payment.amount_tiyin,
                        provider_state=PaymeState.CREATED,
                        provider_created_ms=(
                            int(created_ms) if created_ms else None
                        ),
                        raw_payload=self._safe_payload(params),
                    )
            except IntegrityError:
                # Konkurent so'rov bizdan oldin ulgurdi — uning yozuvini qaytaramiz.
                row = ProviderTransaction.objects.get(
                    provider=self.name, provider_event_id=payme_id
                )
                return (
                    {
                        "create_time": self._datetime_to_ms(row.created_at),
                        "transaction": str(row.id),
                        "state": row.provider_state,
                    },
                    row.payment_id,
                    payme_id,
                )

            if payment.provider != self.name:
                payment.provider = self.name
                payment.save(update_fields=["provider", "updated_at"])

        audit.record(
            AuditAction.PAYME_TRANSACTION_CREATED,
            entity_type="Payment",
            entity_id=row.payment_id,
            metadata={
                "provider_transaction_id": row.id,
                "payme_transaction_id": payme_id,
                "amount_tiyin": row.amount_tiyin,
            },
        )
        return (
            {
                "create_time": self._datetime_to_ms(row.created_at),
                "transaction": str(row.id),
                "state": row.provider_state,
            },
            row.payment_id,
            payme_id,
        )

    def _perform_transaction(self, params: dict):
        """
        PerformTransaction — to'lovni CONFIRMED qiladigan YAGONA Payme yo'li.

        Takroriy chaqiruv ikkinchi marta TAQSIMLAMAYDI: yozuv allaqachon
        `state=2` bo'lgani uchun yadroga umuman bormaydi (§18, F-8).
        """
        payme_id = self._require_id(params)

        with transaction.atomic():
            row = (
                ProviderTransaction.objects.select_for_update()
                .filter(provider=self.name, provider_event_id=payme_id)
                .first()
            )
            if row is None:
                raise _NOT_FOUND()

            if row.provider_state == PaymeState.PERFORMED:
                # Idempotentlik: o'sha javob, hech qanday yangi effekt.
                return (
                    {
                        "transaction": str(row.id),
                        "perform_time": self._datetime_to_ms(row.performed_at),
                        "state": row.provider_state,
                    },
                    row.payment_id,
                    payme_id,
                )

            if row.provider_state != PaymeState.CREATED:
                raise _NOT_ALLOWED()

            if self._is_timed_out(row):
                # Atomic blokdan tashqarida bekor qilinadi — aks holda
                # quyidagi `raise` bekor qilishni orqaga qaytarardi.
                raise _TimedOut(row)

            payment = Payment.objects.select_for_update().get(pk=row.payment_id)
            if payment.status == PaymentStatus.CONFIRMED:
                # Boshqa yo'l bilan allaqachon tasdiqlangan — yozuvni
                # moslashtiramiz, lekin QAYTA taqsimlamaymiz.
                self._mark_performed(row, payment.paid_at or timezone.now())
                return (
                    {
                        "transaction": str(row.id),
                        "perform_time": self._datetime_to_ms(row.performed_at),
                        "state": row.provider_state,
                    },
                    row.payment_id,
                    payme_id,
                )
            if payment.status != PaymentStatus.PENDING:
                raise _NOT_ALLOWED()

            performed_at = timezone.now()
            self._mark_performed(row, performed_at)

            payment_services.confirm_payment(
                payment,
                actor=None,
                paid_at=performed_at,
                audit_metadata={
                    "provider": self.name,
                    "payme_transaction_id": payme_id,
                    "provider_transaction_id": row.id,
                },
            )

        self._close_session(row)
        self._notify(row)
        audit.record(
            AuditAction.PAYME_PAYMENT_PERFORMED,
            entity_type="Payment",
            entity_id=row.payment_id,
            metadata={
                "payme_transaction_id": payme_id,
                "provider_transaction_id": row.id,
                "amount_tiyin": row.amount_tiyin,
            },
        )
        logger.info(
            "payme_performed",
            extra={
                "payment_public_id": str(payment.public_id),
                "provider_transaction_id": row.id,
                "provider_event_id": payme_id,
                "provider": self.name,
                "status_transition": "PENDING->CONFIRMED",
            },
        )
        return (
            {
                "transaction": str(row.id),
                "perform_time": self._datetime_to_ms(row.performed_at),
                "state": row.provider_state,
            },
            row.payment_id,
            payme_id,
        )

    def _cancel_transaction(self, params: dict):
        """
        CancelTransaction.

        To'lov O'CHIRILMAYDI (F-3): holat REVERSED/FAILED bo'ladi,
        taqsimotlar bazada qoladi va hisoblanmalar qarzga qaytadi.
        """
        payme_id = self._require_id(params)
        reason = params.get("reason")

        with transaction.atomic():
            row = (
                ProviderTransaction.objects.select_for_update()
                .filter(provider=self.name, provider_event_id=payme_id)
                .first()
            )
            if row is None:
                raise _NOT_FOUND()

            if row.provider_state in (
                PaymeState.CANCELLED, PaymeState.CANCELLED_AFTER_PERFORM
            ):
                # Takroriy bekor qilish — o'sha javob, yangi reversal YO'Q.
                return (
                    {
                        "transaction": str(row.id),
                        "cancel_time": self._datetime_to_ms(row.cancelled_at),
                        "state": row.provider_state,
                    },
                    row.payment_id,
                    payme_id,
                )

            payment = Payment.objects.select_for_update().get(pk=row.payment_id)
            cancelled_at = timezone.now()

            if row.provider_state == PaymeState.PERFORMED:
                if not getattr(settings, "PAYME_ALLOW_CANCEL_AFTER_PERFORM", True):
                    raise PaymeError(
                        PaymeErrorCode.CANNOT_CANCEL,
                        uz="Xizmat ko'rsatilgan, tranzaksiyani bekor qilib bo'lmaydi.",
                        ru="Заказ выполнен. Невозможно отменить транзакцию.",
                        en="Order completed. Transaction cannot be cancelled.",
                    )
                new_state = PaymeState.CANCELLED_AFTER_PERFORM
                if payment.status == PaymentStatus.CONFIRMED:
                    payment_services.reverse_payment(
                        payment,
                        actor=None,
                        reason=f"Payme CancelTransaction · reason={reason}",
                    )
            else:
                new_state = PaymeState.CANCELLED
                if payment.status == PaymentStatus.PENDING:
                    payment_services.fail_payment(
                        payment, reason=f"Payme bekor qildi · reason={reason}"
                    )

            row.provider_state = new_state
            row.status = ProviderTransactionStatus.CANCELLED
            row.cancelled_at = cancelled_at
            row.cancel_reason = int(reason) if reason is not None else None
            row.save(
                update_fields=[
                    "provider_state", "status", "cancelled_at", "cancel_reason",
                    "updated_at",
                ]
            )

        audit.record(
            AuditAction.PAYME_PAYMENT_CANCELLED,
            entity_type="Payment",
            entity_id=row.payment_id,
            metadata={
                "payme_transaction_id": payme_id,
                "provider_transaction_id": row.id,
                "reason": reason,
                "state": row.provider_state,
            },
        )
        return (
            {
                "transaction": str(row.id),
                "cancel_time": self._datetime_to_ms(row.cancelled_at),
                "state": row.provider_state,
            },
            row.payment_id,
            payme_id,
        )

    def _check_transaction(self, params: dict):
        """CheckTransaction — faqat o'qish, takroriy so'rov xavfsiz."""
        payme_id = self._require_id(params)
        row = ProviderTransaction.objects.filter(
            provider=self.name, provider_event_id=payme_id
        ).first()
        if row is None:
            raise _NOT_FOUND()
        return self._statement_row(row, full=False), row.payment_id, payme_id

    def _get_statement(self, params: dict):
        """
        GetStatement — akt-sverka uchun.

        Rasmiy talablar: qidiruv Payme'dagi YARATILISH vaqti bo'yicha,
        `from <= time <= to` (ikkala chegara kiradi), o'sish tartibida
        saralangan.
        """
        try:
            start = int(params.get("from"))
            end = int(params.get("to"))
        except (TypeError, ValueError):
            raise self._invalid_rpc() from None

        rows = (
            ProviderTransaction.objects.filter(
                provider=self.name,
                provider_created_ms__gte=start,
                provider_created_ms__lte=end,
            )
            .select_related("payment")
            .order_by("provider_created_ms", "id")
        )
        return (
            {"transactions": [self._statement_row(r, full=True) for r in rows]},
            None,
            "",
        )

    _HANDLERS = {
        "CheckPerformTransaction": _check_perform,
        "CreateTransaction": _create_transaction,
        "PerformTransaction": _perform_transaction,
        "CancelTransaction": _cancel_transaction,
        "CheckTransaction": _check_transaction,
        "GetStatement": _get_statement,
        "SetFiscalData": _set_fiscal_data,
    }

    # ------------------------------------------------------------ yordamchi
    def _resolve_account(self, params: dict) -> Payment:
        """
        `account` dan to'lovni topadi.

        Qiymat — `Payment.public_id` (UUID). Ixtiyoriy `PAY-` prefiksi
        qabul qilinadi. Telefon yoki foydalanuvchi ID ishlatilmaydi (§15).
        """
        account = params.get("account")
        if not isinstance(account, dict):
            raise _account_error(self.account_field)

        raw = account.get(self.account_field)
        if raw is None or not str(raw).strip():
            raise _account_error(self.account_field)

        value = str(raw).strip()
        if value.upper().startswith("PAY-"):
            value = value[4:]
        try:
            public_id = uuid.UUID(value)
        except (ValueError, AttributeError, TypeError):
            raise _account_error(self.account_field) from None

        payment = (
            Payment.objects.select_related("tenant", "tenant__user", "market_place")
            .filter(public_id=public_id)
            .first()
        )
        if payment is None:
            raise _account_error(self.account_field)
        return payment

    def _assert_amount(self, payment: Payment, params: dict) -> None:
        """
        Summa AYNAN mos kelishi shart.

        Payme summani tiyinda yuboradi — konvertatsiya yo'q, faqat
        taqqoslash. Kelgan qiymat hech qachon YOZILMAYDI (§16).
        """
        raw = params.get("amount")
        try:
            amount = int(raw)
        except (TypeError, ValueError):
            raise PaymeError(
                PaymeErrorCode.INVALID_AMOUNT,
                uz="Summa noto'g'ri.", ru="Неверная сумма.", en="Invalid amount.",
            ) from None
        if amount != payment.amount_tiyin:
            # Atomic ichida: rollbackdan keyin ham qolishi uchun `record_denied`.
            audit.record_denied(
                AuditAction.PAYMENT_RECONCILIATION_MISMATCH,
                entity_type="Payment",
                entity_id=payment.id,
                metadata={
                    "provider": self.name,
                    "reason": "amount_mismatch",
                    "expected_tiyin": payment.amount_tiyin,
                    "reported_tiyin": amount,
                },
            )
            raise PaymeError(
                PaymeErrorCode.INVALID_AMOUNT,
                uz="Summa noto'g'ri.", ru="Неверная сумма.", en="Invalid amount.",
            )

    def _assert_payable(self, payment: Payment) -> None:
        """
        To'lov hali to'lanishi mumkinmi (holat, muddat, shartnoma).

        BARCHA xatolar `account` oralig'ida (-31099 … -31050) — bu yerdagi
        har bir shart HISOB holatiga tegishli, tranzaksiya holatiga emas.
        `-31008` ni bu yerda ishlatib bo'lmaydi: rasmiy talab bo'yicha u
        faqat Perform/Cancel dagi tranzaksiya holati uchun (песочница
        «Состояние счета "Заблокирован"» testi shuni rad etadi).
        """
        if payment.status != PaymentStatus.PENDING:
            raise _not_payable_error(self.account_field)

        if payment.is_checkout_expired:
            raise _expired_error(self.account_field)

        session = getattr(payment, "payment_session", None)
        if session is not None and session.is_expired:
            raise _expired_error(self.account_field)

        # Bitta to'lovda bir vaqtda bitta FAOL Payme tranzaksiyasi.
        #
        # Bu tekshiruv ATAYLAB shu yerda — `CheckPerformTransaction` va
        # `CreateTransaction` uchun YAGONA manba. Ilgari u faqat
        # `CreateTransaction` ichida turardi va ikki metod bir-biriga zid
        # javob berardi: CheckPerform `allow: true` deb, CreateTransaction
        # esa o'sha zahoti rad etardi. Payme har doim avval CheckPerform
        # chaqirgani uchun foydalanuvchi «to'lash mumkin» ekranini ko'rib,
        # keyin xatoga urilardi.
        if ProviderTransaction.objects.filter(
            payment=payment,
            provider=self.name,
            provider_state__in=(PaymeState.CREATED, PaymeState.PERFORMED),
        ).exists():
            raise _busy_error(self.account_field)

        if not tenant_can_receive_payment(payment.tenant):
            raise _account_error(self.account_field)

    def _is_timed_out(self, row: ProviderTransaction) -> bool:
        """Payme 12 soatdan keyin taymaut bo'yicha bekor qiladi."""
        if row.provider_state != PaymeState.CREATED or not row.provider_created_ms:
            return False
        limit = getattr(settings, "PAYME_TRANSACTION_TIMEOUT_MS", 43_200_000)
        now_ms = int(timezone.now().timestamp() * 1000)
        return (now_ms - int(row.provider_created_ms)) > limit

    def _cancel_by_timeout(self, row: ProviderTransaction) -> None:
        """Taymaut bo'yicha bekor qilish: state=-1, reason=4 (rasmiy qoida)."""
        with transaction.atomic():
            row = ProviderTransaction.objects.select_for_update().get(pk=row.pk)
            payment = Payment.objects.select_for_update().filter(
                pk=row.payment_id
            ).first()
            row.provider_state = PaymeState.CANCELLED
            row.status = ProviderTransactionStatus.CANCELLED
            row.cancelled_at = timezone.now()
            row.cancel_reason = PaymeCancelReason.TIMEOUT
            row.save(
                update_fields=[
                    "provider_state", "status", "cancelled_at", "cancel_reason",
                    "updated_at",
                ]
            )
            if payment is not None and payment.status == PaymentStatus.PENDING:
                payment_services.fail_payment(
                    payment, reason="Payme taymaut (12 soat)"
                )

    @staticmethod
    def _mark_performed(row: ProviderTransaction, performed_at) -> None:
        row.provider_state = PaymeState.PERFORMED
        row.status = ProviderTransactionStatus.SUCCEEDED
        row.performed_at = performed_at
        row.save(
            update_fields=["provider_state", "status", "performed_at", "updated_at"]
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
        """QR sessiyasi bo'lsa uni yopadi. Xatolik to'lovni bekor qilmaydi."""
        from apps.qr_payments import services as qr_services

        payment = Payment.objects.filter(pk=row.payment_id).first()
        session = getattr(payment, "payment_session", None)
        if session is None:
            return
        try:
            qr_services.mark_paid(session)
        except Exception:  # noqa: BLE001
            logger.exception("payme_session_close_failed payment_id=%s", row.payment_id)

    def _statement_row(self, row: ProviderTransaction, *, full: bool) -> dict:
        """CheckTransaction / GetStatement uchun rasmiy shakldagi qator."""
        base = {
            "create_time": self._datetime_to_ms(row.created_at),
            "perform_time": self._datetime_to_ms(row.performed_at),
            "cancel_time": self._datetime_to_ms(row.cancelled_at),
            "transaction": str(row.id),
            "state": row.provider_state,
            "reason": row.cancel_reason,
        }
        if not full:
            return base
        return {
            "id": row.provider_event_id,
            "time": row.provider_created_ms or self._datetime_to_ms(row.created_at),
            "amount": row.amount_tiyin,
            "account": {self.account_field: str(row.payment.public_id)},
            **base,
        }

    @staticmethod
    def _require_id(params: dict) -> str:
        value = params.get("id")
        if not isinstance(value, str) or not value.strip():
            raise _NOT_FOUND()
        return value.strip()[:128]

    @staticmethod
    def _safe_payload(params: dict) -> dict:
        """
        Kuzatuv uchun payload — sirlardan tozalangan.

        `account` obyekti saqlanadi (u bizning public_id), lekin boshqa
        hech narsa qo'shilmaydi. Karta ma'lumoti Payme'dan umuman kelmaydi.
        """
        return {
            "amount": params.get("amount"),
            "time": params.get("time"),
            "account": params.get("account"),
        }

    # ------------------------------------------------------------ solishtirish
    def get_payment_status(self, payment) -> ProviderStatus:
        """
        Ichki `ProviderTransaction` asosidagi holat.

        Payme'ga CHIQUVCHI chaqiruv qilinmaydi: Merchant API protokolida
        so'rovlarni Payme yuboradi, merchant emas. Tashqi tekshiruv
        kabinetdagi akt-sverka orqali bajariladi.
        """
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
            paid=row.provider_state == PaymeState.PERFORMED,
            cancelled=row.provider_state in (
                PaymeState.CANCELLED, PaymeState.CANCELLED_AFTER_PERFORM
            ),
            amount_tiyin=row.amount_tiyin,
        )

    def reconcile(self, *, date_from: date, date_to: date) -> list[ProviderStatus]:
        rows = ProviderTransaction.objects.filter(
            provider=self.name,
            received_at__date__gte=date_from,
            received_at__date__lte=date_to,
        ).order_by("provider_created_ms", "id")
        return [
            ProviderStatus(
                provider=self.name,
                checked=True,
                found=True,
                state=r.provider_state,
                paid=r.provider_state == PaymeState.PERFORMED,
                cancelled=r.provider_state in (
                    PaymeState.CANCELLED, PaymeState.CANCELLED_AFTER_PERFORM
                ),
                amount_tiyin=r.amount_tiyin,
                raw={"provider_transaction_id": r.id, "payment_id": r.payment_id},
            )
            for r in rows
        ]


def _note_for(code: int) -> str:
    """Kuzatuv yozuvi uchun qisqa, sirdan tozalangan izoh."""
    return {
        PaymeErrorCode.INSUFFICIENT_PRIVILEGE: "auth_invalid",
        PaymeErrorCode.INVALID_AMOUNT: "amount_mismatch",
        PaymeErrorCode.TRANSACTION_NOT_FOUND: "transaction_not_found",
        PaymeErrorCode.OPERATION_NOT_ALLOWED: "state_not_allowed",
        PaymeErrorCode.ACCOUNT_NOT_FOUND: "account_not_found",
        PaymeErrorCode.ACCOUNT_NOT_PAYABLE: "account_not_payable",
        PaymeErrorCode.ACCOUNT_EXPIRED: "account_expired",
        PaymeErrorCode.ACCOUNT_BUSY: "account_busy",
        PaymeErrorCode.RECEIPT_NOT_FOUND: "receipt_not_found",
        PaymeErrorCode.CANNOT_CANCEL: "cancel_not_allowed",
        PaymeErrorCode.JSON_PARSE: "json_parse",
        PaymeErrorCode.INVALID_RPC: "invalid_rpc",
        PaymeErrorCode.METHOD_NOT_FOUND: "method_not_found",
        PaymeErrorCode.METHOD_NOT_POST: "not_post",
    }.get(code, "error")
