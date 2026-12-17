"""So'rov identifikatorini o'rnatuvchi middleware."""

from __future__ import annotations

from core.context import (
    CHANNEL_ADMIN,
    CHANNEL_MINIAPP,
    CHANNEL_PROVIDER,
    get_request_id,
    new_request_id,
    set_channel,
    set_request_id,
)

#: Tokensiz kirish nuqtalari (login, provayder callbacklari) — kanal yo'l
#: bo'yicha. Token bilan kelgan so'rovda autentifikatsiya sinfi ustun yozadi.
PATH_CHANNELS = (
    ("/api/v1/payments/", CHANNEL_PROVIDER),
    ("/api/v1/webhooks/", CHANNEL_PROVIDER),
    ("/api/v1/auth/admin/", CHANNEL_ADMIN),
    ("/api/v1/auth/telegram/miniapp/", CHANNEL_MINIAPP),
)


def _channel_for_path(path: str) -> str:
    return next((channel for prefix, channel in PATH_CHANNELS if path.startswith(prefix)), "")

HEADER = "HTTP_X_REQUEST_ID"


class RequestIDMiddleware:
    """
    Har bir so'rovga kuzatuv identifikatori biriktiradi.

    Tashqi X-Request-ID sarlavhasi qabul qilinadi (nginx/kuzatuv zanjiri uchun),
    lekin ishonchsiz kirish bo'lgani uchun uzunligi cheklanadi.
    """

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        incoming = (request.META.get(HEADER) or "")[:64]
        request_id = incoming or new_request_id()
        set_request_id(request_id)
        request.request_id = request_id
        # Kanal har so'rovda NOLdan: autentifikatsiya sinfi keyin o'rnatadi.
        set_channel(_channel_for_path(request.path))
        from apps.audit import services as audit

        # Oldingi so'rovdan qolgan rad etish navbati bu so'rovga o'tmasin.
        audit.reset_denied()

        try:
            response = self.get_response(request)
            response["X-Request-ID"] = get_request_id()
            return response
        finally:
            # Rad etilgan urinishlar auditi (servis tranzaksiyasi rollback
            # bo'lgan bo'lsa ham) — so'rov oxirida, har qanday tranzaksiyadan
            # tashqarida yoziladi. Istisnoni o'zi ushlab 200 qaytaradigan
            # yo'llar (Click/Payme) uchun ham shu nuqta ishlaydi.
            audit.flush_denied()
            audit.reset_denied()
            # Oqim keyingi ishga (boshqa so'rov yoki fon vazifasi) eski
            # so'rov identifikatori/kanali bilan o'tib ketmasin.
            set_request_id("")
            set_channel("")
