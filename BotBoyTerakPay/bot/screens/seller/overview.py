"""Sotuvchi: menyu, bosh sahifa, qarzdorlik, hisoblanmalar, savdo joyi, profil."""

from __future__ import annotations

from datetime import date  # noqa: F401

from bot.callbacks import compact_id, safe_filter
from bot.formatters import (
    CHARGE_STATUS,
    MONTHS,
    debt_state,
    fdate,
    fdate_short,
    h,
    local_today,
    mask_phone,
    money,
    status,
)
from bot.screens.common import role_switch_button
from bot.screens.engine import (
    SELLER,
    Ctx,
    Kb,
    Screen,
    b,
    back_button,
    first_index,
    page_info,
    page_params,
    refresh_button,
    screen,
    slice_page,
    webapp_button,
)
from bot.screens.seller.common import NO_SHOP, seller_get

R = SELLER


# ================================================================= menyu (81)
@screen("s.menu", role=R)
async def menu(ctx: Ctx) -> Screen:
    kb = (
        Kb()
        .row(b("🏠 Bosh sahifa", "s.home"))
        .row(b("💳 To'lov qilish", "s.pay"), b("📊 Qarzdorlik", "s.debt"))
        .row(b("💰 To'lovlarim", "s.pays"), b("📅 Hisoblanmalar", "s.chg"))
        .row(b("🏪 Savdo joyim", "s.shops"), b("💵 Naqd berdim", "s.cash"))
        .row(b("📄 Shartnoma", "s.ctr"), b("🔔 Bildirishnomalar", "s.ntf"))
        .row(b("💬 Murojaatlar", "s.sup"), b("👤 Profil", "s.prof"))
        .row(webapp_button("📱 Mini App", "seller"))
        .row(role_switch_button(ctx))
    )
    return Screen(
        f"<b>🏪 Sotuvchi kabineti</b>\n\n👤 {h(ctx.full_name)}\n"
        f"📅 Bugun: {fdate(local_today())}\n\nKerakli bo'limni tanlang:",
        kb.build(),
    )


# ================================================================= bosh sahifa (82)
@screen("s.home", role=R)
async def home(ctx: Ctx) -> Screen:
    data = await seller_get(ctx, "/seller/dashboard/")
    if not data.get("has_active_shop"):
        return Screen(NO_SHOP, Kb().row(b("💬 Murojaat", "s.sup")).nav(R).build())

    shop = data.get("shop") or {}
    debt = data.get("debt") or {}
    today = data.get("today") or {}
    lines = [
        "<b>🏠 Bosh sahifa</b>\n",
        f"👤 {h(ctx.full_name)}",
        f"🏪 Savdo joyi: <b>{h(shop.get('market_place_code'))}</b>",
        f"📍 Sektor: {h(shop.get('sector_name') or shop.get('sector_code'))} · {h(shop.get('market_name'))}",
        f"📅 {fdate(data.get('as_of'))}\n",
        f"💳 Bugungi to'lov:\n<b>{money(debt.get('today_due_tiyin'))}</b>"
        + ("" if today.get("has_charge") else "  <i>(bugun hisoblanma yo'q)</i>"),
        f"🔴 Oldingi qarz:\n<b>{money(debt.get('previous_debt_tiyin'))}</b>",
        f"💰 Jami qarz:\n<b>{money(debt.get('total_due_tiyin'))}</b>",
        f"🟢 Avans:\n<b>{money(debt.get('available_credit_tiyin'))}</b>\n",
        f"Holat: {debt_state(debt.get('total_due_tiyin'), today.get('status'))}",
    ]
    unread = int(data.get("unread_notifications") or 0)
    if unread:
        lines.append(f"\n🔔 O'qilmagan bildirishnomalar: <b>{unread}</b>")

    kb = (
        Kb()
        .row(b("💳 To'lash", "s.pay"), b("💵 Naqd berdim", "s.cash"))
        .row(b("📊 Qarzdorlik", "s.debt"), b("📅 Hisoblanmalar", "s.chg"))
    )
    if len(data.get("shops") or []) > 1:
        kb.row(b("🔀 Savdo joyini almashtirish", "s.shops"))
    kb.row(refresh_button("s.home"), b("🏠 Asosiy menu", "s.menu"))
    return Screen("\n".join(lines), kb.build())


