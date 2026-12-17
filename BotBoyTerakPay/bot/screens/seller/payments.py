"""
Sotuvchi: online to'lov (83), to'lovlar tarixi (84), «Naqd berdim» (86).

MOLIYAVIY INVARIANTLAR:
  * bot to'lovni HECH QACHON o'zi «to'landi» demaydi — holat faqat backenddan
    (provayder callback'idan keyin) o'qiladi;
  * «Naqd berdim» — TO'LOV EMAS: pattachi tasdiqlamaguncha qarz kamaymaydi;
  * summa tugmalardagi qiymatlar backend javobidan olinadi, callback'da summa yo'q;
  * har bir yaratish so'rovi idempotency kaliti bilan (ikki marta bosish xavfsiz).
"""

from __future__ import annotations

from bot.callbacks import compact_id, safe_filter
from bot.formatters import (
    DECLARATION_STATUS,
    PAYMENT_DISPLAY_STATUS,
    fdate,
    fdatetime,
    ftime,
    h,
    money,
    parse_amount_tiyin,
    provider,
    short_ref,
    status,
)
from bot.screens.engine import (
    SELLER,
    Ctx,
    Kb,
    Screen,
    ScreenError,
    b,
    back_button,
    first_index,
    page_info,
    page_params,
    refresh_button,
    screen,
    text_input,
    url_button,
    webapp_button,
)
from bot.screens.seller.common import NO_SHOP, seller_get

R = SELLER
KNOWN_PROVIDERS = ("CLICK", "PAYME")


async def _dashboard(ctx: Ctx) -> dict:
    data = await seller_get(ctx, "/seller/dashboard/")
    if not data.get("has_active_shop"):
        raise ScreenError(NO_SHOP)
    return data


def _preset_amount(data: dict, preset: str) -> int:
    """Tugma qaysi summani bildirishini BACKEND javobidan oladi (hisob yo'q)."""
    debt = data.get("debt") or {}
    key = "today_due_tiyin" if preset == "t" else "total_due_tiyin"
    amount = int(debt.get(key) or 0)
    if amount <= 0:
        raise ScreenError("Bu variant bo'yicha to'lanadigan summa yo'q.")
    return amount


# ================================================================= to'lov (83)
@screen("s.pay", role=R)
async def pay(ctx: Ctx) -> Screen:
    data = await _dashboard(ctx)
    info = await ctx.api.get("/seller/payments/providers/")
    available = [p.upper() for p in info.get("providers") or []]
    debt = data.get("debt") or {}
    shop = data.get("shop") or {}

    lines = [
        "<b>💳 To'lov qilish</b>\n",
        f"🏪 Savdo joyi: <b>{h(shop.get('market_place_code'))}</b>",
        f"Bugungi: <b>{money(debt.get('today_due_tiyin'))}</b>",
        f"Jami qarz: <b>{money(debt.get('total_due_tiyin'))}</b>",
    ]
    kb = Kb()
    if available:
        lines.append("\nTo'lov usulini tanlang:")
        kb.grid([b(provider(p), "s.payp", f=p) for p in available], width=2)
    else:
        lines.append(
            "\n⚠️ Online to'lov hozircha ulanmagan.\nNaqd to'lovdan foydalaning."
        )
    unavailable = [p for p in KNOWN_PROVIDERS if p not in available]
    if available and unavailable:
        lines.append(
            "<i>" + ", ".join(provider(p) for p in unavailable)
            + " — hozircha ulanmagan.</i>"
        )
    lines.append(
        f"\n<i>Eng kam summa: {money(info.get('min_amount_tiyin'))}</i>"
    )
    kb.row(b("💵 Naqd berdim", "s.cash"))
    kb.nav(R, back=back_button("s.home"))
    return Screen("\n".join(lines), kb.build())


async def _require_provider(ctx: Ctx, name: str) -> str:
    info = await ctx.api.get("/seller/payments/providers/")
    available = [p.upper() for p in info.get("providers") or []]
    if name not in available:
        raise ScreenError(
            f"{provider(name)} hozircha ulanmagan. Boshqa usulni tanlang.",
            back=back_button("s.pay"),
        )
    return name


