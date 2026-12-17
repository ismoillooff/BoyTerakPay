"""Sotuvchi ekranlari uchun umumiy yordamchilar."""

from __future__ import annotations

from bot.api import BackendError
from bot.screens.engine import Ctx, ScreenError

NO_SHOP = (
    "🏪 Faol savdo joyi topilmadi.\n\n"
    "Shartnomangiz holati bo'yicha bozor ma'muriyatiga murojaat qiling."
)


async def selected_contract(ctx: Ctx) -> str | None:
    """Tanlangan savdo joyi (multi-shop). Egalikni baribir backend tekshiradi."""
    return await ctx.get_data("s_contract")


async def seller_get(ctx: Ctx, path: str, **params) -> dict:
    """
    Tanlangan shartnoma bilan GET. Tanlov eskirgan bo'lsa (shartnoma yopilgan
    yoki boshqaga o'tgan — backend 404) tanlov tozalanadi va asosiy joy olinadi.
    """
    contract = await selected_contract(ctx)
    try:
        return await ctx.api.get(path, contract=contract, **params)
    except BackendError as exc:
        if exc.not_found and contract:
            await ctx.set_data(s_contract=None)
            try:
                return await ctx.api.get(path, **params)
            except BackendError as inner:
                if inner.not_found:
                    raise ScreenError(NO_SHOP) from inner
                raise
        if exc.not_found:
            raise ScreenError(NO_SHOP) from exc
        raise
