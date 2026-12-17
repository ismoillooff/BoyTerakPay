"""
Inline navigatsiya dvigateli (104-105, 112-113-bo'limlar).

Har bir ekran = matn + inline klaviatura. Ekranlar registrda kod bo'yicha
saqlanadi:

    @screen("s.debt", role=SELLER)
    async def seller_debt(ctx) -> Screen: ...

Navigatsiya ishlovchisi (handlers/navigation.py) har bir callback uchun:

    ACK -> (moliyaviy bo'lsa: ⏳ holat) -> backend session (identity + holat
    + rol) -> rol darvozasi -> ekran -> xabarni TAHRIRLASH

Rol darvozasi faqat UX: haqiqiy ruxsat, qamrov va egalik backendda
tekshiriladi (110-bo'lim).
"""

from __future__ import annotations

import logging
import math
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field

from aiogram import Bot
from aiogram.exceptions import TelegramBadRequest
from aiogram.fsm.context import FSMContext
from aiogram.types import (
    CallbackQuery,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    Message,
    WebAppInfo,
)

from bot.api import BackendClient, BackendError, UserApi
from bot.callbacks import Nav, compact_id, expand_id
from bot.config import settings
from bot.services.pending import PendingStore
from bot.states import Input

logger = logging.getLogger("boyterakpay.bot.screens")

SELLER, COLLECTOR, CASHIER = "seller", "collector", "cashier"
ROLE_PREFIX = {SELLER: "s", COLLECTOR: "c", CASHIER: "k"}
ROLE_TITLE = {SELLER: "Sotuvchi", COLLECTOR: "Pattachi", CASHIER: "Kassir"}

MESSAGE_LIMIT = 4000  # Telegram 4096 — HTML teglar uchun zaxira bilan

# ================================================================= ekran
@dataclass
class Screen:
    text: str
    rows: list[list[InlineKeyboardButton]] = field(default_factory=list)
    #: False — joriy xabar tahrirlanmaydi, YANGI xabar yuboriladi (kvitansiya,
    #: muhim natija, matn kiritishga javob).
    replace: bool = True
    #: Telefon so'rash kerak (reply klaviatura faqat yangi xabarda ishlaydi).
    contact_request: bool = False

    @property
    def markup(self) -> InlineKeyboardMarkup | None:
        rows = [r for r in self.rows if r]
        return InlineKeyboardMarkup(inline_keyboard=rows) if rows else None


class ScreenError(Exception):
    """Foydalanuvchiga ko'rsatiladigan tayyor xabar (masalan, eskirgan amal)."""

    def __init__(self, text: str, *, back: InlineKeyboardButton | None = None):
        super().__init__(text)
        self.text = text
        self.back = back


# ================================================================= tugmalar
def b(text: str, s: str, i: str = "", p: int = 0, f: str = "") -> InlineKeyboardButton:
    """Callback tugma. 64 bayt chegarasidan oshsa filtr tashlab yuboriladi."""
    try:
        data = Nav(s=s, i=i, p=p, f=f).pack()
    except ValueError:
        data = Nav(s=s, i=i, p=p).pack()
    if len(data.encode()) > 64:
        data = Nav(s=s, i=i).pack()
    return InlineKeyboardButton(text=text, callback_data=data)


def url_button(text: str, href: str | None) -> InlineKeyboardButton | None:
    """Telegram URL tugmasi faqat http(s)/tg sxemasi bilan ishlaydi."""
    if not href or not str(href).startswith(("https://", "http://", "tg://")):
        return None
    return InlineKeyboardButton(text=text, url=str(href))


def webapp_button(text: str, route: str = "") -> InlineKeyboardButton | None:
    """
    Mini App tugmasi. Manzil ENVIRONMENT'dan olinadi (hardcode yo'q) va faqat
    HTTPS bo'lsa beriladi — aks holda Telegram butun xabarni rad etadi.
    """
    base = settings.mini_app_url
    if not base.startswith("https://"):
        return None
    href = settings.mini_app_route(route) if route else base
    return InlineKeyboardButton(text=text, web_app=WebAppInfo(url=href))


class Kb:
    """Klaviatura yig'uvchi. `None` tugmalar avtomatik tashlab yuboriladi."""

    def __init__(self) -> None:
        self.rows: list[list[InlineKeyboardButton]] = []

    def row(self, *buttons: InlineKeyboardButton | None) -> "Kb":
        clean = [x for x in buttons if x is not None]
        if clean:
            self.rows.append(clean)
        return self

    def grid(self, buttons: list[InlineKeyboardButton | None], width: int = 2) -> "Kb":
        clean = [x for x in buttons if x is not None]
        for start in range(0, len(clean), width):
            self.rows.append(clean[start:start + width])
        return self

    def pager(self, s: str, page: int, pages: int, *, i: str = "", f: str = "") -> "Kb":
        if pages <= 1:
            return self
        return self.row(
            b("◀️", s, i=i, p=page - 1, f=f) if page > 1 else b("·", "noop"),
            b(f"{page}/{pages}", "noop"),
            b("▶️", s, i=i, p=page + 1, f=f) if page < pages else b("·", "noop"),
        )

    def nav(
        self,
        role: str | None,
        *,
        back: InlineKeyboardButton | None = None,
        refresh: InlineKeyboardButton | None = None,
    ) -> "Kb":
        return self.row(back, refresh, home_button(role))

    def build(self) -> list[list[InlineKeyboardButton]]:
        return self.rows