@screen("s.payp", role=R)
async def pay_provider(ctx: Ctx) -> Screen:
    name = await _require_provider(ctx, safe_filter(ctx.nav.f).upper())
    data = await _dashboard(ctx)
    debt = data.get("debt") or {}
    kb = Kb()
    if int(debt.get("today_due_tiyin") or 0) > 0:
        kb.row(b(f"Bugungi: {money(debt['today_due_tiyin'])}", "s.payq", f=f"{name}.t"))
    if int(debt.get("total_due_tiyin") or 0) > 0:
        kb.row(b(f"Jami qarz: {money(debt['total_due_tiyin'])}", "s.payq", f=f"{name}.a"))
    kb.row(b("✏️ Boshqa summa", "s.paym", f=name))
    kb.nav(R, back=back_button("s.pay"))
    return Screen(
        f"<b>💳 {provider(name)} orqali to'lov</b>\n\nQancha to'laysiz?", kb.build()
    )


def _pay_confirm(ctx: Ctx, token: str) -> Screen:
    item = ctx.pending.get(ctx.tg_id, token, "s.pay")
    if item is None:
        raise ScreenError("⌛️ Amal muddati tugagan. Qaytadan boshlang.")
    p = item.params
    text = (
        "<b>💳 To'lovni tasdiqlang</b>\n\n"
        f"🏪 Savdo joyi: <b>{h(p.get('place'))}</b>\n"
        f"💵 Summa: <b>{money(p['amount'])}</b>\n"
        f"🏦 Provayder: <b>{provider(p['provider'])}</b>\n\n"
        "To'lov havolasi yaratiladi. To'lov provayder tasdiqlagandan keyingina "
        "hisobga olinadi."
    )
    kb = Kb().row(b("✅ To'lov havolasini yaratish", "s.payx", i=token))
    kb.row(b("❌ Bekor qilish", "s.pay"))
    return Screen(text, kb.build())


async def _prepare_payment(ctx: Ctx, name: str, amount: int, data: dict | None = None) -> Screen:
    data = data or await _dashboard(ctx)
    shop = data.get("shop") or {}
    token = ctx.prepare(
        "s.pay",
        provider=name,
        amount=amount,
        contract=data.get("selected_contract"),
        place=shop.get("market_place_code"),
    )
    return _pay_confirm(ctx, token)


@screen("s.payq", role=R)
async def pay_preset(ctx: Ctx) -> Screen:
    name, _, preset = safe_filter(ctx.nav.f).partition(".")
    name = await _require_provider(ctx, name.upper())
    data = await _dashboard(ctx)
    return await _prepare_payment(ctx, name, _preset_amount(data, preset), data)


@screen("s.paym", role=R)
async def pay_custom(ctx: Ctx) -> Screen:
    name = await _require_provider(ctx, safe_filter(ctx.nav.f).upper())
    await ctx.ask("s.pay.amount", provider=name)
    return Screen(
        "✏️ To'lov summasini so'mda yozing.\n\nMasalan: <code>150000</code>",
        Kb().row(b("❌ Bekor qilish", "s.payp", f=name)).build(),
    )


@text_input("s.pay.amount", role=R)
async def pay_custom_input(ctx: Ctx, text: str) -> Screen:
    amount = parse_amount_tiyin(text)
    name = str(ctx.params.get("provider") or "")
    if amount is None:
        return Screen(
            "⚠️ Summani faqat raqam bilan yozing, masalan <code>150000</code>.",
            Kb().row(b("❌ Bekor qilish", "s.payp", f=name)).build(),
        )
    await ctx.done_input()
    name = await _require_provider(ctx, name)
    return await _prepare_payment(ctx, name, amount)