# ================================================================= qarzdorlik (85)
@screen("s.debt", role=R)
async def debt(ctx: Ctx) -> Screen:
    data = await seller_get(ctx, "/seller/debt/")
    summary = data.get("summary") or {}
    oldest = summary.get("oldest_unpaid_date")
    overdue = int(summary.get("overdue_days") or 0)
    lines = [
        "<b>📊 Qarzdorlik</b>\n",
        f"Bugungi hisob:\n<b>{money(summary.get('today_due_tiyin'))}</b>\n",
        f"Oldingi qarz:\n<b>{money(summary.get('previous_debt_tiyin'))}</b>\n",
        f"Jami:\n<b>{money(summary.get('total_due_tiyin'))}</b>\n",
        f"Avans:\n<b>{money(summary.get('available_credit_tiyin'))}</b>\n",
        f"Eng eski qarz sanasi: <b>{fdate(oldest) if oldest else '—'}</b>"
        + (f" ({overdue} kun)" if overdue else ""),
        f"To'lanmagan kunlar: <b>{int(summary.get('unpaid_charge_count') or 0)}</b>\n",
        f"Status:\n{debt_state(summary.get('total_due_tiyin'), None)}",
    ]
    kb = Kb()
    if data.get("unpaid_days"):
        kb.row(b("📅 Qarzdorlik tarixi", "s.debth"))
    if int(summary.get("total_due_tiyin") or 0) > 0:
        kb.row(b("💳 To'lash", "s.pay"), b("💵 Naqd berdim", "s.cash"))
    kb.nav(R, back=back_button("s.home"), refresh=refresh_button("s.debt"))
    return Screen("\n".join(lines), kb.build())


@screen("s.debth", role=R)
async def debt_history(ctx: Ctx) -> Screen:
    data = await seller_get(ctx, "/seller/debt/")
    rows, page, pages = slice_page(list(data.get("unpaid_days") or []), ctx.nav.p)
    lines = ["<b>📅 Qarzdorlik tarixi</b>\n<i>To'lanmagan kunlar (eng eskisidan)</i>\n"]
    if not rows:
        lines.append("✅ To'lanmagan kun yo'q.")
    for row in rows:
        lines.append(
            f"• {fdate(row.get('billing_date'))} — <b>{money(row.get('amount_tiyin'))}</b>"
            f"\n   {status(CHARGE_STATUS, row.get('status'))}"
        )
    kb = Kb().pager("s.debth", page, pages)
    kb.nav(R, back=back_button("s.debt"))
    return Screen("\n".join(lines), kb.build())


# ================================================================= hisoblanmalar
CHARGE_FILTERS = {"": "Hammasi", "unpaid": "To'lanmagan", "paid": "To'langan"}


@screen("s.chg", role=R)
async def charges(ctx: Ctx) -> Screen:
    flt = safe_filter(ctx.nav.f)
    flt = flt if flt in CHARGE_FILTERS else ""
    params = page_params(ctx.nav.p)
    if flt:
        params["status"] = flt.upper()
    data = await seller_get(ctx, "/seller/charges/", **params)
    rows, page, pages = page_info(data, ctx.nav.p)

    lines = [f"<b>📅 Hisoblanmalar</b> · {CHARGE_FILTERS[flt]}\n"]
    if not rows:
        lines.append("<i>Hisoblanma topilmadi.</i>")
    for row in rows:
        lines.append(
            f"• {fdate(row.get('billing_date'))} · {h(row.get('market_place_code'))}\n"
            f"   <b>{money(row.get('amount_tiyin'))}</b> — {status(CHARGE_STATUS, row.get('status'))}"
        )
    kb = Kb().row(*[
        b(("✅ " if key == flt else "") + label, "s.chg", f=key)
        for key, label in CHARGE_FILTERS.items()
    ])
    kb.pager("s.chg", page, pages, f=flt)
    kb.row(b("🗓 Oylik kalendar", "s.cal"))
    kb.nav(R, back=back_button("s.home"), refresh=refresh_button("s.chg", p=page, f=flt))
    return Screen("\n".join(lines), kb.build())


