"""
Audit yozish xizmati.

Chaqiruv nuqtasi bitta: `record()`. Maxfiy ma'lumot (to'liq telefon, initData
xom satri, token) bu yerga UZATILMASIN — telefon core.phone.mask_phone bilan
niqoblanadi.

Rad etilgan xavfli urinishlar uchun `record_denied()`: servis tranzaksiyasi
rollback bo'lganda ham yozuv saqlanadi (quyida batafsil).
"""

from __future__ import annotations

import contextvars
import logging
import re
from functools import wraps

from django.db import transaction

from apps.audit.constants import AuditAction, AuditOutcome
from apps.audit.models import AuditLog
from core.context import get_channel, get_request_id

logger = logging.getLogger("boyterakpay.audit")


def _with_channel(metadata: dict | None) -> dict:
    """Kanal (admin / miniapp / telegram_bot / provider / system) — chaqiruvchi bermagan bo'lsa."""
    result = dict(metadata or {})
    if "channel" not in result:
        channel = get_channel()
        if channel:
            result["channel"] = channel
    return result


def record(
    action: str,
    *,
    actor=None,
    actor_role: str = "",
    telegram_user_id: int | None = None,
    entity_type: str = "",
    entity_id: str | int = "",
    before: dict | None = None,
    after: dict | None = None,
    metadata: dict | None = None,
    outcome: str = AuditOutcome.SUCCESS,
    ip_address: str | None = None,
    user_agent: str = "",
    request_id: str | None = None,
) -> AuditLog:
    """Bitta audit yozuvini qo'shadi va uni qaytaradi."""
    entry = AuditLog(
        action=action,
        outcome=outcome,
        actor_user_id=getattr(actor, "id", None),
        actor_label=getattr(actor, "full_name", "") or "",
        actor_role=actor_role,
        telegram_user_id=telegram_user_id,
        entity_type=entity_type,
        entity_id=str(entity_id) if entity_id != "" else "",
        before=before,
        after=after,
        metadata=_with_channel(metadata),
        request_id=request_id if request_id is not None else get_request_id(),
        ip_address=ip_address,
        user_agent=(user_agent or "")[:300],
    )
    entry.save()
    logger.info(
        "audit",
        extra={
            "audit_action": action,
            "audit_outcome": outcome,
            "entity_type": entity_type,
            "entity_id": str(entity_id),
        },
    )
    return entry


# ---------------------------------------------------------------- rad etilgan urinishlar
#
# Muammo: servis `@transaction.atomic` ichida FAILURE audit yozib, keyin istisno
# ko'tarsa, rollback audit yozuvini ham o'chiradi — xavfli urinish izsiz qoladi.
#
# Nega boshqa yo'llar emas:
#   * `transaction.on_commit` — rollbackda umuman chaqirilmaydi;
#   * ikkinchi DB ulanishi — SQLite `IMMEDIATE` rejimida birinchi ulanish yozuv
#     qulfini ushlab turadi, ikkinchisi busy_timeout gacha kutib yiqiladi.
#
# Yechim: biznes-tranzaksiya ichida yozuv NAVBATGA qo'yiladi va tranzaksiya
# tugagach (rollbackdan KEYIN) yoziladi. Flush nuqtalari: `persist_denials`
# dekoratori (servis chegarasi), DRF exception handler va `RequestIdMiddleware`
# (so'rov oxiri — istisnoni o'zi ushlab 200 qaytaradigan Click/Payme uchun).

_pending_denials: contextvars.ContextVar[list | None] = contextvars.ContextVar(
    "audit_pending_denials", default=None
)

#: Metadata kalitlari — maxfiy qiymat saqlanmaydi (kalit qoladi, qiymat yashiriladi).
_SECRET_KEY_RE = re.compile(
    r"token|secret|password|passwd|authorization|cookie|init_?data|signature|sign_string|hash"
    r"|(?:^|_)(?:otp|pin|sign)(?:_|$)",
    re.IGNORECASE,
)
_REDACTED = "[redacted]"


