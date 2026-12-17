"""
Telegram identifikatsiyasi va bog'lanish xizmati.

Bu modul `/start` oqimining BUTUN xavfsizlik mantig'ini o'zida saqlaydi.
Bot (aiogram) faqat matn ko'rsatadi va bu servisga murojaat qiladi — bot
ichida hech qanday biznes qarori qabul qilinmaydi (3, 84-bo'limlar).
"""

from __future__ import annotations

import logging

from django.db import transaction

from apps.audit import services as audit
from apps.audit.constants import AuditAction, AuditOutcome
from apps.roles.selectors import build_access_context
from apps.users import selectors
from apps.users.constants import TelegramLinkEventType, TelegramLinkStatus, UserStatus
from apps.users.models import TelegramLinkEvent, User
from core.exceptions import ValidationError
from core.phone import PhoneError, mask_phone, normalize_phone

logger = logging.getLogger("boyterakpay.users")


# Bot ko'rsatadigan holatlar. Bot matnni shu kalitlar bo'yicha tanlaydi.
class BotState:
    LINKED = "LINKED"                    # tayyor, panel tugmalari beriladi
    NEED_CONTACT = "NEED_CONTACT"        # telefon so'ralsin
    PHONE_NOT_FOUND = "PHONE_NOT_FOUND"  # bazada yo'q
    BLOCKED = "BLOCKED"                  # SUSPENDED / TERMINATED
    NO_ROLE = "NO_ROLE"                  # foydalanuvchi bor, faol roli yo'q
    REBIND_BLOCKED = "REBIND_BLOCKED"    # boshqa Telegram profilga ulangan
    TELEGRAM_TAKEN = "TELEGRAM_TAKEN"    # bu Telegram boshqa foydalanuvchida


def _panels_payload(user: User) -> dict:
    """Foydalanuvchining roliga qarab ochiladigan panellar va kontekst."""
    context = build_access_context(user)
    panels = context.mini_app_panels

    payload = {
        "state": BotState.LINKED if panels else BotState.NO_ROLE,
        "user": {
            "public_id": str(user.public_id),
            "full_name": user.full_name,
        },
        "panels": panels,
        "roles": sorted(context.roles),
        "seller": None,
        "collector": None,
    }
    if "seller" in panels:
        payload["seller"] = selectors.describe_seller(user)
    if "collector" in panels:
        payload["collector"] = selectors.describe_collector(user)
    return payload


def resolve_bot_start(*, telegram_user_id: int) -> dict:
    """
    `/start` bosilganda bot nima qilishi kerakligini aniqlaydi.

    Ulangan foydalanuvchidan telefon QAYTA so'ralmaydi (23-bo'lim).
    """
    audit.record(
        AuditAction.BOT_START,
        telegram_user_id=telegram_user_id,
        entity_type="TelegramUser",
        entity_id=telegram_user_id,
    )

    user = selectors.find_by_telegram_id(telegram_user_id)
    if user is None:
        return {"state": BotState.NEED_CONTACT}

    if not user.is_access_allowed:
        audit.record(
            AuditAction.ACCESS_DENIED_SUSPENDED,
            actor=user,
            outcome=AuditOutcome.FAILURE,
            telegram_user_id=telegram_user_id,
            entity_type="User",
            entity_id=user.id,
            metadata={"status": user.status},
        )
        return {"state": BotState.BLOCKED, "status": user.status}

    payload = _panels_payload(user)
    audit.record(
        AuditAction.ROLE_RESOLVED,
        actor=user,
        telegram_user_id=telegram_user_id,
        entity_type="User",
        entity_id=user.id,
        metadata={"roles": payload["roles"], "panels": payload["panels"]},
    )
    return payload


def issue_bot_session(*, telegram_user_id: int) -> dict:
    """
    Bot 2.0 — bot foydalanuvchi nomidan ishlashi uchun qisqa muddatli token.

    Bot buni HAR BIR callback/amal oldidan chaqiradi, shuning uchun bu yerda
    Mini App autentifikatsiyasidagi darvozalar aynan takrorlanadi:

        Telegram ID -> BAZADAN foydalanuvchi -> holat darvozasi
        -> rol BAZADAN -> token (faqat identity, rol tokenga yozilmaydi)

    Muvaffaqiyatli chaqiruvlar auditga yozilmaydi (har tugma bosilishi jurnalni
    to'ldirib yuborardi) — bloklangan urinishlar esa yoziladi.
    """
    from django.conf import settings as dj_settings

    from core.tokens import AUDIENCE_BOT, issue_token

    user = selectors.find_by_telegram_id(telegram_user_id)
    if user is None:
        return {"state": BotState.NEED_CONTACT}

    if not user.is_access_allowed:
        audit.record(
            AuditAction.ACCESS_DENIED_SUSPENDED,
            actor=user,
            outcome=AuditOutcome.FAILURE,
            telegram_user_id=telegram_user_id,
            entity_type="User",
            entity_id=user.id,
            metadata={"status": user.status, "channel": "bot"},
        )
        return {"state": BotState.BLOCKED, "status": user.status}

    context = build_access_context(user)
    panels = context.mini_app_panels
    payload = {
        "state": BotState.LINKED if panels else BotState.NO_ROLE,
        "user": {"public_id": str(user.public_id), "full_name": user.full_name},
        "panels": panels,
        "roles": sorted(context.roles),
    }
    if not panels:
        return payload

    ttl = int(dj_settings.JWT_BOT_ACCESS_TTL_SECONDS)
    payload["access_token"] = issue_token(
        user_id=user.id,
        audience=AUDIENCE_BOT,
        ttl_seconds=ttl,
        # Rebind himoyasi: token faqat shu Telegram ID uchun yaroqli.
        extra_claims={"tg": str(telegram_user_id)},
    )
    payload["expires_in"] = ttl
    return payload


