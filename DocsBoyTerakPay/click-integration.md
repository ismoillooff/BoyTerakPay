# Click integratsiyasi (SHOP API)

Manba: **Click rasmiy hujjati** — `docs.click.uz/shop-api/requests`,
`docs.click.uz/shop-api/errors`, `docs.click.uz/click-button`
(2026-09-15 holatiga qayta tekshirilgan).

---

## 1. Transport

> **Qaysi domen.** Click whitelist uchun callbacklar alohida
> `https://click.nyrosoft.uz` hostida. Bu vhost faqat `prepare` va `complete`
> yo‘llarini backendga uzatadi; boshqa URL’lar 404 qaytaradi. Foydalanuvchi
> qaytish sahifasi `https://boyterak.nyrosoft.uz/payment/result` da qoladi.

| | |
|---|---|
| So'rov | `POST`, `Content-Type: application/x-www-form-urlencoded` |
| Tana | `form-data` (urlencoded) |
| Javob | `application/json` |
| Bosqichlar | **Prepare** (`action=0`) → **Complete** (`action=1`) |

| Bosqich | Endpoint |
|---|---|
| Prepare | `POST https://click.nyrosoft.uz/api/v1/payments/click/prepare/` |
| Complete | `POST https://click.nyrosoft.uz/api/v1/payments/click/complete/` |

Ikkalasi ham sotuvchi autentifikatsiyasidan **mustaqil** (so'rov Click
serveridan keladi), lekin `sign_string` tekshiruvi **majburiy**.
CSRF istisnosi faqat shu ikki view'ga beriladi.

### Whitelist qiymatlari

| Maydon | Qiymat |
|---|---|
| Callback domen | `click.nyrosoft.uz` |
| Origin IPv4 | `188.245.121.141` |
| DNS rejimi | `DNS only` |
| Ruxsat etilgan yo‘llar | faqat `prepare/` va `complete/` |

`click.nyrosoft.uz` ildizi, Payme yo‘li va boshqa API marshrutlari nginx
darajasida `404` qaytaradi. Asosiy `boyterak.nyrosoft.uz` hostidagi Click
callback yo‘llari ham yopilgan — whitelistni chetlab o‘tuvchi ikkinchi URL yo‘q.

---

## 2. Imzo (`sign_string`)

Rasmiy formulalar — **aynan shu tartibda**, hech qanday ajratuvchisiz:

```
Prepare:
  md5(click_trans_id + service_id + SECRET_KEY + merchant_trans_id
      + amount + action + sign_time)

Complete:
  md5(click_trans_id + service_id + SECRET_KEY + merchant_trans_id
      + merchant_prepare_id + amount + action + sign_time)
```

Muhim tafsilotlar:

* `SECRET_KEY` — ulanishda beriladigan yagona satr, **faqat backendda**;
* konkatenatsiya **xom satrlar** ustida — kelgan qiymatlar qayta
  formatlanmaydi (`amount` `"50000.00"` bo'lib kelsa, imzoga aynan
  `50000.00` kiradi, `50000` emas);
* `sign_time` formati `YYYY-MM-DD HH:mm:ss`, u ham xom holda ishlatiladi;
* taqqoslash **`hmac.compare_digest()`** bilan — doimiy vaqtli;
* imzo noto'g'ri bo'lsa → `error = -1` (`SIGN CHECK FAILED!`) va
  **moliyaviy holat o'zgarmaydi**.

`sign_string` va `SECRET_KEY` **logga yozilmaydi**.

---

## 3. Prepare (`action = 0`)

### So'rov parametrlari

| # | Parametr | Tip | Izoh |
|---|---|---|---|
| 1 | `click_trans_id` | bigint | Click tizimidagi tranzaksiya raqami |
| 2 | `service_id` | int | Servis ID |
| 3 | `click_paydoc_id` | bigint | Click tizimidagi to'lov raqami |
| 4 | `merchant_trans_id` | varchar | Buyurtma ID / litsevoy hisob / login |
| 5 | `amount` | float | To'lov summasi (**so'mda**) |
| 6 | `action` | int | Prepare uchun `0` |
| 7 | `error` | int | Holat kodi, `0` — muvaffaqiyat |
| 8 | `error_note` | varchar | Holat tavsifi |
| 9 | `sign_time` | varchar | `YYYY-MM-DD HH:mm:ss` |
| 10 | `sign_string` | varchar | MD5 (yuqoridagi formula) |

### Javob parametrlari