def _payment_result(row: dict, *, checkout_url: str, token: str, duplicate: bool) -> Screen:
    display = row.get("display_status") or "PENDING"
    lines = [
        "<b>💳 To'lov</b>\n",
        f"🆔 To'lov ID: <code>{short_ref(row.get('payment_id'))}</code>",
        f"💵 Summa: <b>{money(row.get('amount_tiyin'))}</b>",
        f"🏦 Provayder: <b>{provider(row.get('provider'))}</b>",
        f"📌 Holat: {status(PAYMENT_DISPLAY_STATUS, display)}",
    ]
    if duplicate:
        lines.append("\n<i>Takroriy bosish — yangi to'lov yaratilmadi.</i>")
    kb = Kb()
    if display == "PENDING":
        if row.get("expires_at"):
            lines.append(f"⏳ Havola {ftime(row.get('expires_at'))} gacha amal qiladi.")
        lines.append(
            "\nℹ️ To'lov faqat provayder tasdiqlagandan keyin hisobga olinadi. "
            "To'lanmagan havola muddati tugagach o'z-o'zidan yopiladi."
        )
        link = url_button(f"💳 {provider(row.get('provider'))} orqali to'lash", checkout_url)
        if link is None and checkout_url:
            lines.append("<i>Bu provayder havolasi Telegram tugmasida ochilmaydi.</i>")
        kb.row(link)
    elif display == "PAID":
        lines.append("\n✅ To'lov provayder tomonidan tasdiqlandi.")
    kb.row(b("🔄 Holatni tekshirish", "s.payr", i=token))
    kb.row(b("💰 To'lovlarim", "s.pays"), b("🏠 Bosh menu", "s.menu"))
    return Screen("\n".join(lines), kb.build())


@screen("s.payx", role=R, financial=True)
async def pay_execute(ctx: Ctx) -> Screen:
    async def call(item):
        p = item.params
        return await ctx.api.post(
            "/seller/payments/create/",
            {
                "contract": p.get("contract"),
                "amount_tiyin": p["amount"],
                "provider": p["provider"],
                "idempotency_key": item.idempotency_key,
            },
        )

    item, row, duplicate = await ctx.execute("s.pay", call)
    return _payment_result(
        row, checkout_url=row.get("checkout_url", ""), token=item.token, duplicate=duplicate
    )


@screen("s.payr", role=R)
async def pay_refresh(ctx: Ctx) -> Screen:
    item = ctx.pending_item("s.pay")
    if item.result is None:
        return _pay_confirm(ctx, item.token)
    payment_id = item.result.get("payment_id")
    fresh = await ctx.api.get(f"/seller/payments/{payment_id}/")
    url = item.result.get("checkout_url", "") if fresh.get("display_status") == "PENDING" else ""
    return _payment_result(fresh, checkout_url=url, token=item.token, duplicate=False)


# ================================================================= to'lovlarim (84)
@screen("s.pays", role=R)
async def payments(ctx: Ctx) -> Screen:
    data = await ctx.api.get("/seller/payments/", **page_params(ctx.nav.p))
    rows, page, pages = page_info(data, ctx.nav.p)
    lines = ["<b>💰 To'lovlarim</b>\n"]
    if not rows:
        lines.append("<i>Hozircha to'lov yo'q.</i>")
    buttons = []
    for index, row in enumerate(rows, start=first_index(page)):
        method = provider(row.get("provider")) if row.get("method") == "ONLINE" else "Naqd"
        lines.append(
            f"<b>{index}.</b> {fdatetime(row.get('created_at'))}\n"
            f"   <b>{money(row.get('amount_tiyin'))}</b> · {method} · "
            f"{status(PAYMENT_DISPLAY_STATUS, row.get('display_status'))}\n"
            f"   Ref: <code>{short_ref(row.get('payment_id'))}</code>"
        )
        buttons.append(b(f"{index}. {short_ref(row.get('payment_id'))}", "s.payd",
                         i=compact_id(row.get("payment_id")), p=page))
    kb = Kb().grid(buttons, width=2).pager("s.pays", page, pages)
    kb.nav(R, back=back_button("s.menu"), refresh=refresh_button("s.pays", p=page))
    return Screen("\n".join(lines), kb.build())


