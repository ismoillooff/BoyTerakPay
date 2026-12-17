"""
DRF ruxsat sinflari.

`RequirePermission` yagona darvoza: view'da faqat kerakli Permission ko'rsatiladi,
rol nomlari view'lar bo'ylab tarqalmaydi.
"""

from __future__ import annotations

from rest_framework.permissions import BasePermission

from apps.roles.constants import Role


class RequirePermission(BasePermission):
    """
    View'da shunday ishlatiladi:

        class QRCreateView(APIView):
            permission_classes = [RequirePermission]
            required_permission = Permission.QR_CREATE
    """

    message = "Bu amal uchun ruxsat yo'q."

    def has_permission(self, request, view) -> bool:
        required = getattr(view, "required_permission", None)
        if required is None:
            raise AssertionError(
                f"{view.__class__.__name__} da `required_permission` ko'rsatilmagan."
            )
        context = getattr(request, "access", None)
        if context is None:
            return False
        return context.has_permission(str(required))


class RequireRole(BasePermission):
    """
    Panel darajasidagi qo'pol filtr (masalan /collector/* faqat COLLECTOR uchun).

    Bu Permission tekshiruvini ALMASHTIRMAYDI — u faqat marshrut darajasidagi
    birinchi to'siq.
    """

    message = "Bu bo'lim sizning rolingiz uchun ochiq emas."

    def has_permission(self, request, view) -> bool:
        required = getattr(view, "required_roles", None)
        if not required:
            raise AssertionError(
                f"{view.__class__.__name__} da `required_roles` ko'rsatilmagan."
            )
        context = getattr(request, "access", None)
        if context is None:
            return False
        return any(context.has_role(str(r)) for r in required)


class IsSeller(RequireRole):
    def has_permission(self, request, view) -> bool:
        context = getattr(request, "access", None)
        return bool(context and context.has_role(Role.SELLER))


class IsCollector(RequireRole):
    def has_permission(self, request, view) -> bool:
        context = getattr(request, "access", None)
        return bool(context and context.has_role(Role.COLLECTOR))


class IsCashier(RequireRole):
    def has_permission(self, request, view) -> bool:
        context = getattr(request, "access", None)
        return bool(context and context.has_role(Role.CASHIER))
