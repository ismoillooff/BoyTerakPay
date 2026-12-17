"""
QR ochish — /api/v1/qr/

Bu endpointlar JWT talab QILMAYDI: sotuvchi QRni telefon kamerasi bilan
skanerlaydi va brauzerda ochadi. Tokenning O'ZI maxfiy kalit — u taxmin
qilib bo'lmaydigan 32 baytdan iborat va bazada faqat xeshi saqlanadi.

Shu sabab bu yerda hech qanday ro'yxat endpointi YO'Q va topilmagan token
bilan muddati tugagan token bir xil javob beradi.
"""

from __future__ import annotations

from rest_framework import serializers
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.payments import providers as provider_registry
from apps.qr_payments import services
from apps.qr_payments.constants import PaymentSessionStatus


class IntentSerializer(serializers.Serializer):
    provider = serializers.CharField(max_length=12)


class QrResolveView(APIView):
    """GET /api/v1/qr/{token}/ — sotuvchi ko'radigan to'lov kartasi."""

    authentication_classes = []
    permission_classes = [AllowAny]
    throttle_scope = "payment_write"

    def get(self, request, token: str):
        session = services.resolve_token(token)
        if session.status == PaymentSessionStatus.PENDING:
            services.register_open(session)
        return Response(_public_row(session))


class QrIntentView(APIView):
    """
    POST /api/v1/qr/{token}/intent/ — provayderga yo'naltirish.

    To'lov BU YERDA tasdiqlanmaydi. Bu yerda faqat kutilayotgan (PENDING)
    to'lov yozuvi yaratiladi; tasdiq webhook orqali keladi (F-9).
    """

    authentication_classes = []
    permission_classes = [AllowAny]
    throttle_scope = "payment_write"

    def post(self, request, token: str):
        session = services.resolve_token(token)
        if not session.is_open:
            raise services.SessionNotOpen()

        serializer = IntentSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        provider_name = serializer.validated_data["provider"].upper()

        provider = provider_registry.get_provider(provider_name)
        payment = services.attach_pending_payment(session, provider=provider_name)
        intent = provider.create_intent(session=session, payment=payment)

        return Response(
            {
                "provider": intent.provider,
                "checkout_url": intent.checkout_url,
                "reference": intent.reference,
                "amount_tiyin": session.amount_tiyin,
                "session": str(session.public_id),
            },
            status=201,
        )


def _public_row(session) -> dict:
    """
    Sotuvchi ko'radigan ma'lumot — MINIMAL.

    Ijarachi ID si, shartnoma va ichki raqamlar ko'rsatilmaydi: QR
    havolasi begona qo'lga tushsa ham u faqat «A-024 · 50 000 so'm»
    ni ko'radi.
    """
    providers = provider_registry.available_providers()
    return {
        "status": session.status,
        "amount_tiyin": session.amount_tiyin,
        "market_place_code": session.market_place.code,
        "tenant_name": session.tenant.name,
        "market_name": session.market_place.sector.market.name,
        "expires_at": session.expires_at.isoformat(),
        "seconds_left": session.seconds_left,
        "is_open": session.is_open,
        "providers": providers,
        # Provayder ulanmagan bo'lsa mijozga aniq sabab beriladi —
        # ishlamaydigan tugma ko'rsatilmaydi (79-bo'lim).
        "online_available": bool(providers),
    }
