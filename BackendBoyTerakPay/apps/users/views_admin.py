"""Admin panel — foydalanuvchilarni boshqarish."""

from __future__ import annotations

from django.db.models import Q
from rest_framework.response import Response

from core.admin_views import AdminAPIView
from apps.reports.scope import build_admin_scope

from apps.contracts.models import ContractStatus
from apps.roles.constants import Permission, Role
from apps.roles.models import RoleAssignment
from apps.roles.permissions import RequirePermission
from apps.users import services, services_admin
from apps.users.models import User
from apps.users.seller_control import scoped_tenant_ids, seller_control
from apps.users.serializers import (
    AdminUserListSerializer,
    CollectorCreateSerializer,
    ReasonSerializer,
    SellerCreateSerializer,
    SetPasswordSerializer,
)
from apps.reports.cash_chain_views import EXPORT_LIMIT, wants_csv
from core.exceptions import NotFoundError
from core.pagination import DefaultPagination

ORG_LEVEL = {Role.OWNER, Role.SUPER_ADMIN, Role.AUDITOR}


def _visible_users(access):
    """
    Foydalanuvchi ko'ra oladigan hisoblar.

    Tashkilot darajasidagi rollar hammani ko'radi. Bozor/sektor darajasidagi
    rollar faqat o'z qamrovidagi rol biriktirmasiga ega hisoblarni ko'radi.
    """
    queryset = User.objects.all()
    if access.roles & ORG_LEVEL:
        return queryset

    visible_ids = RoleAssignment.objects.active().filter(
        Q(sector_id__in=list(access.sector_ids))
        | Q(market_id__in=sorted(build_admin_scope(access).market_ids))
    ).values_list("user_id", flat=True)

    # Sotuvchilar qamrovga savdo joyi orqali kiradi (rol biriktirmasi qamrovsiz).
    seller_ids = User.objects.filter(
        tenants__contracts__status=ContractStatus.ACTIVE,
        tenants__contracts__market_place__sector_id__in=list(access.sector_ids),
    ).values_list("id", flat=True)

    return queryset.filter(Q(id__in=visible_ids) | Q(id__in=seller_ids)).distinct()


def _serialize(users) -> list[dict]:
    """N+1 siz: rollar va savdo joylari oldindan yig'iladi."""
    user_ids = [u.id for u in users]

    roles: dict[int, list[str]] = {}
    for row in RoleAssignment.objects.active().filter(user_id__in=user_ids).values(
        "user_id", "role"
    ):
        roles.setdefault(row["user_id"], []).append(row["role"])

    places: dict[int, list[str]] = {}
    from apps.contracts.models import RentalContract

    for row in RentalContract.objects.filter(
        tenant__user_id__in=user_ids, status=ContractStatus.ACTIVE
    ).values("tenant__user_id", "market_place__code"):
        places.setdefault(row["tenant__user_id"], []).append(row["market_place__code"])

    return [
        {
            "public_id": u.public_id,
            "full_name": u.full_name,
            "phone_normalized": u.phone_normalized,
            "status": u.status,
            "telegram_link_status": u.telegram_link_status,
            "telegram_user_id": u.telegram_user_id,
            "telegram_linked_at": u.telegram_linked_at,
            "roles": sorted(set(roles.get(u.id, []))),
            "places": sorted(places.get(u.id, [])),
            "has_password": u.has_usable_password(),
            "created_at": u.created_at,
        }
        for u in users
    ]


class AdminUserListView(AdminAPIView):
    """GET /api/v1/admin/users/ — ism, telefon, Telegram ID bo'yicha qidiruv."""

    permission_classes = [RequirePermission]
    required_permission = Permission.USER_VIEW

    def get(self, request):
        queryset = _visible_users(request.access)

        search = (request.query_params.get("search") or "").strip()
        if search:
            queryset = queryset.filter(
                Q(full_name__icontains=search)
                | Q(phone_normalized__icontains=search)
                | Q(telegram_username__icontains=search)
                | Q(telegram_user_id__icontains=search)
                | Q(tenants__contracts__market_place__code__icontains=search)
            ).distinct()

        if request.query_params.get("status"):
            queryset = queryset.filter(status=request.query_params["status"].upper())
        if request.query_params.get("role"):
            role = request.query_params["role"].upper()
            queryset = queryset.filter(
                id__in=RoleAssignment.objects.active().filter(role=role).values("user_id")
            )
        if request.query_params.get("telegram") == "linked":
            queryset = queryset.filter(telegram_link_status="LINKED")
        elif request.query_params.get("telegram") == "unlinked":
            queryset = queryset.exclude(telegram_link_status="LINKED")

        queryset = _apply_seller_filters(queryset, request)

        if wants_csv(request):
            return _users_csv(queryset.order_by("full_name")[:EXPORT_LIMIT], request.access)

        paginator = DefaultPagination()
        page = paginator.paginate_queryset(queryset.order_by("full_name"), request, view=self)
        return paginator.get_paginated_response(
            AdminUserListSerializer(_serialize(page), many=True).data
        )


