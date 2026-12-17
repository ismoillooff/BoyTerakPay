"""
Rol berish va bekor qilish (admin panel).

Nima uchun alohida modul: rol berish — tizimdagi eng xavfli amal. Uning
qoidalari bitta joyda turishi va o'qilganda to'liq ko'rinishi kerak.

IKKI DARVOZA:

1. **Privilege escalation.** Admin FAQAT o'zida BOR ruxsatlardan tashkil
   topgan rolni bera oladi. Qoida bitta qatorda ifodalanadi:
   `ROLE_PERMISSIONS[role] <= actor.permissions`. Natijada `SUPER_ADMIN`
   (unda `payment.reverse` va `cashbox.adjust` YO'Q) `OWNER` yoki
   `FINANCE_ADMIN` rolini bera olmaydi — ya'ni o'ziga yuqoriroq vakolat
   yasay olmaydi.

2. **Qamrov.** Rol darajasi (`SCOPE_BY_ROLE`) qaysi obyektga bog'lanishini
   aytadi, obyekt esa adminning HOZIRGI qamrovida bo'lishi shart.
   Qamrovdan tashqari obyekt — 404 (403 emas: obyekt borligini oshkor
   qilmaslik uchun).

Har ikkala amal auditga yoziladi. Biriktirma O'CHIRILMAYDI — `REVOKED`
holatiga o'tadi va `valid_to` belgilanadi (tarix saqlanadi).
"""

from __future__ import annotations

from django.db import transaction
from django.utils import timezone

from apps.audit import services as audit
from apps.audit.constants import AuditAction
from apps.collectors.models import CollectorAssignment
from apps.markets.models import Market, Organization
from apps.roles.constants import ROLE_PERMISSIONS, SCOPE_BY_ROLE, Role, ScopeLevel
from apps.roles.models import RoleAssignment, RoleAssignmentStatus
from apps.sectors.models import Sector
from apps.users.models import User
from core.exceptions import ConflictError, NotFoundError, PermissionDeniedError, ValidationError

#: Mini App rollari admin panelidan berilmaydi — ular o'z oqimlari orqali
#: yaratiladi (sotuvchi shartnoma bilan, pattachi sektor bilan, kassir bozor
#: bilan). Aks holda shartnomasiz sotuvchi yoki portfelsiz pattachi paydo
#: bo'lardi va hisob-kitob buzilardi.
SELF_SERVICE_ROLES = frozenset({Role.SELLER})


def assignable_roles(access) -> list[str]:
    """Admin bera oladigan rollar (privilege escalation darvozasi)."""
    actor_permissions = set(access.permissions)
    return sorted(
        role
        for role, permissions in ROLE_PERMISSIONS.items()
        if role not in SELF_SERVICE_ROLES and set(permissions) <= actor_permissions
    )


def permission_matrix() -> list[dict]:
    """Rol × ruxsat jadvali — `ROLE_PERMISSIONS` dan hosil qilinadi."""
    return [
        {
            "role": role,
            "label": Role(role).label,
            "scope_level": SCOPE_BY_ROLE[role],
            "permissions": sorted(ROLE_PERMISSIONS[role]),
            "permission_count": len(ROLE_PERMISSIONS[role]),
        }
        for role in Role.values
    ]


def _as_id(value, label: str) -> int | None:
    if value in (None, ""):
        return None
    try:
        return int(value)
    except (TypeError, ValueError) as exc:
        raise ValidationError(f"{label} identifikatori butun son bo'lishi kerak.") from exc


def assignment_in_scope(assignment: RoleAssignment, access) -> bool:
    """Biriktirmaning O'Z qamrovi aktor qamrovida ekanini tekshiradi."""
    from apps.reports.scope import build_admin_scope

    if assignment.organization_id:
        return assignment.organization_id in access.organization_ids
    if assignment.market_id:
        return assignment.market_id in build_admin_scope(access).market_ids
    if assignment.sector_id:
        return assignment.sector_id in access.sector_ids
    return True


