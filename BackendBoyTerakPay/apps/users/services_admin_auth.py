"""
Admin web autentifikatsiyasi.

Telegram identifikatsiyasidan ALOHIDA xavfsizlik chegarasi (76-bo'lim):
admin panelga faqat parol bilan olingan `admin` auditoriyali token kiradi.
Mini App tokeni bu yerda ishlamaydi va aksincha.

2FA uchun tayyor: `authenticate_admin()` ikkinchi omilni qo'shish uchun
yagona nuqta — parol tekshiruvidan keyin, token berishdan oldin.
"""

from __future__ import annotations

import logging
from datetime import timedelta

from django.conf import settings
from django.contrib.auth import authenticate
from django.core.cache import cache
from django.db import transaction
from django.utils import timezone

from apps.audit import services as audit
from apps.audit.constants import AuditAction, AuditOutcome
from apps.roles.selectors import build_access_context
from apps.users.models import AdminSession, User
from core.exceptions import AuthenticationError, PermissionDeniedError
from core.phone import PhoneError, mask_phone, normalize_phone
from core.tokens import (
    AUDIENCE_ADMIN,
    TOKEN_TYPE_REFRESH,
    decode_token,
    issue_token,
)

logger = logging.getLogger("boyterakpay.admin_auth")

# Admin panelga kirish uchun kamida bitta boshqaruv roli talab qilinadi.
# Faqat SELLER yoki COLLECTOR bo'lgan foydalanuvchi bu yerga kira olmaydi.
from apps.roles.constants import Role  # noqa: E402

ADMIN_PANEL_ROLES = frozenset({
    Role.OWNER, Role.SUPER_ADMIN, Role.MARKET_ADMIN,
    Role.FINANCE_ADMIN, Role.SECTOR_MANAGER, Role.AUDITOR, Role.CASHIER,
})

# ---------------------------------------------------------------- qulflash
#
# Throttling (`admin_login: 10/min`) faqat MANZIL bo'yicha chelak beradi —
# taqsimlangan IP'lardan sekin brute-force uni aylanib o'tadi. Shu sabab
# ikkinchi qatlam: HISOB bo'yicha qulflash.
#
# Hisoblagich `DatabaseCache` da (Redis yo'q, LocMemCache jarayonlar aro
# bo'lishilmaydi). Kalit — kiritilgan identifikatorning normallashtirilgan
# ko'rinishi: hisob MAVJUD BO'LMASA ham hisoblanadi, aks holda qulflanish
# faktining o'zi mavjud login'larni sanab topishga yo'l ochardi.
LOGIN_MAX_ATTEMPTS = 5
LOGIN_LOCK_SECONDS = 15 * 60
LOGIN_ATTEMPT_WINDOW_SECONDS = 15 * 60


def _attempt_key(identifier: str) -> str:
    return f"admin_login_fail:{identifier}"


def _lock_key(identifier: str) -> str:
    return f"admin_login_lock:{identifier}"


def login_lock_seconds_left(identifier: str) -> int:
    """Qulf tugashiga qolgan soniya (0 — qulflanmagan)."""
    until = cache.get(_lock_key(identifier))
    if not until:
        return 0
    left = int(until - timezone.now().timestamp())
    return max(0, left)


def _register_failure(identifier: str, *, ip, user_agent) -> None:
    attempts = (cache.get(_attempt_key(identifier)) or 0) + 1
    cache.set(_attempt_key(identifier), attempts, LOGIN_ATTEMPT_WINDOW_SECONDS)
    if attempts < LOGIN_MAX_ATTEMPTS:
        return
    cache.set(
        _lock_key(identifier),
        timezone.now().timestamp() + LOGIN_LOCK_SECONDS,
        LOGIN_LOCK_SECONDS,
    )
    cache.delete(_attempt_key(identifier))
    audit.record(
        AuditAction.ADMIN_LOGIN_LOCKED,
        outcome=AuditOutcome.FAILURE,
        entity_type="AdminLogin",
        metadata={
            "login_masked": mask_phone(identifier) if identifier.startswith("+") else "***",
            "attempts": attempts,
            "lock_seconds": LOGIN_LOCK_SECONDS,
        },
        ip_address=ip,
        user_agent=user_agent,
    )


def _clear_failures(identifier: str) -> None:
    cache.delete(_attempt_key(identifier))
    cache.delete(_lock_key(identifier))


def register_login_failure(identifier: str, *, ip, user_agent) -> None:
    """Tashqi kirish nuqtalari (masalan /django-admin/) uchun ochiq nom."""
    _register_failure(identifier, ip=ip, user_agent=user_agent)


def clear_login_failures(identifier: str) -> None:
    _clear_failures(identifier)


def normalize_login_identifier(raw: str) -> str:
    try:
        return normalize_phone(raw)
    except PhoneError:
        return (raw or "").strip()


