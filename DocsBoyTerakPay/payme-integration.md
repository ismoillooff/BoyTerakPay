# Payme integratsiyasi (Merchant API)

Manba: **Payme Business rasmiy hujjati** — `developer.help.paycom.uz`
(Merchant API protokoli, metodlar, xatolar, tiplar; 2026-08-31 holatiga).

> Diqqat: rasmiy saytda ikkita sahifa **almashib ketgan** —
> `/metody-merchant-api/checktransaction/` sahifasida **CheckPerformTransaction**
> mazmuni, `/metody-merchant-api/checkperformtransaction/` sahifasida esa
> **CheckTransaction** mazmuni turibdi. Quyidagi tavsif metod NOMI bo'yicha
> to'g'rilangan.

---

## 1. Transport va autentifikatsiya

> **Qaysi domen.** Provayder kabinetlariga va qaytish manzillariga
> `https://boyterak.nyrosoft.uz` yoziladi. Frontend va API bitta hostda;
> nginx `/api/` yo‘lini backendga proksilaydi. Alohida API subdomeni kerak emas.

| | |
|---|---|
| Protokol | JSON-RPC 2.0 ustidan HTTP/1.1 `POST`, TLS majburiy |
| Endpoint | `POST https://boyterak.nyrosoft.uz/api/v1/payments/payme/` |
| So'rov | `{"method": "...", "params": {...}, "id": <int>}` |
| Javob | `{"result": {...}, "id": <int>}` yoki `{"error": {...}, "id": <int>}` |
| HTTP status | **HAR DOIM 200.** 200 dan farqli status Payme tomonidan `-32400` deb qabul qilinadi |
| Auth | `Authorization: Basic base64("Paycom:" + MERCHANT_KEY)` |