@screen("s.payd", role=R)
async def payment_detail(ctx: Ctx) -> Screen:
    row = await ctx.api.get(f"/seller/payments/{ctx.uuid()}/")
    method = provider(row.get("provider")) if row.get("method") == "ONLINE" else "💵 Naqd"
    lines = [
        "<b>📄 To'lov tafsiloti</b>\n",
        f"🆔 Ref: <code>{short_ref(row.get('payment_id'))}</code>",
        f"📅 Sana: {fdatetime(row.get('created_at'))}",
        f"💵 Summa: <b>{money(row.get('amount_tiyin'))}</b>",
        f"🏦 Usul: {method}",
        f"🏪 Savdo joyi: {h(row.get('market_place_code') or '—')}",
        f"📌 Holat: {status(PAYMENT_DISPLAY_STATUS, row.get('display_status'))}",
    ]
    if row.get("paid_at"):
        lines.append(f"✅ Tasdiqlangan: {fdatetime(row.get('paid_at'))}")
    allocations = row.get("allocations") or []
    if allocations:
        lines.append("\n<b>Qaysi kunlarga yozildi:</b>")
        for alloc in allocations[:10]:
            lines.append(f"• {fdate(alloc.get('billing_date'))} — {money(alloc.get('amount_tiyin'))}")
        if len(allocations) > 10:
            lines.append(f"<i>… va yana {len(allocations) - 10} kun</i>")
    lines.append(f"\nHozirgi jami qarz: <b>{money(row.get('debt_after'))}</b>")
    kb = Kb().row(refresh_button("s.payd", i=ctx.nav.i, p=ctx.nav.p))
    kb.nav(R, back=back_button("s.pays", p=ctx.nav.p))
    return Screen("\n".join(lines), kb.build())


# ================================================================= naqd berdim (86)
@screen("s.cash", role=R)
async def cash(ctx: Ctx) -> Screen:
    data = await _dashboard(ctx)
    shop = data.get("shop") or {}
    debt = data.get("debt") or {}
    collector = shop.get("collector") or {}
    open_rows = (await ctx.api.get(
        "/seller/cash-declarations/", status="open", page=1, page_size=3
    )).get("results") or []

    lines = [
        "<b>💵 Naqd berdim</b>\n",
        "Naqd pulni pattachiga berganingizni shu yerda bildirasiz.\n",
        f"🏪 Savdo joyi: <b>{h(shop.get('market_place_code'))}</b>",
        f"💼 Pattachi: <b>{h(collector.get('full_name')) if collector else '—'}</b>",
        f"💰 Jami qarz: <b>{money(debt.get('total_due_tiyin'))}</b>",
        "\n⚠️ <i>Bu hali TO'LOV emas — pattachi tasdiqlagandan keyin hisoblanadi.</i>",
    ]
    if open_rows:
        lines.append("\n<b>Tasdiq kutilayotgan e'lonlar:</b>")
        for row in open_rows:
            lines.append(
                f"• {money(row.get('amount_tiyin'))} — {fdatetime(row.get('declared_at'))}"
                f"\n   {status(DECLARATION_STATUS, row.get('status'))}"
            )
    kb = Kb()
    if not collector:
        lines.append(
            "\n⚠️ Sektoringizga pattachi biriktirilmagan. Ma'muriyatga murojaat qiling."
        )
    else:
        if int(debt.get("today_due_tiyin") or 0) > 0:
            kb.row(b(f"Bugungi: {money(debt['today_due_tiyin'])}", "s.cashq", f="t"))
        if int(debt.get("total_due_tiyin") or 0) > 0:
            kb.row(b(f"Jami qarz: {money(debt['total_due_tiyin'])}", "s.cashq", f="a"))
        kb.row(b("✏️ Boshqa summa", "s.cashm"))
    kb.row(b("📜 E'lonlarim", "s.cdl"))
    kb.nav(R, back=back_button("s.home"))
    return Screen("\n".join(lines), kb.build())


def _cash_confirm(ctx: Ctx, token: str) -> Screen:
    item = ctx.pending.get(ctx.tg_id, token, "s.cash")
    if item is None:
        raise ScreenError("⌛️ Amal muddati tugagan. Qaytadan boshlang.")
    p = item.params
    text = (
        "<b>💵 Naqd berdim — tasdiqlang</b>\n\n"
        f"💵 Summa:\n<b>{money(p['amount'])}</b>\n\n"
        f"Pattachi:\n<b>{h(p.get('collector'))}</b>\n\n"
        f"Savdo joyi:\n<b>{h(p.get('place'))}</b>"
    )
    kb = Kb().row(b("✅ Naqd berdim", "s.cashx", i=token), b("❌ Bekor qilish", "s.cash"))
    return Screen(text, kb.build())


