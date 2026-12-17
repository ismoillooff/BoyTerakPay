"""
Provayder adapteri — umumiy interfeys.

CHEGARA QOIDASI (vazifa §2):

  * Yadro (`payments.services`, `payments.allocation`) provayder NOMINI
    bilishi mumkin, lekin provayderga xos imzo/hash/RPC mantiqini BILMAYDI.
  * Adapter esa `DailyCharge`, `PaymentAllocation` yoki `CreditEntry` ni
    bevosita o'zgartirmaydi — u faqat `payments.services` ni chaqiradi.

Shu sabab har bir adapter «protokol tarjimoni»: provayder so'rovini
yadro chaqiruviga va yadro holatini provayder javobiga aylantiradi.
Protokolning bironta ham raqami (xato kodi, state, imzo formulasi) bu
fayldan tashqariga chiqmaydi.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from datetime import date, datetime


@dataclass(frozen=True)
class ProviderIntent:
    """Provayderga yo'naltirish uchun ma'lumot."""

    provider: str
    checkout_url: str
    reference: str


@dataclass(frozen=True)
class ProviderStatus:
    """
    Provayder tomonidagi holat — solishtirish (reconciliation) uchun.

    `found=False` bo'lsa provayderda bunday tranzaksiya yo'q. Bu «to'lov
    bo'lmagan» degani EMAS: chaqiruv o'chirilgan bo'lishi ham mumkin,
    shuning uchun `checked` alohida bayroq.
    """

    provider: str
    checked: bool = False
    found: bool = False
    state: int | None = None
    paid: bool = False
    cancelled: bool = False
    amount_tiyin: int | None = None
    raw: dict = field(default_factory=dict)


@dataclass(frozen=True)
class ProviderCallbackResult:
    """
    Adapterning callback javobi.

    `body` — provayder protokolidagi TAYYOR javob tanasi. View uni
    o'zgartirmasdan qaytaradi; DRF'ning umumiy xato konverti bu yerga
    aralashmaydi, chunki Payme JSON-RPC va Click SHOP API o'z formatini
    talab qiladi (§63).

    `http_status` deyarli har doim 200: Payme 200 dan farqli statusni
    `-32400` deb qabul qiladi, Click esa JSON javobni kutadi.
    """

    body: dict
    http_status: int = 200
    # Kuzatuv yozuvi uchun (PaymentWebhookEvent) — moliyaviy manba emas.
    operation: str = ""
    event_identifier: str = ""
    payment_id: int | None = None
    processing_status: str = ""
    response_code: int = 0
    note: str = ""


def tenant_can_receive_payment(tenant) -> bool:
    """
    Ijarachi to'lovni QABUL QILA oladimi.

    Bu `user.is_access_allowed` dan ATAYLAB kengroq: u faqat ACTIVE ni
    o'tkazadi, ya'ni Telegramga hali ulanmagan (INVITED) ijarachi uchun
    QR orqali to'lash ham imkonsiz bo'lardi. Pul qabul qilishni bloklash
    faqat haqiqiy sabab bilan bo'ladi — bloklangan yoki to'xtatilgan hisob
    (§10: «suspended user emas»).
    """
    from apps.tenants.models import TenantStatus
    from apps.users.constants import UserStatus

    if tenant is None or tenant.status != TenantStatus.ACTIVE:
        return False
    user = getattr(tenant, "user", None)
    if user is None:
        return False
    return user.status not in (UserStatus.SUSPENDED, UserStatus.TERMINATED)


class PaymentProviderAdapter(ABC):
    """Barcha to'lov provayderlari uchun umumiy shartnoma."""

    #: `PaymentProvider` qiymati
    name: str = ""

    # ------------------------------------------------------------ sozlama
    @abstractmethod
    def is_enabled(self) -> bool:
        """ENV'da yoqilgan VA to'liq sozlanganmi."""

    @abstractmethod
    def configuration_errors(self) -> list[str]:
        """
        Yetishmayotgan sozlamalar ro'yxati — Django system check uchun.

        DIQQAT: bu yerda faqat o'zgaruvchi NOMI qaytariladi, QIYMATI
        hech qachon emas (§55).
        """

    @property
    def environment(self) -> str:
        """`test` yoki `production`. Sandbox va production aralashmaydi (§54)."""
        return "test"

    # ------------------------------------------------------------ checkout
    @abstractmethod
    def create_intent(self, *, payment, session=None) -> ProviderIntent:
        """
        Provayder checkout URL'ini yasaydi.

        URL BACKENDDA yasaladi: frontend na merchant sirini, na undan hosil
        bo'lgan imzoni, na base64 payloadni o'zi yig'maydi (§23, §30).
        """

    # ------------------------------------------------------------ callback
    @abstractmethod
    def verify_callback(self, request) -> None:
        """
        Provayder autentifikatsiyasi/imzosi.

        MOLIYAVIY O'ZGARISHDAN OLDIN chaqiriladi. Muvaffaqiyatsiz bo'lsa
        provayder spetsifikatsiyasidagi xatoni ko'taradi va holat
        o'zgarmaydi (§28, §51).
        """

    @abstractmethod
    def handle_callback(self, request, *, operation: str = "") -> ProviderCallbackResult:
        """
        Provayder so'rovini qayta ishlaydi va TAYYOR javob tanasini qaytaradi.

        `operation` — bir nechta endpointi bor provayderlar uchun
        (Click: `prepare` | `complete`). Payme uchun bo'sh: metod RPC
        tanasining ichida keladi.
        """

    # ------------------------------------------------------------ so'rov
    def get_payment_status(self, payment) -> ProviderStatus:
        """
        Provayderdagi holatni so'raydi (reconciliation).

        Sukut bo'yicha «tekshirilmadi» — chiquvchi chaqiruv har bir
        provayderda mavjud emas va u ENV bilan boshqariladi.
        """
        return ProviderStatus(provider=self.name, checked=False)

    def cancel_payment(self, payment, *, reason: str = "") -> bool:
        """
        Provayder tomonida bekor qilishni boshlaydi.

        Sukut bo'yicha `False` — ko'p provayderlarda bekor qilish merchant
        kabinetidan yoki alohida API orqali bajariladi.
        """
        return False

    def reconcile(
        self, *, date_from: date, date_to: date
    ) -> list[ProviderStatus]:
        """Oraliqdagi provayder tranzaksiyalari (solishtirish uchun)."""
        return []

    # ------------------------------------------------------------ yordamchi
    @staticmethod
    def _ms_to_datetime(value) -> datetime | None:
        """Provayder 13 xonali millisekund timestamp'ini datetime'ga."""
        from django.utils import timezone as dj_timezone

        if not value:
            return None
        return dj_timezone.datetime.fromtimestamp(
            int(value) / 1000, tz=dj_timezone.utc
        )

    @staticmethod
    def _datetime_to_ms(value) -> int:
        """datetime'ni 13 xonali millisekundga. Bo'sh bo'lsa 0 (Payme talabi)."""
        if value is None:
            return 0
        return int(value.timestamp() * 1000)