def _sanitize(value, key: str = ""):
    """Maxfiy kalitlar yashiriladi, telefonlar niqoblanadi, uzun satrlar qisqartiriladi."""
    if key and _SECRET_KEY_RE.search(key):
        return _REDACTED
    if isinstance(value, dict):
        return {str(k): _sanitize(v, str(k)) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_sanitize(v, key) for v in value][:50]
    if isinstance(value, str):
        if "phone" in key.lower():
            from core.phone import mask_phone

            return mask_phone(value)
        return value[:300]
    return value


def _in_business_atomic() -> bool:
    """
    Hozir biznes-tranzaksiya ichidamizmi?

    Test freymvorki o'rab turgan tranzaksiya (`_from_testcase`) hisobga
    olinmaydi — Django o'zi ham `durable` tekshiruvida shunday qiladi.
    """
    connection = transaction.get_connection()
    return any(not getattr(block, "_from_testcase", False) for block in connection.atomic_blocks)


def record_denied(
    action: str,
    *,
    actor=None,
    entity_type: str = "",
    entity_id: str | int = "",
    metadata: dict | None = None,
    ip_address: str | None = None,
    user_agent: str = "",
) -> None:
    """
    Rad etilgan / xavfli urinish (403/409, soxta summa, SoD) — rollbackdan omon qoladigan audit.

    Tranzaksiyadan tashqarida darhol yoziladi; ichida esa navbatga qo'yiladi va
    tranzaksiya tugagach yoziladi. Metadata `_sanitize` dan o'tadi.
    """
    entry = AuditLog(
        action=action,
        outcome=AuditOutcome.FAILURE,
        actor_user_id=getattr(actor, "id", None),
        actor_label=getattr(actor, "full_name", "") or "",
        entity_type=entity_type,
        entity_id=str(entity_id) if entity_id != "" else "",
        metadata=_with_channel(_sanitize(metadata or {})),
        request_id=get_request_id(),
        ip_address=ip_address,
        user_agent=(user_agent or "")[:300],
    )
    pending = _pending_denials.get()
    if pending is None:
        pending = []
        _pending_denials.set(pending)
    pending.append(entry)
    flush_denied()


def flush_denied() -> int:
    """
    Navbatdagi rad etilgan urinishlarni yozadi — faqat biznes-tranzaksiyadan tashqarida.

    Hech qachon istisno ko'tarmaydi: audit yozilmasligi asl xatoni (403/409)
    yashirmasligi kerak. Yozilgan yozuvlar soni qaytadi.
    """
    pending = _pending_denials.get()
    if not pending or _in_business_atomic():
        return 0
    written = 0
    while pending:
        entry = pending.pop(0)
        try:
            with transaction.atomic():
                entry.save()
            written += 1
            logger.info(
                "audit",
                extra={
                    "audit_action": entry.action,
                    "audit_outcome": entry.outcome,
                    "entity_type": entry.entity_type,
                    "entity_id": entry.entity_id,
                },
            )
        except Exception:  # noqa: BLE001 — audit asl xatoni almashtirmasin
            logger.exception("audit_denied_write_failed action=%s", entry.action)
    return written


def reset_denied() -> None:
    """So'rov boshida: oldingi so'rovdan qolgan navbat (oqim qayta ishlatilganda) tozalanadi."""
    _pending_denials.set(None)


def persist_denials(function):
    """
    Servis chegarasi: funksiya tugagach (xato bilan ham) navbatdagi rad etishlar yoziladi.

    `@transaction.atomic` dan TASHQARIDA (yuqorida) qo'yiladi. Ichma-ich
    chaqiruvda (masalan, `resolve_handover_dispute` → `confirm_handover`) ichki
    chegara hali tashqi tranzaksiya ichida — flush no-op, tashqi chegara yozadi.
    """

    @wraps(function)
    def wrapped(*args, **kwargs):
        try:
            return function(*args, **kwargs)
        finally:
            flush_denied()

    return wrapped


__all__ = [
    "record", "record_denied", "flush_denied", "reset_denied", "persist_denials",
    "AuditAction", "AuditOutcome",
]