async def _prepare_cash(ctx: Ctx, amount: int, data: dict | None = None) -> Screen:
    data = data or await _dashboard(ctx)
    shop = data.get("shop") or {}
    collector = shop.get("collector") or {}
    if not collector:
        raise ScreenError(
            "Sektoringizga pattachi biriktirilmagan. Ma'muriyatga murojaat qiling."
        )
    token = ctx.prepare(
        "s.cash",
        amount=amount,
        contract=data.get("selected_contract"),
        place=shop.get("market_place_code"),
        collector=collector.get("full_name"),
    )
    return _cash_confirm(ctx, token)


@screen("s.cashq", role=R)
async def cash_preset(ctx: Ctx) -> Screen:
    data = await _dashboard(ctx)
    return await _prepare_cash(ctx, _preset_amount(data, safe_filter(ctx.nav.f)), data)


@screen("s.cashm", role=R)
async def cash_custom(ctx: Ctx) -> Screen:
    await ctx.ask("s.cash.amount")
    return Screen(
        "✏️ Pattachiga bergan naqd summangizni so'mda yozing.\n\n"
        "Masalan: <code>500000</code>",
        Kb().row(b("❌ Bekor qilish", "s.cash")).build(),
    )


@text_input("s.cash.amount", role=R)
async def cash_custom_input(ctx: Ctx, text: str) -> Screen:
    amount = parse_amount_tiyin(text)
    if amount is None:
        return Screen(
            "⚠️ Summani faqat raqam bilan yozing, masalan <code>500000</code>.",
            Kb().row(b("❌ Bekor qilish", "s.cash")).build(),
        )
    await ctx.done_input()
    return await _prepare_cash(ctx, amount)


@screen("s.cashx", role=R, financial=True)
async def cash_execute(ctx: Ctx) -> Screen:
    async def call(item):
        p = item.params
        return await ctx.api.post(
            "/seller/cash-declarations/",
            {
                "amount_tiyin": p["amount"],
                "contract": p.get("contract"),
                "idempotency_key": item.idempotency_key,
            },
        )

    _, row, duplicate = await ctx.execute("s.cash", call)
    text = (
        "✅ <b>Naqd pul haqidagi ma'lumot yuborildi.</b>\n\n"
        f"💵 Summa: <b>{money(row.get('amount_tiyin'))}</b>\n"
        f"💼 Pattachi: {h(row.get('collector_name'))}\n"
        f"📌 Holat: {status(DECLARATION_STATUS, row.get('status'))}\n\n"
        "Bu hali <b>TO'LOV</b> sifatida tasdiqlanmadi.\n\n"
        "Pattachi tasdiqlagandan keyin to'lov hisoblanadi."
    )
    if duplicate:
        text += "\n\n<i>Takroriy bosish — yangi e'lon yaratilmadi.</i>"
    kb = Kb().row(b("📜 E'lonlarim", "s.cdl")).nav(R)
    return Screen(text, kb.build())


@screen("s.cdl", role=R)
async def declarations(ctx: Ctx) -> Screen:
    data = await ctx.api.get("/seller/cash-declarations/", **page_params(ctx.nav.p))
    rows, page, pages = page_info(data, ctx.nav.p)
    lines = ["<b>📜 Naqd e'lonlarim</b>\n"]
    if not rows:
        lines.append("<i>Hozircha e'lon yo'q.</i>")
    for index, row in enumerate(rows, start=first_index(page)):
        line = (
            f"<b>{index}.</b> {fdatetime(row.get('declared_at'))} · "
            f"<b>{money(row.get('amount_tiyin'))}</b>\n"
            f"   {h(row.get('market_place_code') or '')} · {h(row.get('collector_name'))}\n"
            f"   {status(DECLARATION_STATUS, row.get('status'))}"
        )
        if row.get("rejection_reason"):
            line += f"\n   Sabab: {h(row.get('rejection_reason'))}"
        lines.append(line)
    kb = Kb().pager("s.cdl", page, pages)
    kb.nav(R, back=back_button("s.cash"), refresh=refresh_button("s.cdl", p=page))
    return Screen("\n".join(lines), kb.build())


__all__ = ["webapp_button"]
