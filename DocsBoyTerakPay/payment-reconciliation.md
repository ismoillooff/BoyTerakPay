# To'lovlarni solishtirish (reconciliation)

Maqsad: BoyTerakPay bazasidagi holat provayder tomonidagi holat bilan mos
kelishini muntazam tekshirish va **nomuvofiqlikni ko'rsatish** — avtomatik
tuzatmaslik.

> Solishtirish hech qachon o'z tashabbusi bilan pul harakatini
> o'zgartirmaydi. U hisobot beradi; qaror odam tomonidan qabul qilinadi.

---

## 1. Buyruq

```bash
python manage.py reconcile_payments [--provider=payme|click]
                                    [--date=YYYY-MM-DD]
                                    [--date-from=YYYY-MM-DD --date-to=YYYY-MM-DD]
                                    [--dry-run]
                                    [--json]
```

| Bayroq | Ma'nosi |
|---|---|
| `--provider` | Faqat bitta provayder. Berilmasa — yoqilganlarning hammasi |
| `--date` | Bitta biznes kuni (`business_date`) |
| `--date-from` / `--date-to` | Oraliq, ikkala chegara kiradi |
| `--dry-run` | Moliyaviy holat o'zgarmaydi; audit yozuvini ham o'chirish uchun `--no-audit` ishlating |
| `--json` | Monitoring uchun mashina o'qiydigan chiqish |
| `--no-audit` | Topilmalarni AuditLog'ga yozmaydi; scheduled unit shu rejimda ishlaydi |

