"""Infratuzilma endpointlari."""

from django.db import connection
from rest_framework.decorators import api_view, authentication_classes, permission_classes
from rest_framework.response import Response

from core.context import get_request_id


@api_view(["GET"])
@authentication_classes([])
@permission_classes([])
def health_view(request):
    """Liveness/readiness tekshiruvi. Hech qanday maxfiy ma'lumot qaytarmaydi."""
    try:
        with connection.cursor() as cursor:
            cursor.execute("SELECT 1")
            cursor.fetchone()
        database_ok = True
    except Exception:  # noqa: BLE001 — sabab mijozga chiqmasligi kerak
        database_ok = False

    status_code = 200 if database_ok else 503
    return Response(
        {"status": "ok" if database_ok else "degraded",
         "database": database_ok,
         "request_id": get_request_id()},
        status=status_code,
    )
