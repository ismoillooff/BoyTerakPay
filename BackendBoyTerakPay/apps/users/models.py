"""
Foydalanuvchi — AUTENTIFIKATSIYA obyekti.

User != Tenant != MarketPlace. User «kim kirmoqda» degan savolga javob beradi;
biznes mavqei RoleAssignment orqali, savdo munosabati esa Tenant/RentalContract
orqali ifodalanadi.

Telegram identifikatori sifatida FAQAT telegram_user_id ishlatiladi.
telegram_username o'zgaruvchan va boshqa odam tomonidan egallab olinishi mumkin,
shuning uchun u hech qachon identity sifatida qabul qilinmaydi.
"""

from __future__ import annotations

from django.contrib.auth.models import AbstractBaseUser, BaseUserManager, PermissionsMixin
from django.db import models
from django.utils import timezone

from apps.users.constants import TelegramLinkEventType, TelegramLinkStatus, UserStatus
from core.models import BaseModel
from core.phone import normalize_phone


class UserManager(BaseUserManager):
    """Telefon raqami identifikator bo'lgan menejer."""

    use_in_migrations = True

    def create_user(self, phone: str, full_name: str, password: str | None = None, **extra):
        if not phone:
            raise ValueError("Telefon raqami majburiy")
        user = self.model(
            phone_normalized=normalize_phone(phone),
            full_name=full_name.strip(),
            **extra,
        )
        # Sotuvchi/pattachi parolsiz yaratiladi — ular faqat Telegram orqali kiradi.
        if password:
            user.set_password(password)
        else:
            user.set_unusable_password()
        user.full_clean(exclude=["password"])
        user.save(using=self._db)
        return user

    def create_superuser(self, phone: str, full_name: str, password: str, **extra):
        extra.setdefault("is_staff", True)
        extra.setdefault("is_superuser", True)
        extra.setdefault("status", UserStatus.ACTIVE)
        if not extra["is_staff"] or not extra["is_superuser"]:
            raise ValueError("Superuser is_staff va is_superuser bo'lishi shart")
        return self.create_user(phone, full_name, password, **extra)


class User(AbstractBaseUser, PermissionsMixin, BaseModel):
    full_name = models.CharField(max_length=200)

    # Identity: E.164 kanonik ko'rinish. Yagona — bir raqam bir shaxsga tegishli.
    phone_normalized = models.CharField(
        max_length=20, unique=True, db_index=True, verbose_name="Telefon (E.164)"
    )
    email = models.EmailField(blank=True)

    status = models.CharField(
        max_length=16,
        choices=UserStatus.choices,
        default=UserStatus.INVITED,
        db_index=True,
    )

    # ---- Telegram bog'lanishi (joriy holat; tarix TelegramLinkEvent'da) ----
    telegram_user_id = models.BigIntegerField(
        null=True, blank=True, unique=True, db_index=True
    )
    telegram_username = models.CharField(max_length=64, blank=True)
    telegram_first_name = models.CharField(max_length=128, blank=True)
    telegram_last_name = models.CharField(max_length=128, blank=True)
    telegram_linked_at = models.DateTimeField(null=True, blank=True)
    telegram_link_status = models.CharField(
        max_length=16,
        choices=TelegramLinkStatus.choices,
        default=TelegramLinkStatus.UNLINKED,
        db_index=True,
    )

    notes = models.TextField(blank=True)

    # Django admin uchun
    is_staff = models.BooleanField(default=False)

    objects = UserManager()

    USERNAME_FIELD = "phone_normalized"
    REQUIRED_FIELDS = ["full_name"]

    class Meta:
        db_table = "users_user"
        verbose_name = "Foydalanuvchi"
        verbose_name_plural = "Foydalanuvchilar"
        ordering = ("full_name",)
        constraints = [
            # Ulangan foydalanuvchida telegram_user_id majburiy; ulanmaganda yo'q.
            models.CheckConstraint(
                condition=(
                    models.Q(telegram_link_status="LINKED", telegram_user_id__isnull=False)
                    | ~models.Q(telegram_link_status="LINKED")
                ),
                name="ck_user_linked_requires_telegram_id",
            ),
        ]
        indexes = [
            models.Index(fields=["status", "telegram_link_status"]),
            models.Index(fields=["full_name"]),
        ]

    def __str__(self) -> str:
        return f"{self.full_name}"

    # ------------------------------------------------------------------ holat
    @property
    def is_access_allowed(self) -> bool:
        """Umumiy kirish darvozasi — SUSPENDED/TERMINATED kirolmaydi."""
        return self.status in UserStatus.access_allowed()

    @property
    def is_telegram_linked(self) -> bool:
        return (
            self.telegram_link_status == TelegramLinkStatus.LINKED
            and self.telegram_user_id is not None
        )

    @property
    def can_use_mini_app(self) -> bool:
        return self.is_access_allowed and self.is_telegram_linked

    def apply_telegram_link(self, *, telegram_user, now=None) -> None:
        """
        Telegram profil ma'lumotlarini biriktiradi (saqlamaydi).

        Chaqiruvchi tranzaksiya ichida save() qiladi — apps/users/services.py.
        """
        now = now or timezone.now()
        self.telegram_user_id = telegram_user["id"]
        self.telegram_username = telegram_user.get("username") or ""
        self.telegram_first_name = telegram_user.get("first_name") or ""
        self.telegram_last_name = telegram_user.get("last_name") or ""
        self.telegram_linked_at = now
        self.telegram_link_status = TelegramLinkStatus.LINKED
        if self.status == UserStatus.INVITED:
            self.status = UserStatus.ACTIVE


