"""
DRF autentifikatsiya sinflari.

Har bir so'rovda quyidagi ketma-ketlik bajariladi:

    Bearer token -> imzo/audience tekshiruvi -> BAZADAN foydalanuvchi
    -> holat darvozasi (SUSPENDED/TERMINATED) -> rol va ruxsatlarni
       BAZADAN qayta hisoblash -> request.access

Ya'ni tokendagi eski rol hech qachon ishlatilmaydi: admin rolni bekor qilsa,
eski token bilan kelgan so'rov ham darhol 403 oladi (24-bo'lim).
"""

from __future__ import annotations

import logging

import jwt
from django.contrib.auth import get_user_model
from rest_framework.authentication import BaseAuthentication, get_authorization_header

from apps.audit.constants import AuditAction, AuditOutcome
from apps.roles.selectors import build_access_context
from core.exceptions import AuthenticationError, PermissionDeniedError
from core.context import (
    CHANNEL_ADMIN,
    CHANNEL_MINIAPP,
    CHANNEL_TELEGRAM_BOT,
    set_channel,
)
from core.tokens import (
    AUDIENCE_ADMIN,
    AUDIENCE_BOT,
    AUDIENCE_MINIAPP,
    AUTH_METHOD_CLAIM,
    AUTH_METHOD_PASSWORD,
    decode_token,
    is_password_token_current,
)

logger = logging.getLogger("boyterakpay.auth")
User = get_user_model()

CHANNEL_BY_AUDIENCE = {
    AUDIENCE_ADMIN: CHANNEL_ADMIN,
    AUDIENCE_MINIAPP: CHANNEL_MINIAPP,
    AUDIENCE_BOT: CHANNEL_TELEGRAM_BOT,
}


class _BaseJWTAuthentication(BaseAuthentication):
    audience: str = ""
    keyword = b"bearer"

    def authenticate(self, request):
        header = get_authorization_header(request).split()
        if not header or header[0].lower() != self.keyword:
            return None  # boshqa sxemaga yo'l beramiz
        if len(header) != 2:
            raise AuthenticationError("Authorization sarlavhasi noto'g'ri.")

        raw_token = header[1].decode("latin-1")

        # --- auditoriya bo'yicha marshrutlash
        # DRF autentifikatsiya sinflarini NAVBAT bilan sinaydi va istisno
        # ko'tarilsa keyingisiga o'tmaydi. Shu sabab «bu token menga tegishli
        # emas» holati istisno EMAS, `None` bo'lishi kerak.
        #
        # XAVFSIZLIK: quyidagi o'qish imzoni tekshirmaydi va U QABUL QILISH
        # QARORI EMAS — u faqat qaysi sxema tokenni ko'rib chiqishini
        # aniqlaydi. Haqiqiy qabul qilish `decode_token()` da, to'liq imzo,
        # muddat va auditoriya tekshiruvidan keyin sodir bo'ladi.
        try:
            unverified = jwt.decode(
                raw_token, options={"verify_signature": False, "verify_aud": False}
            )
        except jwt.InvalidTokenError as exc:
            raise AuthenticationError("Token yaroqsiz.") from exc

        if unverified.get("aud") != self.audience:
            return None

        self.check_request(request)
        payload = decode_token(raw_token, audience=self.audience)

        try:
            user = User.objects.get(pk=int(payload["sub"]))
        except (User.DoesNotExist, ValueError, KeyError) as exc:
            raise AuthenticationError("Foydalanuvchi topilmadi.") from exc

        self.check_user(user, request)
        self.check_payload(payload, user)

        request.access = build_access_context(user)
        request.token_audience = self.audience
        set_channel(CHANNEL_BY_AUDIENCE.get(self.audience, ""))
        return (user, payload)

    def check_request(self, request) -> None:
        """Auditoriyaga xos qo'shimcha so'rov darvozasi (sukut bo'yicha yo'q)."""

    def check_payload(self, payload, user) -> None:
        """Token turiga xos qo'shimcha darvoza (sukut bo'yicha yo'q)."""

    def check_user(self, user, request) -> None:
        if not user.is_access_allowed:
            self._audit_blocked(user, request)
            raise PermissionDeniedError(
                "Akkauntingiz vaqtincha bloklangan. Administratorga murojaat qiling."
            )

    def _audit_blocked(self, user, request) -> None:
        from apps.audit import services as audit

        audit.record(
            AuditAction.ACCESS_DENIED_SUSPENDED,
            actor=user,
            outcome=AuditOutcome.FAILURE,
            telegram_user_id=user.telegram_user_id,
            entity_type="User",
            entity_id=user.id,
            metadata={"status": user.status, "audience": self.audience},
            ip_address=_client_ip(request),
            user_agent=request.META.get("HTTP_USER_AGENT", ""),
        )

    def authenticate_header(self, request) -> str:
        return 'Bearer realm="api"'


