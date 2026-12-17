"""
Pattachi: sotuvchilar (91), qarzdorlar (92), marshrut (95), savdo joyi kartasi.

Ro'yxatlar FAQAT backend qaytargan qamrov ichida (CollectorAssignment). Bot
hech qanday ID bo'yicha qamrovni o'zi tekshirmaydi — begona savdo joyi ID si
backendda 404 beradi. Qarz va holat backend selectorlaridan olinadi.

Kelib chiqish (`f`) formati kartadan «Orqaga» to'g'ri ro'yxatga qaytishi uchun:
    s.<status>  — sotuvchilar ro'yxati;  d.<yosh>  — qarzdorlar;  r — marshrut;
    i           — muammo uchun savdo joyi tanlash rejimi.
"""

from __future__ import annotations

from bot.callbacks import compact_id, safe_filter
from bot.config import settings
from bot.formatters import (
    CHARGE_STATUS,
    METHOD,
    PAYMENT_STATUS,
    VISIT_RESULT,
    clip,
    fdate,
    fdate_short,
    full_phone,
    h,
    mask_phone,
    money,
    money_short,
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
    text_input,
    webapp_button,
)

R = COLLECTOR

SHOP_FILTERS = {"all": "Hammasi", "paid": "To'lagan", "unpaid": "Qarzdor", "pending": "Kutilmoqda"}
AGE_FILTERS = {"": "Hammasi", "1": "1 kun", "2-3": "2–3 kun", "4-7": "4–7 kun", "7+": "7+ kun"}


def _origin_back(f: str, p: int) -> object:
    kind, _, value = f.partition(".")
    if kind == "d":
        return back_button("c.dbt", p=p, f=value)
    if kind == "r":
        return back_button("c.route", p=p)
    if kind == "i":
        return back_button("c.shops", p=p, f="i")
    return back_button("c.shops", p=p, f=value if value in SHOP_FILTERS else "")


def _row_line(index: int, row: dict) -> str:
    flags = []
    if row.get("has_waiting_cash"):
        flags.append("💵")
    if row.get("has_open_qr"):
        flags.append("📲")
    return (
        f"<b>{index}. {h(row.get('market_place_code'))}</b> · {h(clip(row.get('tenant_name'), 32))}"
        f" {' '.join(flags)}\n"
        f"   Qarz: <b>{money(row.get('total_due_tiyin'))}</b>"
        f" · Bugun: {status(CHARGE_STATUS, row.get('today_status'))}"
    )


# ================================================================= sotuvchilar (91)
@screen("c.shops", role=R)
async def shops(ctx: Ctx) -> Screen:
    raw = safe_filter(ctx.nav.f)
    pick_issue = raw == "i"
    flt = "all" if pick_issue or raw not in SHOP_FILTERS else raw
    search = await ctx.get_data("c_search") or ""

    params = page_params(ctx.nav.p)
    params.update(status=flt, sort="route", search=search)
    data = await ctx.api.get("/collector/shops/", **params)
    rows, page, pages = page_info(data, ctx.nav.p)

    title = "⚠️ Muammo uchun savdo joyini tanlang" if pick_issue else "👥 Sotuvchilar"
    lines = [f"<b>{title}</b> · {SHOP_FILTERS[flt]} ({int(data.get('count') or 0)})"]
    if search:
        lines.append(f"🔎 Qidiruv: <b>{h(search)}</b>")
    lines.append("")
    if not rows:
        lines.append("<i>Hech narsa topilmadi.</i>")
    buttons = []
    origin = "i" if pick_issue else f"s.{flt}"
    target = "c.isc" if pick_issue else "c.shop"
    for index, row in enumerate(rows, start=first_index(page)):
        lines.append(_row_line(index, row))
        buttons.append(b(f"{index}. {row.get('market_place_code')}", target,
                         i=compact_id(row.get("market_place_public_id")), p=page, f=origin))

    kb = Kb().grid(buttons, width=3)
    kb.pager("c.shops", page, pages, f="i" if pick_issue else flt)
    if not pick_issue:
        kb.grid([
            b(("✅ " if key == flt else "") + label, "c.shops", f=key)
            for key, label in SHOP_FILTERS.items()
        ], width=4)
    kb.row(
        b("🔎 Qidirish", "c.srch", f="i" if pick_issue else flt),
        b("✖️ Qidiruvni tozalash", "c.srchx", f="i" if pick_issue else flt) if search else None,
    )
    back = back_button("c.iss") if pick_issue else back_button("c.home")
    kb.nav(R, back=back, refresh=refresh_button("c.shops", p=page, f="i" if pick_issue else flt))
    return Screen("\n".join(lines), kb.build())


