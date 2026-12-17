# Moliyaviy invariantlar

Bular tizimning **buzilmas qoidalari**. Har biri kodda qayerda majburlanishi
ko'rsatilgan. Agar qoida faqat izohda yozilgan bo'lsa — u qoida emas.

## F-1 · Pul yo'qolmaydi va paydo bo'lmaydi

Taqsimlash, bo'lish va yaxlitlashda bir tiyin ham yo'qolmaydi.

`Σ(PaymentAllocation.amount) ≤ Payment.amount` — qolgani avans jurnaliga.

*Qayerda:* `core.money.split_evenly()` (test bilan qoplangan) · butun son
arifmetikasi (ADR-0002) ✅ · `payments/allocation.py` ✅

## F-2 · Har bir harakatning kelib chiqishi ma'lum

Hech bir summa «qayerdan kelgani noma'lum» holatda bo'lmaydi. Har bir pul
harakatida: manba, maqsad, aktor, summa, usul, vaqt, holat, ma'lumotnoma.

*Qayerda:* `Payment.created_by` · `Payment.source` · `AuditLog` ·
`CashboxEntry.entry_type` ✅

## F-3 · Tasdiqlangan moliyaviy yozuv o'chirilmaydi

Tuzatish faqat `REVERSAL` yoki `ADJUSTMENT` orqali.

*Qayerda:* `AuditLog.delete()` → `RuntimeError` ✅ · `on_delete=PROTECT`
barcha moliyaviy FK'larda ✅ · `payments.services.reverse_payment()` ✅ ·
`CashHandover.delete()` va `CashboxEntry.delete()` → `RuntimeError` ✅

## F-4 · Qarz hisoblanadi, saqlanmaydi

`tenant.debt = …` kabi o'zgaruvchan maydon **yo'q**. Qarz har doim
hisoblanadi:

```
qarz = Σ(DailyCharge.payable) − Σ(Allocation.amount) − Σ(qo'llanilgan avans)
```

*Qayerda:* `billing/debt.py` ✅ — modelda `debt` maydoni yo'q

## F-5 · Pattachi qo'lidagi naqd hisoblanadi

```
qoldiq = Σ(tasdiqlangan qabul) − Σ(tasdiqlangan topshiriq)
```

O'zgaruvchan `collector.balance` maydoni **yaratilmaydi**.

*Qayerda:* `cashbox/selectors.py: collector_cash_balance()` ✅ —
`collector.balance` maydoni yo'q. PENDING topshiriq qoldiqni
kamaytirmaydi, lekin uni ikkinchi marta topshirishga ham yo'l qo'ymaydi.

## F-6 · Kunlik hisoblanma idempotent

Scheduler ikki marta ishlasa ham ikkinchi hisoblanma yaratilmaydi.

*Qayerda:* `uq_daily_charge_contract_date_active` — DB constraint ✅

## F-7 · Stavka o'zgarishi o'tmishga ta'sir qilmaydi

`DailyCharge.rate_snapshot` yaratilgan paytda nusxalanadi va shartnomadan
qayta o'qilmaydi.

*Qayerda:* `DailyCharge.rate_snapshot_tiyin` ✅

## F-8 · Webhook idempotent

Provayder bir hodisani 10 marta yuborsa ham moliyaviy effekt bir marta.

*Qayerda:* `uq_provider_event` UNIQUE ✅ + `BEGIN IMMEDIATE` ✅ —
`payments/webhooks.py` takroriy hodisada `duplicate: true` qaytaradi

## F-9 · Online to'lovni faqat provayder tasdiqlaydi

Brauzer redirect'i, mijoz so'rovi yoki QR mazmuni tasdiqlash emas.

*Qayerda:* `payments/services.py` — `CONFIRMED` ga o'tish faqat webhook
yoki provayder API tekshiruvidan ✅ — `qr_payments.services.mark_paid()`
faqat webhook zanjiridan chaqiriladi; pattachi ekrani holatni
SO'RAYDI, o'zi qaror qilmaydi

## F-10 · Naqdni faqat qabul qiluvchi tasdiqlaydi

Sotuvchining «berdim» degani to'lov emas. Pattachi tasdiqlagunicha
`WAITING`; rad etsa `DISPUTED` va tarix saqlanadi.

*Qayerda:* `cash/services.py` holat mashinasi ✅ —
`ck_cash_declaration_confirmed_requires_payment` DB darajasida ham
«tasdiqlandi, lekin to'lov yo'q» holatiga yo'l qo'ymaydi

## F-11 · Holat o'tishlari cheklangan

`Payment.status = "CONFIRMED"` deb to'g'ridan-to'g'ri yozish taqiqlangan.
Har bir o'tish holat mashinasidan o'tadi; noto'g'ri o'tish
`InvalidStateTransition` beradi.

*Qayerda:* `core.exceptions.InvalidStateTransition` ✅ ·
`ALLOWED_PAYMENT_TRANSITIONS` · `ALLOWED_DECLARATION_TRANSITIONS` ·
`ALLOWED_HANDOVER_TRANSITIONS` · `ALLOWED_SESSION_TRANSITIONS` ✅

## F-12 · Shartnoma qarzi ijarachi bilan bog'langan

Savdo joyi egasi almashganda yangi shartnoma ochiladi; eski qarz yangi
ijarachiga **o'tmaydi**.

*Qayerda:* `DailyCharge.contract_id` (savdo joyiga emas, shartnomaga
bog'lanish) ✅ · `UNIQUE(market_place) WHERE status='ACTIVE'` ✅

## F-13 · Har bir moliyaviy amal auditga tushadi

*Qayerda:* `apps/audit/services.record()` ✅ — barcha moliyaviy servislardan
chaqiriladi

---

## Admin javob bera olishi kerak bo'lgan savollar

Arxitektura shu savollarga ishonchli javob bermasa — arxitektura noto'g'ri.

| Savol | Manba |
|---|---|
| Bugun qancha tushishi kerak? | `Σ DailyCharge.payable(bugun)` |
| Qancha tushdi? online? naqd? | `Σ Allocation` × `Payment.method` |
| Kim qarzdor? | F-4 formulasi, ijarachi kesimida |
| Qaysi pattachida qancha naqd? | F-5 formulasi · admin dashboard `cash_chain` |
| Qaysi to'lov qaysi kunni yopdi? | `PaymentAllocation` |
| Qancha avans bor? | `CreditEntry` jurnali |
| Qaysi amal bekor qilingan? | `Payment.status=REVERSED` + `AuditLog` |
| QRni kim, kimga, qancha uchun yaratgan? | `PaymentSession` + `AuditLog` |
| Provayder tasdiqladimi? | `ProviderTransaction.provider_event_id` |
| Foydalanuvchi botni qachon aktivlashtirdi? | `AuditLog(TELEGRAM_LINKED)` |
| Telegram linkni kim uzgan? | `TelegramLinkEvent.performed_by` |
| Bloklangan hisob kirishga urindimi? | `AuditLog(ACCESS_DENIED_SUSPENDED)` |
