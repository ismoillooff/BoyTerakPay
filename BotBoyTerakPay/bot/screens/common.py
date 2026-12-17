"""Umumiy ekranlar: rol tanlash, bildirishnomalar (barcha rollar uchun)."""

from __future__ import annotations

from bot.callbacks import compact_id, safe_filter
from bot.formatters import clip, fdatetime, h
from bot.screens.engine import (
    CASHIER,
    COLLECTOR,
    REGISTRY,
    ROLE_PREFIX,
    SELLER,
    Ctx,
    Kb,
    Screen,
    b,
    first_index,
    page_info,
    page_params,
    screen,
    webapp_button,
)

ROLE_BUTTON = {SELLER: "🏪 Sotuvchi", COLLECTOR: "💼 Pattachi", CASHIER: "🏦 Kassir"}


@screen("home")
async def home(ctx: Ctx) -> Screen:
    """Kirish: bitta rol bo'lsa to'g'ri menyuga, bir nechta bo'lsa tanlash."""
    panels = ctx.panels
    if len(panels) == 1:
        return await REGISTRY[f"{ROLE_PREFIX[panels[0]]}.menu"].fn(ctx)
    kb = Kb()
    for panel in panels:
        kb.row(b(ROLE_BUTTON[panel], f"{ROLE_PREFIX[panel]}.menu"))
    kb.row(webapp_button("📱 Mini App"))
    return Screen(
        f"Assalomu alaykum, <b>{h(ctx.full_name)}</b>.\n\n"
        "Sizda bir nechta vazifa mavjud. Qaysi panel bilan ishlaysiz?",
        kb.build(),
    )


def role_switch_button(ctx: Ctx):
    return b("🔀 Rolni almashtirish", "home") if len(ctx.panels) > 1 else None


# ================================================================= bildirishnoma
NOTIFICATION_KIND = {
    "PAYMENT": "💳", "CASH": "💵", "DEBT": "📊", "CHARGE": "📅",
    "SUPPORT": "💬", "CONTRACT": "📄", "ACCOUNT": "👤", "SYSTEM": "⚙️",
}

#: Backend `link.screen` -> (rol, bot ekrani, ID kerakmi). Bildirishnoma
#: ichidagi havola ham, backend yuborgan «🤖 Botda ko'rish» tugmasi ham shu
#: jadval orqali ochiladi.
DEEP_LINKS: dict[str, list[tuple[str, str, bool]]] = {
    "payment": [(SELLER, "s.payd", True)],
    "cash_declaration": [(SELLER, "s.cdl", False)],
    "ticket": [(SELLER, "s.tkt", True)],
    "charge": [(SELLER, "s.chg", False)],
    "debt": [(SELLER, "s.debt", False)],
    "collection": [(COLLECTOR, "c.cold", True)],
    "cash_confirmation": [(COLLECTOR, "c.cfd", True)],
    "handover": [(COLLECTOR, "c.hod", True)],
    "issue": [(COLLECTOR, "c.isd", True)],
    "cashier_handover": [(CASHIER, "k.ho", True)],
    "cashier_handovers": [(CASHIER, "k.hol", False)],
}


def deep_link_target(link: dict | None, panels: list[str]) -> tuple[str, str] | None:
    """(bot ekrani, compact id) — foydalanuvchi roli mos kelsa."""
    if not isinstance(link, dict):
        return None
    for role, code, needs_id in DEEP_LINKS.get(str(link.get("screen") or ""), []):
        if role not in panels:
            continue
        ident = compact_id(link.get("public_id"))
        if needs_id and not ident:
            continue
        return code, ident
    return None


def _register_notifications(role: str) -> None:
    prefix = ROLE_PREFIX[role]
    base = f"/{role}/notifications/"

    @screen(f"{prefix}.ntf", role=role)
    async def notifications(ctx: Ctx) -> Screen:
        unread_only = safe_filter(ctx.nav.f) == "u"
        params = page_params(ctx.nav.p)
        if unread_only:
            params["unread"] = "1"
        data = await ctx.api.get(base, **params)
        rows, page, pages = page_info(data, ctx.nav.p)
        unread = int(data.get("unread_count") or 0)

        lines = [f"<b>🔔 Bildirishnomalar</b>\nO'qilmagan: <b>{unread}</b>"]
        if not rows:
            lines.append("\n<i>Hozircha bildirishnoma yo'q.</i>")
        kb = Kb()
        buttons = []
        for index, row in enumerate(rows, start=first_index(page)):
            mark = "🔵" if not row.get("is_read") else "⚪️"
            icon = NOTIFICATION_KIND.get(row.get("kind"), "🔔")
            lines.append(
                f"\n{mark} <b>{index}.</b> {icon} <b>{h(clip(row.get('title'), 70))}</b>"
                f"\n{h(clip(row.get('body'), 140))}"
                f"\n<i>{fdatetime(row.get('created_at'))}</i>"
            )
            buttons.append(b(f"{mark} {index}", f"{prefix}.ntfo",
                             i=compact_id(row.get("public_id")), p=page, f=ctx.nav.f))
        kb.grid(buttons, width=3)
        kb.pager(f"{prefix}.ntf", page, pages, f=ctx.nav.f)
        kb.row(
            b("📬 Hammasi" if unread_only else "🔵 O'qilmaganlar",
              f"{prefix}.ntf", f="" if unread_only else "u"),
            b("✅ Hammasini o'qish", f"{prefix}.ntfa", f=ctx.nav.f) if unread else None,
        )
        kb.nav(role, refresh=b("🔄 Yangilash", f"{prefix}.ntf", p=page, f=ctx.nav.f))
        return Screen("\n".join(lines), kb.build())

    @screen(f"{prefix}.ntfo", role=role)
    async def notification_open(ctx: Ctx) -> Screen:
        public_id = ctx.uuid()
        params = page_params(ctx.nav.p)
        if safe_filter(ctx.nav.f) == "u":
            params["unread"] = "1"
        data = await ctx.api.get(base, **params)
        row = next((r for r in data.get("results") or [] if r.get("public_id") == public_id), None)
        if row is None:
            # Sahifa o'zgargan bo'lishi mumkin — faqat o'qildi deb belgilaymiz.
            await ctx.api.post(f"{base}{public_id}/read/")
            return await notifications(ctx)
        if not row.get("is_read"):
            await ctx.api.post(f"{base}{public_id}/read/")

        icon = NOTIFICATION_KIND.get(row.get("kind"), "🔔")
        text = (
            f"{icon} <b>{h(row.get('title'))}</b>\n\n{h(clip(row.get('body'), 1500))}"
            f"\n\n<i>{fdatetime(row.get('created_at'))}</i>\n✅ O'qildi"
        )
        kb = Kb()
        target = deep_link_target(row.get("link"), ctx.panels)
        if target:
            kb.row(b("↗️ Ochish", target[0], i=target[1]))
        kb.nav(role, back=b("◀️ Orqaga", f"{prefix}.ntf", p=ctx.nav.p, f=ctx.nav.f))
        return Screen(text, kb.build())

    @screen(f"{prefix}.ntfa", role=role)
    async def notifications_read_all(ctx: Ctx) -> Screen:
        await ctx.api.post(f"{base}read-all/")
        ctx.nav = ctx.nav.model_copy(update={"p": 1, "f": ""})
        return await notifications(ctx)


for _role in (SELLER, COLLECTOR, CASHIER):
    _register_notifications(_role)


@screen("noop")
async def noop(ctx: Ctx) -> Screen:  # pragma: no cover — ishlovchi oldinroq to'xtatadi
    return Screen("")
