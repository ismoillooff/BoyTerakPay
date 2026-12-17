"""
To'lovga qo'lda tuzatish (§46).

Nima uchun bu ADMIN PANELDA TUGMA EMAS:

  Admin panelidagi «Mark as paid» tugmasi kunlik ish oqimining bir qismiga
  aylanadi va bir bosishda soxta to'lov yaratishi mumkin. Buyruq esa
  serverga kirishni, aniq sababni va aktorni talab qiladi — ya'ni u
  istisno amali bo'lib qoladi.

Har bir chaqiruv auditga tushadi. Sabab MAJBURIY.
"""

from __future__ import annotations

from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from apps.audit import services as audit
from apps.audit.constants import AuditAction
from apps.payments import services as payment_services
from apps.payments.constants import PaymentStatus
from apps.payments.models import Payment
from apps.roles.constants import Permission
from apps.roles.selectors import build_access_context
from apps.users.models import User

ACTIONS = ("confirm", "reverse", "fail")


class Command(BaseCommand):
    help = (
        "To'lov holatini sabab bilan tuzatadi. Faqat solishtirish hisoboti "
        "asosida, PAYMENT_REVERSE ruxsatiga ega foydalanuvchi nomidan."
    )

    def add_arguments(self, parser):
        parser.add_argument("--payment", required=True, help="Payment.public_id")
        parser.add_argument("--action", required=True, choices=ACTIONS)
        parser.add_argument("--reason", required=True)
        parser.add_argument(
            "--actor", required=True,
            help=(
                "Amalni bajarayotgan adminning telefon raqami "
                "(USERNAME_FIELD) — auditga yoziladi."
            ),
        )
        parser.add_argument("--yes", action="store_true", help="Tasdiqni o'tkazib yuborish")

    def handle(self, *args, **options):
        reason = (options["reason"] or "").strip()
        if len(reason) < 10:
            raise CommandError(
                "Sabab kamida 10 belgidan iborat bo'lishi kerak — "
                "u audit jurnalida qoladi."
            )

        actor = self._resolve_actor(options["actor"])
        payment = Payment.objects.filter(public_id=options["payment"]).first()
        if payment is None:
            raise CommandError("To'lov topilmadi.")

        action = options["action"]
        self.stdout.write(
            f"\n  to'lov     : {payment.public_id}\n"
            f"  summa      : {payment.amount_tiyin} tiyin\n"
            f"  joriy holat: {payment.status}\n"
            f"  amal       : {action}\n"
            f"  aktor      : {actor.full_name}\n"
            f"  sabab      : {reason}\n"
        )
        if not options["yes"]:
            answer = input("Davom etilsinmi? [yes/NO]: ").strip().lower()
            if answer != "yes":
                self.stdout.write(self.style.WARNING("Bekor qilindi."))
                return

        before = payment.status
        with transaction.atomic():
            if action == "confirm":
                if payment.status != PaymentStatus.PENDING:
                    raise CommandError(
                        f"Faqat PENDING to'lovni tasdiqlash mumkin "
                        f"(joriy: {payment.status})."
                    )
                payment_services.confirm_payment(
                    payment, actor=actor,
                    audit_metadata={"manual_correction": True, "reason": reason},
                )
            elif action == "reverse":
                payment_services.reverse_payment(
                    payment, actor=actor, reason=f"Qo'lda tuzatish: {reason}"
                )
            else:
                payment_services.fail_payment(
                    payment, actor=actor, reason=f"Qo'lda tuzatish: {reason}"
                )

            audit.record(
                AuditAction.PAYMENT_CORRECTION_APPLIED,
                actor=actor,
                entity_type="Payment",
                entity_id=payment.id,
                before={"status": before},
                after={"status": Payment.objects.get(pk=payment.pk).status},
                metadata={"action": action, "reason": reason},
            )

        payment.refresh_from_db()
        self.stdout.write(
            self.style.SUCCESS(f"\n  yangi holat: {payment.status}\n")
        )

    @staticmethod
    def _resolve_actor(identifier: str) -> User:
        """
        Aktorni telefon raqami bo'yicha topadi va RUXSATINI tekshiradi.

        Ruxsat bazadan qayta o'qiladi — buyruq qatoridagi da'voga
        ishonilmaydi.
        """
        from core.phone import mask_phone, normalize_phone

        try:
            phone = normalize_phone(identifier)
        except Exception:  # noqa: BLE001
            phone = (identifier or "").strip()

        actor = User.objects.filter(phone_normalized=phone).first()
        if actor is None:
            raise CommandError("Foydalanuvchi topilmadi.")
        if not actor.is_access_allowed:
            raise CommandError("Foydalanuvchi hisobi faol emas.")

        access = build_access_context(actor)
        if not access.has_permission(Permission.PAYMENT_REVERSE):
            raise CommandError(
                f"{mask_phone(phone)} da `{Permission.PAYMENT_REVERSE}` "
                "ruxsati yo'q."
            )
        return actor