Sukut bo'yicha provider transaction va allocation oraliqi — **kecha va
bugun** (kechikkan callback'lar shu oynaga tushadi). `PENDING_STALE` esa
ataylab bu oynaga bog'lanmaydi: scheduler barcha eski PENDING intentlarni
ko'radi (chiqish 200 ta yozuv bilan cheklangan).

---

## 2. Nima solishtiriladi

Har bir `ProviderTransaction` uchun:

| Manba | Nima olinadi |
|---|---|
| Ichki | `Payment.status`, `amount_tiyin`, `ProviderTransaction.status`, `provider_state` |
| **Payme** | `CheckTransaction` (agar `PAYME_ALLOW_OUTBOUND=true`) |
| **Click** | Provayder status lookup mavjud bo'lsa; aks holda faqat ichki izchillik |

Payme uchun tashqi chaqiruv `PAYME_ALLOW_OUTBOUND` bilan boshqariladi.
O'chiq bo'lsa buyruq faqat **ichki izchillik** tekshiruvlarini bajaradi.

---

## 3. Nomuvofiqlik turlari

| Kod | Holat | Nima qilish kerak |
|---|---|---|
| `PENDING_STALE` | `PENDING` bo'lib qolgan, `PAYMENT_PENDING_ALERT_MINUTES` dan uzoq | Provayderda holatni tekshirish |
| `PROVIDER_PAID_LOCAL_PENDING` | Provayderda `state=2`, bizda `PENDING` | **Jiddiy** — callback yetib kelmagan |
| `LOCAL_PAID_PROVIDER_CANCELLED` | Bizda `CONFIRMED`, provayderda `-1`/`-2` | **Jiddiy** — reversal kerak |
| `AMOUNT_MISMATCH` | Summalar farq qiladi | **Jiddiy** — sozlash xatosi yoki hujum |
| `ORPHAN_PROVIDER_TX` | `ProviderTransaction` bor, `Payment` yo'q | Ma'lumot yaxlitligi buzilgan |
| `ALLOCATION_GAP` | `CONFIRMED`, lekin `Σ allocation + Σ credit ≠ amount` | Taqsimlashni qayta ishga tushirish |
| `DOUBLE_ALLOCATION` | `Σ allocation > amount` | **Eng jiddiy** — F-1 buzilgan |
| `PREPARE_WITHOUT_COMPLETE` | Click Prepare bor, Complete yo'q, 24 soatdan oshdi | Click bilan tekshirish |
| `MISSING_PROVIDER_TRANSACTION` | Tasdiqlangan yoki stale online Payment uchun provider qatori yo'q | Checkout tashlab ketilganmi yoki kuzatuv yo'qolganmi, kabinetdan tekshirish |
| `LOCAL_CONFIRMED_PROVIDER_NOT_SUCCEEDED` | Payment `CONFIRMED`, ammo muvaffaqiyatli provider qatori yo'q | **Jiddiy** — provider kabineti va audit bilan qo'lda tekshirish |
| `DUPLICATE_PROVIDER_REFERENCE` | Bitta bo'sh bo'lmagan provider reference bir nechta qatorda | **Jiddiy** — provayder chek IDlarini solishtirish |

Har bir topilma `PAYMENT_RECONCILIATION_MISMATCH` audit hodisasi sifatida
yoziladi (`metadata` da kod, `payment_public_id`, ikkala tomondagi qiymat).
**Sir auditga tushmaydi.**

---

## 4. Chiqish namunasi

```
reconcile_payments --provider=payme --date=2026-08-30

Payme · 2026-08-30 · 41 tranzaksiya tekshirildi

  OK                              38
  PENDING_STALE                    2
  PROVIDER_PAID_LOCAL_PENDING      1   ← ARALASHUV KERAK

  PROVIDER_PAID_LOCAL_PENDING
    payment=8f1c...  amount=5 000 000 tiyin
    provider_state=2  local_status=PENDING
    tavsiya: PerformTransaction qayta yuborilishini so'rang yoki
             CheckTransaction natijasi bilan qo'lda tasdiqlang

Hech narsa o'zgartirilmadi (read-only).
```

Chiqish kodi: `0` — nomuvofiqlik yo'q; `1` — jiddiy nomuvofiqlik bor
(monitoring shu bo'yicha ogohlantiradi).

---

## 5. Nima uchun avtomatik tuzatilmaydi

`PROVIDER_PAID_LOCAL_PENDING` holatida to'lovni avtomatik `CONFIRMED`
qilish xavfli:

* provayder javobi eskirgan yoki noto'g'ri talqin qilingan bo'lishi mumkin;
* tuzatish taqsimlashni ishga tushiradi va qarzni o'zgartiradi;
* qaytarish uchun teskari yozuv kerak bo'ladi.

Shu sabab buyruq faqat **hisobot** beradi. Tuzatish alohida, aniq
moliyaviy amal orqali:

```bash
python manage.py reconcile_payments --provider=payme --date=2026-08-30
# hisobotni o'qing, keyin:
python manage.py apply_payment_correction \
    --payment=<public_id> --action=confirm \
    --reason="Payme CheckTransaction state=2, callback yetib kelmagan" \
    --actor=<admin_login>
```

`apply_payment_correction` — `PAYMENT_REVERSE` ruxsatiga ega
foydalanuvchi uchun, **sabab majburiy**, har bir chaqiruv auditga tushadi.
Admin panelda **«Mark as paid» tugmasi yo'q** (§46).

---

## 6. Rejalashtirish

`systemd` timer, kuniga bir marta (billing hisoblashdan keyin):

```
DocsBoyTerakPay/deploy/systemd/boyterakpay-payments-reconcile.service
DocsBoyTerakPay/deploy/systemd/boyterakpay-payments-reconcile.timer
```

Buyruq moliyaviy jadvallarni o'zgartirmaydi. Oddiy qo'lda ishlatilganda
topilmalarni AuditLog'ga yozadi; scheduled unit `--no-audit` bilan to'liq
read-only ishlaydi. Systemd `Type=oneshot` va `flock` parallel scheduled
yugurishni bloklaydi.

---

## 7. Salomatlik ko'rsatkichlari

`GET /api/v1/admin/payments/health/` (`payment.view` ruxsati):

```json
{
  "payme": {"enabled": true,  "env": "test",       "configured": true},
  "click": {"enabled": false, "env": "test",       "configured": false},
  "last_success": {"payme": "2026-08-31T09:12:04Z", "click": null},
  "failed_callbacks_24h": 3,
  "signature_failures_24h": 1,
  "pending_over_threshold": 2,
  "threshold_minutes": 30
}
```

Sir qiymatlari **hech qachon** qaytarilmaydi — faqat
`configured: true|false`.

Qo'shimcha operator ko'rsatkichlari: `payment_status_counts`, barcha sana
oynasidan eski `pending_over_threshold`, `provider_mismatches`,
`provider_mismatch_count` va `allocation_mismatch_count`. Payment detail
endpointi internal Payment → ProviderTransaction → WebhookEvent → Allocation
→ DailyCharge → Credit → Notification → AuditLog zanjirini hamda conservation
natijasini ko'rsatadi; Authorization, imzo, callback raw body va merchant
kalitlari qaytarilmaydi.

## 8. Stale PENDING siyosati

1. Eski PENDING avtomatik `CONFIRMED` yoki `FAILED` qilinmaydi.
2. Avval ProviderTransaction, callback tarixi va provider kabinetidagi final
   holat solishtiriladi.
3. Provider success bo'lsa — `PROVIDER_PAID_LOCAL_PENDING`, operator dalil
   bilan alohida correction oqimini ishlatadi.
4. Provider failed/cancelled bo'lsa — autentik callback yoki tekshirilgan
   operator correction oqimi orqali terminal holatga o'tkaziladi.
5. Provider qatori yo'q bo'lsa — `MISSING_PROVIDER_TRANSACTION`; checkout
   expiry faqat yangi urinishni yopadi, Paymentni moliyaviy taxmin bilan
   o'zgartirmaydi.
6. Holat noma'lum bo'lsa — `REQUIRES_MANUAL_REVIEW`; pul holati aniqlanmaguncha
   hech qanday avtomatik mutatsiya yo'q.
