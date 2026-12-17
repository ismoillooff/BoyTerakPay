"""
Provayder callback endpointlari — /api/v1/payments/

Bu view'lar:

  * SELLER autentifikatsiyasini TALAB QILMAYDI (so'rov provayder
    serveridan keladi), lekin provayder autentifikatsiyasi MAJBURIY;
  * javobni provayder protokolining AYNAN o'z formatida qaytaradi —
    loyihaning umumiy xato konverti bu yerga aralashmaydi (§63);
  * har bir so'rovni `PaymentWebhookEvent` ga kuzatuv uchun yozadi
    (sirlarsiz, xom tanasiz — faqat SHA-256 xeshi).

CSRF: DRF `APIView.as_view()` o'zi `csrf_exempt` bilan o'raladi, ya'ni
istisno FAQAT shu view'larga tegishli. Global `CsrfViewMiddleware`
o'chirilmaydi (§31).

MUHIM: bu yerda hech qanday moliyaviy mantiq YO'Q. View faqat adapterni
chaqiradi va uning javobini qaytaradi.
"""

from __future__ import annotations

import hashlib
import logging

from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.payments.constants import PaymentProvider, WebhookProcessingStatus
from apps.payments.models import PaymentWebhookEvent
from apps.payments.providers import _ADAPTERS
from apps.payments.providers.base import ProviderCallbackResult
from apps.payments.providers.click import CLICK_ERROR_NOTES, ClickError
from apps.payments.providers.payme import PaymeErrorCode

logger = logging.getLogger("boyterakpay.payments")


def _client_ip(request) -> str | None:
    forwarded = request.META.get("HTTP_X_FORWARDED_FOR", "")
    if forwarded:
        return forwarded.split(",")[0].strip() or None
    return request.META.get("REMOTE_ADDR") or None


def _body_hash(raw: bytes) -> str:
    """
    Xom tananing SHA-256 xeshi.

    Tananing O'ZI saqlanmaydi: takroriy yetkazishni aniqlash uchun xesh
    yetarli, lekin u mazmunni oshkor qilmaydi (§35).
    """
    return hashlib.sha256(raw or b"").hexdigest()


def _record_event(
    *, provider: str, result: ProviderCallbackResult, request, raw_body: bytes
) -> None:
    """Kuzatuv yozuvi. Xatoligi callback'ni HECH QACHON buzmaydi."""
    try:
        PaymentWebhookEvent.objects.create(
            provider=provider,
            operation=(result.operation or "")[:32],
            event_identifier=(result.event_identifier or "")[:128],
            payment_id=result.payment_id,
            processing_status=result.processing_status or WebhookProcessingStatus.ACCEPTED,
            response_code=result.response_code,
            request_hash=_body_hash(raw_body),
            remote_ip=_client_ip(request),
            note=(result.note or "")[:200],
        )
    except Exception:  # noqa: BLE001
        logger.exception("webhook_event_log_failed provider=%s", provider)


