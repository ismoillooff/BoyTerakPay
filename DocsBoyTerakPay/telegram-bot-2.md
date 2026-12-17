# Telegram Bot 2.0 — to'liq inline operatsiyalar

Bot Mini App'ning Telegram chatda bajarsa bo'ladigan barcha asosiy amallarini
**inline tugmalar** orqali beradi. `/start` — yagona kirish nuqtasi; `/menu` va
`/help` — yordamchi. Navigatsiya slash-buyruqlar bilan emas, tugmalar bilan.

## 1. Arxitektura

```
Telegram ─► Bot (aiogram 3, polling)
              │ 1) POST /api/v1/internal/bot/session/   (X-Internal-Token)
              │    → identity + ACTIVE/BLOCKED + rol BAZADAN → aud=bot JWT (300 s)
              │ 2) /api/v1/internal/bot/api/{seller,collector,cashier}/...
              ▼    (Bearer aud=bot + X-Internal-Token, 127.0.0.1:8002, HTTP)
          Django — Mini App bilan AYNAN BIR XIL view/servis/selectorlar
              ▼
          Baza
Mini App ─► /api/v1/{seller,collector,cashier}/...  (aud=miniapp, nginx orqali)
```

* Botda biznes mantiq **yo'q**: qarz, balans, holat, taqsimot, kassa — hammasi
  backend javobidan ko'rsatiladi.
* `internal/bot/api/` — `config/api_urls.py` dagi `_bot_role_patterns`: Mini App
  URLconf'lari `botapi` namespace bilan ikkinchi marta ulangan. View'lar bitta.
* Bot **har** callback / matn kiritishda session'ni qayta oladi — rol o'zgarsa,
  bloklansa yoki Telegram qayta bog'lansa, keyingi bosishdayoq amal qiladi.

## 2. Xavfsizlik modeli (`core/authentication.py::BotDelegatedJWTAuthentication`)

| Darvoza | Natija |
|---|---|
| Token faqat ichki `/session/` dan (servis tokeni) | Admin/panelsiz foydalanuvchiga token berilmaydi |
| `X-Internal-Token` + loopback majburiy | Sizib chiqqan bot JWT yolg'iz ishlamaydi |
| `X-Forwarded-*` / `X-Real-IP` bo'lsa rad | nginx orqali (ommaviy) kelgan so'rovda bot tokeni ishlamaydi |
| Faqat `/api/v1/internal/bot/api/{seller,collector,cashier}/` | nginx bu yo'lga tashqaridan 404; ommaviy `/api/v1/seller/` va admin API bot tokenini qabul qilmaydi |
| `tg` claim = foydalanuvchining joriy Telegram ID | Rebind/unlink eski tokenni darhol o'ldiradi |
| Rol/qamrov har so'rovda bazadan | Callback'dagi ID ruxsat emas — begona ID 404/403 |
| `/session/` throttle Telegram ID bo'yicha (120/min) | Bir foydalanuvchi boshqalarni bloklay olmaydi |

Bot tomonda: callback_data `v1:<ekran>:<id>:<sahifa>:<filtr>` (≤64 bayt), ID faqat
32-hex UUID yoki 8 belgili amal kaliti; summa/telefon hech qachon callback'da emas.
Loglarda bot tokeni, servis tokeni, `Bearer`/JWT, initData avtomatik tozalanadi;
httpx/httpcore WARNING dan past tushmaydi. Bot faqat shaxsiy chatda javob beradi
va backend manzili loopback bo'lmasa ishga tushmaydi.

## 3. Moliyaviy amallar

Har bir moliyaviy amal: **tanlash → tasdiqlash oynasi → [✅ Ha]**.

* Tasdiqlash oynasi ochilganda parametrlar va BITTA idempotency kaliti bot
  xotirasida saqlanadi (`bot/services/pending.py`), tugmada faqat qisqa kalit.
* [✅ Ha] bosilishi bilan callback ACK, tugmalar «⏳ Bajarilmoqda…» ga almashadi,
  parallel bosish lock'ga uriladi, takroriy bosish saqlangan natijani ko'rsatadi.
* Backend o'z idempotentligi bilan ikkinchi himoya: payment create (yangi
  ixtiyoriy `idempotency_key`), QR sessiya, naqd qabul, naqd e'lon, topshirish —
  `(user, key)` unikal; tasdiq/nizo — `select_for_update` + holat tekshiruvi.
