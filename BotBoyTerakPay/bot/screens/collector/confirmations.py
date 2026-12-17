"""
Pattachi: naqd tasdiqlar (94-bo'lim).

Sotuvchi «naqd berdim» degan e'lon faqat shu yerda tasdiqlanganda TO'LOVga
aylanadi (backend `confirm_declaration` — to'lov + taqsimot). Bot faqat
tugma va tasdiqlash oynasini beradi; tasdiq backendda idempotent.

Backend bildirishnomasidagi «❌ BEKOR QILISH» / «✅ TASDIQLASH» tugmalari
to'g'ridan-to'g'ri `c.cfr` / `c.cfa` ekranlarini ochadi (callback
`v1:c.cfa:<hex>:0:`) — o'sha xabar tahrirlanib, «Ha» bosqichidan keyin
natija bilan almashadi. Bosgan foydalanuvchi nomidan backend egalikni
tekshiradi: begona pattachi uchun 404.
"""

from __future__ import annotations

from bot.callbacks import compact_id, safe_filter
from bot.formatters import (
    DECLARATION_STATUS,
    clip,
    fdatetime,
    ftime,
    h,
    money,
    short_ref,
    status,
)
from bot.screens.engine import (
    COLLECTOR,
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
)

R = COLLECTOR
WAITING = "WAITING_COLLECTOR_CONFIRMATION"
REJECT_REASONS = {
    "NOT_RECEIVED": "Pulni olmadim",
    "WRONG_AMOUNT": "Noto'g'ri summa",
    "WRONG_COLLECTOR": "Noto'g'ri pattachi",
    "OTHER": "Boshqa",
}


@screen("c.cf", role=R)
async def confirmations(ctx: Ctx) -> Screen:
    show_all = safe_filter(ctx.nav.f) == "all"
    params = page_params(ctx.nav.p)
    params["status"] = "all" if show_all else "waiting"
    data = await ctx.api.get("/collector/cash-confirmations/", **params)
    rows, page, pages = page_info(data, ctx.nav.p)

    lines = [
        "<b>💵 Naqd tasdiqlar</b>",
        f"Kutilmoqda: <b>{int(data.get('waiting_count') or 0)}</b>\n",
    ]
    if not rows:
        lines.append("✅ Tasdiq kutayotgan e'lon yo'q." if not show_all else "<i>E'lon yo'q.</i>")
    buttons = []
    for index, row in enumerate(rows, start=first_index(page)):
        lines.append(
            f"<b>{index}. {h(clip(row.get('tenant_name'), 30))}</b>\n"
            f"   {h(row.get('market_place_code') or '—')} · <b>{money(row.get('amount_tiyin'))}</b>"
            f" · {ftime(row.get('declared_at'))}\n"
            f"   {status(DECLARATION_STATUS, row.get('status'))}"
        )
        buttons.append(b(f"{index}. 👁", "c.cfd", i=compact_id(row.get("public_id")),
                         p=page, f=safe_filter(ctx.nav.f)))
    kb = Kb().grid(buttons, width=3).pager("c.cf", page, pages, f=safe_filter(ctx.nav.f))
    kb.row(b("🟡 Kutilayotganlar" if show_all else "📜 Hammasi", "c.cf", f="" if show_all else "all"))
    kb.nav(R, back=back_button("c.home"), refresh=refresh_button("c.cf", p=page, f=safe_filter(ctx.nav.f)))
    return Screen("\n".join(lines), kb.build())


async def _declaration(ctx: Ctx) -> dict:
    return await ctx.api.get(f"/collector/cash-confirmations/{ctx.uuid()}/")


def _declaration_text(row: dict) -> str:
    lines = [
        "<b>💵 Naqd e'loni</b>\n",
        f"👤 {h(row.get('tenant_name'))}",
        f"🏪 {h(row.get('market_place_code') or '—')}",
        f"💵 Summa: <b>{money(row.get('amount_tiyin'))}</b>",
        f"🕒 {fdatetime(row.get('declared_at'))} · {h(row.get('declared_by'))}",
        f"📌 Holat: {status(DECLARATION_STATUS, row.get('status'))}",
    ]
    if row.get("resolved_at"):
        lines.append(f"✔️ Hal qilingan: {fdatetime(row.get('resolved_at'))}")
    if row.get("rejection_reason"):
        reason = REJECT_REASONS.get(row.get("rejection_reason"), row.get("rejection_reason"))
        lines.append(f"Sabab: {h(reason)}")
    if row.get("payment_public_id"):
        lines.append(f"🆔 To'lov: <code>{short_ref(row.get('payment_public_id'))}</code>")
    return "\n".join(lines)


