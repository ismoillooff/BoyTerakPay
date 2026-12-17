"""Bildirishnoma turlari va holatlari."""

from django.db import models


class NotificationKind(models.TextChoices):
    """
    Bildirishnoma turi.

    Har bir tur Mini App'da o'z belgisiga va CHUQUR HAVOLASIGA ega —
    foydalanuvchi bosganda tegishli ekran ochiladi.
    """

    PAYMENT = "PAYMENT", "To'lov"
    CASH = "CASH", "Naqd to'lov"
    DEBT = "DEBT", "Qarzdorlik"
    CHARGE = "CHARGE", "Kunlik hisoblanma"
    SUPPORT = "SUPPORT", "Murojaat"
    CONTRACT = "CONTRACT", "Shartnoma"
    ACCOUNT = "ACCOUNT", "Hisob"
    SYSTEM = "SYSTEM", "Tizim"


class NotificationChannel(models.TextChoices):
    """
    Yetkazish kanali.

    IN_APP — Mini App bildirishnomalar markazida ko'rinadi.
    TELEGRAM — bot orqali xabar yuboriladi.

    Bitta hodisa ikkala kanalga ham tushishi mumkin, lekin YOZUV BITTA:
    biznes mantiq takrorlanmasligi kerak (54-bo'lim).
    """

    IN_APP = "IN_APP", "Ilova ichida"
    TELEGRAM = "TELEGRAM", "Telegram"


class TelegramDeliveryStatus(models.TextChoices):
    PENDING = "PENDING", "Navbatda"
    PROCESSING = "PROCESSING", "Yuborilmoqda"
    SENT = "SENT", "Yuborildi"
    FAILED = "FAILED", "Yuborilmadi"
    RETRYING = "RETRYING", "Qayta urinish kutilmoqda"
    DEAD = "DEAD", "Qayta urinishlar tugadi"
    SKIPPED = "SKIPPED", "O'tkazib yuborildi"
