"""Pattachi: menyu, bosh sahifa, yig'im/kun yakuni, natijalar, profil."""

from __future__ import annotations

from bot.formatters import fdate, ftime, h, local_today, mask_phone, money, percent
from bot.screens.common import role_switch_button
from bot.screens.engine import (
    COLLECTOR,
    Ctx,
    Kb,
    Screen,
    b,
    back_button,
    refresh_button,
    screen,
    webapp_button,
)

R = COLLECTOR


@screen("c.menu", role=R)
async def menu(ctx: Ctx) -> Screen:
    kb = (
        Kb()
        .row(b("🏠 Bosh sahifa", "c.home"))
        .row(b("👥 Sotuvchilar", "c.shops"), b("📊 Qarzdorlar", "c.dbt"))
        .row(b("💰 Yig'im", "c.coll"), b("🗺 Marshrut", "c.route"))
        .row(b("💵 Naqd tasdiqlar", "c.cf"), b("📲 QR to'lov", "c.qrl"))
        .row(b("🏦 Kassa", "c.box"), b("📤 Pul topshirish", "c.ho"))
        .row(b("📜 Tarix", "c.hist"), b("⚠️ Muammolar", "c.iss"))
        .row(b("🔔 Bildirishnomalar", "c.ntf"), b("📈 Natijalar", "c.perf"))
        .row(b("👤 Profil", "c.prof"), webapp_button("📱 Mini App", "collector"))
        .row(role_switch_button(ctx))
    )
    return Screen(
        f"<b>💼 Pattachi paneli</b>\n\n👤 {h(ctx.full_name)}\n"
        f"📅 Bugun: {fdate(local_today())}\n\nKerakli bo'limni tanlang:",
        kb.build(),
    )


@screen("c.home", role=R)
async def home(ctx: Ctx) -> Screen:
    data = await ctx.api.get("/collector/dashboard/")
    col = data.get("collection") or {}
    cash = data.get("cash") or {}
    pending = data.get("pending") or {}
    route = data.get("route") or {}
    sectors = ", ".join(h(s.get("sector_code")) for s in data.get("sectors") or []) or "—"

    text = "\n".join([
        "<b>🏠 Bugungi holat</b>",
        f"📍 Hudud: <b>{sectors}</b> · {fdate(data.get('as_of'))}\n",
        f"🎯 Bugungi reja: <b>{money(col.get('expected_tiyin'))}</b>",
        f"✅ Bugun yig'ildi: <b>{money(col.get('collected_tiyin'))}</b>",
        f"⏳ Qoldi: <b>{money(col.get('remaining_tiyin'))}</b>",
        f"📈 Undirish: <b>{percent(col.get('collection_rate'))}</b>\n",
        f"🟢 To'laganlar: <b>{int(col.get('paid_count') or 0)}</b>",
        f"🔴 Qarzdorlar: <b>{int(col.get('unpaid_count') or 0) + int(col.get('partial_count') or 0)}</b>",
        f"🟡 Naqd tasdiq kutilmoqda: <b>{int(pending.get('cash_confirmations') or 0)}</b>\n",
        f"💵 Naqd yig'ildi: <b>{money(col.get('cash_tiyin'))}</b>",
        f"👛 Qo'ldagi pul: <b>{money(cash.get('in_hand_tiyin'))}</b>",
        f"📤 Topshirish kutilmoqda: <b>{money(cash.get('pending_handover_tiyin'))}</b>",
        f"🗺 Marshrut: {int(route.get('done') or 0)}/{int(route.get('total') or 0)}",
    ])
    if not data.get("online_payment_available"):
        text += "\n\n<i>Online to'lov (QR) hozircha ulanmagan.</i>"
    kb = (
        Kb()
        .row(b("👥 Sotuvchilar", "c.shops"), b("📊 Qarzdorlar", "c.dbt"))
        .row(b("💰 Yig'im", "c.coll"), b("💵 Tasdiqlar", "c.cf"))
        .row(b("📲 QR", "c.qrl"), b("🗺 Marshrut", "c.route"))
        .row(b("🏦 Kassa", "c.box"), b("📤 Pul topshirish", "c.ho"))
        .row(refresh_button("c.home"), webapp_button("📱 Mini App", "collector"))
        .row(b("🏠 Asosiy menu", "c.menu"))
    )
    return Screen(text, kb.build())


