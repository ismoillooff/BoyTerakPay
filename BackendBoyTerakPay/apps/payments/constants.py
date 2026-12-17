"""To'lov domeni lug'ati."""

from django.db import models


class PaymentMethod(models.TextChoices):
    """
    To'lov usuli.

    ONLINE va CASH ataylab ajratilgan: ular BOSHQA tasdiqlash zanjiriga ega.
    ONLINE ni faqat provayder tasdiqlaydi (F-9), CASH ni esa faqat pulni
    qabul qilgan odam (F-10).
    """

    CASH = "CASH", "Naqd"
    ONLINE = "ONLINE", "Online"


class PaymentStatus(models.TextChoices):
    """
    To'lov holati.

    O'tishlar `ALLOWED_PAYMENT_TRANSITIONS` bilan cheklangan (F-11) —
    `payment.status = "CONFIRMED"` deb to'g'ridan-to'g'ri yozish taqiqlangan.
    """

    PENDING = "PENDING", "Kutilmoqda"
    CONFIRMED = "CONFIRMED", "Tasdiqlangan"
    FAILED = "FAILED", "Muvaffaqiyatsiz"
    REVERSED = "REVERSED", "Bekor qilingan"

    @classmethod
    def counts_as_paid(cls) -> set[str]:
        """Qarzni kamaytiradigan holatlar. FAQAT tasdiqlangan to'lov."""
        return {cls.CONFIRMED}

    @classmethod
    def terminal(cls) -> set[str]:
        return {cls.FAILED, cls.REVERSED}


ALLOWED_PAYMENT_TRANSITIONS: dict[str, set[str]] = {
    PaymentStatus.PENDING: {
        PaymentStatus.CONFIRMED,
        PaymentStatus.FAILED,
    },
    # Tasdiqlangan to'lov O'CHIRILMAYDI — faqat teskari yozuv bilan
    # qaytariladi (F-3).
    PaymentStatus.CONFIRMED: {PaymentStatus.REVERSED},
    PaymentStatus.FAILED: set(),
    PaymentStatus.REVERSED: set(),
}


class PaymentSource(models.TextChoices):
    """To'lov qayerdan kelib chiqqani — F-2 invarianti («kelib chiqishi ma'lum»)."""

    COLLECTOR_CASH = "COLLECTOR_CASH", "Pattachi naqd qabul qildi"
    SELLER_DECLARED_CASH = "SELLER_DECLARED_CASH", "Sotuvchi naqd e'lon qildi"
    QR_SESSION = "QR_SESSION", "QR sessiya"
    SELLER_ONLINE = "SELLER_ONLINE", "Sotuvchi online to'lovi"
    ADMIN_MANUAL = "ADMIN_MANUAL", "Admin qo'lda kiritdi"


class PaymentProvider(models.TextChoices):
    CLICK = "CLICK", "Click"
    PAYME = "PAYME", "Payme"
    MOCK = "MOCK", "Test provayderi"


class ProviderTransactionStatus(models.TextChoices):
    CREATED = "CREATED", "Yaratildi"
    SUCCEEDED = "SUCCEEDED", "Muvaffaqiyatli"
    FAILED = "FAILED", "Muvaffaqiyatsiz"
    CANCELLED = "CANCELLED", "Bekor qilindi"


class CreditEntryKind(models.TextChoices):
    """
    Avans jurnali yozuvi turi.

    Avans SALDO sifatida saqlanmaydi — u JURNAL bo'lib, qoldiq
    Σ(amount_tiyin) sifatida hisoblanadi (F-4 tamoyilining avansga
    qo'llanishi). Shu sabab `amount_tiyin` BELGILI: kirim musbat,
    ishlatilishi manfiy.
    """

    OVERPAYMENT = "OVERPAYMENT", "Ortiqcha to'lov"
    APPLIED = "APPLIED", "Qarzga qo'llanildi"
    REVERSAL = "REVERSAL", "Qaytarish"
    ADJUSTMENT = "ADJUSTMENT", "Tuzatish"


class WebhookProcessingStatus(models.TextChoices):
    """
    Provayder callback'i qanday tugagani (§35).

    ACCEPTED va DUPLICATE ajratilgan: takroriy yetkazish XATO EMAS, u
    normal holat (F-8). Ularni bir xil belgilash monitoringda soxta
    signal berardi.
    """

    ACCEPTED = "ACCEPTED", "Qabul qilindi"
    DUPLICATE = "DUPLICATE", "Takroriy yetkazish"
    REJECTED = "REJECTED", "Rad etildi"
    FAILED = "FAILED", "Xatolik"


class ProviderEnvironment(models.TextChoices):
    """Provayder muhiti. Sandbox va production ARALASHTIRILMAYDI (§54)."""

    TEST = "test", "Test (sandbox)"
    PRODUCTION = "production", "Production"


# Online to'lovga ruxsat berilgan provayderlar. CASH bu ro'yxatda YO'Q —
# u butunlay boshqa tasdiqlash zanjiriga ega (F-10).
ONLINE_PROVIDERS = (PaymentProvider.PAYME, PaymentProvider.CLICK, PaymentProvider.MOCK)
