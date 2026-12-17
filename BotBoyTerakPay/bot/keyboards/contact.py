"""Telefon so'rash klaviaturasi."""

from aiogram.types import KeyboardButton, ReplyKeyboardMarkup, ReplyKeyboardRemove

from bot.texts import uz


def request_contact_keyboard() -> ReplyKeyboardMarkup:
    """
    Telefonni ulashish uchun REPLY klaviatura.

    Inline tugma bilan kontakt so'rab bo'lmaydi — Telegram'da request_contact
    faqat ReplyKeyboardButton'da mavjud (14, 64-bo'limlar).
    """
    return ReplyKeyboardMarkup(
        keyboard=[[KeyboardButton(text=uz.CONTACT_BUTTON, request_contact=True)]],
        resize_keyboard=True,
        one_time_keyboard=True,
        input_field_placeholder="Tugmani bosing",
    )


def remove_keyboard() -> ReplyKeyboardRemove:
    """Kontakt olingandan keyin klaviatura olib tashlanadi (64-bo'lim)."""
    return ReplyKeyboardRemove()