| # | Parametr | Tip |
|---|---|---|
| 1 | `click_trans_id` | bigint |
| 2 | `merchant_trans_id` | varchar |
| 3 | `merchant_prepare_id` | int |
| 4 | `error` | int |
| 5 | `error_note` | varchar |

### Tekshiruvlar tartibi

```
1. sign_string                        noto'g'ri → -1
2. service_id == CLICK_SERVICE_ID     mos emas  → -8
3. action == 0                        mos emas  → -3
4. merchant_trans_id → Payment        topilmadi → -5
5. amount                             mos emas  → -2
6. so'rovdagi error < 0               → to'lovni bekor qil, -9 qaytar
7. Payment allaqachon CONFIRMED       → -4
8. Payment REVERSED / FAILED          → -9
9. sessiya muddati tugagan            → -5
```

Muvaffaqiyat: `ProviderTransaction` yaratiladi
(`provider=CLICK`, `provider_event_id=click_trans_id`, `state=0`),
`merchant_prepare_id` sifatida uning `id` si qaytariladi.

**Takroriy Prepare** — `UNIQUE(provider, provider_event_id)` ishlaydi,
yangi yozuv yaratilmaydi va **o'sha** `merchant_prepare_id` qaytariladi.

---

## 4. Complete (`action = 1`)

### So'rov parametrlari

| # | Parametr | Tip | Izoh |
|---|---|---|---|
| 1 | `click_trans_id` | bigint | |
| 2 | `service_id` | int | |
| 3 | `click_paydoc_id` | bigint | |
| 4 | `merchant_trans_id` | varchar | |
| 5 | `merchant_prepare_id` | int | **Prepare bosqichida olingan** |
| 6 | `amount` | float | so'mda |
| 7 | `action` | int | Complete uchun `1` |
| 8 | `error` | int | |
| 9 | `error_note` | varchar | |
| 10 | `sign_time` | varchar | |
| 11 | `sign_string` | varchar | MD5 (Complete formulasi) |

### Javob parametrlari

| # | Parametr | Tip |
|---|---|---|
| 1 | `click_trans_id` | bigint |
| 2 | `merchant_trans_id` | varchar |
| 3 | `merchant_confirm_id` | int |
| 4 | `error` | int |
| 5 | `error_note` | varchar |

### Tekshiruvlar tartibi

```
1. sign_string                                   noto'g'ri → -1
2. service_id                                    mos emas  → -8
3. action == 1                                   mos emas  → -3
4. merchant_prepare_id → ProviderTransaction     topilmadi → -6
5. tranzaksiya shu merchant_trans_id ga tegishli  emas     → -6
6. click_trans_id mos                            emas      → -6
7. amount                                        mos emas  → -2
8. so'rovdagi error < 0    → reverse/fail qil, -9 qaytar
9. Payment allaqachon CONFIRMED                  → -4  (Already paid)
10. Payment REVERSED                             → -9  (Transaction cancelled)
```

Muvaffaqiyat — **bitta atomik tranzaksiya ichida**:

```
atomic + select_for_update:
    ProviderTransaction.state ← 1, performed_at ← now
    payments.services.confirm_payment()   ← PAID + FIFO allocation
    qr_payments: sessiya PAID
    audit: CLICK_COMPLETED
    notifications.notify(dedupe_key=...)
```

**Takroriy Complete** → `-4` (`Already paid`). Rasmiy hujjat aynan shuni
talab qiladi: «javob xato bo'lishi mumkin emas, faqat oldin tasdiqlangan
(`-4`) yoki oldin bekor qilingan (`-9`) hollardan tashqari».

**Prepare'siz Complete** → `-6` (`Transaction does not exist`).

---

## 5. Summa

Click summani **so'mda** (`float`, `N.NN`) yuboradi. Ichki format — tiyin.

```python
# adapter ichida, faqat Decimal
reported = Decimal(raw_amount)                 # "50000.00"
tiyin = int((reported * 100).to_integral_value(ROUND_HALF_UP))
if tiyin != payment.amount_tiyin:
    return error(-2)                           # Incorrect parameter amount
```

```
ichki:  5 000 000 tiyin
Click:  50000.00 so'm
```

`float` **hech qachon** ishlatilmaydi. Konvertatsiya faqat
`providers/click.py` ichida.

---

## 6. Xato kodlari (rasmiy jadval)

### Click tizimi qaytaradigan

| `error` | Izoh |
|---|---|
| `0` | Muvaffaqiyat |
| `< 0` | Merchant to'lovni bekor qilishi va **`-9`** qaytarishi shart |

