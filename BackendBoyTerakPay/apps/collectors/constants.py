"""Pattachi operatsion lug'ati."""

from django.db import models


class VisitResult(models.TextChoices):
    """
    Savdo joyiga tashrif natijasi — OPERATSION holat.

    MUHIM AJRATISH (25-bo'lim): bu MOLIYAVIY holat EMAS. `DailyCharge.status`
    pulning holatini bildiradi va faqat to'lovdan hosil bo'ladi; bu yerdagi
    holat esa «pattachi borganda nima ko'rdi» degan savolga javob beradi.
    Ikkisini aralashtirish — pattachi tugma bosib qarzni «to'langan» qilib
    qo'yishi demakdir.
    """

    PAID = "PAID", "To'ladi"
    UNPAID = "UNPAID", "To'lamadi"
    SELLER_ABSENT = "SELLER_ABSENT", "Sotuvchi yo'q"
    SHOP_CLOSED = "SHOP_CLOSED", "Savdo joyi yopiq"
    REFUSED_TO_PAY = "REFUSED_TO_PAY", "To'lashdan bosh tortdi"
    ISSUE_REPORTED = "ISSUE_REPORTED", "Muammo bildirildi"
    SKIPPED = "SKIPPED", "O'tkazib yuborildi"


class IssueCategory(models.TextChoices):
    """Pattachi bildiradigan muammo turlari (26-bo'lim)."""

    SHOP_CLOSED = "SHOP_CLOSED", "Savdo joyi yopiq"
    SELLER_ABSENT = "SELLER_ABSENT", "Sotuvchi yo'q"
    REFUSED_TO_PAY = "REFUSED_TO_PAY", "To'lashdan bosh tortdi"
    SELLER_CHANGED = "SELLER_CHANGED", "Sotuvchi almashtirilgan"
    WRONG_PHONE = "WRONG_PHONE", "Telefon noto'g'ri"
    WRONG_RATE = "WRONG_RATE", "Tarif noto'g'ri"
    WRONG_SHOP_DATA = "WRONG_SHOP_DATA", "Savdo joyi ma'lumoti noto'g'ri"
    PAYMENT_PROBLEM = "PAYMENT_PROBLEM", "To'lov muammosi"
    QR_NOT_WORKING = "QR_NOT_WORKING", "QR ishlamadi"
    OTHER = "OTHER", "Boshqa"


class IssueStatus(models.TextChoices):
    OPEN = "OPEN", "Ochiq"
    IN_REVIEW = "IN_REVIEW", "Ko'rib chiqilmoqda"
    RESOLVED = "RESOLVED", "Hal qilindi"
    CLOSED = "CLOSED", "Yopildi"

    @classmethod
    def open_statuses(cls) -> set[str]:
        return {cls.OPEN, cls.IN_REVIEW}


ALLOWED_ISSUE_TRANSITIONS: dict[str, set[str]] = {
    IssueStatus.OPEN: {IssueStatus.IN_REVIEW, IssueStatus.RESOLVED, IssueStatus.CLOSED},
    IssueStatus.IN_REVIEW: {IssueStatus.RESOLVED, IssueStatus.CLOSED},
    IssueStatus.RESOLVED: {IssueStatus.CLOSED, IssueStatus.IN_REVIEW},
    IssueStatus.CLOSED: set(),
}
