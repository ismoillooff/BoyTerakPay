# Online to'lovni productionga chiqarish — ro'yxat

Har bir band **tekshirib belgilanadi**. Belgilanmagan band qolgan bo'lsa,
provayder productionga o'tkazilmaydi.

---

## 0. Oldindan shart

- [ ] `pytest` to'liq o'tadi
- [ ] `python manage.py check --deploy --settings=config.settings.prod` toza
- [ ] `python manage.py makemigrations --check --dry-run` — «No changes detected»
- [ ] `python manage.py migrate` productionda muvaffaqiyatli
- [ ] Baza zaxirasi olingan (`db.sqlite3` + WAL)

---

## 1. Sirlar

- [ ] `PAYME_*` va `CLICK_*` faqat `BackendBoyTerakPay/.env` da
- [ ] `.env` git'da **yo'q** (`git check-ignore -v BackendBoyTerakPay/.env`)
- [ ] `.env.example` da qiymatsiz nomlar bor
- [ ] Frontend `.env*` fayllarida `PAYME_` / `CLICK_` **yo'q**:
      `grep -rIn "PAYME_\|CLICK_" FrontBoyTerakPay/` → bo'sh
- [ ] `VITE_` prefiksli hech qanday sir yaratilmagan
- [ ] Hujjatlarda real kalit yozilmagan
- [ ] Kalitlar log'da chiqmaydi: `journalctl -u boyterakpay-api | grep -i "secret\|authorization\|sign_string"` → bo'sh

---

## 2. Sandbox (avval)

### Payme

- [ ] `PAYME_ENV=test`, `PAYME_TEST_KEY` sozlangan
- [ ] Kassa sozlamalarida Endpoint URL ko'rsatilgan
- [ ] Account maydoni nomi `PAYME_ACCOUNT_FIELD` bilan mos
- [ ] Hisob turi — **bir martalik** (одноразовый)
- [ ] 1-ssenariy: tasdiqlanmagan tranzaksiyani yaratish va bekor qilish — **o'tdi**
- [ ] 2-ssenariy: yaratish, tasdiqlash, tasdiqlangan tranzaksiyani bekor qilish — **o'tdi**
- [ ] Noto'g'ri avtorizatsiya → `-32504`
- [ ] Noto'g'ri summa → `-31001`
- [ ] Mavjud bo'lmagan account → `-31050`
- [ ] Holat ruxsat bermagan amal → `-31008`
- [ ] `GetStatement` oraliq bo'yicha to'g'ri ro'yxat qaytaradi

### Click

- [ ] `CLICK_ENV=test`, test `CLICK_SECRET_KEY` sozlangan
- [ ] Prepare URL va Complete URL kabinetda ko'rsatilgan
- [ ] Prepare — muvaffaqiyatli, `merchant_prepare_id` qaytadi
- [ ] Complete — muvaffaqiyatli, to'lov `CONFIRMED`
- [ ] Noto'g'ri imzo → `-1`, moliyaviy holat **o'zgarmadi**
- [ ] Noto'g'ri summa → `-2`
- [ ] Noma'lum `merchant_trans_id` → `-5`
- [ ] Prepare'siz Complete → `-6`
- [ ] Takroriy Complete → `-4`
- [ ] So'rovda `error < 0` → to'lov bekor qilindi, javob `-9`

---

## 3. Idempotentlik va konkurentlik

- [ ] Bir xil Payme `CreateTransaction` ikki marta → **bitta** yozuv
- [ ] Bir xil Payme `PerformTransaction` ikki marta → **bitta** allocation
- [ ] Bir xil Click Complete ikki marta → `-4`, **bitta** allocation
- [ ] Ikki parallel callback → `Σ allocation ≤ payment.amount`
- [ ] Takroriy callback **ikkinchi** bildirishnoma yubormaydi
- [ ] `UNIQUE(provider, provider_event_id)` bazada mavjud:
      `sqlite3 db.sqlite3 ".indexes payments_provider_transaction"`

---

## 4. Moliyaviy invariantlar

- [ ] F-1: `Σ(allocation) ≤ payment.amount`, ortiqcha → `CreditEntry`
- [ ] F-3: bekor qilishda hech bir yozuv `DELETE` qilinmaydi
- [ ] F-8: bir provayder hodisasi bir marta moliyaviy ta'sir qiladi
- [ ] F-9: `CONFIRMED` ga o'tish **faqat** provayder callback'idan
- [ ] F-11: `transition()` dan chetlab o'tuvchi status yozuvi yo'q:
      `grep -rn 'status = PaymentStatus.CONFIRMED' apps/` → faqat `services.py`
