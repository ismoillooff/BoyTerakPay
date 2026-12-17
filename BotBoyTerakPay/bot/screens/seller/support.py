"""Sotuvchi: murojaatlar (88-bo'lim)."""

from __future__ import annotations

from bot.callbacks import compact_id, safe_filter
from bot.formatters import TICKET_STATUS, clip, fdatetime, h, status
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
)

R = SELLER
MIN_TEXT = 5
MAX_TEXT = 4000


async def _categories(ctx: Ctx) -> dict[str, str]:
    meta = await ctx.api.get("/seller/support/meta/")
    return {c["value"]: c["label"] for c in meta.get("categories") or []}


@screen("s.sup", role=R)
async def support(ctx: Ctx) -> Screen:
    kb = Kb().row(b("➕ Yangi murojaat", "s.supn")).row(b("📂 Murojaatlarim", "s.tks"))
    kb.nav(R, back=back_button("s.menu"))
    return Screen(
        "<b>💬 Murojaatlar</b>\n\nSavol, muammo yoki taklifingizni ma'muriyatga "
        "yuboring. Javob shu yerda va bildirishnomada keladi.",
        kb.build(),
    )


@screen("s.supn", role=R)
async def new_ticket(ctx: Ctx) -> Screen:
    categories = await _categories(ctx)
    kb = Kb().grid([b(label, "s.supc", f=value) for value, label in categories.items()], width=2)
    kb.nav(R, back=back_button("s.sup"))
    return Screen("<b>➕ Yangi murojaat</b>\n\nMavzuni tanlang:", kb.build())


@screen("s.supc", role=R)
async def ticket_category(ctx: Ctx) -> Screen:
    categories = await _categories(ctx)
    category = safe_filter(ctx.nav.f)
    if category not in categories:
        raise ScreenError("Noma'lum mavzu. Qaytadan tanlang.", back=back_button("s.supn"))
    await ctx.ask("s.sup.text", category=category)
    return Screen(
        f"<b>{h(categories[category])}</b>\n\n✍️ Murojaat matnini bitta xabarda yozing.",
        Kb().row(b("❌ Bekor qilish", "s.sup")).build(),
    )


@text_input("s.sup.text", role=R)
async def ticket_text(ctx: Ctx, text: str) -> Screen:
    category = str(ctx.params.get("category") or "")
    if not MIN_TEXT <= len(text) <= MAX_TEXT:
        return Screen(
            f"⚠️ Matn {MIN_TEXT}–{MAX_TEXT} belgi oralig'ida bo'lsin. Qaytadan yozing.",
            Kb().row(b("❌ Bekor qilish", "s.sup")).build(),
        )
    await ctx.done_input()
    categories = await _categories(ctx)
    token = ctx.prepare("s.sup", category=category, body=text)
    return Screen(
        "<b>💬 Murojaatni tasdiqlang</b>\n\n"
        f"Mavzu: <b>{h(categories.get(category, category))}</b>\n\n"
        f"{h(clip(text, 1500))}",
        Kb().row(b("✅ Yuborish", "s.supx", i=token), b("❌ Bekor qilish", "s.sup")).build(),
    )


@screen("s.supx", role=R, financial=True)
async def ticket_submit(ctx: Ctx) -> Screen:
    async def call(item):
        p = item.params
        subject = clip(p["body"].splitlines()[0], 80)
        return await ctx.api.post(
            "/seller/support/",
            {
                "category": p["category"],
                "subject": subject,
                "body": p["body"],
                "contract": await ctx.get_data("s_contract"),
                "attach_shop": True,
            },
        )

    _, ticket, _ = await ctx.execute("s.sup", call)
    text = (
        "✅ <b>Murojaat yuborildi.</b>\n\n"
        f"Raqam: <code>{h(ticket.get('reference'))}</code>\n"
        f"Holat: {status(TICKET_STATUS, ticket.get('status'))}"
    )
    kb = Kb().row(b("👁 Ko'rish", "s.tkt", i=compact_id(ticket.get("public_id"))))
    kb.nav(R, back=back_button("s.sup"))
    return Screen(text, kb.build())


