"""
Mini App'ga Telegram'siz kirish: telefon + parol.

Mini App brauzerda (https://app.boyterak.uz/app/) ochilganda Telegram
initData yo'q — foydalanuvchi telefon raqami va admin o'rnatgan parol bilan
kiradi. Natija Telegram oqimi bilan AYNAN bir xil: `miniapp` auditoriyali
qisqa muddatli token, rol va panellar har safar BAZADAN.

Himoya qatlamlari admin login bilan umumiy:
  - `miniapp_auth` throttling (manzil bo'yicha);
  - hisob bo'yicha qulflash (`services_admin_auth` hisoblagichi — bir telefon
    uchun admin va Mini App urinishlari bitta hisoblagichda, ya'ni ikki
    kirish nuqtasidan navbatma-navbat sinab limitni ikki baravar qilib
    bo'lmaydi);
  - xato xabari bir xil: mavjud raqamlarni sanab topish mumkin emas.
"""

from __future__ import annotations

from django.contrib.auth import authenticate

from apps.audit import services as audit
from apps.audit.constants import AuditAction, AuditOutcome
from apps.roles.selectors import build_access_context
from apps.users import services_admin_auth as lockout
from apps.users.models import User
from core.exceptions import AuthenticationError, PermissionDeniedError
from core.phone import mask_phone

METHOD = "password"


def _masked(identifier: str) -> str:
    return mask_phone(identifier) if identifier.startswith("+") else "***"


def login_with_password(*, login_identifier: str, password: str, request):
    """
    Telefon + parolni tekshiradi va (user, access_context) qaytaradi.

    Admin `login()` kabi ATAYLAB tranzaksiyasiz: rad etish yo'lidagi audit
    yozuvi istisno bilan birga rollback bo'lib ketmasligi kerak.
    """
    ip, user_agent = lockout._client_meta(request)
    phone = lockout.normalize_login_identifier(login_identifier)

    def fail(reason: str, *, user: User | None = None, **extra) -> None:
        audit.record(
            AuditAction.MINI_APP_AUTH_FAILED,
            actor=user,
            outcome=AuditOutcome.FAILURE,
            entity_type="User" if user else "MiniAppLogin",
            entity_id=user.id if user else "",
            metadata={"method": METHOD, "reason": reason,
                      "login_masked": _masked(phone), **extra},
            ip_address=ip,
            user_agent=user_agent,
        )

    locked_for = lockout.login_lock_seconds_left(phone)
    if locked_for:
        fail("locked", seconds_left=locked_for)
        minutes = max(1, (locked_for + 59) // 60)
        raise AuthenticationError(
            f"Juda ko'p noto'g'ri urinish. {minutes} daqiqadan so'ng qayta urining."
        )

    user = authenticate(request, username=phone, password=password) if password else None
    if user is None:
        fail("bad_credentials")
        lockout.register_login_failure(phone, ip=ip, user_agent=user_agent)
        raise AuthenticationError("Telefon raqam yoki parol noto'g'ri.")

    if not user.is_access_allowed:
        fail("inactive", user=user, status=user.status)
        raise PermissionDeniedError(
            "Akkauntingiz vaqtincha bloklangan. Administratorga murojaat qiling."
        )

    context = build_access_context(user)
    if not context.mini_app_panels:
        fail("no_active_role", user=user)
        raise PermissionDeniedError("Sizga hech qanday faol rol biriktirilmagan.")

    lockout.clear_login_failures(phone)
    return user, context, {"ip_address": ip, "user_agent": user_agent}