def link_telegram_by_contact(
    *,
    from_user_id: int,
    contact_user_id: int | None,
    contact_phone: str,
    telegram_profile: dict,
) -> dict:
    """
    Telegram kontakti orqali hisobni bog'laydi.

    Xavfsizlik qadamlari (hech biri o'tkazib yuborilmaydi):
      1) kontakt AYNAN xabar yuboruvchiga tegishli bo'lishi shart;
      2) telefon kanonik ko'rinishga keltiriladi;
      3) foydalanuvchi faqat MAVJUD registrdan topiladi — avto ro'yxatdan
         o'tkazish yo'q;
      4) bloklangan hisob ulanmaydi;
      5) boshqa Telegram profilga ulangan hisob AVTOMATIK qayta ulanmaydi;
      6) bu Telegram profili boshqa hisobda band bo'lsa — rad etiladi;
      7) har bir natija audit jurnaliga tushadi.
    """
    # 1 — kontakt egaligini tekshirish (15-bo'lim).
    if contact_user_id is None or contact_user_id != from_user_id:
        audit.record(
            AuditAction.CONTACT_REJECTED_FOREIGN,
            outcome=AuditOutcome.FAILURE,
            telegram_user_id=from_user_id,
            entity_type="TelegramUser",
            entity_id=from_user_id,
            metadata={"contact_user_id": contact_user_id},
        )
        raise ValidationError(
            "Faqat o'zingizning kontaktingizni yuborishingiz mumkin."
        )

    # 2 — normalizatsiya.
    try:
        phone = normalize_phone(contact_phone)
    except PhoneError as exc:
        audit.record(
            AuditAction.CONTACT_RECEIVED,
            outcome=AuditOutcome.FAILURE,
            telegram_user_id=from_user_id,
            metadata={"reason": "unparsable_phone"},
        )
        raise ValidationError("Telefon raqamini o'qib bo'lmadi.") from exc

    audit.record(
        AuditAction.CONTACT_RECEIVED,
        telegram_user_id=from_user_id,
        entity_type="TelegramUser",
        entity_id=from_user_id,
        metadata={"phone_masked": mask_phone(phone)},
    )

    # DIQQAT — tranzaksiya chegarasi ataylab AYNAN shu yerda boshlanadi.
    # Yuqoridagi 1–2 qadamlar xato bo'lsa istisno ko'tariladi; agar ular
    # tranzaksiya ichida bo'lganida, rad etish haqidagi audit yozuvi ham
    # rollback bo'lib ketardi. Ya'ni hujum sodir bo'lgan paytda aynan uning
    # izi yo'qolardi. Quyidagi qadamlar esa istisno ko'tarmaydi — ular holat
    # QAYTARADI, shuning uchun tranzaksiya commit bo'ladi va audit saqlanadi.
    return _link_verified_contact(
        from_user_id=from_user_id,
        phone=phone,
        telegram_profile=telegram_profile,
    )