- [ ] F-13: har bir tasdiqlash/bekor qilish auditda

---

## 5. Xavfsizlik

- [ ] Payme Basic auth `hmac.compare_digest()` bilan
- [ ] Click `sign_string` `hmac.compare_digest()` bilan
- [ ] CSRF istisnosi **faqat** uchta provayder endpointida
- [ ] Global `CsrfViewMiddleware` o'chirilmagan
- [ ] Provayder endpointlarida JWT talab qilinmaydi, lekin provayder auth **majburiy**
- [ ] Summa frontenddan **qabul qilinmaydi** — server hisoblaydi/solishtiradi
- [ ] `tenant_id` frontenddan **olinmaydi** — egalik zanjiridan chiqariladi
- [ ] Throttling: `payment_write` scope provayder endpointlarida
- [ ] HTTPS majburiy (`SECURE_SSL_REDIRECT = True`)
- [ ] Karta ma'lumoti (PAN/CVV) serverga **kelmaydi**
- [ ] Admin panelda kalit **ko'rsatilmaydi**
- [ ] Admin panelda «Mark as paid» tugmasi **yo'q**

---

## 6. Frontend

- [ ] `payment/result` sahifasi statusni **backenddan** so'raydi
- [ ] Sahifa `PAID` ni return URL asosida **ko'rsatmaydi**
- [ ] `PENDING` uchun «To'lov tasdig'i kutilmoqda» matni bor
- [ ] Telegram Mini App'dan checkout to'g'ri ochiladi (`openLink`)
- [ ] Qaytgach dashboard yangilanadi
- [ ] Provayder logotiplari brand guideline'ga mos
- [ ] Provayder o'chirilgan bo'lsa tugma **ko'rsatilmaydi**

---

## 7. Productionga o'tkazish

- [ ] `PAYME_ENV=production`, `PAYME_MERCHANT_KEY` (kabinet kaliti) qo'yildi
- [ ] `CLICK_ENV=production`, production `CLICK_SECRET_KEY` qo'yildi
- [ ] **Test kalitlari production'da qolmagan**
- [ ] **Production kalitlari test endpointiga yuborilmaydi**
- [ ] Payme kabinetda Endpoint URL: `https://boyterak.nyrosoft.uz/api/v1/payments/payme/`
- [ ] Click kabinetda Prepare: `https://click.nyrosoft.uz/api/v1/payments/click/prepare/`
- [ ] Click kabinetda Complete: `https://click.nyrosoft.uz/api/v1/payments/click/complete/`
- [ ] Return URL: `https://boyterak.nyrosoft.uz/payment/result`
- [ ] `systemctl restart boyterakpay-api` — xatosiz ko'tarildi
- [ ] `GET /api/v1/admin/payments/health/` → `configured: true`

---

## 8. Birinchi real to'lov

- [ ] Eng kichik summa bilan (masalan 1 000 so'm) **real** to'lov
- [ ] `Payment.status = CONFIRMED`
- [ ] `PaymentAllocation` yaratildi, `DailyCharge` yopildi
- [ ] Sotuvchiga bildirishnoma keldi
- [ ] Pattachiga bildirishnoma keldi
- [ ] Admin panelda ko'rinadi, `provider_transaction_id` bilan
- [ ] Provayder kabinetida ham o'sha tranzaksiya ko'rinadi
- [ ] `reconcile_payments --date=<bugun>` → nomuvofiqlik **yo'q**

---

## 9. Monitoring

- [ ] `boyterakpay-payments-reconcile.timer` yoqilgan
- [ ] Jiddiy nomuvofiqlikda ogohlantirish sozlangan (exit code `1`)
- [ ] `signature_failures_24h` kuzatiladi (hujum belgisi)
- [ ] `pending_over_threshold` kuzatiladi
- [ ] Log'da sir yo'qligi qayta tekshirildi

---

## 10. Qaytarish rejasi (rollback)

Jiddiy muammo yuz bersa:

1. `.env` da `PAYME_ENABLED=false` va/yoki `CLICK_ENABLED=false`;
2. `systemctl restart boyterakpay-api`;
3. Online tugmalar Mini App'da yo'qoladi, **naqd oqimi ishlashda davom etadi**;
4. Kelib qolgan callback'lar baribir qayta ishlanadi — o'chirish faqat
   **yangi** to'lov boshlanishini to'xtatadi, pulni yo'qotmaydi;
5. `reconcile_payments` bilan holatni tekshiring.

Migratsiyani orqaga qaytarish **talab qilinmaydi**: PHASE 12 faqat
qo'shimcha maydon va jadval qo'shadi, mavjudlarini o'zgartirmaydi.