def _apply_seller_filters(queryset, request):
    """
    Sotuvchi nazorati filtrlari: bozor, sektor, savdo turi, pattachi, qarz.

    Hammasi QAMROV ichida: `market`/`sector` faqat toraytiradi
    (`scope_from_request`), pattachi faqat qamrovdagi portfellar orasidan
    izlanadi, qarz esa qamrovdagi hisoblanmalardan hisoblanadi.
    """
    from apps.reports import metrics
    from apps.reports.analytics.people import _portfolios
    from apps.reports.scope import scope_from_request
    from apps.shops.models import MarketPlace
    from core.dates import business_today

    params = request.query_params
    active = {"tenants__contracts__status": ContractStatus.ACTIVE}

    if params.get("market") or params.get("sector"):
        scope = scope_from_request(request)
        queryset = queryset.filter(
            **active,
            tenants__contracts__market_place__sector_id__in=sorted(scope.sector_ids),
        )

    trade_type = (params.get("trade_type") or "").strip()[:120]
    if trade_type:
        queryset = queryset.filter(**active, tenants__contracts__trade_type__icontains=trade_type)

    collector_public_id = (params.get("collector") or "").strip()
    if collector_public_id:
        scope = build_admin_scope(request.access)
        collector = User.objects.filter(public_id=collector_public_id).first() \
            if _is_uuid(collector_public_id) else None
        portfolio = _portfolios(scope).get(collector.id) if collector else None
        if portfolio is None:
            return queryset.none()
        place_ids = MarketPlace.objects.filter(portfolio.q()).values("id")
        queryset = queryset.filter(**active, tenants__contracts__market_place_id__in=place_ids)

    debt = (params.get("debt") or "").strip()
    debt_min = params.get("debt_min_tiyin")
    if debt in ("has", "none") or debt_min not in (None, ""):
        from apps.reports.scope import _int_param

        minimum = _int_param(debt_min, "debt_min_tiyin") if debt_min not in (None, "") else 1
        by_tenant = metrics.outstanding_by(
            build_admin_scope(request.access), business_today(), "tenant_id"
        )
        debtor_tenants = [tid for tid, v in by_tenant.items() if v["outstanding_tiyin"] >= max(minimum, 1)]
        if debt == "none":
            queryset = queryset.exclude(tenants__id__in=debtor_tenants)
        else:
            queryset = queryset.filter(tenants__id__in=debtor_tenants)

    return queryset.distinct()


def _is_uuid(value: str) -> bool:
    import uuid

    try:
        uuid.UUID(value)
    except ValueError:
        return False
    return True


def _users_csv(users, access):
    from apps.reports.analytics.common import phone_for
    from apps.reports.analytics_views import csv_response

    rows = _serialize(list(users))
    return csv_response(
        "foydalanuvchilar.csv",
        ["Ism", "Telefon", "Holat", "Telegram", "Rollar", "Savdo joylari"],
        (
            [
                r["full_name"],
                phone_for(access, r["phone_normalized"]),
                r["status"],
                r["telegram_link_status"],
                " ".join(r["roles"]),
                " ".join(r["places"]),
            ]
            for r in rows
        ),
    )


class AdminUserDetailView(AdminAPIView):
    """
    GET /api/v1/admin/users/{public_id}/ — foydalanuvchi 360°.

    Ro'yxatdagi maydonlardan tashqari: rol biriktirmalari (qamrovi bilan),
    ijarachi profillari, shartnomalar, pattachi portfeli, kassir bozorlari,
    qarz va oxirgi to'lov, Telegram bog'lanish tarixi, audit izi.

    Hammasi bitta so'rovda — admin bir odam haqidagi savolga javob olish
    uchun besh sahifani aylanib chiqmasligi kerak.
    """

    permission_classes = [RequirePermission]
    required_permission = Permission.USER_VIEW

    def get(self, request, public_id):
        user = _visible_users(request.access).filter(public_id=public_id).first()
        if user is None:
            raise NotFoundError("Foydalanuvchi topilmadi.")

        data = _serialize([user])[0]
        # Qamrov: bir odam boshqa bozorda ham ijarachi bo'lsa, o'sha bozor
        # ijarasi/qarzi/auditi bozor adminiga ko'rinmaydi.
        tenant_ids = scoped_tenant_ids(user, request.access)
        telegram_events = [
            {
                "created_at": e.created_at,
                "event_type": e.event_type,
                "telegram_user_id": e.telegram_user_id,
                "performed_by": e.performed_by.full_name if e.performed_by else None,
                "reason": e.reason,
            }
            for e in user.telegram_link_events.select_related("performed_by")[:20]
        ]
        return Response(AdminUserListSerializer(data).data | {
            "telegram_events": telegram_events,
            "last_login": user.last_login.isoformat() if user.last_login else None,
            "notes": user.notes,
            "role_assignments": _role_assignments(user, request.access),
            "tenants": _tenants(user, tenant_ids),
            "contracts": _contracts(user, tenant_ids),
            "collector": _collector_profile(user),
            "cashier": _cashier_profile(user),
            "finance": _finance_summary(user, tenant_ids),
            "seller_control": seller_control(user, request.access),
            "active_sessions": _active_session_count(user),
            "audit_timeline": _audit_timeline(user, request.access),
        })


