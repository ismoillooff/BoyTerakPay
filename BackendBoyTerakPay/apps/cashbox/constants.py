"""Kassa lug'ati va topshiriq holat mashinasi."""

from django.db import models


class HandoverStatus(models.TextChoices):
    """
    Kassaga topshirish holati.

    Pattachining qo'lidagi naqd FAQAT kassir tasdiqlagach kamayadi (35-bo'lim).
    PENDING holatdagi topshiriq pulni «yo'q» qilmaydi — u hali yo'lda.
    """

    PENDING = "PENDING", "Kassir tasdig'i kutilmoqda"
    CONFIRMED = "CONFIRMED", "Tasdiqlandi"
    DISPUTED = "DISPUTED", "Nizoli"
    CANCELLED = "CANCELLED", "Bekor qilindi"

    @classmethod
    def open_statuses(cls) -> set[str]:
        return {cls.PENDING, cls.DISPUTED}

    @classmethod
    def reduces_collector_balance(cls) -> set[str]:
        """Pattachi qoldig'ini kamaytiradigan holatlar — FAQAT tasdiqlangan."""
        return {cls.CONFIRMED}


ALLOWED_HANDOVER_TRANSITIONS: dict[str, set[str]] = {
    HandoverStatus.PENDING: {
        HandoverStatus.CONFIRMED,
        HandoverStatus.DISPUTED,
        HandoverStatus.CANCELLED,
    },
    # Nizoni faqat admin yopadi.
    HandoverStatus.DISPUTED: {HandoverStatus.CONFIRMED, HandoverStatus.CANCELLED},
    # Tasdiqlangan topshiriq o'zgarmaydi va O'CHIRILMAYDI (F-3).
    HandoverStatus.CONFIRMED: set(),
    HandoverStatus.CANCELLED: set(),
}


class CashboxEntryType(models.TextChoices):
    """
    Kassa jurnali yozuvi turi.

    `amount_tiyin` BELGILI: kirim musbat, chiqim manfiy. Kassa qoldig'i
    saqlanmaydi — u jurnal yig'indisi (F-4 tamoyilining kassaga qo'llanishi).
    """

    HANDOVER = "HANDOVER", "Pattachidan topshiriq"
    DEPOSIT = "DEPOSIT", "Bankka topshirish"
    ADJUSTMENT = "ADJUSTMENT", "Tuzatish"
    REVERSAL = "REVERSAL", "Teskari yozuv"
