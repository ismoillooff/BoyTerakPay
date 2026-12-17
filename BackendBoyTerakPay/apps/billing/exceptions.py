"""
Billing domen xatolari.

Muhim tamoyil: stavka topilmasa yoki noaniq bo'lsa — JIM QOLIB nol yoki
sukut qiymat ishlatilmaydi. Har bir bunday holat aniq xato bo'lib chiqadi,
chunki noto'g'ri stavka bilan yaratilgan hisoblanma keyinchalik topish
juda qiyin moliyaviy xatoga aylanadi.
"""

from core.exceptions import ConflictError, DomainError, ValidationError


class RateNotFound(DomainError):
    code = "rate_not_found"
    http_status = 422
    message = "Ushbu sana uchun ijara stavkasi topilmadi."


class AmbiguousRate(ConflictError):
    code = "ambiguous_rate"
    message = "Ushbu sanaga bir nechta stavka to'g'ri keldi — davrlar kesishgan."


class InvalidRate(ValidationError):
    code = "invalid_rate"
    message = "Ijara stavkasi musbat bo'lishi kerak."


class OverlappingRatePeriod(ConflictError):
    code = "overlapping_rate_period"
    message = "Stavka davri mavjud davr bilan kesishadi."


class ChargeAlreadyExists(ConflictError):
    code = "charge_already_exists"
    message = "Bu shartnoma va sana uchun hisoblanma allaqachon mavjud."


class ChargeImmutable(ConflictError):
    code = "charge_immutable"
    message = (
        "Hisoblanma summasi o'zgartirilmaydi. Xato bo'lsa uni bekor qilib, "
        "yangi to'g'rilangan hisoblanma yarating."
    )


class ChargeNotCancellable(ConflictError):
    code = "charge_not_cancellable"
    message = "Bu hisoblanmani bekor qilib bo'lmaydi."


class BillingRunLocked(ConflictError):
    code = "billing_run_locked"
    message = "Hisoblash jarayoni allaqachon ishlamoqda."