# ---------------------------------------------------------------- 360° bo'laklari
def _role_assignments(user: User, access) -> list[dict]:
    from apps.users import services_admin_roles as roles_service

    return [
        roles_service.serialize_assignment(a)
        for a in roles_service.assignments_of(user)[:50]
        if roles_service.assignment_in_scope(a, access)
    ]


def _tenants(user: User, tenant_ids: list[int]) -> list[dict]:
    from apps.tenants.models import Tenant

    return [
        {
            "id": tenant.id,
            "public_id": str(tenant.public_id),
            "display_name": tenant.name,
            "market": tenant.market.name,
            "market_id": tenant.market_id,
            "status": tenant.status,
        }
        for tenant in Tenant.objects.select_related("market").filter(user=user, id__in=tenant_ids)
    ]


def _contracts(user: User, tenant_ids: list[int]) -> list[dict]:
    from apps.contracts.models import RentalContract

    rows = (
        RentalContract.objects.select_related("market_place__sector__market", "tenant")
        .filter(tenant__user=user, tenant_id__in=tenant_ids)
        .order_by("-start_date")[:50]
    )
    return [
        {
            "public_id": str(c.public_id),
            "market_place": c.market_place.code,
            "sector": c.market_place.sector.code,
            "market": c.market_place.sector.market.name,
            "daily_rate_tiyin": c.daily_rate,
            "trade_type": c.trade_type,
            "start_date": str(c.start_date),
            "end_date": str(c.end_date) if c.end_date else None,
            "status": c.status,
        }
        for c in rows
    ]


def _collector_profile(user: User) -> dict | None:
    from apps.collectors.models import CollectorAssignment

    assignments = list(
        CollectorAssignment.objects.select_related("sector__market")
        .filter(collector=user)
        .order_by("-valid_from")[:50]
    )
    if not assignments:
        return None
    return {
        "assignments": [
            {
                "id": a.id,
                "sector_id": a.sector_id,
                "sector": a.sector.code,
                "sector_name": a.sector.name,
                "market": a.sector.market.name,
                "status": a.status,
                "valid_from": a.valid_from.isoformat() if a.valid_from else None,
                "valid_to": a.valid_to.isoformat() if a.valid_to else None,
            }
            for a in assignments
        ],
        "active_sectors": sum(1 for a in assignments if a.status == "ACTIVE"),
    }


def _cashier_profile(user: User) -> dict | None:
    markets = [
        {"id": a.market_id, "name": a.market.name}
        for a in RoleAssignment.objects.active()
        .select_related("market")
        .filter(user=user, role=Role.CASHIER, market__isnull=False)
    ]
    if not markets:
        return None
    return {"markets": markets}


def _finance_summary(user: User, tenant_ids: list[int]) -> dict | None:
    """Sotuvchi bo'lsa: qarz, to'lovlar soni, oxirgi to'lov. Aks holda None."""
    from apps.billing.debt import compute_debt
    from apps.payments.constants import PaymentStatus
    from apps.payments.models import Payment

    if not tenant_ids:
        return None

    # Qarz SAQLANMAYDI — hisoblanadi (F-4). Bu yerda ham shu yagona
    # manbadan olinadi, alohida formula yozilmaydi.
    summaries = [compute_debt(tenant_id) for tenant_id in tenant_ids]
    outstanding = sum(s.total_due_tiyin for s in summaries)
    credit = sum(s.available_credit_tiyin for s in summaries)
    unpaid_charges = sum(s.unpaid_charge_count for s in summaries)
    overdue_days = max((s.overdue_days for s in summaries), default=0)

    confirmed = Payment.objects.filter(
        tenant_id__in=tenant_ids, status=PaymentStatus.CONFIRMED
    )
    last = confirmed.order_by("-paid_at").values_list("paid_at", flat=True).first()
    return {
        "outstanding_tiyin": outstanding,
        "available_credit_tiyin": credit,
        "unpaid_charge_count": unpaid_charges,
        "overdue_days": overdue_days,
        "confirmed_payment_count": confirmed.count(),
        "last_payment_at": last.isoformat() if last else None,
    }


