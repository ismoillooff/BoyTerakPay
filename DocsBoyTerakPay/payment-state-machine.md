# To'lov holat mashinasi

Bu hujjat **yagona mapping manbai**: provayder holatlari qanday qilib
BoyTerakPay ichki holatlariga aylanadi.

---

## 1. Ichki holatlar

`apps/payments/constants.py` → `PaymentStatus`:

| Holat | Ma'nosi | Qarzni kamaytiradimi |
|---|---|---|
| `PENDING` | Yaratilgan, tasdiq kutilmoqda | **yo'q** |
| `CONFIRMED` | Tasdiqlangan | **ha** |
| `FAILED` | Amalga oshmadi | yo'q |
| `REVERSED` | Bekor qilingan (teskari yozuv bilan) | yo'q |

### Ruxsat etilgan o'tishlar

```
        ┌──────────────┐
        │   PENDING    │
        └──┬────────┬──┘
           │        │
   CONFIRMED        FAILED  (terminal)
           │
        REVERSED  (terminal)
```

`ALLOWED_PAYMENT_TRANSITIONS`:

```python
PENDING   → {CONFIRMED, FAILED}
CONFIRMED → {REVERSED}
FAILED    → {}          # terminal
REVERSED  → {}          # terminal
```

`payment.status = "CONFIRMED"` deb **to'g'ridan-to'g'ri yozish taqiqlangan**
(F-11). Har bir o'tish `payments.services.transition()` dan o'tadi;
noto'g'ri o'tish `InvalidStateTransition` beradi.

### Nima uchun `CREATED` va `REFUNDED` alohida emas

