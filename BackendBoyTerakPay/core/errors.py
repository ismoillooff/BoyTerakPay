"""
Yagona API xato konverti.

Har bir xato javobi quyidagi shaklda bo'ladi:

    {"error": {"code": "...", "message": "...", "details": {...},
               "request_id": "..."}}

Xom traceback hech qachon mijozga chiqmaydi.
"""

from __future__ import annotations

import logging

from django.core.exceptions import ValidationError as DjangoValidationError
from django.http import Http404
from rest_framework import exceptions as drf_exceptions
from rest_framework.response import Response
from rest_framework.views import exception_handler as drf_default_handler

from core.context import get_request_id
from core.exceptions import DomainError

logger = logging.getLogger("boyterakpay.errors")

_DRF_CODE_MAP = {
    drf_exceptions.NotAuthenticated: "authentication_required",
    drf_exceptions.AuthenticationFailed: "authentication_failed",
    drf_exceptions.PermissionDenied: "permission_denied",
    drf_exceptions.NotFound: "not_found",
    drf_exceptions.MethodNotAllowed: "method_not_allowed",
    drf_exceptions.Throttled: "rate_limited",
    drf_exceptions.ParseError: "parse_error",
}


def _envelope(code: str, message: str, details: dict | None = None) -> dict:
    return {
        "error": {
            "code": code,
            "message": message,
            "details": details or {},
            "request_id": get_request_id(),
        }
    }


def api_exception_handler(exc, context):
    """DRF uchun markazlashgan xato ishlovchisi."""
    from apps.audit import services as audit

    # View'ning servis tranzaksiyalari allaqachon rollback bo'lgan — rad
    # etilgan urinish auditini javobdan OLDIN yozamiz (403/409 bo'lsa ham).
    audit.flush_denied()

    if isinstance(exc, DomainError):
        # Biznes qoidasi buzilishi — kutilgan holat, stack trace kerak emas.
        logger.info(
            "domain_error",
            extra={"error_code": exc.code, "error_message": exc.message},
        )
        return Response(
            _envelope(exc.code, exc.message, exc.details), status=exc.http_status
        )

    if isinstance(exc, Http404):
        return Response(_envelope("not_found", "So'ralgan obyekt topilmadi."), status=404)

    if isinstance(exc, DjangoValidationError):
        return Response(
            _envelope(
                "validation_error",
                "Kiritilgan ma'lumot noto'g'ri.",
                {"fields": exc.message_dict if hasattr(exc, "message_dict") else {}},
            ),
            status=400,
        )

    if isinstance(exc, drf_exceptions.ValidationError):
        return Response(
            _envelope(
                "validation_error",
                "Kiritilgan ma'lumot noto'g'ri.",
                {"fields": exc.detail},
            ),
            status=400,
        )

    if isinstance(exc, (ValueError, OverflowError)):
        # Masalan `filter(pk="abc")` yoki SQLite INTEGER toshishi. Mijoz
        # kiritishi sabab — 400; texnik matn mijozga chiqmaydi, lekin serverda
        # iz qoladi (haqiqiy dasturiy xatoni yashirmaslik uchun).
        logger.warning("invalid_input_value", exc_info=True)
        return Response(
            _envelope("validation_error", "Kiritilgan qiymat noto'g'ri formatda."),
            status=400,
        )

    response = drf_default_handler(exc, context)
    if response is not None:
        code = next(
            (v for k, v in _DRF_CODE_MAP.items() if isinstance(exc, k)), "error"
        )
        message = getattr(exc, "detail", None)
        return Response(
            _envelope(code, str(message) if message else "Xatolik yuz berdi."),
            status=response.status_code,
        )

    # Kutilmagan xato: to'liq traceback faqat serverda qoladi.
    logger.exception("unhandled_exception")
    return Response(
        _envelope("internal_error", "Ichki xatolik yuz berdi."), status=500
    )
