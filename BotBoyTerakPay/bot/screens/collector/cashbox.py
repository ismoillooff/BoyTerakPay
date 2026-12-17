"""
Pattachi: kassa (qo'ldagi naqd) va pul topshirish (96-bo'lim).

Balans backendda hisoblanadi (F-5). Topshirish summasi backenddagi
«topshirish mumkin» chegarasidan oshsa backend rad etadi (InsufficientCash).
Topshirish kassir tasdig'igacha PENDING — kassaga pul faqat kassir
tasdig'ida yoziladi.
"""

from __future__ import annotations

from bot.callbacks import compact_id, expand_id
from bot.formatters import (
    HANDOVER_STATUS,
    fdate,
    fdatetime,
    h,
    money,
    parse_amount_tiyin,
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
)

R = COLLECTOR


@screen("c.box", role=R)
async def cash_balance(ctx: Ctx) -> Screen:
    data = await ctx.api.get("/collector/cash-balance/")
    text = "\n".join([
        "<b>🏦 Kassa (qo'ldagi naqd)</b>\n",
        f"💵 Naqd yig'ilgan (jami): <b>{money(data.get('received_tiyin'))}</b>",
        f"   bugun: {money(data.get('received_today_tiyin'))}",
        f"👛 Qo'lda: <b>{money(data.get('in_hand_tiyin'))}</b>",
        f"⏳ Topshirishda band (kassir kutilmoqda): <b>{money(data.get('pending_handover_tiyin'))}</b>",
        f"✅ Topshirish mumkin: <b>{money(data.get('available_to_hand_over_tiyin'))}</b>",
        f"📤 Bugun topshirilgan: <b>{money(data.get('handed_over_today_tiyin'))}</b>",
        f"🟠 Nizodagi: {money(data.get('disputed_handover_tiyin'))}",
        f"🧾 Topshirilmagan to'lovlar: {int(data.get('unhanded_payment_count') or 0)} ta",
    ])
    kb = Kb()
    if int(data.get("available_to_hand_over_tiyin") or 0) > 0:
        kb.row(b("📤 Pul topshirish", "c.ho"))
    kb.row(b("📜 Topshirishlar tarixi", "c.hos"))
    kb.nav(R, back=back_button("c.home"), refresh=refresh_button("c.box"))
    return Screen(text, kb.build())


@screen("c.ho", role=R)
async def handover_start(ctx: Ctx) -> Screen:
    data = await ctx.api.get("/collector/cash-balance/")
    available = int(data.get("available_to_hand_over_tiyin") or 0)
    if available <= 0:
        raise ScreenError(
            "Topshirish uchun naqd yo'q (hammasi topshirilgan yoki kassir tasdig'ida).",
            back=back_button("c.box"),
        )
    markets = data.get("markets") or []
    if len(markets) > 1 and not ctx.nav.i:
        kb = Kb()
        for market in markets:
            kb.row(b(f"🏬 {market.get('name')}", "c.ho", i=compact_id(market.get("public_id"))))
        kb.nav(R, back=back_button("c.box"))
        return Screen("<b>📤 Pul topshirish</b>\n\nQaysi bozor kassasiga topshirasiz?", kb.build())

    market_hex = ctx.nav.i or (compact_id(markets[0].get("public_id")) if markets else "")
    market_name = next(
        (m.get("name") for m in markets if compact_id(m.get("public_id")) == market_hex), "—"
    )
    kb = Kb().row(b(f"Hammasi: {money(available)}", "c.hoq", i=market_hex, f="all"))
    kb.row(b("✏️ Boshqa summa", "c.hom", i=market_hex))
    kb.nav(R, back=back_button("c.box"))
    return Screen(
        "<b>📤 Pul topshirish</b>\n\n"
        f"🏬 Bozor kassasi: <b>{h(market_name)}</b>\n"
        f"✅ Topshirish mumkin: <b>{money(available)}</b>\n\n"
        "Summani tanlang:",
        kb.build(),
    )


async def _prepare(ctx: Ctx, market_hex: str, amount: int | None) -> Screen:
    data = await ctx.api.get("/collector/cash-balance/")
    available = int(data.get("available_to_hand_over_tiyin") or 0)
    if amount is None:
        amount = available
    if amount <= 0:
        raise ScreenError("Topshirish uchun naqd yo'q.", back=back_button("c.box"))
    market_id = expand_id(market_hex) if market_hex else None
    market_name = next(
        (m.get("name") for m in data.get("markets") or []
         if compact_id(m.get("public_id")) == market_hex), None
    ) or ((data.get("markets") or [{}])[0].get("name") if data.get("markets") else "—")
    token = ctx.prepare("c.ho", market=market_id, amount=amount, market_name=market_name)
    text = (
        "<b>📤 Pul topshirish — tasdiqlang</b>\n\n"
        f"💵 Summa: <b>{money(amount)}</b>\n"
        f"🏬 Kassa: <b>{h(market_name)}</b>\n"
        "🧾 Havola raqami: tasdiqdan so'ng beriladi\n\n"
        "Pul kassirga topshiriladi. Kassir qabul qilmaguncha summa «band» bo'lib turadi."
    )
    if amount > available:
        text += f"\n\n⚠️ Topshirish mumkin: {money(available)} — backend rad etishi mumkin."
    kb = Kb().row(b("✅ Topshirish", "c.hox", i=token), b("❌ Bekor", "c.box"))
    return Screen(text, kb.build())