def _active_session_count(user: User) -> int:
    from django.utils import timezone

    from apps.users.models import AdminSession

    return AdminSession.objects.filter(
        user=user, revoked_at__isnull=True, expires_at__gt=timezone.now()
    ).count()


def _audit_timeline(user: User, access) -> list[dict]:
    """Shu hisob bo'yicha so'nggi hodisalar (obyekt sifatida ham, aktor sifatida ham)."""
    from django.db.models import Q

    from apps.audit.models import AuditLog

    rows = AuditLog.objects.filter(
        Q(entity_type="User", entity_id=str(user.id)) | Q(actor_user_id=user.id)
    )
    if not (access.roles & ORG_LEVEL):
        from apps.reports.views import _scoped_audit

        rows = _scoped_audit(rows, access)
    rows = rows.order_by("-created_at")[:40]
    return [
        {
            "created_at": row.created_at.isoformat(),
            "action": row.action,
            "outcome": row.outcome,
            "actor_label": row.actor_label or None,
            "metadata": row.metadata or {},
            "before": row.before,
            "after": row.after,
        }
        for row in rows
    ]


class SellerCreateView(AdminAPIView):
    """POST /api/v1/admin/sellers/ — «CREATE SELLER» formasi (11-bo'lim)."""

    permission_classes = [RequirePermission]
    required_permission = Permission.USER_CREATE

    def post(self, request):
        serializer = SellerCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data

        result = services_admin.create_seller(
            full_name=data["full_name"],
            phone=data["phone"],
            market_place_id=data["market_place_id"],
            daily_rate_tiyin=data["daily_rate_tiyin"],
            start_date=data["start_date"],
            collector_id=data.get("collector_id"),
            notes=data.get("notes", ""),
            actor=request.user,
            access=request.access,
        )
        return Response(_serialize([result["user"]])[0], status=201)


class CollectorCreateView(AdminAPIView):
    """POST /api/v1/admin/collectors/ (12-bo'lim)."""

    permission_classes = [RequirePermission]
    required_permission = Permission.USER_CREATE

    def post(self, request):
        serializer = CollectorCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data

        result = services_admin.create_collector(
            full_name=data["full_name"],
            phone=data["phone"],
            market_id=data["market_id"],
            sector_ids=data["sector_ids"],
            notes=data.get("notes", ""),
            actor=request.user,
            access=request.access,
        )
        return Response(_serialize([result["user"]])[0], status=201)


class _UserActionView(AdminAPIView):
    permission_classes = [RequirePermission]

    def get_user(self, request, public_id) -> User:
        user = _visible_users(request.access).filter(public_id=public_id).first()
        if user is None:
            raise NotFoundError("Foydalanuvchi topilmadi.")
        # Bu sinfdagi hamma amal mutatsiya: ierarxiya darvozasi majburiy.
        from apps.users.guards import ensure_can_manage

        ensure_can_manage(request.access, request.user, user)
        return user


class UserSuspendView(_UserActionView):
    """POST /api/v1/admin/users/{public_id}/suspend/"""

    required_permission = Permission.USER_SUSPEND

    def post(self, request, public_id):
        serializer = ReasonSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        user = services_admin.suspend_user(
            user=self.get_user(request, public_id),
            actor=request.user,
            reason=serializer.validated_data["reason"],
        )
        return Response(_serialize([user])[0])


class UserReactivateView(_UserActionView):
    """POST /api/v1/admin/users/{public_id}/reactivate/"""

    required_permission = Permission.USER_SUSPEND

    def post(self, request, public_id):
        user = services_admin.reactivate_user(
            user=self.get_user(request, public_id), actor=request.user
        )
        return Response(_serialize([user])[0])


class UserTelegramUnlinkView(_UserActionView):
    """POST /api/v1/admin/users/{public_id}/telegram-unlink/ (36-bo'lim)."""

    required_permission = Permission.USER_TELEGRAM_UNLINK

    def post(self, request, public_id):
        serializer = ReasonSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        user = self.get_user(request, public_id)
        services.unlink_telegram(
            user=user, performed_by=request.user,
            reason=serializer.validated_data["reason"],
        )
        user.refresh_from_db()
        return Response(_serialize([user])[0])


class UserSetPasswordView(_UserActionView):
    """
    POST /api/v1/admin/users/{public_id}/set-password/

    Mini App'ga brauzerda (Telegram'siz) kirish uchun parol o'rnatadi.
    Parol hech qayerda qaytarilmaydi va auditga yozilmaydi.
    """

    required_permission = Permission.USER_UPDATE

    def post(self, request, public_id):
        serializer = SetPasswordSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        user = services_admin.set_user_password(
            user=self.get_user(request, public_id),
            actor=request.user,
            password=serializer.validated_data["password"],
        )
        return Response(_serialize([user])[0])
