# Arxitektura va qabul qilingan qarorlar

## Papka tuzilmasi

```
BoyTerakPay/
├── BackendBoyTerakPay/     Django + DRF — VAKOLAT va BIZNES MANTIQ
│   ├── config/             sozlamalar (base/dev/prod/test), URL, WSGI/ASGI
│   ├── core/               domendan mustaqil yadro (pul, telefon, xato, JWT…)
│   └── apps/               16 domen moduli
├── BotBoyTerakPay/         aiogram 3 — KIRISH NUQTASI va BILDIRISHNOMA
│   └── bot/                config, api, handlers, keyboards, texts
├── FrontBoyTerakPay/       React + TS + Tailwind
│   ├── miniapp/            Telegram Mini App (sotuvchi/pattachi/kassir)
│   └── admin/              Boshqaruv paneli (alohida xavfsizlik chegarasi)
├── DocsBoyTerakPay/        hujjatlar
└── README.md
```

Qat'iy qoida: frontend fayli backend papkasiga, backend fayli frontend
papkasiga tushmaydi. Bot backend biznes mantig'ini takrorlamaydi.

## Mas'uliyat chegaralari

```mermaid
flowchart LR
    TG[Telegram] --> BOT[BotBoyTerakPay<br/>aiogram]
    TG --> MA[Mini App<br/>React]
    ADM[Admin brauzer] --> AD[Admin SPA<br/>React]

    BOT -->|ichki servis tokeni<br/>faqat localhost| BE
    MA -->|initData → JWT aud=miniapp| BE
    AD -->|parol → JWT aud=admin| BE

    BE[BackendBoyTerakPay<br/>Django + DRF<br/>VAKOLAT] --> DB[(SQLite<br/>MOLIYAVIY HAQIQAT)]
    PROV[Click / Payme] -->|webhook: yagona<br/>tasdiqlash manbai| BE

    style BE fill:#1e40af,color:#fff
    style DB fill:#065f46,color:#fff
```

| Komponent | Vazifasi | Vazifasi EMAS |
|---|---|---|
| Bot | kirish nuqtasi, identity bog'lash, rol yo'naltirish, bildirishnoma | biznes qaror qabul qilish |
| Mini App | sotuvchi/pattachi interfeysi | ruxsat berish, summa hisoblash |
| Admin SPA | nazorat, audit, hisobot | avtorizatsiya manbai |
| Backend | **yagona vakolat** | — |
| SQLite | **moliyaviy haqiqat manbai** | — |
| Provayder webhook | online to'lovni **yagona tasdiqlash** | — |

---

## ADR-0001 — Backend: Django + DRF

**Kontekst.** Dastlabki spetsifikatsiya FastAPI'ni ko'rsatgan edi; buyurtmachi
keyinchalik Django + DRF ni tanladi.

**Qaror.** Django 5.2 + DRF.

**Sabab.** Loyihaning og'irlik markazi — moliyaviy yozuvlar, migratsiyalar,
tranzaksiya chegaralari va admin nazorati. Django'ning migratsiya tizimi,
`transaction.atomic`, constraint qo'llab-quvvatlashi va tayyor admin paneli
aynan shu ehtiyojlarga to'g'ri keladi. Asinxronlik bu tizimda tor joy emas:
og'ir yuk manbai — bot polling, u alohida jarayonda.

**Oqibat.** Bot alohida jarayon bo'lgani uchun backend bilan ichki HTTP API
orqali gaplashadi (ADR-0006).

---

## ADR-0002 — Pul: butun son, tiyinda

**Qaror.** Barcha summalar `BigInteger` sifatida **tiyinda** saqlanadi
(1 UZS = 100 tiyin). `MoneyField` — `core/fields.py`.

**Sabab.**
1. `float` yaxlitlash siljishini keltiradi — moliyaviy tizimda qabul qilinmas.
2. `Decimal` ham to'liq yechim emas: **SQLite'da haqiqiy `NUMERIC` turi yo'q**,
   Django uni matn/real sifatida saqlaydi, natijada DB darajasidagi `CHECK`
   va taqqoslashlar ishonchsiz bo'ladi.
3. Butun son arifmetikasi determinlashgan; `BIGINT` diapazoni (~9.2·10¹⁸)
   UZS uchun amalda cheksiz.

**Oqibat.** Chegarada (foydalanuvchi kiritishi, provayder javobi) konvertatsiya
`core.money.to_tiyin()` orqali, ko'rsatish `format_uzs()` orqali. Bo'lish
kerak bo'lganda `split_evenly()` ishlatiladi — u qoldiqni yo'qotmaydi.

---

## ADR-0003 — Baza: SQLite (PostgreSQL emas)

**Qaror.** SQLite, WAL rejimida, `transaction_mode="IMMEDIATE"` bilan.

**Sabab.** Buyurtmachi talabi.

**Xavf va uni qoplash.** SQLite'da `SELECT … FOR UPDATE` **no-op**, ya'ni
qatorni qulflab bo'lmaydi. Bu holda yo'qolgan yangilanish (lost update)
xavfi paydo bo'ladi. Qoplash choralari:

| Chora | Nima beradi |
|---|---|
| `transaction_mode="IMMEDIATE"` | `atomic` blok **darhol** yozuv qulfini oladi → yozuvlar global ketma-ketlashadi, lost update yo'q |
| `PRAGMA journal_mode=WAL` | o'qish yozishni bloklamaydi |
| `PRAGMA busy_timeout=15000` | «database is locked» o'rniga kutish |
| `PRAGMA foreign_keys=ON` | SQLite'da sukut bo'yicha **o'chiq** — majburiy yoqiladi |
| UNIQUE / CHECK constraint'lar | asosiy himoya qulfda emas, **sxemada** |
| idempotentlik kalitlari | takroriy webhook ikkinchi marta pul harakatlantirmaydi |

**Cheklov.** Yozuv parallelligi bitta. Bir bozor miqyosida (yuzlab sotuvchi,
kuniga minglab operatsiya) bu yetarli. Ko'p bozorga kengayganda PostgreSQL'ga
o'tish kerak bo'ladi — kod shunga tayyor yozilgan (`select_for_update()`
chaqiruvlari joyida qoldirilgan, ORM'dan tashqari SQL ishlatilmagan).

---

## ADR-0004 — Redis o'rniga DatabaseCache

**Qaror.** Redis ishlatilmaydi. Kesh/throttling — `DatabaseCache`.

**Sabab.** Buyurtmachi talabi.

**Muhim nuqta.** `LocMemCache` **yaramaydi**: u jarayon ichida, backend esa
bir nechta ishchi jarayonda ishlaydi. Bunday holda `initData` replay himoyasi
va rate limiting jarayonlar orasida bo'lishilmasdi — ya'ni himoya yolg'on
bo'lardi. `DatabaseCache` esa umumiy bazada, shuning uchun barcha jarayonlar
bir xil holatni ko'radi.

Bot ichidagi tezlik cheklovi jarayon xotirasida (bot bitta jarayon), backend
esa mustaqil ikkinchi qatlam sifatida cheklaydi.

---

## ADR-0005 — Docker o'rniga systemd

**Qaror.** Docker va docker-compose ishlatilmaydi.

**Sabab.** Buyurtmachi talabi; mashinada Docker o'rnatilmagan va u allaqachon
48 ta saytni systemd + nginx orqali yuritadi. Yagona naqshga rioya qilish
operatsion murakkablikni kamaytiradi.

**Oqibat.** Deploy artefaktlari (systemd unit, nginx konfiguratsiya)
PHASE 18 da `DocsBoyTerakPay/deploy/` ichida tayyorlanadi.

---

## ADR-0006 — Bot ↔ Backend aloqasi: ichki HTTP API

**Variantlar.** (a) bot Django ORM'ni import qiladi; (b) bot ichki HTTP API'ga
murojaat qiladi.

**Qaror.** (b) — ichki HTTP API, `/api/v1/internal/bot/`.

**Sabab.** Papkalar qat'iy ajratilishi talab qilingan; ORM importi bot
papkasiga backend kodini olib kirardi. HTTP chegarasi botni mustaqil
deploy qilish va qayta ishga tushirishga imkon beradi.

**Himoya.** `X-Internal-Token` (doimiy vaqtli taqqoslash) **va** faqat
loopback manzillar (`127.0.0.0/8`, `::1`). Ikkalasi ham majburiy.

---

## ADR-0007 — Fon vazifalari: idempotent management buyruqlari

**Qaror.** Celery/ARQ o'rniga Django management buyruqlari + systemd timer
(yoki cron).

**Sabab.** Celery broker sifatida Redis talab qiladi, u esa ADR-0004 bo'yicha
yo'q. Bu tizimdagi fon vazifalari — kunlik hisoblash, QR muddatini yopish,
reconciliation, eslatma — **jadval bo'yicha** ishlaydi, navbat semantikasi
talab qilmaydi.

**Majburiy shart.** Har bir buyruq **idempotent** bo'lishi kerak: ikki marta
ishga tushsa ham ikkinchi effekt bermasin. Buni DB constraint ta'minlaydi
(masalan `UNIQUE(contract_id, billing_date)`).

Bildirishnomalar `notifications` jadvalidagi **outbox** orqali: biznes
tranzaksiya xabar yuborilishini kutmaydi va xabar yuborilmagani uchun
rollback bo'lmaydi.

---

## ADR-0008 — Frontend: Vite + React (Next.js emas)

**Qaror.** Vite + React + TypeScript + Tailwind v4, statik `dist`.

**Sabab.** Telegram Mini App — sof mijoz tomonidagi SPA. SSR bu yerda hech
narsa bermaydi (kontent shaxsiy, SEO yo'q, birinchi bayt Telegram
webview'ida hal qiluvchi emas), lekin doimiy Node jarayonini talab qilardi.
Statik `dist` nginx tomonidan beriladi — jarayon yo'q, xotira yo'q,
cold start yo'q. Mashinada allaqachon bir nechta Node SSR jarayoni bor,
ularning ustiga yana ikkitasini qo'shish asossiz.

**Oqibat.** Mini App va Admin — ikkita mustaqil bundle. Bu ataylab: ularning
autentifikatsiyasi ham, auditoriyasi ham, xavf profili ham boshqacha.
