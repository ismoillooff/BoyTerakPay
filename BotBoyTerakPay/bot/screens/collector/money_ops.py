"""
Pattachi: naqd qabul qilish va QR / to'lov sessiyasi (93-bo'lim).

  * summa varianti (`today` / `total`) backendga PRESET sifatida ketadi —
    summani backend QAYTA hisoblaydi; ixtiyoriy summa jami qarzdan oshmasligini
    ham backend tekshiradi;
  * QR — Mini App ishlatadigan AYNAN o'sha `PaymentSession` (parallel model yo'q);
  * har ikkala amal idempotency kaliti bilan, tasdiqlash oynasidan keyin.
"""

from __future__ import annotations

from bot.callbacks import compact_id, safe_filter
from bot.formatters import (
    DECLARATION_STATUS,
    QR_STATUS,
    fdatetime,
    ftime,
    h,
    money,
    parse_amount_tiyin,
    provider,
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
    text_input,
    url_button,
    webapp_button,
)

R = COLLECTOR
KIND_TITLE = {"col": "💵 Naqd qabul qilish", "qr": "📲 QR to'lov"}


async def _shop(ctx: Ctx, place_id: str) -> dict:
    data = await ctx.api.get(f"/collector/shops/{place_id}/")
    if not data.get("has_contract"):
        raise ScreenError("Bu joyda amaldagi shartnoma yo'q.")
    if int((data.get("money") or {}).get("total_due_tiyin") or 0) <= 0:
        raise ScreenError(
            f"{h(data.get('market_place_code'))} bo'yicha to'lanmagan qarz yo'q.",
            back=back_button("c.shop", i=compact_id(place_id)),
        )
    return data


async def _amount_menu(ctx: Ctx, kind: str) -> Screen:
    place_id = ctx.uuid()
    if kind == "qr":
        me = await ctx.api.get("/collector/dashboard/")
        if not me.get("online_payment_available"):
            raise ScreenError(
                "⚠️ Online to'lov hozircha ulanmagan — QR yaratib bo'lmaydi.\n"
                "Naqd qabul qilishdan foydalaning.",
                back=back_button("c.shop", i=ctx.nav.i, p=ctx.nav.p, f=safe_filter(ctx.nav.f)),
            )
    data = await _shop(ctx, place_id)
    info = data.get("money") or {}
    tenant = data.get("tenant") or {}
    i, p, f = ctx.nav.i, ctx.nav.p, safe_filter(ctx.nav.f)
    code = f"c.{kind}q"
    kb = Kb()
    if int(info.get("today_due_tiyin") or 0) > 0:
        kb.row(b(f"Bugungi: {money(info['today_due_tiyin'])}", code, i=i, p=p, f="today"))
    kb.row(b(f"Jami qarz: {money(info['total_due_tiyin'])}", code, i=i, p=p, f="total"))
    kb.row(b("✏️ Boshqa summa", f"c.{kind}m", i=i, p=p, f=f))
    if kind == "qr":
        kb.row(webapp_button("📷 Scanner / Mini App", f"collector/shops/{place_id}"))
    kb.nav(R, back=back_button("c.shop", i=i, p=p, f=f))
    return Screen(
        f"<b>{KIND_TITLE[kind]}</b>\n\n🏪 <b>{h(data.get('market_place_code'))}</b> · "
        f"{h(tenant.get('name'))}\nJami qarz: <b>{money(info.get('total_due_tiyin'))}</b>\n\n"
        "Summani tanlang:",
        kb.build(),
    )


def _confirm(ctx: Ctx, kind: str, token: str) -> Screen:
    item = ctx.pending.get(ctx.tg_id, token, f"c.{kind}")
    if item is None:
        raise ScreenError("⌛️ Amal muddati tugagan. Qaytadan boshlang.")
    p = item.params
    place_hex = compact_id(p["place"])
    if kind == "col":
        text = (
            "<b>💵 Naqd qabul qilish</b>\n\n"
            f"🏪 {h(p['code'])} · {h(p['tenant'])}\n"
            f"💵 Summa: <b>{money(p['amount'])}</b>\n\n"
            f"{money(p['amount'])} naqd pulni haqiqatdan qabul qilganingizni tasdiqlaysizmi?"
        )
        yes = "✅ Ha, qabul qildim"
    else:
        text = (
            "<b>📲 QR to'lov yaratish</b>\n\n"
            f"🏪 {h(p['code'])} · {h(p['tenant'])}\n"
            f"💵 Summa: <b>{money(p['amount'])}</b>\n\n"
            "Sotuvchi uchun to'lov sahifasi (QR) yaratilsinmi?"
        )
        yes = "✅ Ha, yaratish"
    if p["preset"] != "custom":
        text += "\n\n<i>Summa backend tomonidan qayta hisoblanadi.</i>"
    kb = Kb().row(b(yes, f"c.{kind}x", i=token), b("❌ Yo'q", "c.shop", i=place_hex))
    return Screen(text, kb.build())


