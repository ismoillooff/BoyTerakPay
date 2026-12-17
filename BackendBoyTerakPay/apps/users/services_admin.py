"""
Admin tomonidan foydalanuvchi yaratish va boshqarish.

Ochiq ro'yxatdan o'tish YO'Q (16-bo'lim). Sotuvchi va pattachi faqat shu
yerdan yaratiladi. Yaratilgan hisob `INVITED` holatida bo'ladi va Telegram
bog'langanda `ACTIVE` ga o'tadi.
"""

from __future__ import annotations

import logging
from datetime import date

from django.db import transaction

from apps.audit import services as audit
from apps.audit.constants import AuditAction
from apps.collectors.models import CollectorAssignment
from apps.contracts.models import ContractStatus, RentalContract
from apps.markets.models import Market
from apps.roles.constants import Role
from apps.roles.models import RoleAssignment, RoleAssignmentStatus
from apps.sectors.models import Sector
from apps.shops.models import MarketPlace, MarketPlaceStatus
from apps.tenants.models import Tenant
from apps.users.constants import UserStatus
from apps.users.models import User
from core.exceptions import ConflictError, NotFoundError, ValidationError
from core.phone import PhoneError, mask_phone, normalize_phone

logger = logging.getLogger("boyterakpay.admin")


def _scope(access):
    from apps.reports.scope import build_admin_scope

    return build_admin_scope(access)


def _get_or_create_user(
    *, phone: str, full_name: str, notes: str = "", access=None, actor: User | None = None
) -> tuple[User, bool]:
    try:
        normalized = normalize_phone(phone)
    except PhoneError as exc:
        raise ValidationError(str(exc)) from exc

    existing = User.objects.filter(phone_normalized=normalized).first()
    if existing is not None:
        if existing.status == UserStatus.TERMINATED:
            raise ConflictError(
                "Bu telefon raqami to'xtatilgan hisobga tegishli. "
                "Avval uni tiklang yoki boshqa raqam kiriting."
            )
        if access is not None and actor is not None:
            # Begona/yuqori darajadagi hisobni o'z qamroviga «tortib» olish yo'q.
            from apps.users.guards import ensure_existing_user_attachable

            ensure_existing_user_attachable(access, actor, existing)
        return existing, False

    user = User.objects.create_user(
        phone=normalized, full_name=full_name.strip(),
        status=UserStatus.INVITED, notes=notes,
    )
    return user, True