Login qismi doim `Paycom` (env orqali `PAYME_MERCHANT_LOGIN` bilan
o'zgartirilishi mumkin), parol qismi — kassa kaliti.

Muvaffaqiyatsiz auth → **`-32504`** («Недостаточно привилегий»). Bu Payme
песочница'sining birinchi majburiy testi.

Kalit `hmac.compare_digest()` bilan solishtiriladi. `Authorization`
sarlavhasi **logga yozilmaydi**.

### Xato konverti

```json
{
  "error": {
    "code": -31050,
    "message": {"ru": "...", "uz": "...", "en": "..."},
    "data": "payment_id"
  },
  "id": 2032
}
```

`message` — **uch tilda majburiy** (account xatolarida foydalanuvchiga
ko'rsatiladi). `data` — `account` obyektining subfield nomi.

---

## 2. Account maydoni

Payme kassa sozlamalaridagi `account` maydoni nomi **ENV orqali**:

```
PAYME_ACCOUNT_FIELD=payment_id
```

Qiymat — BoyTerakPay `Payment.public_id` (UUID). Sabab: u allaqachon
yagona, indekslangan va taxmin qilib bo'lmaydigan. Telefon raqami yoki
foydalanuvchi ID'si **ishlatilmaydi** — ular sanab chiqishga (enumeration)
imkon berardi.

Ixtiyoriy `PAY-` prefiksi qabul qilinadi va olib tashlanadi.

Account topilmasa yoki formati noto'g'ri bo'lsa → **`-31050`**,
`data = "<PAYME_ACCOUNT_FIELD>"`.

---

## 3. Summa

Payme summani **tiyinda** yuboradi — BoyTerakPay ichki formati bilan bir xil.
Konvertatsiya **yo'q**, faqat qat'iy tenglik tekshiruvi:

```python
if int(params["amount"]) != payment.amount_tiyin:
    raise PaymeError(-31001)   # Неверная сумма
```

---

## 4. Metodlar

### 4.1 CheckPerformTransaction

**So'rov:** `amount` (tiyin), `account` (obyekt).
**Javob:** `{"result": {"allow": true}}`

Tekshiruvlar (shu tartibda):

| Shart | Xato |
|---|---|
| `account` formati noto'g'ri / to'lov topilmadi | `-31050` |
| summa mos emas | `-31001` |
| to'lov allaqachon CONFIRMED / REVERSED / FAILED | `-31051` |
| checkout yoki sessiya muddati tugagan | `-31052` |
| shartnoma/sotuvchi faol emas | `-31050` |

> **HISOB holati ≠ TRANZAKSIYA holati.** Hisob bilan bog'liq har qanday
> muammo `-31099…-31050` oralig'ida bo'lishi SHART. `-31008` faqat
> tranzaksiya holati uchun (`PerformTransaction`, `CancelTransaction`).
> Песочница «Состояние счета "Заблокирован"» testi `CheckPerformTransaction`
> dan `-31008` kelsa uni yiqilish deb belgilaydi.

### 4.2 CreateTransaction

**So'rov:** `id` (Payme tranzaksiya ID, 24 belgi), `time` (ms), `amount`,
`account`.
**Javob:** `{"result": {"create_time": <ms>, "transaction": "<bizning id>", "state": 1}}`

**Idempotent.** Shu `id` bilan tranzaksiya allaqachon bor bo'lsa:

* holati `1` (yaratilgan) → **o'sha** javob qaytariladi, yangi yozuv yaratilmaydi;
* holati `2` yoki manfiy → `-31008`.

Boshqa `id` bilan **o'sha** to'lovga ikkinchi tranzaksiya kelsa → **`-31053`**
(bir to'lovda bir vaqtda bitta faol tranzaksiya).

> Diqqat: bu yerda `-31008` EMAS, `account` oralig'i (`-31050…-31099`)
> qaytariladi. Gap operatsiyada emas, **hisob holatida** — hisobda
> tugallanmagan tranzaksiya bor. Песочница «CreateTransaction с новой
> транзакцией. Состояние счета: "В ожидании оплаты"» testi aynan shuni
> talab qiladi va `-31008` ni rad etadi.

Yaratish `transaction.atomic()` + `select_for_update()` ichida —
konkurent `CreateTransaction` ikkita yozuv hosil qilmaydi.

**Taymaut.** Payme tranzaksiyani yaratilganidan **12 soat**
(43 200 000 ms) keyin bekor qiladi: `state = -1`, `reason = 4`. Biz ham
`CheckTransaction` da shu chegarani hisobga olamiz.

### 4.3 PerformTransaction

**So'rov:** `id`.
**Javob:** `{"result": {"transaction": "...", "perform_time": <ms>, "state": 2}}`

```
atomic + select_for_update:
    tranzaksiya topilmadi                  → -31003
    state == 2 (allaqachon bajarilgan)     → o'sha javobni qaytar (idempotent)
    state != 1                             → -31008
    ─────────────────────────────────────────────────────────
    state ← 2, perform_time ← now
    payments.services.confirm_payment()     ← PAID + FIFO allocation
    audit: PAYME_PAYMENT_PERFORMED
    notifications.notify(dedupe_key=...)
```

Takroriy `PerformTransaction` **ikkinchi marta taqsimlamaydi**: yozuv
allaqachon `state=2` bo'lgani uchun yadroga umuman bormaydi.

### 4.4 CancelTransaction

**So'rov:** `id`, `reason`.
**Javob:** `{"result": {"transaction": "...", "cancel_time": <ms>, "state": -1 | -2}}`

| Joriy holat | Yangi state | Yadro amali |
|---|---|---|
| `1` (yaratilgan, to'lanmagan) | `-1` | `fail_payment()` — hech narsa taqsimlanmagan |
| `2` (bajarilgan) | `-2` | `reverse_payment(reason=...)` — teskari yozuv |

`Payment` **o'chirilmaydi** (F-3). `PaymentAllocation` qatorlari bazada
qoladi, lekin `paid_amounts()` ularni sanamaydi — hisoblanmalar avtomatik
qarzga qaytadi.

`-31007` (Заказ выполнен, bekor qilib bo'lmaydi) qaytarish qoidasi
`PAYME_ALLOW_CANCEL_AFTER_PERFORM=false` bo'lganda ishlaydi. Sukut bo'yicha
`true` — chunki ijara xizmati qaytarilishi mumkin.

Takroriy `CancelTransaction` — o'sha javob, yangi reversal **yo'q**.

### 4.5 CheckTransaction

**So'rov:** `id`.
**Javob:**

```json
{"result": {
  "create_time": 1399114284039,
  "perform_time": 1399114285002,
  "cancel_time": 0,
  "transaction": "5123",
  "state": 2,
  "reason": null
}}
```

Topilmasa → `-31003`. Yozmaydi, faqat o'qiydi. Takroriy so'rov xavfsiz.

### 4.6 GetStatement

**So'rov:** `from` (ms), `to` (ms).
**Javob:** `{"result": {"transactions": [ ... ]}}`

* qidiruv **Payme'dagi yaratilish vaqti** (`params.time`) bo'yicha;
* shart `from <= time <= to` — ikkala chegara ham kiradi;
* saralash — yaratilish vaqti bo'yicha **o'sish** tartibida;
* muvaffaqiyatsiz `CreateTransaction` yozuvlari ro'yxatga **kirmaydi**;
* tranzaksiya yo'q bo'lsa — bo'sh ro'yxat.

Shu sabab `ProviderTransaction.provider_created_ms` maydoni indekslangan.

### 4.7 SetFiscalData

Rasmiy Payme hujjatida metodning o'zi ixtiyoriy, ammo fiskal natijani
kuzatish uchun BoyTerakPay uni amalga oshiradi. `type=PERFORM` va
`type=CANCEL` kelgan cheklar `ProviderTransaction.fiscal_data` ichida
mos ravishda `perform_data` va `cancel_data` sifatida **alohida** saqlanadi;
bir callback ikkinchisini bosmaydi. Metod moliyaviy holatni o'zgartirmaydi.

`CheckPerformTransaction.detail` yuborilsa, item ichidagi `code` (IKPU),
`package_code` va `vat_percent` rasmiy fiskal maydonlardir. Ularning
merchant uchun to'g'ri qiymati koddan aniqlanmaydi. Productionda
`PAYME_IKPU_CODE` va `PAYME_PACKAGE_CODE` tasdiqlanmaguncha Payme fiskal
tayyor deb baholanmaydi va qiymatlar taxminan yaratilmaydi.

---

## 5. Xato kodlari (rasmiy jadval)

### Umumiy

| Kod | Ma'nosi |
|---|---|
| `-32300` | So'rov `POST` emas |
| `-32700` | JSON parse xatosi |
| `-32600` | RPC so'rovda majburiy maydon yo'q yoki tip mos emas |
| `-32601` | Metod topilmadi (`data` da metod nomi) |
| `-32602` | Parametr noto'g'ri (`SetFiscalData` type/body) |
| `-32504` | **Yetarli vakolat yo'q — auth xatosi** |
| `-32400` | Tizim (ichki) xatosi |

### Merchant javoblari

| Kod | Ma'nosi | Qaysi metodlarda |
|---|---|---|
| `-31001` | Noto'g'ri summa | CheckPerform, Create |
| `-31003` | Tranzaksiya topilmadi | Perform, Cancel, Check |
| `-31007` | Buyurtma bajarilgan, bekor qilib bo'lmaydi | Cancel |
| `-31008` | **Tranzaksiya** holati ruxsat bermaydi | Perform, Cancel |
| `-31050…-31099` | **Hisob** bo'yicha xato | CheckPerform, Create |

BoyTerakPay ishlatadigan `account` kodlari:

| Kod | Qachon |
|---|---|
| `-31050` | topilmadi · format noto'g'ri · sotuvchi bloklangan |
| `-31051` | allaqachon to'langan yoki bekor qilingan |
| `-31052` | checkout / QR sessiya muddati tugagan |
| `-31053` | hisobda tugallanmagan tranzaksiya bor (band) |

> Bu tekshiruvlar `_assert_payable()` da — `CheckPerformTransaction` va
> `CreateTransaction` uchun YAGONA manba. Ikki metod bir hisob haqida
> zid javob bera olmaydi: Payme har doim avval CheckPerform chaqiradi,
> shuning uchun u `allow: true` deb, Create esa rad etsa — foydalanuvchi
> «to'lash mumkin» ekranini ko'rib, keyin xatoga urilardi.

---

## 6. Tranzaksiya holatlari va sabablari

| `state` | Ma'nosi |
|---|---|
| `1` | Yaratildi, tasdiqlash kutilmoqda |
| `2` | Muvaffaqiyatli bajarildi |
| `-1` | Bekor qilindi (holat `1` dan) |
| `-2` | Bajarilgandan keyin bekor qilindi (holat `2` dan) |

| `reason` | Ma'nosi |
|---|---|
| `1` | Bir yoki bir nechta oluvchi topilmadi / faol emas |
| `2` | Protsessingda debet operatsiyasi xatosi |
| `3` | Tranzaksiya bajarilish xatosi |
| `4` | **Taymaut bo'yicha bekor qilindi** (12 soat) |
| `5` | Pulni qaytarish |
| `10` | Noma'lum xato |

---

## 7. Checkout URL

Chek **backendda** yasaladi. Frontend base64 yig'maydi.

```
<checkout_base>/base64("m=<MERCHANT_ID>;ac.<ACCOUNT_FIELD>=<payment.public_id>;a=<amount_tiyin>;l=uz;c=<return_url>")
```

Parametrlar (rasmiy):

| Param | Ma'nosi |
|---|---|
| `m` | Kassa (merchant) ID |
| `ac` | `Account` obyekti — `ac.<field>=<value>` |
| `a` | Summa **tiyinda** |
| `l` | Til: `ru` \| `uz` \| `en` |
| `c` | To'lovdan keyingi qaytish URL'i |
| `ct` | Qaytishgacha kutish vaqti (ms) |
| `cr` | ISO valyuta kodi |

Ajratuvchi — **nuqtali vergul** (`;`).

| Muhit | `checkout_base` |
|---|---|
| `PAYME_ENV=test` | `https://test.paycom.uz` |
| `PAYME_ENV=production` | `https://checkout.paycom.uz` |

Return URL: `https://boyterak.nyrosoft.uz/payment/result?payment=<public_id>`
— **status manbai emas**, sahifa statusni backenddan so'raydi.

---

## 8. ENV o'zgaruvchilari

```
PAYME_ENABLED=true
PAYME_ENV=test                 # test | production
PAYME_MERCHANT_ID=             # kassa ID (developer parametrlarida)
PAYME_MERCHANT_KEY=            # kabinet kaliti (production)
PAYME_TEST_KEY=                # песочница kaliti (test)
PAYME_MERCHANT_LOGIN=Paycom    # Basic auth login qismi
PAYME_ACCOUNT_FIELD=payment_id # kassadagi account maydoni nomi
PAYME_CHECKOUT_LANG=uz
```

`PAYME_ENABLED=true` bo'lsa-yu `PAYME_MERCHANT_ID` yoki tegishli kalit
bo'sh bo'lsa — Django system check **`payments.E001`** ni beradi va
production'da jarayon ko'tarilmaydi. Kalit qiymati chiqishga **yozilmaydi**.

---

## 9. Merchant kabinetiga kiritiladigan qiymatlar

| Maydon | Qiymat |
|---|---|
| Endpoint URL | `https://boyterak.nyrosoft.uz/api/v1/payments/payme/` |
| Account maydoni nomi | `payment_id` (yoki `PAYME_ACCOUNT_FIELD` dagi qiymat) |
| Account maydoni turi | matn (string) |
| Hisob turi | **bir martalik** (одноразовый) — har to'lov o'z chekiga ega |
| Return URL | `https://boyterak.nyrosoft.uz/payment/result` |

---

## 10. Sandbox testlari

> **Amaliy qo'llanma:** [payme-sandbox-testing.md](payme-sandbox-testing.md)
> — qaysi maydonga qaysi qiymat, har bir testdan nima kutiladi, xato
> chiqqanda nima qilish. Песочница'ga o'tirishdan oldin o'shani oching.

Песочница: `https://test.paycom.uz`. Kassa yaratilgach ikkita kalit
beriladi: kabinet uchun `key` va песочница uchun `TEST_KEY`.

Ikki majburiy ssenariy:

1. **Tasdiqlanmagan tranzaksiyani yaratish va bekor qilish** — ichiga
   xavfsizlik tekshiruvi kiradi, shuning uchun birinchi bo'lib o'tkaziladi;
2. **Yaratish, tasdiqlash va tasdiqlangan tranzaksiyani bekor qilish.**

Tekshiriladi: noto'g'ri avtorizatsiya (`-32504`), noto'g'ri summa
(`-31001`), mavjud bo'lmagan account (`-31050`), holat ruxsat bermagan
operatsiya (`-31008`), takroriy chaqiruvlar.