@screen("c.coll", role=R)
async def collection(ctx: Ctx) -> Screen:
    """Bugungi yig'im + kun yakuni (DayClosePage bilan bir xil backend)."""
    data = await ctx.api.get("/collector/day-close/")
    col = data.get("collection") or {}
    cash = data.get("cash") or {}
    pending = data.get("pending") or {}
    lines = [
        "<b>💰 Bugungi yig'im</b>\n",
        f"🎯 Reja: <b>{money(col.get('expected_tiyin'))}</b>",
        f"✅ Yig'ildi: <b>{money(col.get('collected_tiyin'))}</b> ({percent(col.get('collection_rate'))})",
        f"   💵 Naqd: {money(col.get('cash_tiyin'))}",
        f"   💳 Online: {money(col.get('online_tiyin'))}",
        f"⏳ Qoldi: <b>{money(col.get('remaining_tiyin'))}</b>",
        f"♻️ Undirilgan eski qarz: {money(data.get('debt_recovered_today_tiyin'))}\n",
        f"👛 Qo'ldagi naqd: <b>{money(cash.get('in_hand_tiyin'))}</b>",
        f"🟡 Naqd tasdiq kutilmoqda: {int(pending.get('cash_confirmations') or 0)}",
        f"📲 Ochiq QR: {int(pending.get('open_qr_sessions') or 0)}",
    ]
    warnings = data.get("warnings") or []
    if warnings:
        lines.append("\n<b>⚠️ Ogohlantirishlar:</b>")
        for warning in warnings[:6]:
            label = warning.get("message") if isinstance(warning, dict) else warning
            lines.append(f"• {h(label)}")
    if data.get("closed"):
        lines.append(f"\n✅ Kun yakunlangan: {ftime(data.get('closed_at'))}")
    kb = Kb().row(b("📜 Yig'im tarixi", "c.hist"), b("👥 Sotuvchilar", "c.shops"))
    if not data.get("closed"):
        kb.row(b("🏁 Kunni yakunlash", "c.dca"))
    kb.nav(R, back=back_button("c.home"), refresh=refresh_button("c.coll"))
    return Screen("\n".join(lines), kb.build())


@screen("c.dca", role=R)
async def day_close_ask(ctx: Ctx) -> Screen:
    token = ctx.prepare("c.dc")
    return Screen(
        "<b>🏁 Kunni yakunlash</b>\n\nBu moliyaviy amal EMAS — faqat bugungi ish "
        "yakunlanganini tasdiqlaysiz. To'lov va kassa yozuvlari o'zgarmaydi.\n\n"
        "Davom etasizmi?",
        Kb().row(b("✅ Ha, yakunlash", "c.dcx", i=token), b("❌ Yo'q", "c.coll")).build(),
    )


@screen("c.dcx", role=R, financial=True)
async def day_close_execute(ctx: Ctx) -> Screen:
    async def call(item):
        return await ctx.api.post("/collector/day-close/", {})

    await ctx.execute("c.dc", call)
    view = await collection(ctx)
    view.text = "✅ Kun yakunlandi.\n\n" + view.text
    return view


@screen("c.perf", role=R)
async def performance(ctx: Ctx) -> Screen:
    data = await ctx.api.get("/collector/performance/")
    lines = ["<b>📈 Natijalar</b>"]
    for key, title in (("today", "Bugun"), ("week", "Shu hafta"), ("month", "Shu oy")):
        period = data.get(key) or {}
        lines.append(
            f"\n<b>{title}</b>\n"
            f"Reja: {money(period.get('expected_tiyin'))}\n"
            f"Yig'ildi: <b>{money(period.get('collected_tiyin'))}</b> ({percent(period.get('collection_rate'))})\n"
            f"Men yig'dim: {money(period.get('my_collected_tiyin'))} · {int(period.get('my_payment_count') or 0)} ta\n"
            f"Tashriflar: {int(period.get('shops_visited') or 0)}"
        )
    kb = Kb().row(webapp_button("📊 Grafiklar — Mini App", "collector/profile/performance"))
    kb.nav(R, back=back_button("c.menu"), refresh=refresh_button("c.perf"))
    return Screen("\n".join(lines), kb.build())


@screen("c.prof", role=R)
async def profile(ctx: Ctx) -> Screen:
    data = await ctx.api.get("/collector/me/")
    user = data.get("user") or {}
    telegram = data.get("telegram") or {}
    sectors = "\n".join(
        f"• {h(s.get('sector_code'))} — {h(s.get('sector_name'))}, {h(s.get('market_name'))}"
        for s in data.get("sectors") or []
    ) or "—"
    text = (
        "<b>👤 Profil</b>\n\n"
        f"Ism: <b>{h(user.get('full_name'))}</b>\n"
        f"Telefon: {mask_phone(user.get('phone_normalized'))}\n"
        f"Telegram: {'@' + h(telegram.get('username')) if telegram.get('username') else 'ulangan'}\n"
        f"Savdo joylari: {int(data.get('shops_count') or 0)}\n\n"
        f"<b>Biriktirilgan sektorlar:</b>\n{sectors}"
    )
    return Screen(text, Kb().nav(R, back=back_button("c.menu")).build())
