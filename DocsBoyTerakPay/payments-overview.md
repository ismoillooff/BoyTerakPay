# To'lovlar — umumiy ko'rinish (PHASE 12)

Bu hujjat online to'lov (Payme va Click) integratsiyasining **arxitektura
shartnomasi**. Kod shu yerda yozilgan qoidalarga bo'ysunadi; qoida faqat
izohda qolsa — u qoida emas.

Moliyaviy invariantlar: [05-financial-invariants.md](05-financial-invariants.md).

---

## 1. Yagona to'lov yadrosi

Payme va Click **parallel to'lov modeli yaratmaydi**. Ikkalasi ham mavjud
yadrodan foydalanadi:

```
Provider callback
      │
      ▼
ProviderTransaction        ← UNIQUE(provider, provider_event_id)   [F-8]
      │
      ▼
payments.services.confirm_payment()   ← YAGONA "PAID" darvozasi   [F-9, F-11]
      │
      ├── payments.allocation.allocate_payment()   ← FIFO, idempotent
      │        ├── PaymentAllocation → DailyCharge
      │        └── CreditEntry (ortiqcha = avans)
      ├── audit.record(...)                        ← [F-13]
      └── notifications.notify(dedupe_key=...)     ← idempotent outbox
```

Yangi allocation algoritmi YOZILMAYDI. Yangi `Payment` modeli YARATILMAYDI.