@screen("c.srch", role=R)
async def search_ask(ctx: Ctx) -> Screen:
    await ctx.ask("c.search", f=safe_filter(ctx.nav.f))
    return Screen(
        "🔎 Savdo joyi kodi yoki sotuvchi ismini yozing.\n\nMasalan: <code>A-024</code> yoki <code>Ali</code>",
        Kb().row(b("❌ Bekor qilish", "c.shops", f=safe_filter(ctx.nav.f))).build(),
    )


@text_input("c.search", role=R)
async def search_input(ctx: Ctx, text: str) -> Screen:
    await ctx.done_input()
    await ctx.set_data(c_search=clip(text.strip(), 40))
    ctx.nav = ctx.nav.model_copy(update={"p": 1, "f": safe_filter(str(ctx.params.get("f") or ""))})
    return await shops(ctx)


@screen("c.srchx", role=R)
async def search_clear(ctx: Ctx) -> Screen:
    await ctx.set_data(c_search="")
    ctx.nav = ctx.nav.model_copy(update={"p": 1})
    return await shops(ctx)


# ================================================================= qarzdorlar (92)
@screen("c.dbt", role=R)
async def debtors(ctx: Ctx) -> Screen:
    age = safe_filter(ctx.nav.f)
    age = age if age in AGE_FILTERS else ""
    params = page_params(ctx.nav.p)
    params.update(age=age, sort="debt")
    data = await ctx.api.get("/collector/debtors/", **params)
    rows = list(data.get("results") or [])
    page = int(data.get("page") or 1)
    pages = int(data.get("num_pages") or 1)
    buckets = data.get("buckets") or {}

    lines = [
        f"<b>📊 Qarzdorlar</b> · {AGE_FILTERS[age]}",
        f"Soni: <b>{int(data.get('count') or 0)}</b> · Jami: <b>{money(data.get('total_tiyin'))}</b>\n",
    ]
    if not rows:
        lines.append("<i>Qarzdor topilmadi.</i>")
    buttons = []
    for index, row in enumerate(rows, start=first_index(page)):
        oldest = row.get("oldest_unpaid_date")
        lines.append(
            f"<b>{index}. {h(row.get('market_place_code'))}</b> · {h(clip(row.get('tenant_name'), 32))}\n"
            f"   Qarz: <b>{money(row.get('total_due_tiyin'))}</b> · {int(row.get('overdue_days') or 0)} kun"
            + (f" · {fdate_short(oldest)} dan" if oldest else "")
        )
        buttons.append(b(f"{index}. {row.get('market_place_code')}", "c.shop",
                         i=compact_id(row.get("market_place_public_id")), p=page, f=f"d.{age}"))
    kb = Kb().grid(buttons, width=3).pager("c.dbt", page, pages, f=age)
    kb.grid([
        b(("✅ " if key == age else "") + label
          + (f" ({buckets.get(key, 0)})" if key else ""), "c.dbt", f=key)
        for key, label in AGE_FILTERS.items()
    ], width=3)
    kb.nav(R, back=back_button("c.home"), refresh=refresh_button("c.dbt", p=page, f=age))
    return Screen("\n".join(lines), kb.build())


