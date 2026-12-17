"""
Bot jarayoni uchun ichki API.

Bu marshrutlar faqat servis tokeni bilan va faqat loopback manzildan ochiq.
Bot ichida biznes mantiq yo'q — u shu endpointlarga murojaat qiladi.
"""

from rest_framework.response import Response
from rest_framework.throttling import SimpleRateThrottle
from rest_framework.views import APIView

from apps.users import services
from apps.users.serializers import BotLinkContactSerializer, BotStartSerializer
from core.internal_auth import InternalServiceAuthentication, IsInternalService


class _InternalView(APIView):
    authentication_classes = [InternalServiceAuthentication]
    permission_classes = [IsInternalService]
    throttle_scope = "bot_internal"


class BotStartView(_InternalView):
    """POST /api/v1/internal/bot/start/ — `/start` uchun holatni aniqlaydi."""

    def post(self, request):
        serializer = BotStartSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        payload = services.resolve_bot_start(
            telegram_user_id=serializer.validated_data["telegram_user_id"]
        )
        return Response(payload)


class PerTelegramUserThrottle(SimpleRateThrottle):
    """
    Ichki so'rovlar anonim va hammasi 127.0.0.1 dan keladi — IP bo'yicha
    throttle BARCHA foydalanuvchilarni bitta chelakka solardi va bir necha
    faol foydalanuvchi qolganlarini «xizmat mavjud emas» holatiga tushirardi.
    Shu sabab kalit — Telegram foydalanuvchisi.
    """

    scope = "bot_session"

    def get_cache_key(self, request, view):
        raw = request.data.get("telegram_user_id") if hasattr(request, "data") else None
        ident = str(raw) if str(raw or "").isdigit() else self.get_ident(request)
        return self.cache_format % {"scope": self.scope, "ident": ident}


class BotSessionView(_InternalView):
    """
    POST /api/v1/internal/bot/session/ — Bot 2.0 delegatsiya tokeni.

    Bot bu token bilan Mini App ishlatadigan AYNAN o'sha /seller/,
    /collector/, /cashier/ endpointlariga murojaat qiladi — shu tariqa
    bot uchun alohida biznes mantiq yoki alohida ruxsat modeli yo'q.
    """

    throttle_classes = [PerTelegramUserThrottle]

    def post(self, request):
        serializer = BotStartSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        return Response(
            services.issue_bot_session(
                telegram_user_id=serializer.validated_data["telegram_user_id"]
            )
        )


class BotLinkContactView(_InternalView):
    """POST /api/v1/internal/bot/link-contact/ — kontakt orqali bog'lash."""

    def post(self, request):
        serializer = BotLinkContactSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        payload = services.link_telegram_by_contact(
            from_user_id=data["from_user_id"],
            contact_user_id=data.get("contact_user_id"),
            contact_phone=data["contact_phone"],
            telegram_profile=data.get("telegram_profile") or {},
        )
        return Response(payload)
