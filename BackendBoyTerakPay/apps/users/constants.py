"""Foydalanuvchi va Telegram bog'lanish holatlari."""

from django.db import models


class UserStatus(models.TextChoices):
    """
    Kirish huquqi hayot sikli.

    Ataylab Telegram bog'lanish holatidan AJRATILGAN: aks holda «bloklangan,
    lekin Telegramga ulangan» kabi mutlaqo real holatni ifodalab bo'lmaydi.
    Telegram tomoni TelegramLinkStatus bilan boshqariladi.
    """

    INVITED = "INVITED", "Taklif qilingan"        # admin yaratdi, hali ulanmagan
    ACTIVE = "ACTIVE", "Faol"
    SUSPENDED = "SUSPENDED", "Vaqtincha bloklangan"
    TERMINATED = "TERMINATED", "To'xtatilgan"

    @classmethod
    def access_allowed(cls) -> set[str]:
        """API va Mini App'ga kirishga ruxsat beruvchi holatlar."""
        return {cls.ACTIVE}

    @classmethod
    def link_allowed(cls) -> set[str]:
        """
        Telegram bog'lashga ruxsat beruvchi holatlar.

        INVITED ataylab KIRITILGAN: admin yaratgan hisob aynan shu holatda
        turadi va uni faollashtirishning yagona yo'li — Telegramni bog'lash.
        Bloklangan (SUSPENDED) va to'xtatilgan (TERMINATED) hisoblar esa
        bog'lanmaydi (66-bo'lim).
        """
        return {cls.INVITED, cls.ACTIVE}


class TelegramLinkStatus(models.TextChoices):
    UNLINKED = "UNLINKED", "Ulanmagan"
    LINKED = "LINKED", "Ulangan"
    REVOKED = "REVOKED", "Uzilgan"


class TelegramLinkEventType(models.TextChoices):
    LINKED = "LINKED", "Ulandi"
    UNLINKED_BY_ADMIN = "UNLINKED_BY_ADMIN", "Admin uzdi"
    REBIND_BLOCKED = "REBIND_BLOCKED", "Qayta ulanishga urinish bloklandi"
