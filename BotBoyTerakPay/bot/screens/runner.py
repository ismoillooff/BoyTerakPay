"""
Ekranni ishga tushirish: session -> rol darvozasi -> ekran -> xato xaritasi.

Har bir callback va har bir matn kiritish shu yerdan o'tadi, shuning uchun
identity, holat (ACTIVE/BLOCKED) va rol HAR SAFAR backenddan qayta olinadi
(110, 119-bo'limlar). Bot rolni callback_data'dan yoki xotiradan olmaydi.
"""

from __future__ import annotations

import logging

from aiogram import Bot
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message

from bot.api import BackendClient, BackendError
from bot.callbacks import Nav
from bot.screens.engine import (
    FORBIDDEN,
    INPUTS,
    REGISTRY,
    UNAVAILABLE,
    Ctx,
    Kb,
    Screen,
    ScreenError,
    b,
    deliver,
    error_screen,
    stale_screen,
)
from bot.services.pending import ActionBusy, PendingStore
from bot.states import Input

logger = logging.getLogger("boyterakpay.bot.runner")


async def resolve_session(backend: BackendClient, tg_id: int, *, retry: Nav | None = None):
    """(session, None) yoki (None, darvoza ekrani)."""
    try:
        payload = await backend.bot_session(tg_id)
    except BackendError:
        kb = Kb()
        if retry is not None:
            kb.row(b("🔄 Qayta urinish", retry.s, i=retry.i, p=retry.p, f=retry.f))
        kb.row(b("🏠 Bosh menu", "home"))
        return None, Screen(UNAVAILABLE, kb.build())

    state = payload.get("state")
    if state == "LINKED" and payload.get("access_token"):
        return payload, None
    if state == "NEED_CONTACT":
        from bot.texts import uz

        return None, Screen(uz.WELCOME_UNLINKED, contact_request=True)

    from bot.services.render import render_state

    text, _ = render_state(payload)
    # BLOCKED / NO_ROLE: operatsion menyu BERILMAYDI (119-bo'lim).
    return None, Screen(text)


async def run_screen(
    *,
    bot: Bot,
    event: CallbackQuery | Message,
    nav: Nav,
    backend: BackendClient,
    pending: PendingStore,
    state: FSMContext,
) -> Screen:
    """Ekranni hisoblaydi va ko'rsatadi. Natija ekranini qaytaradi (testlar uchun)."""
    tg_id = event.from_user.id
    sdef = REGISTRY.get(nav.s)
    if sdef is None:
        view = stale_screen()
        await deliver(bot, event, view)
        return view

    # Har qanday navigatsiya kutilayotgan matn kiritishni bekor qiladi.
    if await state.get_state() == Input.text.state:
        await state.set_state(None)
        await state.update_data(input=None)

    session, gate = await resolve_session(backend, tg_id, retry=nav)
    if gate is not None:
        await deliver(bot, event, gate)
        return gate

    view = await _guarded(sdef.role, session, lambda ctx: sdef.fn(ctx), Ctx(
        backend=backend,
        tg_id=tg_id,
        session=session,
        api=backend.as_user(session["access_token"]),
        nav=nav,
        state=state,
        pending=pending,
    ), retry=nav)
    await deliver(bot, event, view)
    return view


async def run_input(
    *,
    bot: Bot,
    message: Message,
    backend: BackendClient,
    pending: PendingStore,
    state: FSMContext,
) -> Screen | None:
    """FSM matn kiritishini ro'yxatdagi ishlovchiga uzatadi."""
    data = await state.get_data()
    spec = data.get("input") or {}
    idef = INPUTS.get(spec.get("kind", ""))
    if idef is None:
        await state.set_state(None)
        return None

    session, gate = await resolve_session(backend, message.from_user.id)
    if gate is not None:
        await state.set_state(None)
        await deliver(bot, message, gate)
        return gate

    ctx = Ctx(
        backend=backend,
        tg_id=message.from_user.id,
        session=session,
        api=backend.as_user(session["access_token"]),
        nav=Nav(s="input", f=""),
        state=state,
        pending=pending,
        params=dict(spec.get("params") or {}),
    )
    text = (message.text or "").strip()
    view = await _guarded(idef.role, session, lambda c: idef.fn(c, text), ctx, retry=None)
    view.replace = False  # foydalanuvchi matniga javob — yangi xabar
    await deliver(bot, message, view)
    return view


async def _guarded(role, session, call, ctx: Ctx, *, retry: Nav | None) -> Screen:
    if role and role not in (session.get("panels") or []):
        return Screen(FORBIDDEN, Kb().row(b("🏠 Bosh menu", "home")).build())
    retry_button = b("retry", retry.s, i=retry.i, p=retry.p, f=retry.f) if retry else None
    try:
        return await call(ctx)
    except ScreenError as exc:
        return Screen(exc.text, Kb().nav(role, back=exc.back).build())
    except ActionBusy:
        return Screen("⏳ Bu amal hozir bajarilmoqda. Bir necha soniya kuting.",
                      Kb().nav(role).build())
    except BackendError as exc:
        return error_screen(exc, retry=retry_button, role=role)
    except Exception:  # noqa: BLE001 — foydalanuvchiga traceback chiqmaydi
        logger.exception("screen_failed screen=%s", ctx.nav.s)
        return Screen(UNAVAILABLE, Kb().nav(role).build())