@screen("s.cal", role=R)
async def calendar(ctx: Ctx) -> Screen:
    today = local_today()
    raw = safe_filter(ctx.nav.f)
    year, month = today.year, today.month
    if len(raw) == 6 and raw.isdigit():
        year, month = int(raw[:4]), int(raw[4:])
        if not 1 <= month <= 12:
            year, month = today.year, today.month
    data = await seller_get(ctx, "/seller/calendar/", year=year, month=month)
    totals = data.get("totals") or {}

    marks = {"PAID": "🟢", "PARTIAL": "🟡", "UNPAID": "🔴", "EXEMPT": "⚪️", "NO_CHARGE": "▫️"}
    cells = []
    for day in data.get("days") or []:
        num = int(str(day.get("date"))[8:10])
        mark = "🔘" if day.get("is_future") and day.get("status") == "NO_CHARGE" else marks.get(day.get("status"), "▫️")
        cells.append(f"{num:02d}{mark}")
    grid = "\n".join(" ".join(cells[i:i + 7]) for i in range(0, len(cells), 7))

    text = (
        f"<b>🗓 {MONTHS[month - 1].capitalize()} {year}</b>\n\n"
        f"<code>{grid}</code>\n\n"
        "🟢 to'langan · 🟡 qisman · 🔴 to'lanmagan · ▫️ hisoblanma yo'q\n\n"
        f"Hisoblangan: <b>{money(totals.get('charged_tiyin'))}</b> ({int(totals.get('charged_days') or 0)} kun)\n"
        f"To'langan: <b>{money(totals.get('paid_tiyin'))}</b>\n"
        f"To'lanmagan: <b>{money(totals.get('unpaid_tiyin'))}</b>"
    )
    prev_y, prev_m = (year - 1, 12) if month == 1 else (year, month - 1)
    next_y, next_m = (year + 1, 1) if month == 12 else (year, month + 1)
    kb = Kb().row(
        b("◀️", "s.cal", f=f"{prev_y}{prev_m:02d}"),
        b("Bu oy", "s.cal"),
        b("▶️", "s.cal", f=f"{next_y}{next_m:02d}"),
    )
    kb.row(webapp_button("📱 Kalendarni Mini App'da ochish", "seller/payments/calendar"))
    kb.nav(R, back=back_button("s.chg"))
    return Screen(text, kb.build())


# ================================================================= savdo joyi (87)
@screen("s.shops", role=R)
async def shops(ctx: Ctx) -> Screen:
    data = await ctx.api.get("/seller/shops/")
    rows = list(data.get("results") or [])
    if not rows:
        return Screen(NO_SHOP, Kb().nav(R).build())
    if len(rows) == 1:
        # f="1" — yagona savdo joyi: «tanlash» tugmasi kerak emas.
        ctx.nav = ctx.nav.model_copy(
            update={"i": compact_id(rows[0].get("contract_public_id")), "f": "1"}
        )
        return await shop_detail(ctx)

    selected = await ctx.get_data("s_contract") or rows[0].get("contract_public_id")
    lines = ["<b>🏪 Savdo joylarim</b>\n\nSizda bir nechta savdo joyi bor. Tanlang:\n"]
    buttons = []
    for row in rows:
        mark = "✅ " if row.get("contract_public_id") == selected else ""
        lines.append(
            f"• {mark}<b>{h(row.get('market_place_code'))}</b> — "
            f"{h(row.get('sector_name') or row.get('sector_code'))}, {h(row.get('market_name'))}"
        )
        buttons.append(b(f"{mark}{row.get('market_place_code')}", "s.shop",
                         i=compact_id(row.get("contract_public_id"))))
    kb = Kb().grid(buttons, width=3)
    kb.nav(R, back=back_button("s.home"))
    return Screen("\n".join(lines), kb.build())


