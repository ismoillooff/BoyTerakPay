"""
Backend holatini Telegram xabariga aylantirish.

Bu YAGONA joyda holat -> matn+klaviatura moslashuvi bajariladi, shuning uchun
`/start` va kontakt oqimlari bir xil natija beradi.
"""

from __future__ import annotations

from aiogram.types import InlineKeyboardMarkup

from bot.keyboards.panels import mini_app_available, panels_keyboard
from bot.texts import uz


def render_state(payload: dict) -> tuple[str, InlineKeyboardMarkup | None]:
    """(matn, klaviatura) juftligini qaytaradi."""
    state = payload.get("state")

    if state == "PHONE_NOT_FOUND":
        return uz.PHONE_NOT_FOUND, None
    if state == "BLOCKED":
        return uz.ACCOUNT_BLOCKED, None
    if state == "REBIND_BLOCKED":
        return uz.REBIND_BLOCKED, None
    if state == "TELEGRAM_TAKEN":
        return uz.TELEGRAM_TAKEN, None
    if state == "NO_ROLE":
        return uz.NO_ROLE, None
    if state != "LINKED":
        # Kutilmagan holat — hech qanday panel berilmaydi.
        return uz.BACKEND_UNAVAILABLE, None

    name = payload.get("user", {}).get("full_name", "")
    panels = payload.get("panels", [])

    if len(panels) > 1:
        text = uz.greet_multi(name, panels)
    elif panels == ["seller"]:
        text = uz.greet_seller(name, payload.get("seller"))
    elif panels == ["collector"]:
        text = uz.greet_collector(name, payload.get("collector"))
    elif panels == ["cashier"]:
        text = uz.greet_cashier(name)
    else:
        return uz.NO_ROLE, None

    # Bot 2.0: panel tugmalari o'rniga to'liq inline menyu keyingi xabarda
    # yuboriladi (screens.common.home). Bu yerda faqat salomlashuv matni.
    keyboard = panels_keyboard(panels)
    if keyboard is None and not mini_app_available():
        text += uz.MINI_APP_NOT_CONFIGURED
    return text, keyboard