* Bot to'lovni hech qachon «to'landi» demaydi: holat faqat provayder callback'idan
  keyin backenddan o'qiladi. «Naqd berdim» — to'lov emas (pattachi tasdig'igacha).

## 4. Mini App ↔ Bot paritet matritsasi

| Imkoniyat | Sotuvchi MA | Sotuvchi Bot | Pattachi MA | Pattachi Bot | Kassir MA | Kassir Bot |
|---|---|---|---|---|---|---|
| Bosh sahifa / dashboard | DONE | DONE | DONE | DONE | DONE | DONE |
| Qarzdorlik + tarixi | DONE | DONE | — | — | — | — |
| Hisoblanmalar (filtr) | DONE | DONE | — | — | — | — |
| Oylik kalendar | DONE | PARTIAL (matnli grid; interaktiv → Mini App) | — | — | — | — |
| Online to'lov (Click/Payme) | DONE | DONE | — | — | — | — |
| To'lovlar tarixi + detail | DONE | DONE | — | — | — | — |
| Naqd berdim + e'lonlar | DONE | DONE | — | — | — | — |
| Savdo joyi / multi-shop / shartnoma | DONE | DONE | — | — | — | — |
| Murojaat: yaratish/ro'yxat/javob | DONE | DONE (uzun tarix: oxirgi 6 xabar) | — | — | — | — |
| Sotuvchilar (filtr, qidiruv, sahifa) | — | — | DONE | DONE | — | — |
| Savdo joyi kartasi, aloqa, tashrif | — | — | DONE | DONE | — | — |
| Qarzdorlar (yosh bo'yicha) | — | — | DONE | DONE | — | — |
| Marshrut | — | — | DONE | DONE | — | — |
| Naqd qabul (bugun/jami/ixtiyoriy) | — | — | DONE | DONE | — | — |
| Naqd tasdiq / rad etish | — | — | DONE | DONE | — | — |
| QR / to'lov sessiyasi (yaratish, holat, bekor) | — | — | DONE | DONE (havola; QR rasm → Mini App) | — | — |
| Kamera skaner | — | — | DONE | N/A → Mini App tugmasi | — | — |
| Kassa (qo'ldagi naqd) + topshirish + tarix | — | — | DONE | DONE | — | — |
| Yig'im tarixi + detail | — | — | DONE | DONE | — | — |
| Muammolar (joy/sektor, kategoriya) | — | — | DONE | DONE | — | — |
| Kun yakuni | — | — | DONE | DONE | — | — |
| Natijalar (KPI) | — | — | DONE | PARTIAL (matn; grafik → Mini App) | — | — |
| Sektor almashtirgich | — | — | DONE | PARTIAL (bot barcha biriktirilgan sektorlarni birga ko'rsatadi) | — | — |
| Kutilayotgan / tasdiqlangan / nizoli topshiriqlar | — | — | — | — | DONE | DONE |
| Topshiriqni qabul qilish | — | — | — | — | DONE | DONE |
| Nizo (sabab, sanalgan summa, izoh) | — | — | — | — | DONE | DONE |
| Kassa + jurnal | — | — | — | — | DONE | DONE (yozuv detail ekrani yo'q) |
| Topshirishlar tarixi | — | — | — | — | DONE | DONE (qidiruv/sana filtri yo'q) |
| Bildirishnomalar + o'qildi + chuqur havola | DONE | DONE | DONE | DONE | DONE | DONE |
| Profil | DONE | DONE | DONE | DONE | DONE | DONE |
| Mini App tugmasi (+ chuqur havolalar) | — | DONE | — | DONE | — | DONE |

## 5. Deploy tartibi (MUHIM)

Backend AVVAL, bot KEYIN. Yangi bot eski backend bilan ishlamaydi (`/session/` yo'q).

```bash
systemctl restart boyterakpay-api.service        # 1. backend (migratsiya yo'q)
curl -s http://127.0.0.1:8002/api/v1/health/
systemctl restart boyterakpay-notification-worker.service   # «🤖 Botda ko'rish» tugmasi
systemctl restart boyterakpay-bot.service        # 2. bot
journalctl -u boyterakpay-bot -n 20 --no-pager   # «Bot ishga tushdi»
```

Orqaga qaytarish: ikkala servisni oldingi kod bilan qayta ishga tushirish kifoya
(bazada o'zgarish yo'q). BotFather'da «Allow Groups» ni o'chirish tavsiya etiladi.

## 6. Testlar

* Backend: `pytest` — `apps/users/tests/test_bot_session.py` (token darvozalari,
  prod SSL-redirect istisnosi, throttle), `apps/collectors/tests/test_bot_additions.py`.
* Bot: `pytest` (BotBoyTerakPay/) — soxta backend + soxta Telegram sessiyasi orqali
  haqiqiy dispatcher; har bir ro'yxatdagi ekran (108 ta) smoke-testdan o'tadi.
* Jonli E2E: `scripts/e2e/run.sh` — vaqtinchalik SQLite + vaqtinchalik backend,
  haqiqiy bot kodi; naqd zanjiri (sotuvchi → pattachi → kassir) va imzolangan Click
  callback bilan online to'lov; oxirida baza invariantlari tekshiriladi.