@transaction.atomic
def create_seller(
    *,
    full_name: str,
    phone: str,
    market_place_id: int,
    daily_rate_tiyin: int,
    start_date: date,
    actor: User,
    collector_id: int | None = None,
    notes: str = "",
    access=None,
) -> dict:
    """
    Sotuvchini yaratadi: User → Tenant → RentalContract → RoleAssignment.

    `access` berilsa (admin API doim beradi) savdo joyi aktorning sektor
    qamrovida bo'lishi SHART — aks holda begona bozorda shartnoma ochilardi.

    Butun amal bitta tranzaksiyada: shartnomasiz sotuvchi yoki rolsiz
    ijarachi qolib ketmasligi kerak.
    """
    if daily_rate_tiyin <= 0:
        raise ValidationError("Kunlik ijara musbat bo'lishi kerak.")

    place = (
        MarketPlace.objects.select_related("sector__market")
        .filter(pk=market_place_id)
        .first()
    )
    if place is None or (
        access is not None and place.sector_id not in _scope(access).sector_ids
    ):
        raise NotFoundError("Savdo joyi topilmadi.")

    active = RentalContract.objects.filter(
        market_place=place, status=ContractStatus.ACTIVE
    ).first()
    if active is not None:
        raise ConflictError(
            f"{place.code} band — joriy ijarachi: {active.tenant.name}. "
            "Avval eski shartnomani yakunlang."
        )

    user, created = _get_or_create_user(
        phone=phone, full_name=full_name, notes=notes, access=access, actor=actor
    )
    market = place.sector.market

    tenant, _ = Tenant.objects.get_or_create(user=user, market=market)

    contract = RentalContract(
        tenant=tenant,
        market_place=place,
        daily_rate=daily_rate_tiyin,
        start_date=start_date,
        status=ContractStatus.ACTIVE,
    )
    try:
        contract.full_clean()
    except Exception as exc:
        # DRF uchun domen xatosiga aylantiriladi; foydalanuvchiga Django
        # ichki ValidationError tuzilmasi sizib chiqmaydi.
        raise ConflictError("Shartnoma davri mavjud shartnoma bilan kesishadi.") from exc
    contract.save()

    place.status = MarketPlaceStatus.OCCUPIED
    place.save(update_fields=["status"])

    RoleAssignment.objects.get_or_create(
        user=user, role=Role.SELLER, organization=None, market=None, sector=None,
        status=RoleAssignmentStatus.ACTIVE,
        defaults={"granted_by": actor},
    )

    if collector_id:
        _ensure_collector_covers(collector_id, place.sector)

    audit.record(
        AuditAction.SELLER_CREATED,
        actor=actor,
        entity_type="User",
        entity_id=user.id,
        after={
            "full_name": user.full_name,
            "phone_masked": mask_phone(user.phone_normalized),
            "market_place": place.code,
            "daily_rate_tiyin": daily_rate_tiyin,
            "start_date": str(start_date),
            "contract_id": contract.id,
        },
        metadata={"user_created": created},
    )
    return {"user": user, "tenant": tenant, "contract": contract, "created": created}


def _ensure_collector_covers(collector_id: int, sector: Sector) -> None:
    """Tanlangan pattachi shu sektorga biriktirilganini tekshiradi."""
    covered = CollectorAssignment.objects.active().filter(
        collector_id=collector_id, sector=sector
    ).exists()
    if not covered:
        raise ValidationError(
            f"Tanlangan pattachi {sector.code} sektoriga biriktirilmagan."
        )


@transaction.atomic
def create_collector(
    *,
    full_name: str,
    phone: str,
    market_id: int,
    sector_ids: list[int],
    actor: User,
    notes: str = "",
    access=None,
) -> dict:
    """Pattachini yaratadi: User → RoleAssignment(sektor) → CollectorAssignment."""
    if not sector_ids:
        raise ValidationError("Kamida bitta sektor tanlanishi kerak.")

    market = Market.objects.filter(pk=market_id).first()
    if market is None or (
        access is not None and market.id not in _scope(access).visible_market_ids
    ):
        raise NotFoundError("Bozor topilmadi.")

    sectors = list(Sector.objects.filter(pk__in=sector_ids, market=market))
    if len(sectors) != len(set(sector_ids)):
        raise ValidationError("Ba'zi sektorlar bu bozorga tegishli emas.")
    if access is not None and any(s.id not in _scope(access).sector_ids for s in sectors):
        raise NotFoundError("Sektor topilmadi.")

    user, created = _get_or_create_user(
        phone=phone, full_name=full_name, notes=notes, access=access, actor=actor
    )

    for sector in sectors:
        RoleAssignment.objects.get_or_create(
            user=user, role=Role.COLLECTOR,
            organization=None, market=None, sector=sector,
            status=RoleAssignmentStatus.ACTIVE,
            defaults={"granted_by": actor},
        )
        CollectorAssignment.objects.get_or_create(
            collector=user, sector=sector, status="ACTIVE",
            defaults={"assigned_by": actor},
        )

    audit.record(
        AuditAction.COLLECTOR_CREATED,
        actor=actor,
        entity_type="User",
        entity_id=user.id,
        after={
            "full_name": user.full_name,
            "phone_masked": mask_phone(user.phone_normalized),
            "market": market.code,
            "sectors": [s.code for s in sectors],
        },
        metadata={"user_created": created},
    )
    return {"user": user, "sectors": sectors, "created": created}