### Merchant tizimi qaytaradigan

| `error` | `error_note` | Ma'nosi |
|---|---|---|
| `0` | `Success` | Muvaffaqiyatli |
| `-1` | `SIGN CHECK FAILED!` | Imzo tekshiruvi xatosi |
| `-2` | `Incorrect parameter amount` | Noto'g'ri summa |
| `-3` | `Action not found` | So'ralgan amal topilmadi |
| `-4` | `Already paid` | Tranzaksiya oldin tasdiqlangan |
| `-5` | `User does not exist` | Foydalanuvchi / buyurtma topilmadi |
| `-6` | `Transaction does not exist` | Tranzaksiya topilmadi |
| `-7` | `Failed to update user` | Foydalanuvchi ma'lumotini yangilab bo'lmadi |
| `-8` | `Error in request from click` | Click so'rovida xato |
| `-9` | `Transaction cancelled` | Tranzaksiya oldin bekor qilingan |

Xato javobida ham HTTP status **200** va JSON tana qaytariladi.

---

## 7. Checkout URL

Rasmiy manzil (havola bilan o'tish varianti):

```
https://my.click.uz/services/pay/
    ?service_id={service_id}
    &merchant_id={merchant_id}
    &amount={amount}
    &transaction_param={transaction_param}
    &return_url={return_url}
    &card_type={card_type}
```

| Parametr | Majburiy | Izoh |
|---|---|---|
| `merchant_id` | ha | Yetkazib beruvchi ID |
| `service_id` | ha | Servis ID |
| `transaction_param` | ha | SHOP API'dagi `merchant_trans_id` ga **mos** |
| `amount` | ha | `N.NN` formatida (so'm) |
| `merchant_user_id` | yo'q | |
| `return_url` | yo'q | To'lovdan keyin qaytish |
| `card_type` | yo'q | `uzcard` \| `humo` |

`transaction_param` = `Payment.public_id`.
`return_url` = `https://boyterak.nyrosoft.uz/payment/result?payment=<public_id>`.

URL **backendda** yasaladi. Frontend `CLICK_SECRET_KEY` ni ham,
undan hosil bo'lgan imzoni ham **olmaydi**.

---

## 8. ENV o'zgaruvchilari

```
CLICK_ENABLED=true
CLICK_ENV=test                 # test | production
CLICK_SERVICE_ID=
CLICK_MERCHANT_ID=
CLICK_SECRET_KEY=              # SHOP API imzo kaliti — FAQAT backendda
CLICK_MERCHANT_USER_ID=        # ixtiyoriy
```

`CLICK_ENABLED=true` bo'lsa-yu majburiy qiymatlardan biri bo'sh bo'lsa —
Django system check **`payments.E002`**. Kalit qiymati chiqishga
**yozilmaydi**.

Rasmiy SHOP API hujjatida checkout uchun alohida sandbox host berilmagan:
checkout har ikki operatsion markerda `https://my.click.uz/services/pay/`,
callback protokoli esa Prepare/Complete bo'lib qoladi. Shu sabab `CLICK_ENV`
URL almashtirgich emas, lekin deployment drift markeri. Noma'lum qiymat
`payments.E004`, production settingsda `test` esa `payments.E005` bilan
startupni to'xtatadi. Amaldagi production konfiguratsiya:
`CLICK_ENV=production` (credential qiymatlari hujjatga kiritilmaydi).

---

## 9. Merchant kabinetiga kiritiladigan qiymatlar

| Maydon | Qiymat |
|---|---|
| Prepare URL | `https://click.nyrosoft.uz/api/v1/payments/click/prepare/` |
| Complete URL | `https://click.nyrosoft.uz/api/v1/payments/click/complete/` |
| Return URL | `https://boyterak.nyrosoft.uz/payment/result` |

---

## 10. Bekor qilish

Muvaffaqiyatli `Complete` dan keyin xizmat ko'rsatib bo'lmasa, rasmiy
hujjat quyidagini talab qiladi: `Complete` ga **muvaffaqiyatli** javob
berish va **alohida** bekor qilish so'rovini yuborish (CLICK MERCHANT API,
`payment/reversal` metodi).

Ya'ni Complete javobini xatoga aylantirib bekor qilishga urinish
**noto'g'ri**. BoyTerakPay'da bu holat `reverse_payment()` orqali
ichkarida bajariladi va `payment/reversal` chaqiruvi qo'lda
(reconciliation hisoboti bo'yicha) amalga oshiriladi.
