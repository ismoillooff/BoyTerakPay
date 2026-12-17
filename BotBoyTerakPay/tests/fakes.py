"""
Testlar uchun soxta backend va soxta Telegram sessiyasi.

  * FakeBackend — httpx.MockTransport: yo'l shabloni bo'yicha javob beradi va
    har bir so'rovni (metod, yo'l, parametrlar, tana, sarlavhalar) yozib boradi.
  * MockedSession — aiogram BaseSession: Telegram'ga ketadigan har bir metodni
    yozib boradi va real bot kodini tarmoqsiz ishlatishga imkon beradi.
"""

from __future__ import annotations

import datetime as dt
import json
import re
import uuid
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

import httpx
from aiogram import Bot
from aiogram.client.session.base import BaseSession
from aiogram.methods import (
    AnswerCallbackQuery,
    EditMessageReplyMarkup,
    EditMessageText,
    SendMessage,
    TelegramMethod,
)
from aiogram.types import (
    CallbackQuery,
    Chat,
    Contact,
    Message,
    Update,
    User,
)

UID = {name: str(uuid.UUID(int=i + 1)) for i, name in enumerate([
    "contract", "contract2", "payment", "place", "place2", "declaration", "session",
    "handover", "notification", "ticket", "issue", "market", "entry", "collection",
    "sector",
])}


def hexid(name: str) -> str:
    return uuid.UUID(UID[name]).hex


# ================================================================= backend
@dataclass
class Call:
    method: str
    path: str
    params: dict
    body: dict | None
    headers: dict


@dataclass
class FakeBackend:
    routes: list[tuple[str, re.Pattern, Any, int]] = field(default_factory=list)
    calls: list[Call] = field(default_factory=list)

    def route(self, method: str, pattern: str, response: Any, status: int = 200) -> None:
        """Keyinroq qo'shilgan marshrut ustun turadi."""
        self.routes.insert(0, (method, re.compile(f"^{pattern}$"), response, status))

    def fail(self, method: str, pattern: str, status: int, code: str = "error",
             message: str = "Xato") -> None:
        self.route(method, pattern, {"error": {"code": code, "message": message,
                                               "request_id": "rid"}}, status)

    def handler(self, request: httpx.Request) -> httpx.Response:
        path = request.url.path
        for prefix in ("/api/v1/internal/bot/api", "/api/v1"):
            if path.startswith(prefix):
                path = path[len(prefix):]
                break
        body = json.loads(request.content) if request.content else None
        self.calls.append(Call(request.method, path, dict(request.url.params), body,
                               dict(request.headers)))
        for method, pattern, response, status in self.routes:
            if method == request.method and pattern.match(path):
                payload = response(request, body) if callable(response) else response
                if isinstance(payload, httpx.Response):
                    return payload
                return httpx.Response(status, json=payload)
        return httpx.Response(404, json={"error": {"code": "not_found",
                                                   "message": "So'ralgan obyekt topilmadi."}})

    def transport(self) -> httpx.MockTransport:
        return httpx.MockTransport(self.handler)

    def find(self, method: str, path_regex: str) -> list[Call]:
        pattern = re.compile(path_regex)
        return [c for c in self.calls if c.method == method and pattern.search(c.path)]


# ================================================================= telegram
class MockedSession(BaseSession):
    def __init__(self) -> None:
        super().__init__()
        self.requests: list[TelegramMethod] = []
        self._message_id = 1000

    async def close(self) -> None:  # pragma: no cover
        pass

    async def stream_content(self, *args, **kwargs):  # pragma: no cover
        yield b""

    async def make_request(self, bot: Bot, method: TelegramMethod, timeout: int | None = None):
        self.requests.append(method)
        if isinstance(method, (SendMessage, EditMessageText, EditMessageReplyMarkup)):
            self._message_id += 1
            chat_id = getattr(method, "chat_id", None) or 1
            return Message(
                message_id=getattr(method, "message_id", None) or self._message_id,
                date=dt.datetime.now(),
                chat=Chat(id=int(chat_id), type="private"),
                text=getattr(method, "text", None) or "x",
            )
        if isinstance(method, AnswerCallbackQuery):
            return True
        return True

    # ------------------------------------------------------------ yordamchilar
    def sent(self, kind=None) -> list[TelegramMethod]:
        kinds = kind or (SendMessage, EditMessageText)
        return [r for r in self.requests if isinstance(r, kinds)]

    def last_view(self):
        """Oxirgi ko'rsatilgan ekran (matn + tugmalar)."""
        views = self.sent()
        assert views, "Hech qanday xabar yuborilmadi/tahrirlanmadi"
        return views[-1]

    def answers(self) -> list[AnswerCallbackQuery]:
        return [r for r in self.requests if isinstance(r, AnswerCallbackQuery)]


def buttons(view) -> list:
    markup = getattr(view, "reply_markup", None)
    if markup is None or not hasattr(markup, "inline_keyboard"):
        return []
    return [button for row in markup.inline_keyboard for button in row]


def button(view, text_part: str):
    for item in buttons(view):
        if text_part in item.text:
            return item
    raise AssertionError(f"Tugma topilmadi: {text_part!r}; bor: {[b.text for b in buttons(view)]}")


# ================================================================= update'lar
USER_ID = 5550001
_update_id = [1]


def _next_id() -> int:
    _update_id[0] += 1
    return _update_id[0]


def tg_user(user_id: int = USER_ID) -> User:
    return User(id=user_id, is_bot=False, first_name="Test", username="tester")


def message_update(text: str | None = None, *, user_id: int = USER_ID,
                   contact: Contact | None = None) -> Update:
    return Update(
        update_id=_next_id(),
        message=Message(
            message_id=_next_id(),
            date=dt.datetime.now(),
            chat=Chat(id=user_id, type="private"),
            from_user=tg_user(user_id),
            text=text,
            contact=contact,
        ),
    )


def callback_update(data: str, *, user_id: int = USER_ID, message_id: int = 777) -> Update:
    return Update(
        update_id=_next_id(),
        callback_query=CallbackQuery(
            id=str(_next_id()),
            from_user=tg_user(user_id),
            chat_instance="ci",
            data=data,
            message=Message(
                message_id=message_id,
                date=dt.datetime.now(),
                chat=Chat(id=user_id, type="private"),
                from_user=User(id=1, is_bot=True, first_name="bot"),
                text="old",
            ),
        ),
    )


Handler = Callable[[httpx.Request, dict | None], Any]