def _resolve_scope(role: str, access, *, organization_id, market_id, sector_id):
    """Rol darajasiga mos obyektni qamrov ichidan topadi."""
    level = SCOPE_BY_ROLE[role]
    organization_id = _as_id(organization_id, "Tashkilot")
    market_id = _as_id(market_id, "Bozor")
    sector_id = _as_id(sector_id, "Sektor")

    if level == ScopeLevel.ORGANIZATION:
        # Admin bitta tashkilotda bo'lsa (odatiy holat), tanlash shart emas.
        if not organization_id and len(access.organization_ids) == 1:
            organization_id = next(iter(access.organization_ids))
        if not organization_id:
            raise ValidationError("Bu rol tashkilot darajasida beriladi — tashkilot tanlang.")
        if int(organization_id) not in {int(i) for i in access.organization_ids}:
            raise NotFoundError("Tashkilot topilmadi.")
        organization = Organization.objects.filter(pk=organization_id).first()
        if organization is None:
            raise NotFoundError("Tashkilot topilmadi.")
        return {"organization": organization, "market": None, "sector": None}

    if level == ScopeLevel.MARKET:
        if not market_id:
            raise ValidationError("Bu rol bozor darajasida beriladi — bozor tanlang.")
        # Faqat TO'LIQ ko'rinadigan bozor: sektor darajasidagi admin
        # butun bozorga rol bera olmaydi.
        from apps.reports.scope import build_admin_scope

        if int(market_id) not in build_admin_scope(access).market_ids:
            raise NotFoundError("Bozor topilmadi.")
        market = Market.objects.filter(pk=market_id).first()
        if market is None:
            raise NotFoundError("Bozor topilmadi.")
        return {"organization": None, "market": market, "sector": None}

    if level == ScopeLevel.SECTOR:
        if not sector_id:
            raise ValidationError("Bu rol sektor darajasida beriladi — sektor tanlang.")
        if int(sector_id) not in {int(i) for i in access.sector_ids}:
            raise NotFoundError("Sektor topilmadi.")
        sector = Sector.objects.select_related("market").filter(pk=sector_id).first()
        if sector is None:
            raise NotFoundError("Sektor topilmadi.")
        return {"organization": None, "market": None, "sector": sector}

    # ScopeLevel.SELF — qamrovsiz rol.
    return {"organization": None, "market": None, "sector": None}


def _scope_label(assignment: RoleAssignment) -> str:
    if assignment.organization_id:
        return assignment.organization.name
    if assignment.market_id:
        return assignment.market.name
    if assignment.sector_id:
        return f"{assignment.sector.market.name} · {assignment.sector.code}"
    return "—"


def serialize_assignment(assignment: RoleAssignment) -> dict:
    return {
        "id": assignment.id,
        "public_id": str(assignment.public_id),
        "role": assignment.role,
        "role_label": Role(assignment.role).label,
        "scope_level": SCOPE_BY_ROLE[assignment.role],
        "scope_label": _scope_label(assignment),
        "organization_id": assignment.organization_id,
        "market_id": assignment.market_id,
        "sector_id": assignment.sector_id,
        "status": assignment.status,
        "valid_from": assignment.valid_from.isoformat() if assignment.valid_from else None,
        "valid_to": assignment.valid_to.isoformat() if assignment.valid_to else None,
        "granted_by": assignment.granted_by.full_name if assignment.granted_by_id else None,
        "revoked_by": assignment.revoked_by.full_name if assignment.revoked_by_id else None,
        "note": assignment.note,
    }


def assignments_of(user: User, *, only_active: bool = False):
    queryset = RoleAssignment.objects.filter(user=user).select_related(
        "organization", "market", "sector", "sector__market", "granted_by", "revoked_by"
    )
    if only_active:
        queryset = queryset.filter(status=RoleAssignmentStatus.ACTIVE)
    return queryset.order_by("-valid_from")