@transaction.atomic
def suspend_user(*, user: User, actor: User, reason: str) -> User:
    """
    Hisobni bloklaydi va barcha admin sessiyalarini darhol yopadi.

    Sessiyalarni yopmaslik xavfli bo'lardi: bloklangan xodim mavjud token
    bilan access TTL tugagunicha ishlashda davom etardi.
    """
    from apps.users import services_admin_auth

    reason = (reason or "").strip()
    if not reason:
        raise ValidationError("Bloklash uchun sabab majburiy.")
    if user.id == actor.id:
        raise ValidationError("O'zingizni bloklay olmaysiz.")

    before = {"status": user.status}
    user.status = UserStatus.SUSPENDED
    user.save(update_fields=["status", "updated_at"])
    services_admin_auth.revoke_all_sessions(user=user, performed_by=actor)

    audit.record(
        AuditAction.USER_SUSPENDED,
        actor=actor,
        entity_type="User",
        entity_id=user.id,
        before=before,
        after={"status": user.status},
        metadata={"reason": reason[:300]},
    )
    return user


@transaction.atomic
def set_user_password(*, user: User, actor: User, password: str) -> User:
    """
    Mini App'ga brauzerda (Telegram'siz) kirish uchun parol o'rnatadi.

    O'z parolini bu yerda o'zgartirish taqiqlangan: admin o'z hisobi uchun
    joriy parolni tasdiqlamasdan yangisini qo'ya olmasligi kerak.
    Parol Django validatorlaridan o'tadi (uzunlik, oddiy/raqamli parollar).
    Agar foydalanuvchida boshqaruv roli bo'lsa, shu parol admin panelga ham
    ishlaydi — ikkalasi bitta hisob.
    """
    from django.contrib.auth.password_validation import validate_password
    from django.core.exceptions import ValidationError as DjangoValidationError

    if user.id == actor.id:
        raise ValidationError("O'z parolingizni bu yerda o'zgartira olmaysiz.")
    if user.status not in (UserStatus.INVITED, UserStatus.ACTIVE):
        raise ValidationError("Bloklangan hisobga parol o'rnatib bo'lmaydi — avval tiklang.")
    try:
        validate_password(password, user=user)
    except DjangoValidationError as exc:
        raise ValidationError(" ".join(exc.messages)) from None

    before = {"has_password": user.has_usable_password(), "status": user.status}
    user.set_password(password)
    # Telegram bog'lanishi kabi: kirish yo'li paydo bo'ldi — taklif holatidan
    # faolga (`User.apply_telegram_link` bilan bir xil qoida).
    if user.status == UserStatus.INVITED:
        user.status = UserStatus.ACTIVE
    user.save(update_fields=["password", "status", "updated_at"])

    audit.record(
        AuditAction.USER_UPDATED,
        actor=actor,
        entity_type="User",
        entity_id=user.id,
        # Parolning o'zi ham, xeshi ham auditga YOZILMAYDI.
        before=before,
        after={"has_password": True, "status": user.status},
        metadata={"field": "password", "purpose": "mini_app_browser_login"},
    )
    return user


@transaction.atomic
def reactivate_user(*, user: User, actor: User) -> User:
    if user.status != UserStatus.SUSPENDED:
        raise ConflictError("Faqat bloklangan hisobni tiklash mumkin.")

    before = {"status": user.status}
    # Telegram ulanmagan bo'lsa INVITED ga qaytadi — u bog'langanda ACTIVE bo'ladi.
    # Kirish yo'li bor (Telegram yoki brauzer paroli) — faol, aks holda taklif.
    user.status = (
        UserStatus.ACTIVE
        if user.is_telegram_linked or user.has_usable_password()
        else UserStatus.INVITED
    )
    user.save(update_fields=["status", "updated_at"])

    audit.record(
        AuditAction.USER_REACTIVATED,
        actor=actor,
        entity_type="User",
        entity_id=user.id,
        before=before,
        after={"status": user.status},
    )
    return user