@transaction.atomic
def _link_verified_contact(*, from_user_id: int, phone: str, telegram_profile: dict) -> dict:
    """Kontakt egaligi tasdiqlangandan keyingi bog'lash qismi."""
    # 3 — mavjud registrdan qidirish. Avto-registratsiya YO'Q (16-bo'lim).
    # DIQQAT: SQLite'da select_for_update() amalda NO-OP. Bu yerdagi haqiqiy
    # himoya — settings dagi transaction_mode="IMMEDIATE": atomic blok darhol
    # yozuv qulfini oladi, ya'ni parallel ikkita kontakt bir vaqtda ulanolmaydi.
    # Qatorni PostgreSQL'ga ko'chirilganda ham to'g'ri qolishi uchun saqlaymiz.
    user = User.objects.select_for_update().filter(phone_normalized=phone).first()
    if user is None:
        audit.record(
            AuditAction.PHONE_NOT_FOUND,
            outcome=AuditOutcome.FAILURE,
            telegram_user_id=from_user_id,
            metadata={"phone_masked": mask_phone(phone)},
        )
        return {"state": BotState.PHONE_NOT_FOUND}

    audit.record(
        AuditAction.PHONE_MATCHED,
        actor=user,
        telegram_user_id=from_user_id,
        entity_type="User",
        entity_id=user.id,
        metadata={"phone_masked": mask_phone(phone)},
    )

    # 4 — holat darvozasi (66-bo'lim). Bu yerda access_allowed EMAS,
    # link_allowed ishlatiladi: admin yaratgan INVITED hisob aynan shu
    # bosqichda faollashishi kerak.
    if user.status not in UserStatus.link_allowed():
        audit.record(
            AuditAction.ACCESS_DENIED_SUSPENDED,
            actor=user,
            outcome=AuditOutcome.FAILURE,
            telegram_user_id=from_user_id,
            entity_type="User",
            entity_id=user.id,
            metadata={"status": user.status},
        )
        return {"state": BotState.BLOCKED, "status": user.status}

    # 5 — avtomatik qayta ulash TAQIQLANGAN (18-bo'lim).
    if user.is_telegram_linked and user.telegram_user_id != from_user_id:
        TelegramLinkEvent.objects.create(
            user=user,
            event_type=TelegramLinkEventType.REBIND_BLOCKED,
            telegram_user_id=from_user_id,
            reason="Boshqa Telegram profiliga ulangan hisobga urinish",
        )
        audit.record(
            AuditAction.ACCOUNT_REBIND_ATTEMPT,
            actor=user,
            outcome=AuditOutcome.FAILURE,
            telegram_user_id=from_user_id,
            entity_type="User",
            entity_id=user.id,
            metadata={"existing_telegram_user_id": user.telegram_user_id},
        )
        return {"state": BotState.REBIND_BLOCKED}

    # 6 — bu Telegram profili boshqa hisobda bandmi.
    occupied_by = (
        User.objects.filter(telegram_user_id=from_user_id)
        .exclude(pk=user.pk)
        .first()
    )
    if occupied_by is not None:
        audit.record(
            AuditAction.TELEGRAM_LINK_FAILED,
            actor=user,
            outcome=AuditOutcome.FAILURE,
            telegram_user_id=from_user_id,
            entity_type="User",
            entity_id=user.id,
            metadata={"conflict_user_id": occupied_by.id},
        )
        return {"state": BotState.TELEGRAM_TAKEN}

    # 7 — bog'lash (tranzaksiya ichida).
    already_linked = user.is_telegram_linked
    user.apply_telegram_link(telegram_user={**telegram_profile, "id": from_user_id})
    user.save(
        update_fields=[
            "telegram_user_id", "telegram_username", "telegram_first_name",
            "telegram_last_name", "telegram_linked_at", "telegram_link_status",
            "status", "updated_at",
        ]
    )
    if not already_linked:
        TelegramLinkEvent.objects.create(
            user=user,
            event_type=TelegramLinkEventType.LINKED,
            telegram_user_id=from_user_id,
        )
    audit.record(
        AuditAction.TELEGRAM_LINKED,
        actor=user,
        telegram_user_id=from_user_id,
        entity_type="User",
        entity_id=user.id,
        after={"telegram_link_status": user.telegram_link_status, "status": user.status},
    )

    payload = _panels_payload(user)
    audit.record(
        AuditAction.ROLE_RESOLVED,
        actor=user,
        telegram_user_id=from_user_id,
        entity_type="User",
        entity_id=user.id,
        metadata={"roles": payload["roles"], "panels": payload["panels"]},
    )
    return payload


@transaction.atomic
def unlink_telegram(*, user: User, performed_by: User, reason: str = "") -> None:
    """
    Admin tomonidan Telegram bog'lanishini uzish (36-bo'lim).

    Foydalanuvchi yozuvi o'chirilmaydi; keyingi `/start` da telefon qayta
    so'raladi. Amal audit va tarix jadvaliga yoziladi.
    """
    previous_id = user.telegram_user_id
    user.telegram_user_id = None
    user.telegram_link_status = TelegramLinkStatus.REVOKED
    user.telegram_linked_at = None
    user.save(
        update_fields=[
            "telegram_user_id", "telegram_link_status", "telegram_linked_at",
            "updated_at",
        ]
    )
    TelegramLinkEvent.objects.create(
        user=user,
        event_type=TelegramLinkEventType.UNLINKED_BY_ADMIN,
        telegram_user_id=previous_id,
        performed_by=performed_by,
        reason=reason[:200],
    )
    audit.record(
        AuditAction.TELEGRAM_UNLINKED,
        actor=performed_by,
        entity_type="User",
        entity_id=user.id,
        before={"telegram_user_id": previous_id},
        after={"telegram_link_status": user.telegram_link_status},
        metadata={"reason": reason[:200]},
    )
