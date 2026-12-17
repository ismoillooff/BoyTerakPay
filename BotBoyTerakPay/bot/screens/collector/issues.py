"""Pattachi: muammolar (97-bo'lim). Kategoriyalar backenddan olinadi."""

from __future__ import annotations

from bot.callbacks import compact_id, expand_id, safe_filter
from bot.formatters import ISSUE_CATEGORY, ISSUE_STATUS, clip, fdatetime, h, status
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
    text_input,
)

R = COLLECTOR
MAX_TEXT = 1000


async def _categories(ctx: Ctx) -> dict[str, str]:
    meta = await ctx.api.get("/collector/issues/meta/")
    return {c["value"]: c["label"] for c in meta.get("categories") or []}


@screen("c.iss", role=R)
async def issues_menu(ctx: Ctx) -> Screen:
    kb = (
        Kb()
        .row(b("➕ Savdo joyi bo'yicha muammo", "c.shops", f="i"))
        .row(b("➕ Umumiy (sektor) muammo", "c.isc"))
        .row(b("📂 Muammolarim", "c.isl"))
    )
    kb.nav(R, back=back_button("c.menu"))
    return Screen("<b>⚠️ Muammolar</b>\n\nMuammoni ma'muriyatga yuboring.", kb.build())


@screen("c.isc", role=R)
async def issue_category(ctx: Ctx) -> Screen:
    """`i` bo'lsa — savdo joyi; bo'lmasa sektor darajasidagi muammo."""
    place_hex = ctx.nav.i
    title = "Umumiy muammo"
    if place_hex:
        data = await ctx.api.get(f"/collector/shops/{ctx.uuid()}/")  # qamrov backendda
        title = f"🏪 {h(data.get('market_place_code'))}"
    categories = await _categories(ctx)
    kb = Kb().grid([b(label, "c.isk", i=place_hex, f=value) for value, label in categories.items()],
                   width=2)
    kb.nav(R, back=back_button("c.shop", i=place_hex) if place_hex else back_button("c.iss"))
    return Screen(f"<b>⚠️ Muammo yuborish</b>\n{title}\n\nKategoriyani tanlang:", kb.build())


@screen("c.isk", role=R)
async def issue_describe(ctx: Ctx) -> Screen:
    categories = await _categories(ctx)
    category = safe_filter(ctx.nav.f)
    if category not in categories:
        raise ScreenError("Noma'lum kategoriya.")
    place = expand_id(ctx.nav.i) if ctx.nav.i else None
    await ctx.ask("c.issue.text", place=place, category=category)
    kb = Kb().row(b("⏭ Izohsiz yuborish", "c.isq", i=ctx.nav.i, f=category))
    kb.row(b("❌ Bekor qilish", "c.iss"))
    return Screen(
        f"<b>{h(categories[category])}</b>\n\n✍️ Muammoni qisqacha yozing (ixtiyoriy).",
        kb.build(),
    )


async def _confirm(ctx: Ctx, place: str | None, category: str, description: str) -> Screen:
    categories = await _categories(ctx)
    code = "Umumiy (sektor)"
    if place:
        data = await ctx.api.get(f"/collector/shops/{place}/")
        code = data.get("market_place_code") or "—"
    token = ctx.prepare("c.is", place=place, category=category, description=description)
    text = (
        "<b>⚠️ Muammoni tasdiqlang</b>\n\n"
        f"Savdo joyi: <b>{h(code)}</b>\n"
        f"Kategoriya: <b>{h(categories.get(category, category))}</b>\n"
        f"Izoh: {h(clip(description, 800)) or '—'}"
    )
    return Screen(text, Kb().row(b("✅ Yuborish", "c.isx", i=token), b("❌ Bekor", "c.iss")).build())


@screen("c.isq", role=R)
async def issue_without_text(ctx: Ctx) -> Screen:
    place = expand_id(ctx.nav.i) if ctx.nav.i else None
    return await _confirm(ctx, place, safe_filter(ctx.nav.f), "")


@text_input("c.issue.text", role=R)
async def issue_text(ctx: Ctx, text: str) -> Screen:
    if len(text) > MAX_TEXT:
        return Screen(f"⚠️ Izoh {MAX_TEXT} belgidan oshmasin.",
                      Kb().row(b("❌ Bekor qilish", "c.iss")).build())
    await ctx.done_input()
    return await _confirm(
        ctx, ctx.params.get("place"), str(ctx.params.get("category") or ""), text
    )


def _issue_text(row: dict) -> str:
    lines = [
        f"📌 {status(ISSUE_STATUS, row.get('status'))}",
        f"🏷 {status(ISSUE_CATEGORY, row.get('category'))}",
        f"🏪 {h(row.get('market_place_code') or 'Umumiy')}"
        + (f" · {h(row.get('tenant_name'))}" if row.get("tenant_name") else ""),
        f"🕒 {fdatetime(row.get('created_at'))}",
    ]
    if row.get("description"):
        lines.append(f"📝 {h(clip(row.get('description'), 800))}")
    if row.get("resolution_note"):
        lines.append(f"🧑‍💼 Javob: {h(row.get('resolution_note'))}")
    return "\n".join(lines)


@screen("c.isx", role=R, financial=True)
async def issue_submit(ctx: Ctx) -> Screen:
    async def call(item):
        p = item.params
        payload = {
            "category": p["category"],
            "description": p.get("description") or "",
            "idempotency_key": item.idempotency_key,
        }
        if p.get("place"):
            payload["market_place"] = p["place"]
        return await ctx.api.post("/collector/issues/", payload)

    _, row, _ = await ctx.execute("c.is", call)
    kb = Kb().row(b("📂 Muammolarim", "c.isl")).nav(R)
    return Screen("✅ <b>Muammo yuborildi.</b>\n\n" + _issue_text(row), kb.build())


@screen("c.isl", role=R)
async def issues_list(ctx: Ctx) -> Screen:
    data = await ctx.api.get("/collector/issues/", **page_params(ctx.nav.p))
    rows, page, pages = page_info(data, ctx.nav.p)
    lines = ["<b>📂 Muammolarim</b>\n"]
    if not rows:
        lines.append("<i>Hozircha muammo yo'q.</i>")
    buttons = []
    for index, row in enumerate(rows, start=first_index(page)):
        lines.append(
            f"<b>{index}.</b> {h(row.get('market_place_code') or 'Umumiy')} · {status(ISSUE_CATEGORY, row.get('category'))}\n"
            f"   {status(ISSUE_STATUS, row.get('status'))} · {fdatetime(row.get('created_at'))}"
        )
        buttons.append(b(f"{index}. 👁", "c.isd", i=compact_id(row.get("public_id")), p=page))
    kb = Kb().grid(buttons, width=3).pager("c.isl", page, pages)
    kb.nav(R, back=back_button("c.iss"), refresh=refresh_button("c.isl", p=page))
    return Screen("\n".join(lines), kb.build())


@screen("c.isd", role=R)
async def issue_detail(ctx: Ctx) -> Screen:
    row = await ctx.api.get(f"/collector/issues/{ctx.uuid()}/")
    kb = Kb().nav(R, back=back_button("c.isl", p=ctx.nav.p))
    return Screen("<b>⚠️ Muammo</b>\n\n" + _issue_text(row), kb.build())
