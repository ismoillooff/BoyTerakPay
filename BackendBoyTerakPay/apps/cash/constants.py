"""Naqd zanjiri lug'ati va holat mashinasi."""

from django.db import models


class CashDeclarationStatus(models.TextChoices):
    """
    Naqd e'loni holati.

    F-10 invarianti: sotuvchining «berdim» degani TO'LOV EMAS. Pul faqat
    uni qabul qilgan pattachi tasdiqlagach to'lovga aylanadi.
    """

    WAITING_COLLECTOR_CONFIRMATION = (
        "WAITING_COLLECTOR_CONFIRMATION", "Pattachi tasdig'i kutilmoqda"
    )
    COLLECTOR_CONFIRMED = "COLLECTOR_CONFIRMED", "Pattachi tasdiqladi"
    REJECTED = "REJECTED", "Rad etildi"
    DISPUTED = "DISPUTED", "Nizoli"
    CANCELLED = "CANCELLED", "Sotuvchi bekor qildi"

    @classmethod
    def open_statuses(cls) -> set[str]:
        return {cls.WAITING_COLLECTOR_CONFIRMATION, cls.DISPUTED}

    @classmethod
    def terminal(cls) -> set[str]:
        return {cls.COLLECTOR_CONFIRMED, cls.REJECTED, cls.CANCELLED}


# Ruxsat etilgan o'tishlar. Ixtiyoriy status yangilash TAQIQLANGAN (F-11).
ALLOWED_DECLARATION_TRANSITIONS: dict[str, set[str]] = {
    CashDeclarationStatus.WAITING_COLLECTOR_CONFIRMATION: {
        CashDeclarationStatus.COLLECTOR_CONFIRMED,
        CashDeclarationStatus.REJECTED,
        CashDeclarationStatus.DISPUTED,
        CashDeclarationStatus.CANCELLED,
    },
    # Nizo hal qilinganda admin uni yopadi yoki tasdiqlaydi.
    CashDeclarationStatus.DISPUTED: {
        CashDeclarationStatus.COLLECTOR_CONFIRMED,
        CashDeclarationStatus.REJECTED,
    },
    # Tasdiqlangan e'lon ortga qaytmaydi — to'lov reversal orqali bekor
    # qilinadi, e'lon esa tarixiy yozuv bo'lib qoladi (F-3).
    CashDeclarationStatus.COLLECTOR_CONFIRMED: set(),
    CashDeclarationStatus.REJECTED: set(),
    CashDeclarationStatus.CANCELLED: set(),
}


class CashDeclarationSource(models.TextChoices):
    """Kim boshlagani — javobgarlik zanjiri uchun."""

    SELLER = "SELLER", "Sotuvchi e'lon qildi"
    COLLECTOR = "COLLECTOR", "Pattachi qabul qildi"


class CashRejectionReason(models.TextChoices):
    """Pattachi «olmadim» deganda ko'rsatadigan sabab (20-bo'lim)."""

    NOT_RECEIVED = "NOT_RECEIVED", "Pulni olmadim"
    WRONG_AMOUNT = "WRONG_AMOUNT", "Noto'g'ri summa"
    WRONG_COLLECTOR = "WRONG_COLLECTOR", "Noto'g'ri pattachi"
    OTHER = "OTHER", "Boshqa"