def home_button(role: str | None) -> InlineKeyboardButton:
    code = f"{ROLE_PREFIX[role]}.menu" if role in ROLE_PREFIX else "home"
    return b("🏠 Bosh menu", code)


def back_button(s: str, i: str = "", p: int = 0, f: str = "") -> InlineKeyboardButton:
    return b("◀️ Orqaga", s, i=i, p=p, f=f)


def refresh_button(s: str, i: str = "", p: int = 0, f: str = "") -> InlineKeyboardButton:
    return b("🔄 Yangilash", s, i=i, p=p, f=f)


# ================================================================= kontekst
@dataclass
class Ctx:
    backend: BackendClient
    tg_id: int
    session: dict
    api: UserApi
    nav: Nav
    state: FSMContext
    pending: PendingStore
    #: Matn kiritish ishlovchisi uchun FSM'da saqlangan parametrlar.
    params: dict = field(default_factory=dict)

    @property
    def panels(self) -> list[str]:
        return list(self.session.get("panels") or [])

    @property
    def full_name(self) -> str:
        return str((self.session.get("user") or {}).get("full_name") or "")

    def uuid(self) -> str:
        """Callback'dagi ID -> UUID. Noto'g'ri bo'lsa «topilmadi» (API'ga yuborilmaydi)."""
        value = expand_id(self.nav.i)
        if value is None:
            raise ScreenError("Ma'lumot topilmadi yoki sizga tegishli emas.")
        return value

    async def get_data(self, key: str, default=None):
        return (await self.state.get_data()).get(key, default)

    async def set_data(self, **values) -> None:
        await self.state.update_data(**values)

    # ------------------------------------------------------------ amallar
    def prepare(self, action: str, **params) -> str:
        """Tasdiqlash oynasi uchun amal + idempotency kaliti. Qaytadi: qisqa kalit."""
        return self.pending.put(self.tg_id, action, params).token

    def pending_item(self, action: str):
        item = self.pending.get(self.tg_id, self.nav.i, action)
        if item is None:
            raise ScreenError(STALE)
        return item

    async def execute(self, action: str, call):
        """
        Tasdiqlangan amalni BIR MARTA bajaradi.

        Qaytadi: (amal, natija, takroriy). Takroriy bosishda backendga qayta
        so'rov YUBORILMAYDI — saqlangan natija ko'rsatiladi. Parallel bosish
        lock'ga uriladi (ActionBusy).
        """
        from bot.services.pending import ActionBusy

        item = self.pending_item(action)
        if item.lock.locked():
            raise ActionBusy()
        async with item.lock:
            if item.result is not None:
                return item, item.result, True
            result = await call(item)
            item.result = result
            return item, result, False

    async def done_input(self) -> None:
        await self.state.set_state(None)
        await self.state.update_data(input=None)

    async def ask(self, kind: str, **params) -> None:
        """Matn kiritishni kutish holatiga o'tish (FSM faqat shu yerda)."""
        await self.state.set_state(Input.text)
        await self.state.update_data(input={"kind": kind, "params": params})


ScreenFn = Callable[[Ctx], Awaitable[Screen]]
InputFn = Callable[[Ctx, str], Awaitable[Screen]]


@dataclass(frozen=True)
class ScreenDef:
    code: str
    fn: ScreenFn
    role: str | None
    financial: bool


@dataclass(frozen=True)
class InputDef:
    kind: str
    fn: InputFn
    role: str | None


REGISTRY: dict[str, ScreenDef] = {}
INPUTS: dict[str, InputDef] = {}


def screen(code: str, *, role: str | None = None, financial: bool = False):
    def decorator(fn: ScreenFn) -> ScreenFn:
        if code in REGISTRY:
            raise RuntimeError(f"Ekran kodi takrorlandi: {code}")
        REGISTRY[code] = ScreenDef(code=code, fn=fn, role=role, financial=financial)
        return fn

    return decorator


def text_input(kind: str, *, role: str | None = None):
    def decorator(fn: InputFn) -> InputFn:
        if kind in INPUTS:
            raise RuntimeError(f"Kiritish turi takrorlandi: {kind}")
        INPUTS[kind] = InputDef(kind=kind, fn=fn, role=role)
        return fn

    return decorator


# ================================================================= xatolar
UNAVAILABLE = "⚠️ Hozir ma'lumotni olishning imkoni bo'lmadi."
FORBIDDEN = "⛔️ Bu amal uchun ruxsatingiz yo'q."
NOT_FOUND = "🔎 Ma'lumot topilmadi yoki sizga tegishli emas."
RATE_LIMITED = "⏳ Juda ko'p so'rov. Birozdan so'ng qayta urinib ko'ring."
SESSION_EXPIRED = "🔐 Sessiya yangilanishi kerak. /start ni bosing."
STALE = "⌛️ Bu tugma eskirgan yoki amal muddati tugagan.\nIltimos, menyudan qaytadan boshlang."


