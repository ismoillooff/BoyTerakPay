"""
Bot jarayoni uchun ichki servis autentifikatsiyasi.

Bot alohida process bo'lgani uchun u backendga HTTP orqali murojaat qiladi.
Bu marshrutlar foydalanuvchi tokeni bilan emas, servis tokeni bilan himoyalanadi
va faqat loopback manzillardan qabul qilinadi.
"""

from __future__ import annotations

import hmac
import ipaddress

from django.conf import settings
from rest_framework.authentication import BaseAuthentication
from rest_framework.permissions import BasePermission

from core.exceptions import AuthenticationError, PermissionDeniedError

HEADER = "HTTP_X_INTERNAL_TOKEN"
_ALLOWED_NETWORKS = (
    ipaddress.ip_network("127.0.0.0/8"),
    ipaddress.ip_network("::1/128"),
)


class InternalServiceAuthentication(BaseAuthentication):
    def authenticate(self, request):
        provided = request.META.get(HEADER, "")
        expected = settings.BOT_INTERNAL_API_TOKEN

        if not expected:
            raise AuthenticationError("Ichki API sozlanmagan.")
        if not provided:
            raise AuthenticationError("Ichki servis tokeni yo'q.")
        # Vaqt bo'yicha hujumdan himoya uchun doimiy vaqtli taqqoslash.
        if not hmac.compare_digest(provided, expected):
            raise AuthenticationError("Ichki servis tokeni noto'g'ri.")

        _assert_loopback(request)
        request.access = None
        from core.context import CHANNEL_TELEGRAM_BOT, set_channel

        set_channel(CHANNEL_TELEGRAM_BOT)
        return (None, None)


class IsInternalService(BasePermission):
    def has_permission(self, request, view) -> bool:
        return request.META.get(HEADER, "") != ""


def _assert_loopback(request) -> None:
    remote = request.META.get("REMOTE_ADDR") or ""
    try:
        address = ipaddress.ip_address(remote)
    except ValueError:
        raise PermissionDeniedError("Ichki API tashqi manzildan chaqirildi.") from None
    if not any(address in network for network in _ALLOWED_NETWORKS):
        raise PermissionDeniedError("Ichki API tashqi manzildan chaqirildi.")