def _client_meta(request) -> tuple[str | None, str]:
    forwarded = request.META.get("HTTP_X_FORWARDED_FOR", "")
    ip = (forwarded.split(",")[0].strip() if forwarded
          else request.META.get("REMOTE_ADDR"))
    return (ip or None), request.META.get("HTTP_USER_AGENT", "")[:300]


def login(*, login_identifier: str, password: str, request) -> dict:
    """
    Parol bilan kirish.

    Xato xabari ataylab BIR XIL: «login yoki parol noto'g'ri». Aks holda
    mavjud login'larni raqamlab topish mumkin bo'lardi.

    DIQQAT — bu funksiya ATAYLAB `@transaction.atomic` bilan o'ralmagan.
    Rad etish yo'llari istisno ko'taradi; agar ular tranzaksiya ichida
    bo'lganida, muvaffaqiyatsiz kirish haqidagi audit yozuvi ham rollback
    bo'lib ketardi. Ya'ni brute-force hujumini aniqlaydigan YAGONA iz aynan
    hujum paytida yo'qolardi. Yozuv amallari quyida, `_start_session()`
    ichida, alohida tranzaksiyada bajariladi.
    """
    ip, user_agent = _client_meta(request)

    phone = normalize_login_identifier(login_identifier)

    locked_for = login_lock_seconds_left(phone)
    if locked_for:
        audit.record(
            AuditAction.ADMIN_LOGIN_FAILED,
            outcome=AuditOutcome.FAILURE,
            entity_type="AdminLogin",
            metadata={"login_masked": mask_phone(phone) if phone.startswith("+") else "***",
                      "reason": "locked", "seconds_left": locked_for},
            ip_address=ip,
            user_agent=user_agent,
        )
        minutes = max(1, (locked_for + 59) // 60)
        raise AuthenticationError(
            f"Hisob vaqtincha qulflangan. {minutes} daqiqadan so'ng qayta urining."
        )

    user = authenticate(request, username=phone, password=password)

    if user is None:
        audit.record(
            AuditAction.ADMIN_LOGIN_FAILED,
            outcome=AuditOutcome.FAILURE,
            entity_type="AdminLogin",
            metadata={"login_masked": mask_phone(phone) if phone.startswith("+") else "***",
                      "reason": "bad_credentials"},
            ip_address=ip,
            user_agent=user_agent,
        )
        _register_failure(phone, ip=ip, user_agent=user_agent)
        raise AuthenticationError("Login yoki parol noto'g'ri.")

    if not user.is_access_allowed:
        audit.record(
            AuditAction.ADMIN_LOGIN_FAILED,
            actor=user,
            outcome=AuditOutcome.FAILURE,
            entity_type="User",
            entity_id=user.id,
            metadata={"reason": "inactive", "status": user.status},
            ip_address=ip,
            user_agent=user_agent,
        )
        raise PermissionDeniedError("Akkauntingiz faol emas.")

    context = build_access_context(user)
    if not (context.roles & ADMIN_PANEL_ROLES) and not user.is_superuser:
        audit.record(
            AuditAction.ADMIN_LOGIN_FAILED,
            actor=user,
            outcome=AuditOutcome.FAILURE,
            entity_type="User",
            entity_id=user.id,
            metadata={"reason": "no_admin_role", "roles": sorted(context.roles)},
            ip_address=ip,
            user_agent=user_agent,
        )
        raise PermissionDeniedError("Sizda boshqaruv paneliga kirish huquqi yo'q.")

    _clear_failures(phone)
    tokens = _start_session(user, context, ip=ip, user_agent=user_agent)
    return {**tokens, "user": user, "context": context}


@transaction.atomic
def _start_session(user: User, context, *, ip, user_agent) -> dict:
    """Muvaffaqiyatli kirishdan keyingi yozuv amallari — bitta tranzaksiyada."""
    tokens = _issue_session(user, ip=ip, user_agent=user_agent)

    user.last_login = timezone.now()
    user.save(update_fields=["last_login"])

    audit.record(
        AuditAction.ADMIN_LOGIN_OK,
        actor=user,
        entity_type="User",
        entity_id=user.id,
        metadata={"roles": sorted(context.roles)},
        ip_address=ip,
        user_agent=user_agent,
    )
    return tokens


def issue_access_for_session(*, user_id: int, session_jti: str) -> str:
    """
    Admin access tokeni — `sid` orqali AdminSession'ga bog'langan.

    Nima uchun: sessiya bekor qilinganda (majburiy chiqarish, bloklash, rol
    olib tashlash) faqat refresh emas, qo'ldagi access token ham DARHOL
    o'lishi kerak. `AdminJWTAuthentication` har so'rovda `sid` bo'yicha
    sessiya faolligini tekshiradi.
    """
    return issue_token(
        user_id=user_id,
        audience=AUDIENCE_ADMIN,
        ttl_seconds=settings.JWT_ADMIN_ACCESS_TTL_SECONDS,
        extra_claims={"sid": session_jti},
    )


def is_session_active(*, session_jti: str, user_id: int) -> bool:
    return AdminSession.objects.filter(
        jti=session_jti,
        user_id=user_id,
        revoked_at__isnull=True,
        expires_at__gt=timezone.now(),
    ).exists()


def issue_session_tokens(user: User) -> dict:
    """Parolsiz sessiya + tokenlar. HTTP orqali ochilmaydi — faqat testlar va ichki kod uchun."""
    return _issue_session(user, ip=None, user_agent="internal")


def _issue_session(user: User, *, ip, user_agent) -> dict:
    refresh_ttl = settings.JWT_ADMIN_REFRESH_TTL_SECONDS
    access_ttl = settings.JWT_ADMIN_ACCESS_TTL_SECONDS

    refresh = issue_token(
        user_id=user.id, audience=AUDIENCE_ADMIN,
        ttl_seconds=refresh_ttl, token_type=TOKEN_TYPE_REFRESH,
    )
    payload = decode_token(refresh, audience=AUDIENCE_ADMIN, token_type=TOKEN_TYPE_REFRESH)

    AdminSession.objects.create(
        user=user,
        jti=payload["jti"],
        expires_at=timezone.now() + timedelta(seconds=refresh_ttl),
        ip_address=ip,
        user_agent=user_agent,
    )
    access = issue_access_for_session(user_id=user.id, session_jti=payload["jti"])
    return {
        "access_token": access,
        "refresh_token": refresh,
        "expires_in": access_ttl,
        "refresh_expires_in": refresh_ttl,
    }


@transaction.atomic
def refresh_session(*, refresh_token: str, request) -> dict:
    """
    Refresh token bilan yangi access token.

    Sessiya bazadan tekshiriladi — bekor qilingan sessiya bilan yangi token
    olib bo'lmaydi, hatto token imzosi to'g'ri bo'lsa ham.
    """
    ip, user_agent = _client_meta(request)
    payload = decode_token(
        refresh_token, audience=AUDIENCE_ADMIN, token_type=TOKEN_TYPE_REFRESH
    )

    session = AdminSession.objects.select_for_update().filter(
        jti=payload["jti"]
    ).first()
    if session is None or not session.is_active:
        raise AuthenticationError("Sessiya bekor qilingan. Qaytadan kiring.")

    user = User.objects.filter(pk=int(payload["sub"])).first()
    if user is None or not user.is_access_allowed:
        raise PermissionDeniedError("Akkauntingiz faol emas.")

    context = build_access_context(user)
    if not (context.roles & ADMIN_PANEL_ROLES) and not user.is_superuser:
        raise PermissionDeniedError("Sizda boshqaruv paneliga kirish huquqi yo'q.")

    session.last_used_at = timezone.now()
    session.save(update_fields=["last_used_at", "updated_at"])

    access = issue_access_for_session(user_id=user.id, session_jti=session.jti)
    audit.record(
        AuditAction.ADMIN_SESSION_REFRESHED,
        actor=user,
        entity_type="AdminSession",
        entity_id=session.id,
        ip_address=ip,
        user_agent=user_agent,
    )
    return {
        "access_token": access,
        "expires_in": settings.JWT_ADMIN_ACCESS_TTL_SECONDS,
        "user": user,
        "context": context,
    }


@transaction.atomic
def logout(*, refresh_token: str, actor, request) -> None:
    """Sessiyani bekor qiladi. Token imzosi yaroqsiz bo'lsa ham jim o'tadi."""
    ip, user_agent = _client_meta(request)
    try:
        payload = decode_token(
            refresh_token, audience=AUDIENCE_ADMIN, token_type=TOKEN_TYPE_REFRESH
        )
    except AuthenticationError:
        return  # chiqish har doim muvaffaqiyatli ko'rinadi

    session = AdminSession.objects.filter(jti=payload["jti"]).first()
    if session is None or session.revoked_at is not None:
        return

    session.revoked_at = timezone.now()
    session.save(update_fields=["revoked_at", "updated_at"])
    audit.record(
        AuditAction.ADMIN_LOGOUT,
        actor=actor,
        entity_type="AdminSession",
        entity_id=session.id,
        ip_address=ip,
        user_agent=user_agent,
    )


@transaction.atomic
def revoke_all_sessions(*, user: User, performed_by) -> int:
    """Foydalanuvchining barcha sessiyalarini yopadi (bloklashda chaqiriladi)."""
    now = timezone.now()
    count = AdminSession.objects.filter(
        user=user, revoked_at__isnull=True, expires_at__gt=now
    ).update(revoked_at=now)
    if count:
        audit.record(
            AuditAction.ADMIN_SESSION_REVOKED,
            actor=performed_by,
            entity_type="User",
            entity_id=user.id,
            metadata={"revoked_sessions": count},
        )
    return count