def _contract_lines(data: dict) -> list[str]:
    collector = data.get("collector") or {}
    return [
        f"🏬 Bozor: <b>{h(data.get('market_name'))}</b>",
        f"📍 Sektor: <b>{h(data.get('sector_name') or data.get('sector_code'))}</b> ({h(data.get('sector_code'))})",
        f"🔢 Joy kodi: <b>{h(data.get('market_place_code'))}</b>",
        f"📄 Shartnoma holati: <b>{h(data.get('contract_status'))}</b>",
        f"💵 Kunlik stavka: <b>{money(data.get('daily_rate_tiyin'))}</b>",
        f"📅 Boshlanish: {fdate(data.get('start_date'))}",
        f"📅 Tugash: {fdate(data.get('end_date')) if data.get('end_date') else 'muddatsiz'}",
        f"💼 Pattachi: {h(collector.get('full_name')) if collector else '<i>biriktirilmagan</i>'}",
    ]


@screen("s.shop", role=R)
async def shop_detail(ctx: Ctx) -> Screen:
    contract_id = ctx.uuid()
    data = await ctx.api.get(f"/seller/shops/{contract_id}/")
    selected = await ctx.get_data("s_contract")
    is_selected = selected == contract_id or safe_filter(ctx.nav.f) == "1"
    text = "<b>🏪 Savdo joyim</b>\n\n" + "\n".join(_contract_lines(data))
    kb = Kb()
    if not is_selected:
        kb.row(b("✅ Shu joyni tanlash", "s.shsel", i=ctx.nav.i))
    kb.row(b("📄 Shartnoma va tarif", "s.ctr", i=ctx.nav.i))
    kb.nav(R, back=back_button("s.home"))
    return Screen(text, kb.build())


@screen("s.shsel", role=R)
async def shop_select(ctx: Ctx) -> Screen:
    contract_id = ctx.uuid()
    # Egalik backendda tekshiriladi: begona ID bu yerda 404 beradi.
    await ctx.api.get(f"/seller/shops/{contract_id}/")
    await ctx.set_data(s_contract=contract_id)
    return await home(ctx)


@screen("s.ctr", role=R)
async def contract(ctx: Ctx) -> Screen:
    if ctx.nav.i:
        contract_id = ctx.uuid()
    else:
        data = await ctx.api.get("/seller/shops/")
        rows = data.get("results") or []
        if not rows:
            return Screen(NO_SHOP, Kb().nav(R).build())
        selected = await ctx.get_data("s_contract")
        contract_id = selected if any(r.get("contract_public_id") == selected for r in rows) \
            else rows[0].get("contract_public_id")
    data = await ctx.api.get(f"/seller/shops/{contract_id}/")
    lines = ["<b>📄 Shartnoma</b>\n", *_contract_lines(data), "\n<b>Tarif tarixi</b>"]
    for rate in (data.get("rate_history") or [])[:8]:
        period = f"{fdate_short(rate.get('valid_from'))} – " + (
            fdate_short(rate.get("valid_to")) if rate.get("valid_to") else "hozir"
        )
        current = " ✅" if rate.get("is_current") else ""
        lines.append(f"• {period}: <b>{money(rate.get('amount_tiyin'))}</b>{current}")
    kb = Kb().nav(R, back=back_button("s.shop", i=compact_id(contract_id)))
    return Screen("\n".join(lines), kb.build())


# ================================================================= profil
@screen("s.prof", role=R)
async def profile(ctx: Ctx) -> Screen:
    data = await ctx.api.get("/seller/me/")
    user = data.get("user") or {}
    telegram = data.get("telegram") or {}
    shops_list = ", ".join(h(s.get("market_place_code")) for s in data.get("shops") or []) or "—"
    markets = ", ".join(h(m.get("market_name")) for m in data.get("markets") or []) or "—"
    text = (
        "<b>👤 Profil</b>\n\n"
        f"Ism: <b>{h(user.get('full_name'))}</b>\n"
        f"Telefon: {mask_phone(user.get('phone_normalized'))}\n"
        f"Telegram: {'@' + h(telegram.get('username')) if telegram.get('username') else 'ulangan'}\n"
        f"Bozor: {markets}\n"
        f"Savdo joylari: {shops_list}\n"
        f"Holat: <b>{h(user.get('status'))}</b>"
    )
    return Screen(text, Kb().nav(R, back=back_button("s.menu")).build())


__all__ = ["first_index"]