| Konsept | Modul | Nima uchun qayta ishlatiladi |
|---|---|---|
| `Payment` | `apps/payments/models.py` | Pul harakati — usul (CASH/ONLINE) dan qat'i nazar bitta jadval |
| `ProviderTransaction` | `apps/payments/models.py` | Provayder hodisasi, `UNIQUE(provider, provider_event_id)` |
| `PaymentAllocation` | `apps/payments/models.py` | To'lov qaysi kunni yopgani |
| `CreditEntry` | `apps/payments/models.py` | Avans jurnali (saldo maydoni YO'Q) |
| `PaymentSession` | `apps/qr_payments/models.py` | QR/link sessiyasi, SHA-256 token |
| `DailyCharge` | `apps/billing/models.py` | Kunlik hisoblanma |
| `AuditLog` | `apps/audit/models.py` | Append-only jurnal |
| `Notification` | `apps/notifications/models.py` | `dedupe_key` bilan idempotent |

---

## 2. Moliyaviy haqiqat manbai

> **PAYMENT INVARIANT.** Provayder tomonidan tasdiqlanmagan online to'lov
> hech qachon PAID bo'lmaydi.

Bu quyidagilarni **anglatmaydi**:

* foydalanuvchi brauzerda «success» ko'rdi;
* foydalanuvchi `return_url` orqali qaytdi;
* frontend `status=paid` deb so'rov yubordi;
* QR skanerlandi.

To'lov faqat va faqat quyidagi ikki yo'ldan biri bilan CONFIRMED bo'ladi:

1. **Payme** `PerformTransaction` RPC chaqiruvi — Basic auth tekshirilgan;
2. **Click** `Complete` callback'i — `sign_string` MD5 tekshirilgan.

`payment/result` sahifasi statusni **backenddan** so'raydi va shuni ko'rsatadi.
Frontendda `PAID` holatini hosil qiladigan kod yo'q.

---

## 3. Summa formati

Ichkarida hamma joyda **tiyin, `BigInteger`** (1 UZS = 100 tiyin).
`float` hech qachon ishlatilmaydi (`core/money.py`, ADR-0002).

| | Provayder formati | Konvertatsiya |
|---|---|---|
| **Payme** | tiyin (butun son) | konvertatsiya **YO'Q** — 1:1 |
| **Click** | so'm (`N.NN`) | `Decimal(tiyin) / 100` |

Konvertatsiya **faqat adapter ichida** bo'ladi. Yadro tiyindan boshqasini
ko'rmaydi.

```
ichki:   5 000 000 tiyin
Payme:   5000000
Click:   50000.00
```

Kelayotgan summa **hech qachon yozilmaydi** — u faqat serverdagi
`payment.amount_tiyin` bilan **solishtiriladi**. Mos kelmasa — provayder
spetsifikatsiyasidagi xato qaytariladi va moliyaviy holat o'zgarmaydi.

---

## 4. Provayder abstraksiyasi

```
apps/payments/providers/
    __init__.py      registr: available_providers(), get_provider()
    base.py          PaymentProviderAdapter — umumiy interfeys
    payme.py         Payme Merchant API (JSON-RPC)
    click.py         Click SHOP API (Prepare/Complete)
    mock.py          faqat dev/test
```

Interfeys:

| Metod | Vazifasi |
|---|---|
| `is_enabled()` | ENV to'liq sozlanganmi |
| `create_checkout(payment)` | provayder checkout URL'ini yasaydi |
| `verify_callback(request)` | imzo/auth — moliyaviy o'zgarishdan OLDIN |
| `handle_callback(request)` | provayder protokoli → yadro chaqiruvi |
| `get_payment_status(payment)` | provayderdagi holatni so'rash (reconciliation) |
| `cancel_payment(payment, reason)` | bekor qilish |
| `reconcile(date_from, date_to)` | solishtirish uchun tranzaksiyalar ro'yxati |

**Chegara qoidasi.** Yadro provayder NOMINI bilishi mumkin
(`Payment.provider`), lekin provayderga xos imzo/hash/RPC mantiqi yadroga
kirmaydi. Teskarisi ham: adapter `DailyCharge` yoki `PaymentAllocation` ni
bevosita o'zgartirmaydi — u faqat `payments.services` ni chaqiradi.

---

## 5. Marshrutlar

> **Qaysi domen.** Frontend, odatiy API va Payme callback
> `https://boyterak.nyrosoft.uz` da. Click whitelist talabi sabab uning
> Prepare/Complete callbacklari `https://click.nyrosoft.uz` da; return
> sahifasi asosiy hostda qoladi.

| Yo'l | Kim chaqiradi | Auth |
|---|---|---|
| `POST /api/v1/seller/payments/create/` | Sotuvchi Mini App | Mini App JWT + `SELLER` |
| `GET /api/v1/seller/payments/{public_id}/` | Sotuvchi Mini App | Mini App JWT + egalik |
| `GET /api/v1/payments/public/{public_id}/status/` | Natija sahifasi | ochiq, faqat status |
| `POST /api/v1/payments/payme/` | **Payme serveri** | Basic auth (`Paycom:KEY`) |
| `POST https://click.nyrosoft.uz/api/v1/payments/click/prepare/` | **Click serveri** | `sign_string` MD5 |
| `POST https://click.nyrosoft.uz/api/v1/payments/click/complete/` | **Click serveri** | `sign_string` MD5 |
| `GET /api/v1/admin/payments/` | Admin panel | `payment.view` |

Provayder endpointlari **JWT talab qilmaydi** (so'rov provayder serveridan
keladi), lekin provayder autentifikatsiyasi **majburiy**. CSRF istisnosi
faqat shu uchta endpointga beriladi — global CSRF o'chirilmaydi.

---

## 6. Idempotentlik

Callback'ning bir necha marta kelishi — **normal holat**, xato emas.

| Qatlam | Mexanizm |
|---|---|
| DB | `UNIQUE(provider, provider_event_id)` — `ProviderTransaction` |
| DB | `UNIQUE(payment, daily_charge)` — `PaymentAllocation` |
| DB | `UNIQUE(recipient, dedupe_key)` — `Notification` |
| Servis | `confirm_payment()` — CONFIRMED bo'lsa darhol qaytadi |
| Servis | `allocate_payment()` — allaqachon taqsimlangan summani ayiradi |
| Tranzaksiya | SQLite `BEGIN IMMEDIATE` + `select_for_update()` |

Ikkinchi marta kelgan callback: **yangi** allocation, **yangi** notification,
**yangi** ledger yozuvi YARATMAYDI — lekin provayderga baribir muvaffaqiyatli
javob qaytaradi (aks holda provayder cheksiz qayta urinadi).

---

## 7. Konkurentlik

Ikkita callback bir vaqtda kelsa:

1. `BEGIN IMMEDIATE` (settings'dagi `transaction_mode`) — birinchi tranzaksiya
   yozuv qulfini darhol oladi;
2. `select_for_update()` — PostgreSQL'ga ko'chganda ham to'g'ri ishlaydi
   (SQLite'da no-op, uni `IMMEDIATE` qoplaydi);
3. `UNIQUE` constraint — mantiqiy himoya buzilsa ham DB darajasida to'xtaydi.

Natija: ikki marta to'lov, ikki marta taqsimlash, ikki marta avans **yo'q**.

---

## 8. Xavfsizlik

| Talab | Qayerda |
|---|---|
| Imzo/auth tekshiruvi | `providers/payme.py`, `providers/click.py` — moliyaviy o'zgarishdan oldin |
| Doimiy vaqtli taqqoslash | `hmac.compare_digest()` |
| Summa serverdan | callback summasi solishtiriladi, yozilmaydi |
| Egalik | `payment` → `tenant` → `user` zanjiri; frontend `tenant_id` ga ishonilmaydi |
| Replay | `UNIQUE(provider, provider_event_id)` |
| Rate limit | `throttle_scope = "payment_write"` |
| Sir redaksiyasi | `core/logging.py` — `Authorization`, `sign_string`, kalitlar logga tushmaydi |
| Karta ma'lumoti | serverga **umuman kelmaydi** — provayder hosted checkout |

Sirlar faqat `BackendBoyTerakPay/.env` da. Frontend `.env` ga
`PAYME_*` / `CLICK_*` **hech qachon** yozilmaydi: `VITE_` prefiksli qiymat
brauzer bundle'iga tushadi.

---

## 9. Qo'shni hujjatlar

* [payme-integration.md](payme-integration.md) — Payme Merchant API
* [click-integration.md](click-integration.md) — Click SHOP API
* [payment-state-machine.md](payment-state-machine.md) — holatlar va mapping
* [payment-reconciliation.md](payment-reconciliation.md) — solishtirish
* [payment-production-checklist.md](payment-production-checklist.md) — ishga tushirish