@transaction.atomic
def create_cashier(
    *, full_name: str, phone: str, market: Market, actor: User, notes: str = "", access=None
) -> dict:
    """Kassirni yaratadi: User → RoleAssignment(CASHIER, bozor)."""
    if len((full_name or "").strip()) < 3:
        raise ValidationError("Ism-familiya majburiy (kamida 3 belgi).")
    user, created = _get_or_create_user(
        phone=phone, full_name=full_name, notes=notes, access=access, actor=actor
    )
    _, granted = RoleAssignment.objects.get_or_create(
        user=user, role=Role.CASHIER, organization=None, market=market, sector=None,
        status=RoleAssignmentStatus.ACTIVE, defaults={"granted_by": actor},
    )
    audit.record(
        AuditAction.CASHIER_CREATED,
        actor=actor,
        entity_type="User",
        entity_id=user.id,
        after={"full_name": user.full_name, "phone_masked": mask_phone(user.phone_normalized),
               "market": market.code},
        metadata={"user_created": created, "role_granted": granted},
    )
    return {"user": user, "created": created}


@transaction.atomic
def assign_collector_sector(*, collector: User, sector: Sector, actor: User) -> CollectorAssignment:
    """
    Pattachini sektorga biriktiradi (rol + portfel). Idempotent: faol
    biriktirma bo'lsa o'shani qaytaradi.
    """
    existing = CollectorAssignment.objects.active().filter(collector=collector, sector=sector).first()
    if existing:
        return existing
    RoleAssignment.objects.get_or_create(
        user=collector, role=Role.COLLECTOR, organization=None, market=None, sector=sector,
        status=RoleAssignmentStatus.ACTIVE, defaults={"granted_by": actor},
    )
    assignment = CollectorAssignment.objects.create(collector=collector, sector=sector, assigned_by=actor)
    audit.record(
        AuditAction.COLLECTOR_ASSIGNED, actor=actor, entity_type="User", entity_id=collector.id,
        after={"sector": sector.code, "market": sector.market.code},
    )
    _reroute_sector_declarations(sector, actor=actor, reason="sektorga pattachi biriktirildi")
    return assignment


@transaction.atomic
def revoke_collector_sector(*, collector: User, sector: Sector, actor: User, reason: str) -> int:
    """
    Biriktirmani bekor qiladi (o'chirmaydi — `REVOKED` + `valid_to`).

    Pattachi qo'lidagi naqd bunga bog'liq EMAS: u pattachining shaxsiy
    javobgarligi bo'lib qoladi va topshirish orqali yopiladi.
    """
    from django.utils import timezone

    reason = (reason or "").strip()
    if len(reason) < 3:
        raise ValidationError("Sabab majburiy (kamida 3 belgi).")
    now = timezone.now()
    count = CollectorAssignment.objects.active().filter(collector=collector, sector=sector).update(
        status="REVOKED", valid_to=now
    )
    if not count:
        raise NotFoundError("Faol biriktirma topilmadi.")
    RoleAssignment.objects.active().filter(user=collector, role=Role.COLLECTOR, sector=sector).update(
        status=RoleAssignmentStatus.REVOKED, valid_to=now, revoked_by=actor, revoked_at=now
    )
    audit.record(
        AuditAction.COLLECTOR_UNASSIGNED, actor=actor, entity_type="User", entity_id=collector.id,
        before={"sector": sector.code}, metadata={"reason": reason[:200]},
    )
    _reroute_sector_declarations(sector, actor=actor, reason="sektordan pattachi olindi")
    return count


def _reroute_sector_declarations(sector, *, actor, reason: str) -> None:
    """Sektor pattachisi o'zgardi — joylaridagi kutilayotgan naqd e'lonlari yangi egaga."""
    from apps.cash.routing import reroute_open_declarations
    from apps.shops.models import MarketPlace

    reroute_open_declarations(places=MarketPlace.objects.filter(sector=sector), actor=actor, reason=reason)