Vazifa spetsifikatsiyasi `CREATED / PENDING / PAID / FAILED / CANCELLED /
REFUNDED` ro'yxatini taklif qiladi. BoyTerakPay'da enum **o'zgartirilmadi**,
chunki `PaymentStatus` billing, cash, cashbox va qr_payments modullarida
allaqachon ishlatiladi va uni qayta nomlash mavjud moliyaviy arxitekturani
buzardi (vazifa §1: «Mavjud payment model yetarli bo'lsa reuse qil»).

O'rniga **mapping** qilinadi:

| Taklif qilingan nom | BoyTerakPay holati | Izoh |
|---|---|---|
| `CREATED` | `PENDING` | Yozuv yaratildi, hali tasdiq yo'q |
| `PENDING` | `PENDING` | Provayder tranzaksiyasi ochildi |
| `PAID` | `CONFIRMED` | Yagona «to'landi» holati |
| `FAILED` | `FAILED` | |
| `CANCELLED` | `FAILED` (tasdiqdan oldin) / `REVERSED` (tasdiqdan keyin) | |
| `REFUNDED` | `REVERSED` | Teskari yozuv, o'chirish yo'q |

API javoblarida frontend uchun **ko'rsatma holati** ham beriladi
(`display_status`: `PAID` / `PENDING` / `FAILED` / `CANCELLED`), lekin
moliyaviy haqiqat manbai — `status`.

---

## 2. Provayder tranzaksiya holatlari

`ProviderTransaction.status` (`ProviderTransactionStatus`):

| Holat | Ma'nosi |
|---|---|
| `CREATED` | Provayder tranzaksiyasi ochildi |
| `SUCCEEDED` | Provayder pulni o'tkazdi |
| `FAILED` | Provayder xato qaytardi |
| `CANCELLED` | Bekor qilindi |

---

## 3. Payme mapping

### `state` → ichki holat

| Payme `state` | `ProviderTransaction.status` | `Payment.status` |
|---|---|---|
| `1` — yaratildi | `CREATED` | `PENDING` |
| `2` — bajarildi | `SUCCEEDED` | `CONFIRMED` |
| `-1` — bekor (1 dan) | `CANCELLED` | `FAILED` |
| `-2` — bekor (2 dan) | `CANCELLED` | `REVERSED` |

### Metod → holat o'tishi

```
CheckPerformTransaction   →  o'zgarish YO'Q (faqat tekshiruv)
CreateTransaction         →  PENDING,   ProviderTransaction state=1
PerformTransaction        →  CONFIRMED, ProviderTransaction state=2   + allocation
CancelTransaction (1→-1)  →  FAILED,    ProviderTransaction state=-1
CancelTransaction (2→-2)  →  REVERSED,  ProviderTransaction state=-2  + unwind
CheckTransaction          →  o'zgarish YO'Q (faqat o'qish)
GetStatement              →  o'zgarish YO'Q (faqat o'qish)
```

### Bekor qilish sabablari

Payme `reason` kodi `ProviderTransaction.cancel_reason` da saqlanadi:
`1` oluvchi topilmadi · `2` debet xatosi · `3` bajarilish xatosi ·
`4` **taymaut (12 soat)** · `5` pul qaytarish · `10` noma'lum.

---

## 4. Click mapping

### `action` → holat o'tishi

| Click `action` | Natija |
|---|---|
| `0` — Prepare | `Payment` `PENDING` da qoladi; `ProviderTransaction` `CREATED` |
| `1` — Complete, `error = 0` | `Payment` → `CONFIRMED`; `ProviderTransaction` → `SUCCEEDED` + allocation |
| `1` — Complete, `error < 0` | `Payment` → `FAILED` yoki `REVERSED`; javob `-9` |

### So'rovdagi `error` qiymati

Rasmiy qoida: Click manfiy `error` yuborsa, merchant to'lovni bekor
qilishi va **`-9`** qaytarishi shart.

```
error == 0   → normal oqim
error <  0   → fail_payment() yoki reverse_payment(); javob -9
```

---

## 5. Sessiya holatlari (QR / link)

`apps/qr_payments/constants.py` → `PaymentSessionStatus`:

```
PENDING → {PAID, EXPIRED, CANCELLED}
PAID      (terminal)
EXPIRED   (terminal)
CANCELLED (terminal)
```

Muddati tugagan sessiya orqali **yangi** provayder to'lovi boshlanmaydi.
Lekin provayder tranzaksiyasi allaqachon ochilgan bo'lsa, callback baribir
qayta ishlanadi — pul kelgan bo'lsa uni «yo'qotib qo'yish» mumkin emas.
Bu holat auditga `metadata.session_expired = true` bilan tushadi.

---

## 6. Taqsimlash (allocation) qoidasi

Tasdiqlash **har doim** taqsimlashni ishga tushiradi. «Tasdiqlangan, lekin
hech qaysi kunni yopmagan» to'lov holati mavjud emas.

```
allocate_payment(payment):
    already   = Σ PaymentAllocation(payment)
    credited  = Σ CreditEntry(payment, OVERPAYMENT)
    remaining = payment.amount_tiyin − already − credited
    if remaining <= 0: return          ← idempotentlik

    ochiq DailyCharge'lar, billing_date bo'yicha ESKIDAN yangiga (FIFO)
    har biriga: take = min(due, remaining)
    qoldiq bo'lsa → CreditEntry(OVERPAYMENT)   ← pul yo'qolmaydi (F-1)
```

Bekor qilinganda (`unwind_allocations`):

* `PaymentAllocation` qatorlari **o'chirilmaydi** (F-3);
* `paid_amounts()` faqat `CONFIRMED` to'lovlarni sanaydi, shuning uchun
  hisoblanmalar avtomatik qarzga qaytadi;
* ishlatilmagan avans `CreditEntry(REVERSAL, manfiy)` bilan qaytariladi.

---

## 7. Nima holatni O'ZGARTIRA OLMAYDI

| Manba | Sabab |
|---|---|
| Return URL / brauzer redirect | Foydalanuvchi uni qo'lda yozishi mumkin |
| Frontend so'rovi | Mijozga ishonilmaydi |
| QR skanerlangani | Skanerlash to'lov emas |
| Admin «Mark as paid» tugmasi | **Bunday tugma yaratilmaydi** (§46) |
| Sessiya muddati tugashi | Sessiya yopiladi, `Payment` holati o'zgarmaydi |

Tuzatish kerak bo'lsa — faqat `reverse_payment(reason=...)` yoki
`CreditEntry(ADJUSTMENT)`, ikkalasi ham **sabab + audit** bilan.

---

## 8. Aktor, endpoint, tranzaksiya va idempotentlik xaritasi

| O'tish | Aktor / endpoint | DB chegarasi | Takrorlanish himoyasi |
|---|---|---|---|
| intent → `Payment.PENDING` | Seller/QR API → `payments.services.create_payment()` | service `transaction.atomic()` | bitta public UUID; holat hali moliyaviy emas |
| CLICK Prepare → provider `CREATED` | CLICK → `POST /api/v1/payments/click/prepare/` | payment va provider qatori `select_for_update()` bilan bitta atomic blok | `uq_provider_event(provider, provider_event_id)`; duplicate o'sha `merchant_prepare_id`ni oladi |
| CLICK Complete → `SUCCEEDED` + `CONFIRMED` + allocation/credit | CLICK → `POST /api/v1/payments/click/complete/` | provider qatori, Payment va allocation **bitta atomic blok** | locked provider holati + idempotent `confirm_payment()` |
| Payme Create → state `1` | Payme → `POST /api/v1/payments/payme/` | Payment/provider qatori bitta atomic blok | `uq_provider_event`; duplicate bir xil natija |
| Payme Perform → state `2` + `CONFIRMED` + allocation/credit | Payme → shu Merchant API endpoint | provider qatori, Payment va allocation **bitta atomic blok** | state `2` qayta kelsa core chaqirilmaydi |
| Payme/CLICK cancel before payment → `FAILED` | provayderning autentik callback'i | provider va Payment bitta atomic blok | terminal state va locked qator |
| Payme cancel after Perform → `REVERSED` + unwind | Payme `CancelTransaction` | provider, Payment, reversal bitta atomic blok | `-2` qayta kelsa yangi reversal yaratilmaydi |
| QR `PENDING` → `PAID` | faqat muvaffaqiyatli provider callback'dan keyin | moliyaviy commitdan keyingi idempotent session service | terminal session state |

Notification va QR sessiyani yopish moliyaviy commitdan keyin bajariladi:
ularning xatosi qabul qilingan pulni orqaga qaytarmaydi. Aksincha,
`Payment`, `ProviderTransaction`, allocation yoki credit saqlanmasa provayderga
hech qachon muvaffaqiyat javobi berilmaydi.
