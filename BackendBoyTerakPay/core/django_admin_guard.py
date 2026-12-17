"""
`/django-admin/login/` uchun hisob qulfi.

Nima uchun: Django'ning standart admin login'i na throttle, na qulflashga
ega. U nginx orqali ochiq va xuddi shu parollarni tekshiradi — ya'ni
`/api/v1/auth/admin/login/` dagi 5 urinish / 15 daqiqa qulfini aylanib
o'tib, superuser parolini cheksiz terib ko'rishga yo'l ochardi.

Bu o'ram API bilan AYNAN bir xil hisoblagich va qulfni ishlatadi
(`services_admin_auth`), shuning uchun ikki kirish nuqtasidagi urinishlar
bir-biriga qo'shiladi.
"""

from __future__ import annotations

from django.contrib import admin
from django.http import HttpResponse

from apps.audit import services as audit
from apps.audit.constants import AuditAction, AuditOutcome
from apps.users import services_admin_auth as admin_auth
from core.phone import mask_phone


def _masked(identifier: str) -> str:
    return mask_phone(identifier) if identifier.startswith("+") else "***"


def guarded_admin_login(request, extra_context=None):
    if request.method != "POST":
        return admin.site.login(request, extra_context)

    ip, user_agent = admin_auth._client_meta(request)
    identifier = admin_auth.normalize_login_identifier(request.POST.get("username", ""))

    locked_for = admin_auth.login_lock_seconds_left(identifier)
    if locked_for:
        audit.record(
            AuditAction.ADMIN_LOGIN_FAILED,
            outcome=AuditOutcome.FAILURE,
            entity_type="AdminLogin",
            metadata={"login_masked": _masked(identifier), "reason": "locked",
                      "channel": "django_admin", "seconds_left": locked_for},
            ip_address=ip,
            user_agent=user_agent,
        )
        minutes = max(1, (locked_for + 59) // 60)
        return HttpResponse(
            f"Hisob vaqtincha qulflangan. {minutes} daqiqadan so'ng qayta urining.",
            status=429,
            content_type="text/plain; charset=utf-8",
        )

    response = admin.site.login(request, extra_context)

    user = getattr(request, "user", None)
    if user is not None and user.is_authenticated and user.is_staff:
        admin_auth.clear_login_failures(identifier)
        return response

    audit.record(
        AuditAction.ADMIN_LOGIN_FAILED,
        outcome=AuditOutcome.FAILURE,
        entity_type="AdminLogin",
        metadata={"login_masked": _masked(identifier), "reason": "bad_credentials",
                  "channel": "django_admin"},
        ip_address=ip,
        user_agent=user_agent,
    )
    admin_auth.register_login_failure(identifier, ip=ip, user_agent=user_agent)
    return response
