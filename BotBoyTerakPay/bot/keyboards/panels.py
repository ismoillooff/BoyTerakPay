"""Mini App panellarini ochuvchi inline klaviatura."""

from __future__ import annotations

from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup, WebAppInfo

from bot.config import settings
from bot.texts import uz


def mini_app_available() -> bool:
    """
    Telegram WebApp tugmasi FAQAT https manzil bilan ishlaydi.

    Development'da manzil http://localhost bo'lishi mumkin — bunday holda
    tugma yuborilsa Telegram butun xabarni rad etadi. Shuning uchun oldindan
    tekshiramiz va foydalanuvchiga tushunarli holat ko'rsatamiz.
    """
    return settings.mini_app_url.startswith("https://")


def panels_keyboard(panels: list[str]) -> InlineKeyboardMarkup | None:
    """Rolga mos Mini App tugmalari. Manzil sozlanmagan bo'lsa None."""
    if not panels or not mini_app_available():
        return None

    rows = [
        [
            InlineKeyboardButton(
                text=uz.PANEL_BUTTONS[panel],
                web_app=WebAppInfo(url=settings.panel_url(panel)),
            )
        ]
        for panel in panels
        if panel in uz.PANEL_BUTTONS
    ]
    return InlineKeyboardMarkup(inline_keyboard=rows) if rows else None
