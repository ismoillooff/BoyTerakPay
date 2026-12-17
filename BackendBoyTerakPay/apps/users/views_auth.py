"""
Mini App autentifikatsiyasi.

Ikki kirish yo'li, bitta natija (`_session_payload`):
  - Telegram ichida: initData (pastdagi oqim);
  - brauzerda: telefon + parol (`MiniAppPasswordLoginView`).

Oqim: initData -> server tomonda imzo tekshiruvi -> BAZADAN foydalanuvchi
-> holat darvozasi -> rolni BAZADAN hisoblash -> qisqa muddatli JWT.

Mijoz yuborgan telegram_user_id yoki rol hech qachon qabul qilinmaydi.
"""

from django.conf import settings
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.audit import services as audit
from apps.audit.constants import AuditAction, AuditOutcome
from apps.roles.selectors import build_access_context
from apps.users import selectors, services_miniapp_auth
from apps.users.serializers import MiniAppAuthSerializer, MiniAppPasswordLoginSerializer
from core.exceptions import AuthenticationError, PermissionDeniedError
from core.telegram import verify_init_data
from core.tokens import AUDIENCE_MINIAPP, issue_token, password_claims


class MiniAppAuthView(APIView):
    """POST /api/v1/auth/telegram/miniapp/"""

    authentication_classes = []
    permission_classes = [AllowAny]
    throttle_scope = "miniapp_auth"

    def post(self, request):
        serializer = MiniAppAuthSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        # 1 — imzo, muddat va takroriy ishlatish tekshiruvi.
        # Telegram Mini App ayni initData satrini WebView refresh/reload
        # paytida qayta beradi. Imzo va qisqa TTL baribir majburiy; faqat
        # bir martalik replay cheklovi refreshni sessiya xatosiga aylantirib
        # qo'ymasligi kerak.
        verified = verify_init_data(
            serializer.validated_data["init_data"],
            enforce_single_use=False,
        )
        telegram_user = verified["user"]
        telegram_user_id = telegram_user["id"]

        # 2 — foydalanuvchini bazadan topamiz (ulangan bo'lishi shart).
        user = selectors.find_by_telegram_id(telegram_user_id)
        if user is None:
            audit.record(
                AuditAction.MINI_APP_AUTH_FAILED,
                outcome=AuditOutcome.FAILURE,
                telegram_user_id=telegram_user_id,
                metadata={"reason": "not_linked"},
            )
            raise AuthenticationError(
                "Hisobingiz topilmadi. Botda /start ni bosib telefon raqamingizni "
                "tasdiqlang."
            )

        # 3 — holat darvozasi.
        if not user.is_access_allowed:
            audit.record(
                AuditAction.ACCESS_DENIED_SUSPENDED,
                actor=user,
                outcome=AuditOutcome.FAILURE,
                telegram_user_id=telegram_user_id,
                entity_type="User",
                entity_id=user.id,
                metadata={"status": user.status},
            )
            raise PermissionDeniedError(
                "Akkauntingiz vaqtincha bloklangan. Administratorga murojaat qiling."
            )

        # 4 — rol va ruxsatlar HAR SAFAR bazadan.
        context = build_access_context(user)
        if not context.mini_app_panels:
            audit.record(
                AuditAction.MINI_APP_AUTH_FAILED,
                actor=user,
                outcome=AuditOutcome.FAILURE,
                telegram_user_id=telegram_user_id,
                entity_type="User",
                entity_id=user.id,
                metadata={"reason": "no_active_role"},
            )
            raise PermissionDeniedError("Sizga hech qanday faol rol biriktirilmagan.")

        audit.record(
            AuditAction.MINI_APP_AUTH_OK,
            actor=user,
            telegram_user_id=telegram_user_id,
            entity_type="User",
            entity_id=user.id,
            metadata={"panels": context.mini_app_panels},
        )
        return Response(_session_payload(user, context))


class MiniAppPasswordLoginView(APIView):
    """
    POST /api/v1/auth/miniapp/login/ — Telegram'siz kirish (telefon + parol).

    Mini App brauzerda ochilganda ishlatiladi. Javob Telegram oqimi bilan
    bir xil shaklda — frontend ikkala yo'lni bir xil qayta ishlaydi.
    Parolni admin panel o'rnatadi (`admin/users/{id}/set-password/`).
    """

    authentication_classes = []
    permission_classes = [AllowAny]
    throttle_scope = "miniapp_auth"

    def post(self, request):
        serializer = MiniAppPasswordLoginSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        user, context, client = services_miniapp_auth.login_with_password(
            login_identifier=serializer.validated_data["phone"],
            password=serializer.validated_data["password"],
            request=request,
        )
        audit.record(
            AuditAction.MINI_APP_AUTH_OK,
            actor=user,
            entity_type="User",
            entity_id=user.id,
            metadata={"panels": context.mini_app_panels,
                      "method": services_miniapp_auth.METHOD},
            **client,
        )
        return Response(_session_payload(user, context, claims=password_claims(user)))


def _session_payload(user, context, *, claims: dict | None = None) -> dict:
    """Mini App sessiyasi: qisqa muddatli token + navigatsiya uchun panellar."""
    token = issue_token(
        user_id=user.id,
        audience=AUDIENCE_MINIAPP,
        ttl_seconds=settings.JWT_MINIAPP_ACCESS_TTL_SECONDS,
        extra_claims=claims,
    )
    return {
        "access_token": token,
        "token_type": "Bearer",
        "expires_in": settings.JWT_MINIAPP_ACCESS_TTL_SECONDS,
        "user": {
            "public_id": str(user.public_id),
            "full_name": user.full_name,
        },
        # Panellar UX uchun; haqiqiy ruxsat har bir so'rovda qayta
        # tekshiriladi (22, 24-bo'limlar).
        "panels": context.mini_app_panels,
        "roles": sorted(context.roles),
        "seller": selectors.describe_seller(user)
        if "seller" in context.mini_app_panels else None,
        "collector": selectors.describe_collector(user)
        if "collector" in context.mini_app_panels else None,
    }


class MeView(APIView):
    """GET /api/v1/auth/me/ — joriy sessiya va roldagi holat."""

    throttle_scope = "miniapp_auth"

    def get(self, request):
        context = request.access
        user = request.user
        return Response(
            {
                "user": {"public_id": str(user.public_id), "full_name": user.full_name},
                "panels": context.mini_app_panels,
                "roles": sorted(context.roles),
                "permissions": sorted(context.permissions),
            }
        )