async def _prepare(ctx: Ctx, kind: str, place_id: str, preset: str, amount: int | None) -> Screen:
    data = await _shop(ctx, place_id)
    info = data.get("money") or {}
    if preset == "today":
        amount = int(info.get("today_due_tiyin") or 0)
    elif preset == "total":
        amount = int(info.get("total_due_tiyin") or 0)
    if not amount or amount <= 0:
        raise ScreenError("Bu variant bo'yicha to'lanadigan summa yo'q.")
    token = ctx.prepare(
        f"c.{kind}",
        place=place_id,
        preset=preset,
        amount=amount,
        code=data.get("market_place_code"),
        tenant=(data.get("tenant") or {}).get("name"),
    )
    return _confirm(ctx, kind, token)


def _register(kind: str) -> None:
    @screen(f"c.{kind}", role=R)
    async def menu(ctx: Ctx) -> Screen:
        return await _amount_menu(ctx, kind)

    @screen(f"c.{kind}q", role=R)
    async def preset(ctx: Ctx) -> Screen:
        choice = safe_filter(ctx.nav.f)
        if choice not in ("today", "total"):
            raise ScreenError("Noma'lum variant.")
        return await _prepare(ctx, kind, ctx.uuid(), choice, None)

    @screen(f"c.{kind}m", role=R)
    async def custom(ctx: Ctx) -> Screen:
        place_id = ctx.uuid()
        await ctx.ask(f"c.{kind}.amount", place=place_id)
        return Screen(
            "✏️ Summani so'mda yozing (jami qarzdan oshmasin).\n\nMasalan: <code>250000</code>",
            Kb().row(b("❌ Bekor qilish", "c.shop", i=ctx.nav.i)).build(),
        )

    @text_input(f"c.{kind}.amount", role=R)
    async def custom_input(ctx: Ctx, text: str) -> Screen:
        place_id = str(ctx.params.get("place") or "")
        amount = parse_amount_tiyin(text)
        if amount is None:
            return Screen(
                "⚠️ Summani faqat raqam bilan yozing, masalan <code>250000</code>.",
                Kb().row(b("❌ Bekor qilish", "c.shop", i=compact_id(place_id))).build(),
            )
        await ctx.done_input()
        return await _prepare(ctx, kind, place_id, "custom", amount)


_register("col")
_register("qr")


# ================================================================= naqd bajarish
@screen("c.colx", role=R, financial=True)
async def collect_execute(ctx: Ctx) -> Screen:
    async def call(item):
        p = item.params
        return await ctx.api.post(
            "/collector/cash-payments/",
            {
                "market_place": p["place"],
                "amount_tiyin": p["amount"],
                "preset": p["preset"],
                "idempotency_key": item.idempotency_key,
            },
        )

    item, row, duplicate = await ctx.execute("c.col", call)
    text = (
        "✅ <b>Naqd qabul qilindi</b>\n\n"
        f"🏪 {h(row.get('market_place_code'))} · {h(row.get('tenant_name'))}\n"
        f"💵 Summa: <b>{money(row.get('amount_tiyin'))}</b>\n"
        f"📌 Holat: {status(DECLARATION_STATUS, row.get('status'))}\n"
        f"🆔 To'lov: <code>{short_ref(row.get('payment_public_id'))}</code>\n\n"
        "Pul qo'lingizdagi naqdga qo'shildi — kassaga topshirishni unutmang."
    )
    if duplicate:
        text += "\n\n<i>Takroriy bosish — yangi yozuv yaratilmadi.</i>"
    place_hex = compact_id(item.params["place"])
    kb = Kb().row(b("🏪 Savdo joyi", "c.shop", i=place_hex), b("🏦 Kassa", "c.box"))
    kb.nav(R)
    return Screen(text, kb.build())


