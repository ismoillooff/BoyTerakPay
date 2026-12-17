"""
Admin panel — rol boshqaruvi.

Ilgari rol faqat Django admin (`/django-admin/`) orqali o'zgartirilardi;
u esa RBAC qamrovini hurmat qilmaydi va `MARKET_ADMIN` u yerga kira
olmaydi. Bu modul o'sha bo'shliqni yopadi.

Qoidalar `services_admin_roles` da (privilege escalation + qamrov).
View'lar yupqa: tekshiruv, chaqiruv, javob.
"""

from __future__ import annotations

from rest_framework.response import Response

from apps.roles.constants import Permission
from apps.roles.permissions import RequirePermission
from apps.users import services_admin_roles as roles_service
from apps.users.views_admin import _visible_users
from core.admin_views import AdminAPIView
from core.exceptions import NotFoundError, ValidationError


def _user_or_404(request, public_id):
    user = _visible_users(request.access).filter(public_id=public_id).first()
    if user is None:
        # Qamrovdan tashqari — 404 (obyekt borligini oshkor qilmaymiz).
        raise NotFoundError("Foydalanuvchi topilmadi.")
    return user


class RoleCatalogView(AdminAPIView):
    """
    GET /api/v1/admin/roles/

    Ruxsat matritsasi (`ROLE_PERMISSIONS` dan hosil qilinadi) va shu admin
    BERA OLADIGAN rollar ro'yxati. Faqat o'qish.
    """

    permission_classes = [RequirePermission]
    required_permission = Permission.USER_VIEW

    def get(self, request):
        return Response({
            "roles": roles_service.permission_matrix(),
            "permissions": [
                {"value": value, "label": label} for value, label in Permission.choices
            ],
            "assignable": roles_service.assignable_roles(request.access),
            "self_service_roles": sorted(roles_service.SELF_SERVICE_ROLES),
        })


class UserRoleListView(AdminAPIView):
    """GET/POST /api/v1/admin/users/{uuid}/roles/"""

    permission_classes = [RequirePermission]
    required_permission = Permission.USER_VIEW

    def get(self, request, public_id):
        user = _user_or_404(request, public_id)
        # Boshqa bozordagi biriktirmalar (qaysi bozorda kim ekani) oshkor qilinmaydi.
        return Response({
            "results": [
                roles_service.serialize_assignment(a)
                for a in roles_service.assignments_of(user)
                if roles_service.assignment_in_scope(a, request.access)
            ],
            "assignable": roles_service.assignable_roles(request.access),
        })

    def post(self, request, public_id):
        # Yozish uchun boshqa ruxsat kerak — GET bilan bir xil emas.
        if not request.access.has_permission(Permission.ROLE_ASSIGN):
            from core.exceptions import PermissionDeniedError

            raise PermissionDeniedError("Rol berish uchun ruxsat yo'q.")

        user = _user_or_404(request, public_id)
        role = (request.data.get("role") or "").strip().upper()
        if not role:
            raise ValidationError("Rol tanlanishi kerak.")

        assignment = roles_service.grant_role(
            user=user,
            role=role,
            actor=request.user,
            access=request.access,
            organization_id=request.data.get("organization_id") or None,
            market_id=request.data.get("market_id") or None,
            sector_id=request.data.get("sector_id") or None,
            note=request.data.get("note", ""),
        )
        return Response(roles_service.serialize_assignment(assignment), status=201)


class UserRoleRevokeView(AdminAPIView):
    """POST /api/v1/admin/users/{uuid}/roles/{id}/revoke/"""

    permission_classes = [RequirePermission]
    required_permission = Permission.ROLE_ASSIGN

    def post(self, request, public_id, assignment_id):
        user = _user_or_404(request, public_id)
        assignment = roles_service.revoke_role(
            user=user,
            assignment_id=assignment_id,
            actor=request.user,
            access=request.access,
            reason=request.data.get("reason", ""),
        )
        return Response(roles_service.serialize_assignment(assignment))
