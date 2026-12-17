"""
Kassir: bosh sahifa, topshirishlarni qabul qilish / nizo, kassa, tarix.

MOLIYAVIY INVARIANTLAR (100–102):
  * CashboxEntry FAQAT backend `confirm_handover` servisida yaratiladi —
    bot faqat tasdiq so'rovini yuboradi (idempotent: CONFIRMED -> qayta yozuv yo'q);
  * nizo topshiriqni o'chirmaydi va kassaga pul kiritmaydi (backend);
  * kassir bot orqali kassa qoldig'ini qo'lda o'zgartira olmaydi — bunday
    endpoint umuman chaqirilmaydi.
"""

from __future__ import annotations

from bot.callbacks import compact_id, safe_filter
from bot.formatters import (
    CASHBOX_ENTRY,
    HANDOVER_STATUS,
    clip,
    fdate,
    fdatetime,
    h,
    local_today,
    mask_phone,
    money,
    parse_amount_tiyin,
    status,
)
from bot.screens.common import role_switch_button
from bot.screens.engine import (
    CASHIER,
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

R = CASHIER
LISTS = {"P": ("PENDING", "📥 Kutilayotgan topshirishlar"),
         "C": ("CONFIRMED", "✅ Tasdiqlanganlar"),
         "D": ("DISPUTED", "⚠️ Nizolar")}
DISPUTE_REASONS = {
    "AMOUNT_MISMATCH": "Summa mos emas",
    "INCOMPLETE_CASH": "Pul to'liq emas",
    "INVALID_DETAILS": "Ma'lumot noto'g'ri",
    "OTHER": "Boshqa",
}


@screen("k.menu", role=R)
async def menu(ctx: Ctx) -> Screen:
    kb = (
        Kb()
        .row(b("🏠 Bosh sahifa", "k.home"))
        .row(b("📥 Kutilayotganlar", "k.hol", f="P"), b("✅ Tasdiqlanganlar", "k.hol", f="C"))
        .row(b("⚠️ Nizolar", "k.hol", f="D"), b("🏦 Kassa", "k.box"))
        .row(b("📜 Tarix", "k.hist"), b("🔔 Bildirishnomalar", "k.ntf"))
        .row(b("👤 Profil", "k.prof"), webapp_button("📱 Mini App", "cashier"))
        .row(role_switch_button(ctx))
    )
    return Screen(
        f"<b>🏦 Kassir paneli</b>\n\n👤 {h(ctx.full_name)}\n"
        f"📅 Bugun: {fdate(local_today())}\n\nKerakli bo'limni tanlang:",
        kb.build(),
    )


@screen("k.home", role=R)
async def home(ctx: Ctx) -> Screen:
    data = await ctx.api.get("/cashier/dashboard/")
    pending = data.get("pending") or {}
    confirmed = data.get("confirmed_today") or {}
    disputed = data.get("disputed") or {}
    text = "\n".join([
        f"<b>🏠 Kassa — {fdate(data.get('as_of'))}</b>\n",
        f"📥 Bugun qabul qilindi: <b>{money(data.get('today_received_tiyin'))}</b>",
        f"⏳ Kutilmoqda: <b>{int(pending.get('count') or 0)}</b> ta · {money(pending.get('amount_tiyin'))}",
        f"✅ Bugun tasdiqlangan: <b>{int(confirmed.get('count') or 0)}</b> ta · {money(confirmed.get('amount_tiyin'))}",
        f"⚠️ Nizolar: <b>{int(disputed.get('count') or 0)}</b> ta · {money(disputed.get('amount_tiyin'))}",
        f"🏦 Kassa qoldig'i: <b>{money(data.get('cashbox_balance_tiyin'))}</b>",
    ])
    kb = (
        Kb()
        .row(b("📥 Pending", "k.hol", f="P"), b("🏦 Kassa", "k.box"))
        .row(b("📜 Tarix", "k.hist"), b("⚠️ Nizolar", "k.hol", f="D"))
        .row(refresh_button("k.home"), webapp_button("📱 Mini App", "cashier"))
        .row(b("🏠 Asosiy menu", "k.menu"))
    )
    return Screen(text, kb.build())


# ================================================================= ro'yxatlar
@screen("k.hol", role=R)
async def handover_list(ctx: Ctx) -> Screen:
    key = safe_filter(ctx.nav.f)
    key = key if key in LISTS else "P"
    backend_status, title = LISTS[key]
    params = page_params(ctx.nav.p)
    params["status"] = backend_status
    data = await ctx.api.get("/cashier/handovers/", **params)
    rows, page, pages = page_info(data, ctx.nav.p)

    lines = [f"<b>{title}</b> ({int(data.get('count') or 0)})\n"]
    if not rows:
        lines.append("<i>Hozircha yo'q.</i>")
    buttons = []
    for index, row in enumerate(rows, start=first_index(page)):
        lines.append(
            f"<b>{index}. {h(clip(row.get('collector_name'), 30))}</b>\n"
            f"   <b>{money(row.get('amount_tiyin'))}</b> · <code>{h(row.get('reference'))}</code>\n"
            f"   {fdatetime(row.get('created_at'))} · {h(row.get('sector_name'))}"
        )
        buttons.append(b(f"{index}. 👁", "k.ho", i=compact_id(row.get("public_id")), p=page, f=key))
    kb = Kb().grid(buttons, width=3).pager("k.hol", page, pages, f=key)
    kb.row(*[b(("• " if k == key else "") + v[1].split(" ", 1)[0], "k.hol", f=k) for k, v in LISTS.items()])
    kb.nav(R, back=back_button("k.home"), refresh=refresh_button("k.hol", p=page, f=key))
    return Screen("\n".join(lines), kb.build())


def _handover_text(row: dict) -> str:
    lines = [
        "<b>📤 Topshirish</b>\n",
        f"💼 Pattachi: <b>{h(row.get('collector_name'))}</b> · {mask_phone(row.get('collector_phone_masked'))}",
        f"📍 {h(row.get('sector_name'))} · {h(row.get('market_name'))}",
        f"💵 Summa: <b>{money(row.get('amount_tiyin'))}</b>",
        f"🧾 Havola: <code>{h(row.get('reference'))}</code>",
        f"🕒 Vaqt: {fdatetime(row.get('created_at'))}",
        f"🧮 To'lovlar soni: {int(row.get('payment_count') or 0)}",
        f"📌 Holat: {status(HANDOVER_STATUS, row.get('status'))}",
    ]
    if row.get("note"):
        lines.append(f"📝 {h(clip(row.get('note'), 300))}")
    if row.get("confirmed_at"):
        lines.append(f"✅ Qabul qilingan: {fdatetime(row.get('confirmed_at'))} · {h(row.get('cashier_name'))}")
    if row.get("status") == "DISPUTED":
        lines.append(f"🔢 Sanalgan: {money(row.get('counted_amount_tiyin'))} · Farq: {money(row.get('mismatch_tiyin'))}")
        if row.get("dispute_note"):
            lines.append(f"Izoh: {h(clip(row.get('dispute_note'), 300))}")
    return "\n".join(lines)


async def _handover(ctx: Ctx, public_id: str | None = None) -> dict:
    return await ctx.api.get(f"/cashier/handovers/{public_id or ctx.uuid()}/")


@screen("k.ho", role=R)
async def handover_detail(ctx: Ctx) -> Screen:
    row = await _handover(ctx)
    i, p, f = ctx.nav.i, ctx.nav.p, safe_filter(ctx.nav.f)
    kb = Kb()
    if row.get("status") == "PENDING":
        kb.row(b("✅ Qabul qilish", "k.hoa", i=i, p=p, f=f), b("⚠️ Muammo bor", "k.hdr", i=i, p=p, f=f))
    kb.nav(R, back=back_button("k.hol", p=p, f=f if f in LISTS else "P"),
           refresh=refresh_button("k.ho", i=i, p=p, f=f))
    return Screen(_handover_text(row), kb.build())


# ================================================================= qabul qilish (100)
@screen("k.hoa", role=R)
async def confirm_ask(ctx: Ctx) -> Screen:
    row = await _handover(ctx)
    if row.get("status") != "PENDING":
        return await handover_detail(ctx)
    token = ctx.prepare("k.ho", handover=row["public_id"], amount=row.get("amount_tiyin"))
    text = (
        f"{_handover_text(row)}\n\n❓ <b>{h(row.get('collector_name'))}</b> tomonidan topshirilgan\n"
        f"<b>{money(row.get('amount_tiyin'))}</b>ni haqiqatdan qabul qildingizmi?"
    )
    kb = Kb().row(b("✅ Ha, qabul qildim", "k.hox", i=token), b("❌ Bekor", "k.ho", i=ctx.nav.i))
    return Screen(text, kb.build())


@screen("k.hox", role=R, financial=True)
async def confirm_execute(ctx: Ctx) -> Screen:
    async def call(item):
        # Sanalgan summa = e'lon qilingan summa. Farq bo'lsa — nizo yo'li.
        return await ctx.api.post(
            f"/cashier/handovers/{item.params['handover']}/confirm/",
            {"counted_amount_tiyin": item.params["amount"], "idempotency_key": item.idempotency_key},
        )

    _, row, duplicate = await ctx.execute("k.ho", call)
    text = "✅ <b>Topshirish qabul qilindi — kassaga kirim yozildi.</b>\n\n" + _handover_text(row)
    if duplicate:
        text += "\n\n<i>Takroriy bosish — qayta yozilmadi.</i>"
    kb = Kb().row(b("📥 Keyingi topshirishlar", "k.hol", f="P"), b("🏦 Kassa", "k.box")).nav(R)
    return Screen(text, kb.build())


# ================================================================= nizo (101)
@screen("k.hdr", role=R)
async def dispute_reason(ctx: Ctx) -> Screen:
    row = await _handover(ctx)
    if row.get("status") != "PENDING":
        return await handover_detail(ctx)
    kb = Kb().grid([b(label, "k.hdc", i=ctx.nav.i, f=value) for value, label in DISPUTE_REASONS.items()],
                   width=2)
    kb.nav(R, back=back_button("k.ho", i=ctx.nav.i))
    return Screen(_handover_text(row) + "\n\n<b>⚠️ Muammo sababini tanlang:</b>", kb.build())


@screen("k.hdc", role=R)
async def dispute_counted(ctx: Ctx) -> Screen:
    reason = safe_filter(ctx.nav.f)
    if reason not in DISPUTE_REASONS:
        raise ScreenError("Noma'lum sabab.")
    row = await _handover(ctx)
    if row.get("status") != "PENDING":
        return await handover_detail(ctx)
    await ctx.ask("k.dispute.counted", handover=row["public_id"], reason=reason)
    kb = Kb()
    if reason in ("INVALID_DETAILS", "OTHER"):
        kb.row(b(f"= E'lon qilingan: {money(row.get('amount_tiyin'))}", "k.hdf", i=ctx.nav.i, f=reason))
    kb.row(b("❌ Bekor", "k.ho", i=ctx.nav.i))
    return Screen(
        f"Sabab: <b>{DISPUTE_REASONS[reason]}</b>\n"
        f"E'lon qilingan: <b>{money(row.get('amount_tiyin'))}</b>\n\n"
        "🔢 Haqiqatda sanalgan summani so'mda yozing (masalan <code>2450000</code>).",
        kb.build(),
    )


async def _ask_note(ctx: Ctx, handover: str, reason: str, counted: int) -> Screen:
    await ctx.ask("k.dispute.note", handover=handover, reason=reason, counted=counted)
    kb = Kb()
    if reason != "OTHER":
        token = ctx.prepare("k.hd", handover=handover, reason=reason, counted=counted, note="")
        kb.row(b("⏭ Izohsiz davom etish", "k.hdq", i=token))
    kb.row(b("❌ Bekor", "k.ho", i=compact_id(handover)))
    hint = "majburiy" if reason == "OTHER" else "ixtiyoriy"
    return Screen(
        f"Sanalgan summa: <b>{money(counted)}</b>\n\n📝 Izoh yozing ({hint}).", kb.build()
    )


@screen("k.hdf", role=R)
async def dispute_full_amount(ctx: Ctx) -> Screen:
    reason = safe_filter(ctx.nav.f)
    if reason not in DISPUTE_REASONS:
        raise ScreenError("Noma'lum sabab.")
    row = await _handover(ctx)
    return await _ask_note(ctx, row["public_id"], reason, int(row.get("amount_tiyin") or 0))


@text_input("k.dispute.counted", role=R)
async def dispute_counted_input(ctx: Ctx, text: str) -> Screen:
    handover = str(ctx.params.get("handover") or "")
    raw = text.strip()
    counted = 0 if raw in ("0", "0 so'm") else parse_amount_tiyin(raw)
    if counted is None:
        return Screen("⚠️ Summani faqat raqam bilan yozing, masalan <code>2450000</code>.",
                      Kb().row(b("❌ Bekor", "k.ho", i=compact_id(handover))).build())
    return await _ask_note(ctx, handover, str(ctx.params.get("reason") or ""), counted)


def _dispute_confirm(ctx: Ctx, token: str) -> Screen:
    item = ctx.pending.get(ctx.tg_id, token, "k.hd")
    if item is None:
        raise ScreenError("⌛️ Amal muddati tugagan. Qaytadan boshlang.")
    p = item.params
    text = (
        "<b>⚠️ Nizoni tasdiqlang</b>\n\n"
        f"Sabab: <b>{DISPUTE_REASONS.get(p['reason'], p['reason'])}</b>\n"
        f"Sanalgan summa: <b>{money(p['counted'])}</b>\n"
        f"Izoh: {h(clip(p.get('note') or '', 300)) or '—'}\n\n"
        "Topshirish o'chirilmaydi va kassaga pul yozilmaydi — admin ko'rib chiqadi."
    )
    kb = Kb().row(b("⚠️ Nizoni yuborish", "k.hdx", i=token), b("❌ Bekor", "k.ho", i=compact_id(p["handover"])))
    return Screen(text, kb.build())


@text_input("k.dispute.note", role=R)
async def dispute_note_input(ctx: Ctx, text: str) -> Screen:
    if len(text) > 280:
        handover_hex = compact_id(str(ctx.params.get("handover") or ""))
        return Screen("⚠️ Izoh 280 belgidan oshmasin.",
                      Kb().row(b("❌ Bekor", "k.ho", i=handover_hex)).build())
    await ctx.done_input()
    p = ctx.params
    token = ctx.prepare("k.hd", handover=p.get("handover"), reason=p.get("reason"),
                        counted=int(p.get("counted") or 0), note=text)
    return _dispute_confirm(ctx, token)


@screen("k.hdq", role=R)
async def dispute_confirm(ctx: Ctx) -> Screen:
    return _dispute_confirm(ctx, ctx.pending_item("k.hd").token)


@screen("k.hdx", role=R, financial=True)
async def dispute_execute(ctx: Ctx) -> Screen:
    async def call(item):
        p = item.params
        return await ctx.api.post(
            f"/cashier/handovers/{p['handover']}/dispute/",
            {"counted_amount_tiyin": p["counted"], "reason": p["reason"], "note": p.get("note") or ""},
        )

    _, row, _ = await ctx.execute("k.hd", call)
    text = "⚠️ <b>Nizo qayd etildi.</b> Kassaga pul yozilmadi.\n\n" + _handover_text(row)
    kb = Kb().row(b("⚠️ Nizolar", "k.hol", f="D"), b("📥 Pending", "k.hol", f="P")).nav(R)
    return Screen(text, kb.build())


# ================================================================= kassa (102)
@screen("k.box", role=R)
async def cashbox(ctx: Ctx) -> Screen:
    data = await ctx.api.get("/cashier/cashbox/", **page_params(ctx.nav.p))
    rows = list(data.get("entries") or [])
    _, page, pages = page_info({"count": data.get("count"), "results": rows}, ctx.nav.p)
    lines = [
        f"<b>🏦 Kassa</b> · {fdate(data.get('as_of'))}\n",
        f"💰 Joriy qoldiq: <b>{money(data.get('balance_tiyin'))}</b>",
        f"📥 Bugungi kirim: <b>{money(data.get('today_in_tiyin'))}</b>",
        f"✏️ Bugungi tuzatish/teskari: {money(data.get('today_adjustments_tiyin'))}",
        f"✅ Tasdiqlangan topshirishlar: {int(data.get('confirmed_handovers_count') or 0)}\n",
        "<b>Kassa jurnali:</b>",
    ]
    if not rows:
        lines.append("<i>Yozuv yo'q.</i>")
    for index, row in enumerate(rows, start=first_index(page)):
        ref = f" · <code>{h(row.get('handover_reference'))}</code>" if row.get("handover_reference") else ""
        lines.append(
            f"<b>{index}.</b> {status(CASHBOX_ENTRY, row.get('entry_type'))} · "
            f"<b>{money(row.get('amount_tiyin'))}</b>{ref}\n"
            f"   {fdatetime(row.get('created_at'))} · {h(clip(row.get('actor_name'), 24))}"
        )
    lines.append("\n<i>Qoldiqni bot orqali o'zgartirib bo'lmaydi.</i>")
    kb = Kb().pager("k.box", page, pages)
    kb.nav(R, back=back_button("k.home"), refresh=refresh_button("k.box", p=page))
    return Screen("\n".join(lines), kb.build())


@screen("k.hist", role=R)
async def history(ctx: Ctx) -> Screen:
    data = await ctx.api.get("/cashier/history/", **page_params(ctx.nav.p))
    rows, page, pages = page_info(data, ctx.nav.p)
    summary = data.get("summary") or {}
    lines = [
        "<b>📜 Topshirishlar tarixi</b>\n",
        f"✅ Tasdiqlangan: {int(summary.get('confirmed_count') or 0)} ta · {money(summary.get('confirmed_amount'))}",
        f"⚠️ Nizoli: {int(summary.get('disputed_count') or 0)} ta · {money(summary.get('disputed_amount'))}\n",
    ]
    if not rows:
        lines.append("<i>Tarix bo'sh.</i>")
    buttons = []
    for index, row in enumerate(rows, start=first_index(page)):
        lines.append(
            f"<b>{index}.</b> {h(clip(row.get('collector_name'), 24))} · <b>{money(row.get('amount_tiyin'))}</b>\n"
            f"   {status(HANDOVER_STATUS, row.get('status'))} · {fdatetime(row.get('created_at'))}"
        )
        buttons.append(b(f"{index}. 👁", "k.ho", i=compact_id(row.get("public_id")), p=page))
    kb = Kb().grid(buttons, width=3).pager("k.hist", page, pages)
    kb.nav(R, back=back_button("k.home"), refresh=refresh_button("k.hist", p=page))
    return Screen("\n".join(lines), kb.build())


@screen("k.prof", role=R)
async def profile(ctx: Ctx) -> Screen:
    data = await ctx.api.get("/cashier/me/")
    user = data.get("user") or {}
    markets = "\n".join(
        f"• {h(m.get('name'))} ({h(m.get('organization_name'))})" for m in data.get("markets") or []
    ) or "—"
    text = (
        "<b>👤 Profil</b>\n\n"
        f"Ism: <b>{h(user.get('full_name'))}</b>\n"
        f"Telefon: {h(user.get('phone_masked'))}\n"
        f"Rol: Kassir\n\n<b>Bozorlar:</b>\n{markets}"
    )
    return Screen(text, Kb().nav(R, back=back_button("k.menu")).build())