# ================================================================= QR bajarish
def _session_screen(row: dict, *, qr_url: str, token: str = "", note: str = "") -> Screen:
    sid = compact_id(row.get("public_id"))
    lines = [
        "<b>📲 QR to'lov</b>\n",
        f"🏪 {h(row.get('market_place_code'))} · {h(row.get('tenant_name'))}",
        f"💵 Summa: <b>{money(row.get('amount_tiyin'))}</b>",
        f"📌 Holat: {status(QR_STATUS, row.get('status'))}",
    ]
    if row.get("status") == "PENDING":
        lines.append(f"⏳ Amal qiladi: {ftime(row.get('expires_at'))} gacha")
        lines.append("👁 Sotuvchi ochdi" if row.get("opened") else "👁 Hali ochilmagan")
    payment = row.get("payment") or {}
    if payment:
        lines.append(
            f"\n✅ To'lov tasdiqlandi: {money(payment.get('amount_tiyin'))} · "
            f"{provider(payment.get('provider'))} · {fdatetime(payment.get('confirmed_at'))}"
        )
    if note:
        lines.append(f"\n<i>{note}</i>")
    kb = Kb()
    if row.get("status") == "PENDING":
        link = url_button("🔗 To'lov sahifasini ochish", qr_url)
        kb.row(link)
        if link is None:
            lines.append("\n<i>QR havolasini Mini App'da ko'rsating.</i>")
        kb.row(webapp_button("📷 QR'ni ekranda ko'rsatish (Mini App)", "collector/collection"))
        kb.row(b("❌ Bekor qilish", "c.qrcn", i=sid))
    kb.row(b("🔄 Holatni tekshirish", "c.qrr", i=token) if token else b("🔄 Holat", "c.qrs", i=sid))
    kb.row(b("📲 QR sessiyalar", "c.qrl"), b("🏠 Bosh menu", "c.menu"))
    return Screen("\n".join(lines), kb.build())


@screen("c.qrx", role=R, financial=True)
async def qr_execute(ctx: Ctx) -> Screen:
    async def call(item):
        p = item.params
        return await ctx.api.post(
            "/collector/payment-sessions/",
            {
                "market_place": p["place"],
                "amount_tiyin": p["amount"],
                "preset": p["preset"],
                "idempotency_key": item.idempotency_key,
            },
        )

    item, row, duplicate = await ctx.execute("c.qr", call)
    note = "Takroriy bosish — yangi sessiya yaratilmadi." if duplicate else ""
    return _session_screen(row, qr_url=row.get("qr_url", ""), token=item.token, note=note)


@screen("c.qrr", role=R)
async def qr_refresh(ctx: Ctx) -> Screen:
    item = ctx.pending_item("c.qr")
    if item.result is None:
        return _confirm(ctx, "qr", item.token)
    fresh = await ctx.api.get(f"/collector/payment-sessions/{item.result.get('public_id')}/")
    return _session_screen(fresh, qr_url=item.result.get("qr_url", ""), token=item.token)


@screen("c.qrs", role=R)
async def qr_status(ctx: Ctx) -> Screen:
    row = await ctx.api.get(f"/collector/payment-sessions/{ctx.uuid()}/")
    # QR token bazada saqlanmaydi — havolani faqat yaratilgan paytda ko'rsatish mumkin.
    return _session_screen(row, qr_url="")


@screen("c.qrcn", role=R)
async def qr_cancel_ask(ctx: Ctx) -> Screen:
    ctx.uuid()
    return Screen(
        "QR sessiyani bekor qilasizmi? Sotuvchi bu havola orqali to'lay olmaydi.",
        Kb().row(b("✅ Ha, bekor qilish", "c.qrcx", i=ctx.nav.i), b("❌ Yo'q", "c.qrs", i=ctx.nav.i)).build(),
    )


@screen("c.qrcx", role=R, financial=True)
async def qr_cancel(ctx: Ctx) -> Screen:
    row = await ctx.api.post(f"/collector/payment-sessions/{ctx.uuid()}/cancel/")
    return _session_screen(row, qr_url="", note="Sessiya bekor qilindi.")


@screen("c.qrl", role=R)
async def qr_sessions(ctx: Ctx) -> Screen:
    data = await ctx.api.get("/collector/payment-sessions/", **page_params(ctx.nav.p))
    rows, page, pages = page_info(data, ctx.nav.p)
    lines = [
        "<b>📲 QR to'lov</b>\n",
        "Yangi QR yaratish uchun sotuvchini tanlang va «📲 QR to'lov» ni bosing.\n",
    ]
    if rows:
        lines.append("<b>So'nggi sessiyalar:</b>")
    buttons = []
    for index, row in enumerate(rows, start=first_index(page)):
        lines.append(
            f"<b>{index}.</b> {h(row.get('market_place_code'))} · {money(row.get('amount_tiyin'))}"
            f" · {status(QR_STATUS, row.get('status'))} · {ftime(row.get('created_at'))}"
        )
        buttons.append(b(f"{index}", "c.qrs", i=compact_id(row.get("public_id"))))
    kb = Kb().grid(buttons, width=4).pager("c.qrl", page, pages)
    kb.row(b("👥 Sotuvchilar", "c.shops"), b("📊 Qarzdorlar", "c.dbt"))
    kb.row(webapp_button("📷 Scanner / Mini App", "collector/collection"))
    kb.nav(R, back=back_button("c.home"), refresh=refresh_button("c.qrl", p=page))
    return Screen("\n".join(lines), kb.build())
