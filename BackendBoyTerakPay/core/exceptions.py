"""
Domen xatolari.

Servis qatlami HTTP haqida hech narsa bilmaydi — u faqat domen xatosini
ko'taradi, core/errors.py esa uni yagona API konvertiga aylantiradi.
"""

from __future__ import annotations


class DomainError(Exception):
    """Barcha biznes qoidasi buzilishlarining ildizi."""

    code = "domain_error"
    http_status = 400
    message = "So'rovni bajarib bo'lmadi."

    def __init__(self, message: str | None = None, *, details: dict | None = None):
        self.message = message or self.message
        self.details = details or {}
        super().__init__(self.message)


class ValidationError(DomainError):
    code = "validation_error"
    http_status = 400
    message = "Kiritilgan ma'lumot noto'g'ri."


class NotFoundError(DomainError):
    code = "not_found"
    http_status = 404
    message = "So'ralgan obyekt topilmadi."


class PermissionDeniedError(DomainError):
    code = "permission_denied"
    http_status = 403
    message = "Bu amal uchun ruxsat yo'q."


class AuthenticationError(DomainError):
    code = "authentication_failed"
    http_status = 401
    message = "Autentifikatsiya amalga oshmadi."


class ConflictError(DomainError):
    code = "conflict"
    http_status = 409
    message = "Amal joriy holat bilan ziddiyatda."


class InvalidStateTransition(ConflictError):
    """
    Holat mashinasi taqiqlagan o'tish (masalan PAID -> PENDING).

    Moliyaviy yozuvlar statusini "shunchaki yangilash" taqiqlangan;
    har bir o'tish shu xato orqali nazorat qilinadi.
    """

    code = "invalid_state_transition"
    message = "Bu holat o'tishi ruxsat etilmagan."


class RateLimitError(DomainError):
    code = "rate_limited"
    http_status = 429
    message = "So'rovlar juda tez-tez yuborilmoqda."