@screen("c.hoq", role=R)
async def handover_all(ctx: Ctx) -> Screen:
    return await _prepare(ctx, ctx.nav.i, None)


@screen("c.hom", role=R)
async def handover_custom(ctx: Ctx) -> Screen:
    await ctx.ask("c.ho.amount", market=ctx.nav.i)
    return Screen(
        "✏️ Topshiriladigan summani so'mda yozing.\n\nMasalan: <code>1500000</code>",
        Kb().row(b("❌ Bekor qilish", "c.box")).build(),
    )


@text_input("c.ho.amount", role=R)
async def handover_custom_input(ctx: Ctx, text: str) -> Screen:
    amount = parse_amount_tiyin(text)
    if amount is None:
        return Screen("⚠️ Summani faqat raqam bilan yozing, masalan <code>1500000</code>.",
                      Kb().row(b("❌ Bekor qilish", "c.box")).build())
    await ctx.done_input()
    return await _prepare(ctx, str(ctx.params.get("market") or ""), amount)


def _handover_lines(row: dict) -> list[str]:
    lines = [
        f"🧾 Havola: <code>{h(row.get('reference'))}</code>",
        f"💵 Summa: <b>{money(row.get('amount_tiyin'))}</b>",
        f"🏬 {h(row.get('market_name'))} · {fdate(row.get('business_date'))}",
        f"📌 Holat: {status(HANDOVER_STATUS, row.get('status'))}",
        f"🕒 Yaratilgan: {fdatetime(row.get('created_at'))}",
    ]
    if row.get("cashier_name"):
        lines.append(f"🏦 Kassir: {h(row.get('cashier_name'))}")
    if row.get("confirmed_at"):
        lines.append(f"✅ Qabul qilingan: {fdatetime(row.get('confirmed_at'))}")
    if row.get("status") == "DISPUTED":
        lines.append(f"🔢 Kassir sanagan: {money(row.get('counted_amount_tiyin'))}")
        lines.append(f"Farq: {money(row.get('mismatch_tiyin'))}")
        if row.get("dispute_note"):
            lines.append(f"Izoh: {h(row.get('dispute_note'))}")
    return lines


@screen("c.hox", role=R, financial=True)
async def handover_execute(ctx: Ctx) -> Screen:
    async def call(item):
        payload = {"amount_tiyin": item.params["amount"], "idempotency_key": item.idempotency_key}
        if item.params.get("market"):
            payload["market"] = item.params["market"]
        return await ctx.api.post("/collector/handovers/", payload)

    _, row, duplicate = await ctx.execute("c.ho", call)
    text = "✅ <b>Topshirish yaratildi — kassir tasdig'i kutilmoqda.</b>\n\n" + "\n".join(_handover_lines(row))
    if duplicate:
        text += "\n\n<i>Takroriy bosish — yangi topshirish yaratilmadi.</i>"
    kb = Kb().row(b("👁 Batafsil", "c.hod", i=compact_id(row.get("public_id"))), b("🏦 Kassa", "c.box"))
    kb.nav(R)
    return Screen(text, kb.build())


@screen("c.hos", role=R)
async def handovers(ctx: Ctx) -> Screen:
    data = await ctx.api.get("/collector/handovers/", **page_params(ctx.nav.p))
    rows, page, pages = page_info(data, ctx.nav.p)
    lines = ["<b>📜 Topshirishlar tarixi</b>\n"]
    if not rows:
        lines.append("<i>Hozircha topshirish yo'q.</i>")
    buttons = []
    for index, row in enumerate(rows, start=first_index(page)):
        lines.append(
            f"<b>{index}.</b> <code>{h(row.get('reference'))}</code> · <b>{money(row.get('amount_tiyin'))}</b>\n"
            f"   {fdatetime(row.get('created_at'))} · {status(HANDOVER_STATUS, row.get('status'))}"
        )
        buttons.append(b(f"{index}. 👁", "c.hod", i=compact_id(row.get("public_id")), p=page))
    kb = Kb().grid(buttons, width=3).pager("c.hos", page, pages)
    kb.nav(R, back=back_button("c.box"), refresh=refresh_button("c.hos", p=page))
    return Screen("\n".join(lines), kb.build())


@screen("c.hod", role=R)
async def handover_detail(ctx: Ctx) -> Screen:
    row = await ctx.api.get(f"/collector/handovers/{ctx.uuid()}/")
    lines = ["<b>📤 Topshirish</b>\n", *_handover_lines(row)]
    if row.get("note"):
        lines.append(f"📝 {h(row.get('note'))}")
    if row.get("resolution_note"):
        lines.append(f"🧑‍💼 Admin qarori: {h(row.get('resolution_note'))}")
    kb = Kb().nav(R, back=back_button("c.hos", p=ctx.nav.p),
                  refresh=refresh_button("c.hod", i=ctx.nav.i, p=ctx.nav.p))
    return Screen("\n".join(lines), kb.build())