def error_screen(exc: BackendError, *, retry: InlineKeyboardButton | None, role: str | None) -> Screen:
    """Backend xatosi -> xavfsiz foydalanuvchi matni. Traceback hech qachon chiqmaydi."""
    kb = Kb()
    if exc.forbidden:
        text = FORBIDDEN
    elif exc.not_found:
        text = NOT_FOUND
    elif exc.rate_limited:
        text = RATE_LIMITED
        kb.row(retry and _retry(retry))
    elif exc.unauthorized:
        text = SESSION_EXPIRED
    elif exc.business:
        from bot.formatters import h

        text = f"⚠️ {h(exc.message)}"
    else:
        text = UNAVAILABLE
        kb.row(retry and _retry(retry))
    kb.nav(role)
    return Screen(text, kb.build())


def _retry(button: InlineKeyboardButton) -> InlineKeyboardButton:
    return InlineKeyboardButton(text="🔄 Qayta urinish", callback_data=button.callback_data)


def stale_screen(role: str | None = None) -> Screen:
    return Screen(STALE, Kb().nav(role).build())


# ================================================================= sahifalash
def page_info(payload: dict, page: int) -> tuple[list, int, int]:
    """DRF sahifali javobi -> (natijalar, joriy sahifa, sahifalar soni)."""
    results = list(payload.get("results") or [])
    count = int(payload.get("count") or 0)
    pages = max(1, math.ceil(count / settings.list_page_size)) if count else 1
    return results, max(1, min(page or 1, pages)), pages


def page_params(page: int) -> dict:
    return {"page": max(1, page or 1), "page_size": settings.list_page_size}


def first_index(page: int) -> int:
    """Sahifadagi birinchi elementning umumiy tartib raqami."""
    return 1 + (max(1, page) - 1) * settings.list_page_size


def slice_page(rows: list, page: int) -> tuple[list, int, int]:
    """Backend to'liq ro'yxat qaytargan joylar uchun (masalan qarz kunlari)."""
    size = settings.list_page_size
    pages = max(1, math.ceil(len(rows) / size))
    page = max(1, min(page or 1, pages))
    return rows[(page - 1) * size: page * size], page, pages


# ================================================================= yetkazish
def _clip_message(text: str) -> str:
    if len(text) <= MESSAGE_LIMIT:
        return text
    # HTML tegini o'rtasidan kesmaslik uchun oxirgi qator chegarasida kesamiz.
    cut = text[:MESSAGE_LIMIT].rsplit("\n", 1)[0]
    return cut + "\n…"


async def deliver(bot: Bot, event: CallbackQuery | Message, view: Screen) -> None:
    """
    Ekranni ko'rsatadi: callback bo'lsa joriy xabar TAHRIRLANADI (105-bo'lim),
    aks holda yangi xabar yuboriladi.
    """
    text = _clip_message(view.text)
    markup = view.markup

    if view.contact_request:
        from bot.keyboards.contact import request_contact_keyboard

        chat_id = _chat_id(event)
        await bot.send_message(chat_id, text, reply_markup=request_contact_keyboard())
        return

    if isinstance(event, CallbackQuery) and view.replace and isinstance(event.message, Message):
        try:
            await event.message.edit_text(
                text, reply_markup=markup, disable_web_page_preview=True
            )
            return
        except TelegramBadRequest as exc:
            if "not modified" in str(exc).lower():
                return
            # Xabar juda eski / o'chirilgan — yangisini yuboramiz.
            logger.info("edit_failed reason=%s", type(exc).__name__)

    await bot.send_message(
        _chat_id(event), text, reply_markup=markup, disable_web_page_preview=True
    )


async def show_processing(event: CallbackQuery) -> None:
    """Moliyaviy tugma bosilgach — tugmalar darhol «⏳» ga almashtiriladi."""
    if not isinstance(event.message, Message):
        return
    try:
        await event.message.edit_reply_markup(
            reply_markup=InlineKeyboardMarkup(
                inline_keyboard=[[b("⏳ Bajarilmoqda…", "noop")]]
            )
        )
    except TelegramBadRequest:
        pass


def _chat_id(event: CallbackQuery | Message) -> int:
    if isinstance(event, CallbackQuery):
        if isinstance(event.message, Message):
            return event.message.chat.id
        return event.from_user.id
    return event.chat.id


__all__ = [
    "CASHIER", "COLLECTOR", "SELLER", "ROLE_PREFIX", "ROLE_TITLE",
    "Ctx", "Kb", "Screen", "ScreenError", "INPUTS", "REGISTRY",
    "b", "back_button", "compact_id", "deliver", "error_screen", "home_button",
    "first_index", "page_info", "page_params", "refresh_button", "screen", "show_processing",
    "slice_page", "stale_screen", "text_input", "url_button", "webapp_button",
]
