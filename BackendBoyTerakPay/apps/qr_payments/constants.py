"""QR to'lov sessiyalari lug'ati."""

from django.db import models


class PaymentSessionStatus(models.TextChoices):
    """
    QR sessiya holati.

    Sessiya BIR MARTALIK: to'langach PAID bo'ladi va boshqa ochilmaydi
    (15-bo'lim, «QR reuse bo'lmasin»).
    """

    PENDING = "PENDING", "To'lov kutilmoqda"
    PAID = "PAID", "To'landi"
    EXPIRED = "EXPIRED", "Muddati tugadi"
    CANCELLED = "CANCELLED", "Bekor qilindi"

    @classmethod
    def open_statuses(cls) -> set[str]:
        return {cls.PENDING}


ALLOWED_SESSION_TRANSITIONS: dict[str, set[str]] = {
    PaymentSessionStatus.PENDING: {
        PaymentSessionStatus.PAID,
        PaymentSessionStatus.EXPIRED,
        PaymentSessionStatus.CANCELLED,
    },
    PaymentSessionStatus.PAID: set(),
    PaymentSessionStatus.EXPIRED: set(),
    PaymentSessionStatus.CANCELLED: set(),
}

# QR ekranda ko'rsatiladigan hisoblagich SHU qiymatdan kelib chiqadi.
# Frontend o'z taymerini yuritmaydi — u `expires_at` ga qaraydi.
DEFAULT_SESSION_TTL_SECONDS = 600
MAX_SESSION_TTL_SECONDS = 1800