@screen("c.cfd", role=R)
async def declaration_detail(ctx: Ctx) -> Screen:
    row = await _declaration(ctx)
    i, p, f = ctx.nav.i, ctx.nav.p, safe_filter(ctx.nav.f)
    kb = Kb()
    if row.get("status") == WAITING:
        kb.row(b("❌ Bekor qilish", "c.cfr", i=i, p=p, f=f), b("✅ Tasdiqlash", "c.cfa", i=i, p=p, f=f))
    kb.nav(R, back=back_button("c.cf", p=p, f=f), refresh=refresh_button("c.cfd", i=i, p=p, f=f))
    return Screen(_declaration_text(row), kb.build())


@screen("c.cfa", role=R)
async def confirm_ask(ctx: Ctx) -> Screen:
    row = await _declaration(ctx)
    if row.get("status") != WAITING:
        return await declaration_detail(ctx)
    token = ctx.prepare("c.cf", declaration=row["public_id"])
    text = (
        f"{_declaration_text(row)}\n\n"
        f"❓ <b>{money(row.get('amount_tiyin'))}</b> naqd pulni haqiqatdan qabul "
        "qilganingizni tasdiqlaysizmi?"
    )
    kb = Kb().row(b("✅ Ha, tasdiqlayman", "c.cfx", i=token), b("❌ Yo'q", "c.cfd", i=ctx.nav.i))
    return Screen(text, kb.build())


@screen("c.cfx", role=R, financial=True)
async def confirm_execute(ctx: Ctx) -> Screen:
    async def call(item):
        return await ctx.api.post(
            f"/collector/cash-confirmations/{item.params['declaration']}/confirm/"
        )

    item, row, duplicate = await ctx.execute("c.cf", call)
    text = "✅ <b>Tasdiqlandi — to'lov yaratildi.</b>\n\n" + _declaration_text(row)
    if duplicate:
        text += "\n\n<i>Takroriy bosish — qayta tasdiqlanmadi.</i>"
    kb = Kb().row(b("💵 Boshqa tasdiqlar", "c.cf"), b("🏦 Kassa", "c.box")).nav(R)
    return Screen(text, kb.build())


@screen("c.cfr", role=R)
async def reject_reason(ctx: Ctx) -> Screen:
    row = await _declaration(ctx)
    if row.get("status") != WAITING:
        return await declaration_detail(ctx)
    kb = Kb().grid([b(label, "c.cfrc", i=ctx.nav.i, f=value)
                    for value, label in REJECT_REASONS.items()], width=2)
    kb.nav(R, back=back_button("c.cfd", i=ctx.nav.i))
    return Screen(_declaration_text(row) + "\n\n<b>Nega bekor qilyapsiz? Sababni tanlang:</b>", kb.build())


@screen("c.cfrc", role=R)
async def reject_ask(ctx: Ctx) -> Screen:
    reason = safe_filter(ctx.nav.f)
    if reason not in REJECT_REASONS:
        raise ScreenError("Noma'lum sabab.")
    row = await _declaration(ctx)
    if row.get("status") != WAITING:
        return await declaration_detail(ctx)
    token = ctx.prepare("c.cfr", declaration=row["public_id"], reason=reason)
    text = (
        f"{_declaration_text(row)}\n\nSabab: <b>{REJECT_REASONS[reason]}</b>\n\n"
        "❓ E'lonni bekor qilasizmi? To'lov yaratilmaydi, sotuvchi qarzi o'zgarmaydi; "
        "holat ma'muriyatga nizo sifatida o'tadi."
    )
    kb = Kb().row(b("✅ Ha, bekor qilish", "c.cfrx", i=token), b("❌ Yo'q", "c.cfd", i=ctx.nav.i))
    return Screen(text, kb.build())


@screen("c.cfrx", role=R, financial=True)
async def reject_execute(ctx: Ctx) -> Screen:
    async def call(item):
        return await ctx.api.post(
            f"/collector/cash-confirmations/{item.params['declaration']}/reject/",
            {"reason": item.params["reason"]},
        )

    _, row, _ = await ctx.execute("c.cfr", call)
    text = "❌ <b>Bekor qilindi.</b> Sotuvchiga xabar yuborildi, holat ma'muriyat ko'rib chiqadi.\n\n" + _declaration_text(row)
    kb = Kb().row(b("💵 Boshqa tasdiqlar", "c.cf")).nav(R)
    return Screen(text, kb.build())
