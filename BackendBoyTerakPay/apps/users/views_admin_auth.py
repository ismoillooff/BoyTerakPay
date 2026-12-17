"""Admin web autentifikatsiyasi endpointlari."""

from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.users import services_admin_auth as admin_auth
from core.admin_views import ADMIN_AUTHENTICATION_CLASSES
from apps.users.serializers import (
    AdminLoginSerializer,
    AdminRefreshSerializer,
    AdminSessionUserSerializer,
)


def _session_payload(user, context, tokens: dict) -> dict:
    return {
        **{k: v for k, v in tokens.items() if k.endswith(("token", "in"))},
        "user": AdminSessionUserSerializer(user).data,
        "roles": sorted(context.roles),
        "permissions": sorted(context.permissions),
        "scope": {
            "market_ids": sorted(context.market_ids),
            "sector_ids": sorted(context.sector_ids),
        },
    }


class AdminLoginView(APIView):
    """POST /api/v1/auth/admin/login/"""

    authentication_classes = []
    permission_classes = [AllowAny]
    throttle_scope = "admin_login"

    def post(self, request):
        serializer = AdminLoginSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        result = admin_auth.login(
            login_identifier=serializer.validated_data["login"],
            password=serializer.validated_data["password"],
            request=request,
        )
        return Response(
            _session_payload(result["user"], result["context"], result)
        )


class AdminRefreshView(APIView):
    """POST /api/v1/auth/admin/refresh/"""

    authentication_classes = []
    permission_classes = [AllowAny]
    throttle_scope = "admin_login"

    def post(self, request):
        serializer = AdminRefreshSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        result = admin_auth.refresh_session(
            refresh_token=serializer.validated_data["refresh_token"], request=request
        )
        return Response(
            _session_payload(result["user"], result["context"], result)
        )


class AdminLogoutView(APIView):
    """POST /api/v1/auth/admin/logout/"""

    authentication_classes = ADMIN_AUTHENTICATION_CLASSES

    def post(self, request):
        serializer = AdminRefreshSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        admin_auth.logout(
            refresh_token=serializer.validated_data["refresh_token"],
            actor=request.user,
            request=request,
        )
        return Response(status=204)


class AdminMeView(APIView):
    """
    GET /api/v1/auth/admin/me/

    Har chaqiruvda rol va ruxsatlar BAZADAN qayta hisoblanadi — frontend
    ularni keshlab qolmasligi uchun.
    """

    authentication_classes = ADMIN_AUTHENTICATION_CLASSES

    def get(self, request):
        context = request.access
        return Response(
            {
                "user": AdminSessionUserSerializer(request.user).data,
                "roles": sorted(context.roles),
                "permissions": sorted(context.permissions),
                "scope": {
                    "market_ids": sorted(context.market_ids),
                    "sector_ids": sorted(context.sector_ids),
                },
            }
        )
