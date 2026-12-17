"""
Backend API mijozi (Bot 2.0).

Arxitektura (79-bo'lim):

    Bot ──> /internal/bot/session/  (servis tokeni)  -> qisqa delegatsiya tokeni
    Bot ──> /internal/bot/api/{seller,collector,cashier}/ — Mini App bilan AYNAN
            o'sha view'lar, faqat ichki (nginx 404) prefiks ostida

Bot bazaga ulanmaydi va moliyaviy hisob-kitob qilmaydi: qarz, balans, holat —
hammasi backend javobidan olinadi.

Xavfsizlik:
  * token, Authorization, servis tokeni HECH QACHON logga yozilmaydi;
  * logga faqat yo'l shabloni (UUIDlarsiz), holat kodi va request_id tushadi;
  * avtomatik qayta urinish FAQAT GET uchun — POST hech qachon takrorlanmaydi
    (moliyaviy amallar backend idempotency kaliti bilan himoyalangan).
"""

from __future__ import annotations

import asyncio
import logging
import re
import uuid
from typing import Any

import httpx

from bot.api.errors import BackendError
from bot.config import settings

logger = logging.getLogger("boyterakpay.bot.api")

_UUIDISH = re.compile(r"[0-9a-fA-F]{8}-?[0-9a-fA-F]{4}-?[0-9a-fA-F]{4}-?[0-9a-fA-F]{4}-?[0-9a-fA-F]{12}")
_RETRY_STATUSES = {502, 503, 504}


def _path_template(path: str) -> str:
    """Log uchun: identifikatorlar `{id}` bilan almashtiriladi."""
    return _UUIDISH.sub("{id}", path)


def _new_request_id() -> str:
    return f"bot-{uuid.uuid4().hex[:20]}"


class BackendClient:
    """Ichki (servis tokeni) va foydalanuvchi nomidagi so'rovlar uchun yagona mijoz."""

    def __init__(self, *, transport: httpx.AsyncBaseTransport | None = None) -> None:
        internal_token = settings.bot_internal_api_token.get_secret_value()
        timeout = httpx.Timeout(settings.request_timeout_seconds, connect=5.0)
        self._internal = httpx.AsyncClient(
            base_url=settings.backend_internal_api_url.rstrip("/"),
            timeout=timeout,
            headers={"X-Internal-Token": internal_token, "Content-Type": "application/json"},
            transport=transport,
        )
        self._api = httpx.AsyncClient(
            base_url=settings.api_root,
            timeout=timeout,
            headers={"X-Internal-Token": internal_token, "Content-Type": "application/json"},
            transport=transport,
        )

    async def aclose(self) -> None:
        await self._internal.aclose()
        await self._api.aclose()

    # ------------------------------------------------------------ ichki API
    async def bot_start(self, telegram_user_id: int) -> dict:
        return await self._send(
            self._internal, "POST", "/start/", json={"telegram_user_id": telegram_user_id}
        )

    async def bot_session(self, telegram_user_id: int) -> dict:
        """Har callback/amal oldidan: identity + holat + rol BACKENDDA qayta tekshiriladi."""
        return await self._send(
            self._internal,
            "POST",
            "/session/",
            json={"telegram_user_id": telegram_user_id},
            retry=True,  # holat o'zgartirmaydi — xavfsiz qayta urinish
        )

    async def link_contact(
        self,
        *,
        from_user_id: int,
        contact_user_id: int | None,
        contact_phone: str,
        telegram_profile: dict,
    ) -> dict:
        return await self._send(
            self._internal,
            "POST",
            "/link-contact/",
            json={
                "from_user_id": from_user_id,
                "contact_user_id": contact_user_id,
                "contact_phone": contact_phone,
                "telegram_profile": telegram_profile,
            },
        )

    # ------------------------------------------------------------ foydalanuvchi nomidan
    def as_user(self, access_token: str) -> "UserApi":
        return UserApi(self, access_token)

    async def user_request(
        self,
        token: str,
        method: str,
        path: str,
        *,
        params: dict | None = None,
        json: dict | None = None,
    ) -> dict:
        return await self._send(
            self._api,
            method,
            path,
            params={k: v for k, v in (params or {}).items() if v not in (None, "")},
            json=json,
            headers={"Authorization": f"Bearer {token}"},
            retry=method == "GET",
        )

    # ------------------------------------------------------------ transport
    async def _send(
        self,
        client: httpx.AsyncClient,
        method: str,
        path: str,
        *,
        params: dict | None = None,
        json: dict | None = None,
        headers: dict | None = None,
        retry: bool = False,
    ) -> dict:
        request_id = _new_request_id()
        all_headers = {"X-Request-ID": request_id, **(headers or {})}
        attempts = 2 if retry else 1
        template = _path_template(path)

        for attempt in range(1, attempts + 1):
            try:
                response = await client.request(
                    method, path, params=params, json=json, headers=all_headers
                )
            except httpx.RequestError as exc:
                logger.warning(
                    "backend_unreachable method=%s path=%s error=%s attempt=%s rid=%s",
                    method, template, type(exc).__name__, attempt, request_id,
                )
                if attempt < attempts:
                    await asyncio.sleep(0.3)
                    continue
                raise BackendError(
                    "Server bilan aloqa yo'q.", code="unreachable", request_id=request_id
                ) from exc

            if response.status_code in _RETRY_STATUSES and attempt < attempts:
                await asyncio.sleep(0.3)
                continue

            if response.status_code >= 400:
                detail = _extract_error(response)
                logger.warning(
                    "backend_error method=%s path=%s status=%s code=%s rid=%s",
                    method, template, response.status_code, detail["code"],
                    detail["request_id"] or request_id,
                )
                raise BackendError(
                    detail["message"],
                    code=detail["code"],
                    status=response.status_code,
                    request_id=detail["request_id"] or request_id,
                )

            try:
                return response.json()
            except ValueError as exc:
                raise BackendError(
                    "Javob o'qilmadi.", code="invalid_response",
                    status=502, request_id=request_id,
                ) from exc

        raise BackendError("Server bilan aloqa yo'q.", code="unreachable")  # pragma: no cover


class UserApi:
    """Bitta foydalanuvchining delegatsiya tokeni bilan bog'langan qulay qobiq."""

    def __init__(self, client: BackendClient, token: str) -> None:
        self._client = client
        self._token = token

    def __repr__(self) -> str:  # token hech qachon repr/logga tushmasin
        return "UserApi(<token>)"

    async def get(self, path: str, **params: Any) -> dict:
        return await self._client.user_request(self._token, "GET", path, params=params)

    async def post(self, path: str, payload: dict | None = None) -> dict:
        return await self._client.user_request(self._token, "POST", path, json=payload or {})


def _extract_error(response: httpx.Response) -> dict:
    try:
        body = response.json().get("error", {})
        return {
            "code": str(body.get("code", "backend_error")),
            "message": str(body.get("message", "Xatolik yuz berdi.")),
            "request_id": str(body.get("request_id") or ""),
        }
    except Exception:  # noqa: BLE001
        return {"code": "backend_error", "message": "Xatolik yuz berdi.", "request_id": ""}
