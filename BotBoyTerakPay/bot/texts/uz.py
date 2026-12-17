"""
Foydalanuvchiga ko'rinadigan barcha matnlar.

Qoida: xato xabarlari tizim ichki tuzilishini oshkor qilmaydi. Masalan
«bu raqam bazada yo'q» o'rniga neytral formulirovka ishlatiladi — aks holda
bot orqali raqamlarni sanab chiqish mumkin bo'lardi (65-bo'lim).

Backenddan kelgan har qanday qiymat (ism, bozor, kod) HTML uchun escape
qilinadi — xabar parse_mode=HTML bilan yuboriladi.
"""

from html import escape as _escape


def _h(value) -> str:
    return _escape(str(value if value is not None else ""), quote=False)


WELCOME_UNLINKED = (
    "<b>Boyterak bozori boshqaruv tizimiga xush kelibsiz.</b>\n\n"
    "Tizimdagi akkauntingizni aniqlash uchun Telegram profilingizga "
    "bog'langan telefon raqamingizni yuboring.\n\n"
    "Quyidagi tugmani bosing — raqam avtomatik yuboriladi."
)

CONTACT_BUTTON = "📱 Telefon raqamimni yuborish"

CONTACT_MUST_BE_OWN = (
    "❗️ Faqat <b>o'zingizning</b> telefon raqamingizni yuborishingiz mumkin.\n\n"
    "Iltimos, quyidagi tugmadan foydalaning."
)

CONTACT_TYPED_MANUALLY = (
    "Telefon raqamini qo'lda yozish orqali tasdiqlab bo'lmaydi.\n\n"
    "Iltimos, <b>«📱 Telefon raqamimni yuborish»</b> tugmasini bosing."
)

PHONE_NOT_FOUND = (
    "Telefon raqamingiz tizimda topilmadi.\n\n"
    "Ro'yxatdan o'tish administrator orqali amalga oshiriladi. "
    "Iltimos, bozor ma'muriyatiga murojaat qiling."
)

ACCOUNT_BLOCKED = (
    "Akkauntingiz vaqtincha faol emas.\n\n"
    "Iltimos, bozor ma'muriyatiga murojaat qiling."
)

REBIND_BLOCKED = (
    "Ushbu akkaunt boshqa Telegram profiliga ulangan.\n\n"
    "Xavfsizlik sababli uni avtomatik ko'chirib bo'lmaydi. "
    "Iltimos, administratorga murojaat qiling."
)

TELEGRAM_TAKEN = (
    "Ushbu Telegram profili boshqa akkauntga ulangan.\n\n"
    "Iltimos, administratorga murojaat qiling."
)

NO_ROLE = (
    "Akkauntingiz topildi, lekin sizga hali hech qanday vazifa "
    "biriktirilmagan.\n\n"
    "Iltimos, bozor ma'muriyatiga murojaat qiling."
)

BACKEND_UNAVAILABLE = (
    "Hozircha tizimga ulanib bo'lmadi. Bir necha daqiqadan so'ng "
    "qayta urinib ko'ring."
)

RATE_LIMITED = "Iltimos, birozdan so'ng qayta urinib ko'ring."

MINI_APP_NOT_CONFIGURED = (
    "\n\n⚠️ <i>Mini App manzili hali sozlanmagan (development rejimi).</i>"
)

PANEL_BUTTONS = {
    "seller": "🏪 Sotuvchi panelini ochish",
    "collector": "💼 Pattachi panelini ochish",
    "cashier": "🏦 Kassir panelini ochish",
}

HELP = (
    "<b>Yordam</b>\n\n"
    "/start — kabinetga kirish va asosiy menyu\n"
    "/menu — asosiy menyuni qayta ochish\n\n"
    "Bot to'liq tugmalar orqali boshqariladi: bo'limni tanlang, ma'lumotni "
    "ko'ring, amalni tasdiqlang. Murakkab ko'rinishlar uchun «📱 Mini App» "
    "tugmasi mavjud.\n\n"
    "Savollar bo'yicha bozor ma'muriyatiga murojaat qiling."
)


def greet_seller(name: str, seller: dict | None) -> str:
    text = f"Assalomu alaykum, <b>{_h(name)}</b>.\n\nAkkauntingiz muvaffaqiyatli aniqlandi."
    if not seller:
        return (
            text
            + "\n\n<i>Faol savdo joyi topilmadi.</i>\n"
            "Shartnomangiz holati bo'yicha ma'muriyatga murojaat qiling."
        )
    primary = seller["primary"]
    text += (
        f"\n\n🏪 Savdo joyi: <b>{_h(primary['market_place_code'])}</b>"
        f"\n📍 Bozor: {_h(primary['market_name'])}"
        f"\n🗂 Sektor: {_h(primary['sector_code'])}"
    )
    extra = len(seller.get("places", [])) - 1
    if extra > 0:
        text += f"\n<i>va yana {extra} ta savdo joyi</i>"
    return text


def greet_collector(name: str, collector: dict | None) -> str:
    text = (
        f"Assalomu alaykum, <b>{_h(name)}</b>.\n\n"
        "Siz <b>pattachi</b> sifatida tizimga kirdingiz."
    )
    if not collector:
        return (
            text
            + "\n\n<i>Sizga hali hech qanday sektor biriktirilmagan.</i>\n"
            "Ma'muriyatga murojaat qiling."
        )
    sectors = ", ".join(_h(s["sector_code"]) for s in collector["sectors"])
    market = _h(collector["sectors"][0]["market_name"])
    return (
        text
        + f"\n\n📍 Bozor: {market}\n🗂 Hududingiz: <b>{sectors}</b>"
    )


def greet_cashier(name: str) -> str:
    return (
        f"Assalomu alaykum, <b>{_h(name)}</b>.\n\n"
        "Siz <b>kassir</b> sifatida tizimga kirdingiz."
    )


def greet_multi(name: str, panels: list[str]) -> str:
    names = {"seller": "Sotuvchi", "collector": "Pattachi", "cashier": "Kassir"}
    listed = ", ".join(names.get(p, p) for p in panels)
    return (
        f"Assalomu alaykum, <b>{_h(name)}</b>.\n\n"
        f"Sizda bir nechta vazifa mavjud: <b>{listed}</b>."
    )