# ================================================================= marshrut (95)
@screen("c.route", role=R)
async def route(ctx: Ctx) -> Screen:
    data = await ctx.api.get("/collector/route/", **page_params(ctx.nav.p))
    rows = list(data.get("results") or [])
    page = int(data.get("page") or 1)
    pages = int(data.get("num_pages") or 1)
    current = data.get("current_index")

    lines = [
        f"<b>🗺 Marshrut</b> · {int(data.get('done') or 0)}/{int(data.get('total') or 0)} bajarildi\n"
    ]
    if not rows:
        lines.append("<i>Marshrutda savdo joyi yo'q.</i>")
    buttons = []
    current_row = None
    for index, row in enumerate(rows, start=first_index(page)):
        mark = "✅" if row.get("is_done") else ("▶️" if row.get("is_current") else "▫️")
        if row.get("is_current"):
            current_row = row
        debt = int(row.get("total_due_tiyin") or 0)
        state = f"{money_short(debt)} qarz" if debt else "To'langan"
        lines.append(
            f"{mark} <b>{index}. {h(row.get('market_place_code'))}</b> — "
            f"{h(clip(row.get('tenant_name'), 24))} — {state}"
        )
        buttons.append(b(f"{index}. {row.get('market_place_code')}", "c.shop",
                         i=compact_id(row.get("market_place_public_id")), p=page, f="r"))

    kb = Kb()
    if current_row is not None:
        cid = compact_id(current_row.get("market_place_public_id"))
        kb.row(b(f"▶️ Keyingi: {current_row.get('market_place_code')}", "c.shop", i=cid, p=page, f="r"))
        kb.row(b("💰 Yig'im", "c.col", i=cid, p=page, f="r"), b("⚠️ Muammo", "c.isc", i=cid, p=page, f="r"))
    elif current is not None:
        kb.row(b("▶️ Keyingi", "c.route", p=int(current) // settings.list_page_size + 1))
    kb.grid(buttons, width=3).pager("c.route", page, pages)
    kb.nav(R, back=back_button("c.home"), refresh=refresh_button("c.route", p=page))
    return Screen("\n".join(lines), kb.build())


# ================================================================= savdo joyi kartasi
@screen("c.shop", role=R)
async def shop_detail(ctx: Ctx) -> Screen:
    data = await ctx.api.get(f"/collector/shops/{ctx.uuid()}/")
    back = _origin_back(safe_filter(ctx.nav.f), ctx.nav.p)
    head = (
        f"<b>🏪 {h(data.get('market_place_code'))}</b> · "
        f"{h(data.get('sector_name') or data.get('sector_code'))}, {h(data.get('market_name'))}"
    )
    if not data.get("has_contract"):
        return Screen(head + "\n\n<i>Bu joyda amaldagi shartnoma yo'q (bo'sh joy).</i>",
                      Kb().nav(R, back=back).build())

    tenant = data.get("tenant") or {}
    money_info = data.get("money") or {}
    payments = data.get("payments") or []
    oldest = money_info.get("oldest_unpaid_date")
    lines = [
        head + "\n",
        f"👤 <b>{h(tenant.get('name'))}</b>",
        f"📞 {mask_phone(tenant.get('phone'))}",
        f"💵 Kunlik stavka: {money(data.get('daily_rate_tiyin'))}\n",
        f"Bugungi hisob: <b>{money(money_info.get('today_due_tiyin'))}</b>"
        f" — {status(CHARGE_STATUS, money_info.get('today_status'))}",
        f"Oldingi qarz: <b>{money(money_info.get('previous_debt_tiyin'))}</b>",
        f"Jami qarz: <b>{money(money_info.get('total_due_tiyin'))}</b>",
        f"Eng eski qarz: {fdate(oldest) if oldest else '—'}"
        + (f" ({int(money_info.get('overdue_days') or 0)} kun)" if oldest else ""),
    ]
    if data.get("visit_result"):
        lines.append(f"📍 Bugungi tashrif: {status(VISIT_RESULT, data.get('visit_result'))}")
    if payments:
        last = payments[0]
        lines.append(
            f"\nOxirgi to'lov: <b>{money(last.get('amount_tiyin'))}</b> · "
            f"{METHOD.get(last.get('method'), h(last.get('method')))} · "
            f"{fdate_short(last.get('business_date') or last.get('created_at'))} · "
            f"{status(PAYMENT_STATUS, last.get('status'))}"
        )
    issues = data.get("open_issues") or []
    if issues:
        lines.append(f"⚠️ Ochiq muammolar: {len(issues)}")

    i, p, f = ctx.nav.i, ctx.nav.p, safe_filter(ctx.nav.f)
    kb = Kb()
    if int(money_info.get("total_due_tiyin") or 0) > 0:
        kb.row(b("💵 Naqd qabul", "c.col", i=i, p=p, f=f), b("📲 QR to'lov", "c.qr", i=i, p=p, f=f))
    kb.row(b("📞 Aloqa", "c.tel", i=i, p=p, f=f), b("⚠️ Muammo", "c.isc", i=i, p=p, f=f))
    kb.row(b("📍 Tashrif natijasi", "c.vis", i=i, p=p, f=f))
    kb.row(refresh_button("c.shop", i=i, p=p, f=f))
    kb.nav(R, back=back)
    return Screen("\n".join(lines), kb.build())


@screen("c.tel", role=R)
async def contact(ctx: Ctx) -> Screen:
    """Telefon faqat backend shu pattachiga shu savdo joyini ochsa ko'rinadi."""
    data = await ctx.api.get(f"/collector/shops/{ctx.uuid()}/")
    tenant = data.get("tenant") or {}
    if not tenant.get("phone"):
        raise ScreenError("Telefon raqami mavjud emas.")
    text = (
        f"<b>📞 Aloqa — {h(data.get('market_place_code'))}</b>\n\n"
        f"👤 {h(tenant.get('name'))}\n📱 {full_phone(tenant.get('phone'))}"
    )
    kb = Kb().nav(R, back=back_button("c.shop", i=ctx.nav.i, p=ctx.nav.p, f=safe_filter(ctx.nav.f)))
    return Screen(text, kb.build())


# ================================================================= tashrif
async def _visit_results(ctx: Ctx) -> dict[str, str]:
    meta = await ctx.api.get("/collector/issues/meta/")
    return {v["value"]: v["label"] for v in meta.get("visit_results") or []}


@screen("c.vis", role=R)
async def visit(ctx: Ctx) -> Screen:
    ctx.uuid()
    results = await _visit_results(ctx)
    i, p, f = ctx.nav.i, ctx.nav.p, safe_filter(ctx.nav.f)
    kb = Kb().grid([b(label, "c.visx", i=i, p=p, f=value) for value, label in results.items()],
                   width=2)
    kb.nav(R, back=back_button("c.shop", i=i, p=p, f=f))
    return Screen("<b>📍 Tashrif natijasi</b>\n\nBugungi tashrif natijasini belgilang:", kb.build())


@screen("c.visx", role=R)
async def visit_save(ctx: Ctx) -> Screen:
    place = ctx.uuid()
    result = safe_filter(ctx.nav.f)
    results = await _visit_results(ctx)
    if result not in results:
        raise ScreenError("Noma'lum natija.")
    # Tashrif moliyaviy amal EMAS; backend kun bo'yicha yangilaydi (upsert).
    await ctx.api.post(f"/collector/shops/{place}/visit/", {"result": result})
    ctx.nav = ctx.nav.model_copy(update={"f": ""})
    view = await shop_detail(ctx)
    view.text = f"✅ Tashrif belgilandi: {h(results[result])}\n\n" + view.text
    return view


__all__ = ["webapp_button"]