@screen("s.tks", role=R)
async def tickets(ctx: Ctx) -> Screen:
    data = await ctx.api.get("/seller/support/", **page_params(ctx.nav.p))
    rows, page, pages = page_info(data, ctx.nav.p)
    lines = ["<b>📂 Murojaatlarim</b>\n"]
    if not rows:
        lines.append("<i>Hozircha murojaat yo'q.</i>")
    buttons = []
    for index, row in enumerate(rows, start=first_index(page)):
        lines.append(
            f"<b>{index}.</b> <code>{h(row.get('reference'))}</code> · "
            f"{status(TICKET_STATUS, row.get('status'))}\n"
            f"   {h(clip(row.get('subject'), 60))}\n"
            f"   <i>{fdatetime(row.get('last_message_at') or row.get('created_at'))}</i>"
        )
        buttons.append(b(f"{index}. {row.get('reference')}", "s.tkt",
                         i=compact_id(row.get("public_id")), p=page))
    kb = Kb().grid(buttons, width=2).pager("s.tks", page, pages)
    kb.row(b("➕ Yangi murojaat", "s.supn"))
    kb.nav(R, back=back_button("s.sup"), refresh=refresh_button("s.tks", p=page))
    return Screen("\n".join(lines), kb.build())


@screen("s.tkt", role=R)
async def ticket_detail(ctx: Ctx) -> Screen:
    ticket = await ctx.api.get(f"/seller/support/{ctx.uuid()}/")
    lines = [
        f"<b>💬 Murojaat</b> <code>{h(ticket.get('reference'))}</code>\n",
        f"Mavzu: <b>{h(ticket.get('subject'))}</b>",
        f"Holat: {status(TICKET_STATUS, ticket.get('status'))}",
        f"Savdo joyi: {h(ticket.get('market_place_code') or '—')}",
    ]
    messages = ticket.get("messages") or []
    if len(messages) > 6:
        lines.append(f"\n<i>… oldingi {len(messages) - 6} ta xabar Mini App'da</i>")
    for message in messages[-6:]:
        who = "👤 Siz" if message.get("author_role") == "SELLER" else f"🏢 {h(message.get('author_label'))}"
        lines.append(
            f"\n{who} · <i>{fdatetime(message.get('created_at'))}</i>\n"
            f"{h(clip(message.get('body'), 450))}"
        )
    kb = Kb()
    if ticket.get("is_open"):
        kb.row(b("✍️ Javob yozish", "s.tkr", i=ctx.nav.i))
    kb.row(refresh_button("s.tkt", i=ctx.nav.i, p=ctx.nav.p))
    kb.nav(R, back=back_button("s.tks", p=ctx.nav.p))
    return Screen("\n".join(lines), kb.build())


@screen("s.tkr", role=R)
async def ticket_reply(ctx: Ctx) -> Screen:
    public_id = ctx.uuid()
    await ctx.ask("s.tkt.reply", ticket=public_id)
    return Screen(
        "✍️ Javobingizni bitta xabarda yozing.",
        Kb().row(b("❌ Bekor qilish", "s.tkt", i=ctx.nav.i)).build(),
    )


@text_input("s.tkt.reply", role=R)
async def ticket_reply_input(ctx: Ctx, text: str) -> Screen:
    ticket_id = str(ctx.params.get("ticket") or "")
    hex_id = compact_id(ticket_id)
    if not hex_id:
        await ctx.done_input()
        raise ScreenError("Murojaat topilmadi.")
    if not 1 <= len(text) <= MAX_TEXT:
        return Screen("⚠️ Matn juda uzun. Qisqartirib yozing.",
                      Kb().row(b("❌ Bekor qilish", "s.tkt", i=hex_id)).build())
    await ctx.done_input()
    await ctx.api.post(f"/seller/support/{ticket_id}/messages/", {"body": text})
    ctx.nav = ctx.nav.model_copy(update={"i": hex_id})
    view = await ticket_detail(ctx)
    view.text = "✅ Javob yuborildi.\n\n" + view.text
    return view
