"""Billing domeni lug'ati."""

from django.db import models


class DailyChargeStatus(models.TextChoices):
    """
    Hisoblanma holati.

    UNPAID / PARTIAL / PAID — bu uchtasi **hosila**: ular to'lov taqsimotidan
    kelib chiqadi va qo'lda o'rnatilmaydi (services.recalculate_status).

    EXEMPT / CANCELLED — bu ikkitasi **aniq biznes qarori**: ular faqat
    vakolatli foydalanuvchi tomonidan, sabab ko'rsatilgan holda qo'yiladi.
    """

    UNPAID = "UNPAID", "To'lanmagan"
    PARTIAL = "PARTIAL", "Qisman to'langan"
    PAID = "PAID", "To'langan"
    EXEMPT = "EXEMPT", "Ozod qilingan"
    CANCELLED = "CANCELLED", "Bekor qilingan"

    @classmethod
    def derived(cls) -> set[str]:
        """To'lovdan hosil bo'ladigan holatlar."""
        return {cls.UNPAID, cls.PARTIAL, cls.PAID}

    @classmethod
    def counts_toward_debt(cls) -> set[str]:
        """
        Qarzga kiradigan holatlar.

        CANCELLED va EXEMPT ataylab CHIQARILGAN: bekor qilingan hisoblanma
        yo'q hisoblanadi, ozod qilingan esa to'lanishi shart emas.
        """
        return {cls.UNPAID, cls.PARTIAL, cls.PAID}

    @classmethod
    def open_statuses(cls) -> set[str]:
        """Hali to'liq yopilmagan hisoblanmalar."""
        return {cls.UNPAID, cls.PARTIAL}


class ChargeSource(models.TextChoices):
    AUTO_DAILY = "AUTO_DAILY", "Avtomatik kunlik"
    ADMIN_MANUAL = "ADMIN_MANUAL", "Qo'lda (admin)"
    IMPORT = "IMPORT", "Import"


class BillingRunStatus(models.TextChoices):
    RUNNING = "RUNNING", "Bajarilmoqda"
    COMPLETED = "COMPLETED", "Tugallandi"
    COMPLETED_WITH_ERRORS = "COMPLETED_WITH_ERRORS", "Xatolar bilan tugallandi"
    FAILED = "FAILED", "Muvaffaqiyatsiz"


class SkipReason(models.TextChoices):
    """Nima uchun hisoblanma yaratilmagani — audit va tekshiruv uchun."""

    ALREADY_EXISTS = "ALREADY_EXISTS", "Allaqachon mavjud"
    OUT_OF_CONTRACT_RANGE = "OUT_OF_CONTRACT_RANGE", "Shartnoma oralig'idan tashqarida"
    CONTRACT_NOT_ACTIVE = "CONTRACT_NOT_ACTIVE", "Shartnoma faol emas"
    BILLING_PAUSED = "BILLING_PAUSED", "Hisoblash to'xtatilgan"
    NON_BILLABLE_DAY = "NON_BILLABLE_DAY", "Hisoblanmaydigan kun"
    MARKET_CLOSED = "MARKET_CLOSED", "Bozor yopiq"


class CalendarExceptionKind(models.TextChoices):
    NO_CHARGE = "NO_CHARGE", "Hisoblanma yo'q"
    MARKET_CLOSED = "MARKET_CLOSED", "Bozor yopiq"
    ALTERNATE_RATE = "ALTERNATE_RATE", "Boshqa stavka"
