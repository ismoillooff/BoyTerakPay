"""
Admin panel API uchun yagona asos.

XAVFSIZLIK: global `DEFAULT_AUTHENTICATION_CLASSES` ikkala auditoriyani
(miniapp va admin) qabul qiladi. Shu sabab admin marshrutlari ataylab FAQAT
`admin` auditoriyali tokenni tan oladi — aks holda Mini App tokeni bilan
kelgan CASHIER yoki COLLECTOR ruxsat nomlari mos kelgani uchungina admin
ma'lumotlarini o'qiy olardi (76-bo'lim: Telegram identifikatsiyasi admin
panel uchun yetarli emas).

Mini App tokeni bu yerda `None` qaytaradi (autentifikatsiya yo'q) → 401.
"""

from __future__ import annotations

from rest_framework.views import APIView

from apps.roles.permissions import RequirePermission
from core.authentication import AdminJWTAuthentication

ADMIN_AUTHENTICATION_CLASSES = [AdminJWTAuthentication]


class AdminAPIView(APIView):
    """Barcha /api/v1/admin/ va /api/v1/billing/ view'lari shundan meros oladi."""

    authentication_classes = ADMIN_AUTHENTICATION_CLASSES
    permission_classes = [RequirePermission]