class TelegramLinkEvent(BaseModel):
    """
    Telegram bog'lanish tarixi — «kim ulagan / kim uzgan» savoliga javob.

    Bu jadval o'chirilmaydi va tahrirlanmaydi (append-only).
    """

    user = models.ForeignKey(
        User, on_delete=models.PROTECT, related_name="telegram_link_events"
    )
    event_type = models.CharField(max_length=32, choices=TelegramLinkEventType.choices)
    telegram_user_id = models.BigIntegerField(null=True, blank=True)
    performed_by = models.ForeignKey(
        User,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="telegram_link_events_performed",
        help_text="Admin amali bo'lsa — kim bajargani. Bot oqimida bo'sh.",
    )
    reason = models.CharField(max_length=200, blank=True)

    class Meta:
        db_table = "users_telegram_link_event"
        verbose_name = "Telegram bog'lanish hodisasi"
        verbose_name_plural = "Telegram bog'lanish hodisalari"
        ordering = ("-created_at",)
        indexes = [models.Index(fields=["user", "-created_at"])]

    def __str__(self) -> str:
        return f"{self.user_id}:{self.event_type}"


class AdminSession(BaseModel):
    """
    Admin web sessiyasi (refresh token uchun).

    Nima uchun bazada saqlanadi: access token qisqa muddatli va stateless,
    lekin refresh token BEKOR QILINISHI mumkin bo'lishi kerak — xodim
    ketganda yoki qurilma yo'qolganda sessiyani darhol yopish shart
    (spetsifikatsiya, 76-bo'lim: session management).

    Faqat `jti` saqlanadi, tokenning o'zi emas.
    """

    user = models.ForeignKey(
        User, on_delete=models.PROTECT, related_name="admin_sessions"
    )
    jti = models.CharField(max_length=64, unique=True, db_index=True)
    expires_at = models.DateTimeField(db_index=True)
    revoked_at = models.DateTimeField(null=True, blank=True)
    last_used_at = models.DateTimeField(null=True, blank=True)

    ip_address = models.GenericIPAddressField(null=True, blank=True)
    user_agent = models.CharField(max_length=300, blank=True)

    class Meta:
        db_table = "users_admin_session"
        verbose_name = "Admin sessiyasi"
        verbose_name_plural = "Admin sessiyalari"
        ordering = ("-created_at",)
        indexes = [models.Index(fields=["user", "-created_at"])]

    def __str__(self) -> str:
        return f"{self.user_id}:{self.jti[:8]}"

    @property
    def is_active(self) -> bool:
        return self.revoked_at is None and self.expires_at > timezone.now()