class _ProviderCallbackView(APIView):
    """Provayder callbacklari uchun umumiy asos."""

    authentication_classes = []
    permission_classes = [AllowAny]

    # THROTTLING ATAYLAB YO'Q (`throttle_classes = []`).
    #
    # Uchta sabab, uchalasi ham hal qiluvchi:
    #
    #   1. PROTOKOL. Payme HTTP 200 dan farqli har qanday statusni `-32400`
    #      deb qabul qiladi, Click esa `error` maydonini BUTUN SON deb
    #      kutadi. DRF'ning 429 javobi ikkalasini ham buzadi: status 200
    #      emas va tana `{"error": "rate_limited"}` — ya'ni satr.
    #      Adapter HTTP 200 ni kafolatlash uchun ehtiyot bo'lib yozilgan,
    #      throttle qatlami esa undan YUQORIDA turib bu kafolatni buzardi.
    #
    #   2. KALIT IP. Barcha callbacklar provayderning bir nechta serveridan
    #      keladi, ya'ni BUTUN BOZOR bitta chelakni bo'lishardi. Bitta Payme
    #      to'lovi kamida uch chaqiruv (CheckPerform + Create + Perform) —
    #      daqiqasiga o'nta parallel to'lov limitni to'ldirardi. Bu hujumga
    #      emas, HALOL trafikka to'siq bo'lardi.
    #
    #   3. HIMOYA BOSHQA JOYDA. Bu endpointlar allaqachon provayder
    #      autentifikatsiyasi bilan yopiq (Payme — Basic auth, Click —
    #      MD5 imzo) va ular YOPIQ HOLATDA ishlamay qoladi: sir sozlanmagan
    #      bo'lsa ham so'rov rad etiladi. Hajm bo'yicha cheklov kerak
    #      bo'lsa u nginx darajasida, provayder IP'lariga moslab qo'yiladi
    #      — protokolni buzmaydigan yagona qatlam.
    throttle_classes: list = []

    provider_name: str = ""
    operation: str = ""

    def _adapter(self):
        adapter_cls = _ADAPTERS.get(self.provider_name)
        return adapter_cls() if adapter_cls else None

    def _disabled_response(self) -> Response:  # pragma: no cover - override
        raise NotImplementedError

    def post(self, request, *args, **kwargs):
        # DRF `request.data` ga TEGILMAYDI: Payme uchun xom tana, Click
        # uchun `request.POST` kerak. `request.data` oqimni o'qib yuborsa,
        # `request.body` ga keyin murojaat qilib bo'lmaydi.
        django_request = getattr(request, "_request", request)

        adapter = self._adapter()
        if adapter is None or not adapter.is_enabled():
            # O'chirilgan provayderdan kelgan callback qabul qilinmaydi.
            return self._disabled_response()

        raw_body = self._raw_body(django_request)
        result = adapter.handle_callback(django_request, operation=self.operation)
        _record_event(
            provider=self.provider_name,
            result=result,
            request=django_request,
            raw_body=raw_body,
        )
        return Response(result.body, status=result.http_status)

    @staticmethod
    def _raw_body(request) -> bytes:
        try:
            return request.body
        except Exception:  # noqa: BLE001
            return b""


class PaymeMerchantView(_ProviderCallbackView):
    """
    POST /api/v1/payments/payme/

    Payme Merchant API'ning YAGONA endpointi — metod RPC tanasining
    ichida keladi. Merchant kabinetida aynan shu manzil ko'rsatiladi.
    """

    provider_name = PaymentProvider.PAYME
    operation = ""

    def _disabled_response(self) -> Response:
        # Sozlanmagan/o'chirilgan endpoint auth xatosidek ko'rinadi —
        # mavjudlik fakti ham ma'lumot (06-threat-model.md).
        return Response(
            {
                "error": {
                    "code": PaymeErrorCode.INSUFFICIENT_PRIVILEGE,
                    "message": {
                        "uz": "Metodni bajarish uchun vakolat yetarli emas.",
                        "ru": "Недостаточно привилегий для выполнения метода.",
                        "en": "Insufficient privilege to perform the method.",
                    },
                },
                "id": None,
            }
        )


class _ClickCallbackView(_ProviderCallbackView):
    provider_name = PaymentProvider.CLICK

    def _disabled_response(self) -> Response:
        return Response(
            {
                "error": ClickError.SIGN_CHECK_FAILED,
                "error_note": CLICK_ERROR_NOTES[ClickError.SIGN_CHECK_FAILED],
            }
        )


class ClickPrepareView(_ClickCallbackView):
    """POST /api/v1/payments/click/prepare/ — Click SHOP API, action=0."""

    operation = "prepare"


class ClickCompleteView(_ClickCallbackView):
    """POST /api/v1/payments/click/complete/ — Click SHOP API, action=1."""

    operation = "complete"