@transaction.atomic
def grant_role(
    *,
    user: User,
    role: str,
    actor: User,
    access,
    organization_id=None,
    market_id=None,
    sector_id=None,
    note: str = "",
) -> RoleAssignment:
    if role not in Role.values:
        raise ValidationError("Noma'lum rol.")
    if role in SELF_SERVICE_ROLES:
        raise ValidationError(
            "Sotuvchi roli shartnoma bilan birga beriladi — «Sotuvchi qo'shish» formasidan foydalaning."
        )
    if role not in assignable_roles(access):
        # Ataylab 403: rol mavjud, lekin bu admin uni bera olmaydi.
        raise PermissionDeniedError(
            "Bu rolni berish uchun vakolatingiz yetarli emas — unda sizda yo'q ruxsatlar bor."
        )
    if user.id == actor.id:
        raise ValidationError("O'zingizga rol bera olmaysiz.")
    from apps.users.guards import ensure_can_manage

    ensure_can_manage(access, actor, user)

    scope = _resolve_scope(
        role, access, organization_id=organization_id, market_id=market_id, sector_id=sector_id
    )

    existing = RoleAssignment.objects.active().filter(
        user=user,
        role=role,
        organization=scope["organization"],
        market=scope["market"],
        sector=scope["sector"],
    ).first()
    if existing is not None:
        raise ConflictError("Bu rol shu qamrovda allaqachon berilgan.")

    assignment = RoleAssignment.objects.create(
        user=user,
        role=role,
        organization=scope["organization"],
        market=scope["market"],
        sector=scope["sector"],
        status=RoleAssignmentStatus.ACTIVE,
        granted_by=actor,
        note=(note or "").strip()[:200],
    )

    # Pattachi roli portfelsiz ma'nosiz: biriktirma ham yaratiladi.
    if role == Role.COLLECTOR and scope["sector"] is not None:
        CollectorAssignment.objects.get_or_create(
            collector=user,
            sector=scope["sector"],
            status="ACTIVE",
            defaults={"assigned_by": actor},
        )

    audit.record(
        AuditAction.ROLE_GRANTED,
        actor=actor,
        entity_type="User",
        entity_id=user.id,
        after={
            "role": role,
            "scope_level": SCOPE_BY_ROLE[role],
            "scope": _scope_label(assignment),
            "assignment_id": assignment.id,
        },
        metadata={"note": (note or "")[:200]},
    )
    return assignment


@transaction.atomic
def revoke_role(*, user: User, assignment_id: int, actor: User, access, reason: str) -> RoleAssignment:
    reason = (reason or "").strip()
    if len(reason) < 3:
        raise ValidationError("Sabab majburiy (kamida 3 belgi).")

    assignment = RoleAssignment.objects.select_related(
        "organization", "market", "sector", "sector__market"
    ).filter(pk=assignment_id, user=user).first()
    if assignment is None or not assignment_in_scope(assignment, access):
        # Foydalanuvchi ko'rinsa ham, uning BOSHQA bozordagi rolini bu admin
        # bekor qila olmaydi — biriktirma qamrovdan tashqarida (404).
        raise NotFoundError("Rol biriktirmasi topilmadi.")
    if assignment.status != RoleAssignmentStatus.ACTIVE:
        raise ConflictError("Bu biriktirma allaqachon bekor qilingan.")
    if assignment.role not in assignable_roles(access):
        raise PermissionDeniedError("Bu rolni bekor qilish uchun vakolatingiz yetarli emas.")
    if user.id == actor.id:
        raise ValidationError("O'z rolingizni bekor qila olmaysiz.")
    from apps.users.guards import ensure_can_manage

    ensure_can_manage(access, actor, user)

    now = timezone.now()
    before = {"status": assignment.status, "role": assignment.role, "scope": _scope_label(assignment)}
    assignment.status = RoleAssignmentStatus.REVOKED
    assignment.valid_to = now
    assignment.revoked_by = actor
    assignment.revoked_at = now
    assignment.save(update_fields=["status", "valid_to", "revoked_by", "revoked_at", "updated_at"])

    if assignment.role == Role.COLLECTOR and assignment.sector_id:
        CollectorAssignment.objects.active().filter(
            collector=user, sector_id=assignment.sector_id
        ).update(status="REVOKED", valid_to=now)

    # Boshqaruv roli olib tashlansa, ochiq admin sessiyalari ham yopiladi:
    # aks holda xodim access TTL tugagunicha eski vakolat bilan ishlardi.
    from apps.users import services_admin_auth

    services_admin_auth.revoke_all_sessions(user=user, performed_by=actor)

    audit.record(
        AuditAction.ROLE_REVOKED,
        actor=actor,
        entity_type="User",
        entity_id=user.id,
        before=before,
        after={"status": assignment.status},
        metadata={"reason": reason[:200], "assignment_id": assignment.id},
    )
    return assignment
