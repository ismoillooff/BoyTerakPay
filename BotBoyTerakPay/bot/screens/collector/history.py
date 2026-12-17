"""Pattachi: yig'im tarixi (to'lovlar)."""

from __future__ import annotations

from bot.callbacks import compact_id, safe_filter
from bot.formatters import (
    METHOD,
    PAYMENT_STATUS,
    clip,
    fdate,
    fdatetime,
    h,
    money,
    provider,
    short_ref,
    status,
)
from bot.screens.engine import (
    COLLECTOR,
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
)

R = COLLECTOR
PERIODS = {"today": "Bugun", "yesterday": "Kecha", "week": "Hafta", "month": "Oy"}


@screen("c.hist", role=R)
async def history(ctx: Ctx) -> Screen:
    period = safe_filter(ctx.nav.f)
    period = period if period in PERIODS else "today"
    params = page_params(ctx.nav.p)
    params["period"] = period
    data = await ctx.api.get("/collector/collections/", **params)
    rows, page, pages = page_info(data, ctx.nav.p)
    totals = data.get("totals") or {}
    lines = [
        f"<b>📜 Yig'im tarixi</b> · {PERIODS[period]}\n",
        f"Jami tasdiqlangan: <b>{money(totals.get('total_tiyin'))}</b>",
        f"💵 Naqd: {money(totals.get('cash_tiyin'))} · 💳 Online: {money(totals.get('online_tiyin'))}",
        f"Yozuvlar: {int(totals.get('count') or 0)}\n",
    ]
    if not rows:
        lines.append("<i>Bu davrda to'lov yo'q.</i>")
    buttons = []
    for index, row in enumerate(rows, start=first_index(page)):
        lines.append(
            f"<b>{index}. {h(row.get('market_place_code') or '—')}</b> · {h(clip(row.get('tenant_name'), 24))}\n"
            f"   <b>{money(row.get('amount_tiyin'))}</b> · {METHOD.get(row.get('method'), '')} · "
            f"{status(PAYMENT_STATUS, row.get('status'))} · {fdatetime(row.get('created_at'))}"
        )
        buttons.append(b(f"{index}. 👁", "c.cold", i=compact_id(row.get("public_id")), p=page, f=period))
    kb = Kb().grid(buttons, width=3).pager("c.hist", page, pages, f=period)
    kb.grid([b(("✅ " if k == period else "") + v, "c.hist", f=k) for k, v in PERIODS.items()], width=4)
    kb.nav(R, back=back_button("c.coll"), refresh=refresh_button("c.hist", p=page, f=period))
    return Screen("\n".join(lines), kb.build())


@screen("c.cold", role=R)
async def collection_detail(ctx: Ctx) -> Screen:
    row = await ctx.api.get(f"/collector/collections/{ctx.uuid()}/")
    lines = [
        "<b>🧾 To'lov tafsiloti</b>\n",
        f"🆔 Ref: <code>{short_ref(row.get('public_id'))}</code>",
        f"🏪 {h(row.get('market_place_code') or '—')} · {h(row.get('tenant_name'))}",
        f"💵 Summa: <b>{money(row.get('amount_tiyin'))}</b>",
        f"Usul: {METHOD.get(row.get('method'), h(row.get('method')))}"
        + (f" · {provider(row.get('provider'))}" if row.get("provider") else ""),
        f"📌 Holat: {status(PAYMENT_STATUS, row.get('status'))}",
        f"📅 {fdate(row.get('business_date'))} · {fdatetime(row.get('confirmed_at') or row.get('created_at'))}",
    ]
    allocations = row.get("allocations") or []
    if allocations:
        lines.append("\n<b>Qaysi kunlarga yozildi:</b>")
        for alloc in allocations[:10]:
            day = alloc.get("billing_date") or alloc.get("billing_date_snapshot")
            lines.append(f"• {fdate(day)} — {money(alloc.get('amount_tiyin'))}")
    if row.get("reversal_reason"):
        lines.append(f"\n↩️ Bekor qilish sababi: {h(row.get('reversal_reason'))}")
    kb = Kb().nav(R, back=back_button("c.hist", p=ctx.nav.p, f=safe_filter(ctx.nav.f)))
    return Screen("\n".join(lines), kb.build())