class MiniAppJWTAuthentication(_BaseJWTAuthentication):
    """
    Mini App tokeni — ikki xil kelib chiqish:

      - Telegram initData orqali: Telegram bog'lanishi har so'rovda talab
        qilinadi (admin uzsa, eski token ham kuchsiz);
      - brauzerda telefon + parol orqali (`amr=pwd`): parol o'zgarmagan
        bo'lishi talab qilinadi (admin yangi parol qo'ysa, eski token kuchsiz).
    """

    audience = AUDIENCE_MINIAPP

    def check_payload(self, payload, user) -> None:
        if payload.get(AUTH_METHOD_CLAIM) == AUTH_METHOD_PASSWORD:
            if not is_password_token_current(payload, user):
                raise AuthenticationError(
                    "Parol o'zgartirilgan. Yangi parol bilan qayta kiring."
                )
            return
        if not user.is_telegram_linked:
            raise AuthenticationError(
                "Telegram bog'lanishi bekor qilingan. Botda /start ni qayta bosing."
            )


class AdminJWTAuthentication(_BaseJWTAuthentication):
    """
    Admin web tokeni.

    Telegram identifikatsiyasi bu yerda YETARLI EMAS — admin paneliga faqat
    parol bilan olingan `admin` auditoriyali token kiradi (76-bo'lim).
    """

    audience = AUDIENCE_ADMIN

    def authenticate(self, request):
        result = super().authenticate(request)
        if result is None:
            return None
        user, payload = result
        # Access token `sid` orqali AdminSession'ga bog'langan. Sessiya
        # yopilsa (majburiy chiqarish, bloklash, rol olib tashlash) access
        # token ham shu so'rovdan boshlab o'ladi — TTL tugashini kutmaydi.
        # `sid` siz eski token rad etiladi; frontend refresh orqali yangisini
        # oladi (refresh sessiyasi faol bo'lsa).
        from apps.users.services_admin_auth import is_session_active

        sid = payload.get("sid")
        if not sid or not is_session_active(session_jti=str(sid), user_id=user.id):
            raise AuthenticationError("Sessiya yopilgan. Qaytadan kiring.")
        return result


class BotDelegatedJWTAuthentication(_BaseJWTAuthentication):
    """
    Bot 2.0 — bot jarayoni foydalanuvchi NOMIDAN ishlaydigan qisqa token.

    Token faqat `/api/v1/internal/bot/session/` orqali, ichki servis tokeni
    bilan beriladi. Bu yerda uch qo'shimcha darvoza bor:

      1. So'rovda ichki servis tokeni ham bo'lishi shart va manzil loopback —
         sizib chiqqan bot JWT o'zi yolg'iz hech narsa ochmaydi. nginx orqali
         kelgan (ommaviy) so'rov ham loopback'dan ko'rinadi, shuning uchun
         proxy sarlavhalari bo'lsa bot tokeni RAD etiladi: bot backendga
         nginx'siz, to'g'ridan-to'g'ri 127.0.0.1 orqali murojaat qiladi;
      2. faqat ICHKI rol panellari (/api/v1/internal/bot/api/{seller,collector,
         cashier}/) — nginx bu prefiksga tashqaridan 404 beradi; ommaviy
         /api/v1/seller/ ham, admin va boshqa marshrutlar ham bot tokeni
         bilan ochilmaydi;
      3. tokendagi `tg` foydalanuvchining HOZIRGI Telegram ID si bilan mos
         bo'lishi shart — qayta bog'lash (rebind) eski tokenni darhol o'ldiradi.

    Rol va qamrov, xuddi Mini App kabi, har so'rovda BAZADAN hisoblanadi.
    """

    audience = AUDIENCE_BOT
    ALLOWED_PREFIXES = (
        "/api/v1/internal/bot/api/seller/",
        "/api/v1/internal/bot/api/collector/",
        "/api/v1/internal/bot/api/cashier/",
    )
    #: nginx ommaviy /api/ so'rovlariga qo'shadigan sarlavhalar.
    PROXY_HEADERS = ("HTTP_X_FORWARDED_PROTO", "HTTP_X_FORWARDED_FOR", "HTTP_X_REAL_IP")

    def check_request(self, request) -> None:
        from core.internal_auth import InternalServiceAuthentication

        if any(request.META.get(h) for h in self.PROXY_HEADERS):
            raise PermissionDeniedError("Bot tokeni ommaviy manzil orqali qabul qilinmaydi.")
        # Servis tokeni va loopback tekshiruvi — ichki API bilan AYNAN bir xil.
        InternalServiceAuthentication().authenticate(request)
        if not request.path.startswith(self.ALLOWED_PREFIXES):
            raise PermissionDeniedError("Bu bo'lim bot orqali ochilmaydi.")

    def authenticate(self, request):
        result = super().authenticate(request)
        if result is None:
            return None
        user, payload = result
        if not user.is_telegram_linked or str(payload.get("tg")) != str(
            user.telegram_user_id
        ):
            raise AuthenticationError(
                "Telegram bog'lanishi o'zgargan. Botda /start ni qayta bosing."
            )
        return result


def _client_ip(request) -> str | None:
    forwarded = request.META.get("HTTP_X_FORWARDED_FOR", "")
    if forwarded:
        return forwarded.split(",")[0].strip()[:45] or None
    return request.META.get("REMOTE_ADDR")
