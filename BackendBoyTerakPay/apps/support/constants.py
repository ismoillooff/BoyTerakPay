"""Murojaat turlari va holat mashinasi."""

from django.db import models


class TicketCategory(models.TextChoices):
    PAYMENT = "PAYMENT", "To'lov bo'yicha"
    DEBT = "DEBT", "Qarzdorlik bo'yicha"
    MARKET_PLACE = "MARKET_PLACE", "Savdo joyi bo'yicha"
    CONTRACT = "CONTRACT", "Shartnoma bo'yicha"
    COLLECTOR = "COLLECTOR", "Pattachi bo'yicha"
    TECHNICAL = "TECHNICAL", "Texnik muammo"
    SUGGESTION = "SUGGESTION", "Taklif"
    OTHER = "OTHER", "Boshqa"


class TicketStatus(models.TextChoices):
    SUBMITTED = "SUBMITTED", "Yuborildi"
    IN_REVIEW = "IN_REVIEW", "Ko'rib chiqilmoqda"
    ANSWERED = "ANSWERED", "Javob berildi"
    CLOSED = "CLOSED", "Yopilgan"

    @classmethod
    def open_statuses(cls) -> set[str]:
        """Xabar qo'shish mumkin bo'lgan holatlar."""
        return {cls.SUBMITTED, cls.IN_REVIEW, cls.ANSWERED}


# Ruxsat etilgan o'tishlar. Ixtiyoriy holat yangilash TAQIQLANGAN —
# har bir o'tish shu jadvaldan o'tadi (57-bo'lim).
ALLOWED_TRANSITIONS: dict[str, set[str]] = {
    TicketStatus.SUBMITTED: {TicketStatus.IN_REVIEW, TicketStatus.ANSWERED,
                             TicketStatus.CLOSED},
    TicketStatus.IN_REVIEW: {TicketStatus.ANSWERED, TicketStatus.CLOSED},
    TicketStatus.ANSWERED: {TicketStatus.IN_REVIEW, TicketStatus.CLOSED},
    TicketStatus.CLOSED: set(),  # yopilgan murojaat qayta ochilmaydi
}


class MessageAuthorRole(models.TextChoices):
    SELLER = "SELLER", "Sotuvchi"
    STAFF = "STAFF", "Xodim"
    SYSTEM = "SYSTEM", "Tizim"


class TicketPriority(models.TextChoices):
    """Operator navbatida saralash uchun. Sotuvchi o'zi belgilamaydi — admin qo'yadi."""

    LOW = "LOW", "Past"
    NORMAL = "NORMAL", "Oddiy"
    HIGH = "HIGH", "Yuqori"
    URGENT = "URGENT", "Shoshilinch"
