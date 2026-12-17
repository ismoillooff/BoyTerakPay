"""
Boshlang'ich administratorni yaratadi.

    manage.py create_initial_admin

Ma'lumotlar FAQAT environmentdan olinadi:

    INITIAL_ADMIN_LOGIN       telefon raqami (USERNAME_FIELD)
    INITIAL_ADMIN_PASSWORD    parol
    INITIAL_ADMIN_FULL_NAME   ism (ixtiyoriy)
    INITIAL_ADMIN_EMAIL       email (ixtiyoriy)

Parol yoki login manba kodida HECH QACHON yozilmaydi.

Idempotent: admin allaqachon mavjud bo'lsa dublikat yaratilmaydi va
mavjud parol O'ZGARTIRILMAYDI (aks holda buyruqni tasodifan qayta ishga
tushirish ishlayotgan hisobning parolini almashtirib yuborardi).
"""

from __future__ import annotations

from django.conf import settings
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError as DjangoValidationError
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from apps.audit import services as audit
from apps.audit.constants import AuditAction
from apps.roles.constants import Role
from apps.roles.models import RoleAssignment, RoleAssignmentStatus
from apps.users.constants import UserStatus
from apps.users.models import User
from core.phone import PhoneError, mask_phone, normalize_phone


class Command(BaseCommand):
    help = "Environment o'zgaruvchilaridan boshlang'ich administrator yaratadi."

    def add_arguments(self, parser):
        parser.add_argument(
            "--role",
            default=Role.SUPER_ADMIN,
            choices=[Role.OWNER, Role.SUPER_ADMIN],
            help="Beriladigan rol (sukut: SUPER_ADMIN)",
        )
        parser.add_argument(
            "--reset-password",
            action="store_true",
            help="Admin mavjud bo'lsa ham parolni environmentdagi qiymatga o'rnatadi.",
        )

    @transaction.atomic
    def handle(self, *args, **options):
        login = _env("INITIAL_ADMIN_LOGIN")
        password = _env("INITIAL_ADMIN_PASSWORD")
        full_name = _env("INITIAL_ADMIN_FULL_NAME", "Administrator")
        email = _env("INITIAL_ADMIN_EMAIL", "")

        if not login or not password:
            raise CommandError(
                "INITIAL_ADMIN_LOGIN va INITIAL_ADMIN_PASSWORD environment "
                "o'zgaruvchilari to'ldirilishi shart. Parolni buyruq qatorida "
                "bermang — u shell tarixida qoladi."
            )

        try:
            phone = normalize_phone(login)
        except PhoneError as exc:
            raise CommandError(f"INITIAL_ADMIN_LOGIN noto'g'ri: {exc}") from exc

        existing = User.objects.filter(phone_normalized=phone).first()

        if existing is not None:
            self.stdout.write(
                self.style.WARNING(
                    f"Administrator allaqachon mavjud: {existing.full_name} "
                    f"({mask_phone(phone)})"
                )
            )
            if options["reset_password"]:
                _validate(password, existing)
                existing.set_password(password)
                existing.save(update_fields=["password"])
                self.stdout.write(self.style.SUCCESS("  Parol yangilandi."))
            else:
                self.stdout.write(
                    "  Parol O'ZGARTIRILMADI. Kerak bo'lsa --reset-password bering."
                )
            self._ensure_admin_capabilities(existing, options["role"])
            return

        _validate(password, None)

        user = User.objects.create_user(
            phone=phone,
            full_name=full_name,
            password=password,
            email=email,
            status=UserStatus.ACTIVE,
            is_staff=True,
            is_superuser=options["role"] == Role.OWNER,
        )
        self._ensure_admin_capabilities(user, options["role"])

        audit.record(
            AuditAction.USER_CREATED,
            actor=user,
            entity_type="User",
            entity_id=user.id,
            after={
                "full_name": user.full_name,
                "phone_masked": mask_phone(phone),
                "role": options["role"],
            },
            metadata={"source": "create_initial_admin"},
        )

        self.stdout.write(self.style.SUCCESS(f"Administrator yaratildi: {full_name}"))
        self.stdout.write(f"  Login : {mask_phone(phone)}")
        self.stdout.write(f"  Rol   : {options['role']}")
        self.stdout.write(f"  Kirish: {settings.TELEGRAM_MINI_APP_URL or ''}")
        self.stdout.write(
            self.style.WARNING("  Parol chiqarilmadi — u environmentda saqlanadi.")
        )

    # ------------------------------------------------------------------
    def _ensure_admin_capabilities(self, user: User, role: str) -> None:
        """Django admin uchun is_staff va API uchun rol biriktirmasi."""
        changed = []
        if not user.is_staff:
            user.is_staff = True
            changed.append("is_staff")
        if user.status != UserStatus.ACTIVE:
            user.status = UserStatus.ACTIVE
            changed.append("status")
        if changed:
            user.save(update_fields=[*changed, "updated_at"])

        # DIQQAT: mavjudlikni QAMROVSIZ tekshiramiz.
        # `get_or_create(organization=None, ...)` yetarli emas: agar rol
        # avval tashkilot qamrovi bilan berilgan bo'lsa, u mos kelmaydi va
        # ikkinchi, dublikat biriktirma yaratiladi. Bu yerdagi savol
        # «foydalanuvchida bu admin roli BORMI», qamrov emas.
        has_role = RoleAssignment.objects.active().filter(user=user, role=role).exists()
        if not has_role:
            RoleAssignment.objects.create(
                user=user, role=role,
                organization=None, market=None, sector=None,
                status=RoleAssignmentStatus.ACTIVE,
            )
            self.stdout.write(f"  {role} roli biriktirildi.")
        else:
            self.stdout.write(f"  {role} roli allaqachon mavjud.")


def _env(name: str, default: str = "") -> str:
    """
    Qiymatni SETTINGS dan o'qiydi — yagona manba.

    `django-environ` haqiqiy environment o'zgaruvchisini `.env` faylidan
    USTUN qo'yadi, shuning uchun settings ikkalasini ham to'g'ri aks ettiradi.
    Bu yerda `os.environ` ni alohida o'qish xato bo'lardi: bo'sh env
    o'zgaruvchisi settings qiymatiga «tushib ketib», «aniq o'chirilgan»
    holatni ifodalab bo'lmasdi.
    """
    return (getattr(settings, name, "") or default).strip()


def _validate(password: str, user) -> None:
    try:
        validate_password(password, user)
    except DjangoValidationError as exc:
        raise CommandError(
            "Parol talablarga javob bermaydi:\n  - " + "\n  - ".join(exc.messages)
        ) from exc
