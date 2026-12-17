# Productionda xavfsiz smoke test — «Naqd berdim» oqimi

Maqsad: jonli tizimda **«Naqd berdim → pattachiga Telegram xabar →
ILOVADA KO'RISH / BEKOR QILISH / TASDIQLASH»** oqimini ko'z bilan tekshirish,
**haqiqiy bozor sotuvchilarining qarziga tegmasdan**.

---

## Nima uchun oddiy sotuvchi bilan sinash mumkin emas

«TASDIQLASH» bosilganda tizim o'z ishini to'g'ri qiladi — va aynan shuning
uchun xavfli:

- `Payment(CASH, CONFIRMED)` yaratiladi;
- FIFO bo'yicha eng eski ochiq kunlar yopiladi → sotuvchining **haqiqiy qarzi
  kamayadi**;
- sotuvchi Telegram'da «Naqd to'lovingiz tasdiqlandi» xabarini **oladi**;
- pattachining qo'lidagi naqd oshadi va u kassaga topshirilishi kutiladi.

«BEKOR QILISH» esa `DISPUTED` e'lon yaratadi — u **admin hal qilmaguncha**
nizolar navbatida turadi va sotuvchiga «pattachi pulni olmaganini bildirdi»
xabari ketadi.

---

## Izolyatsiya qanday ta'minlangan

Test ma'lumotlari **butunlay alohida tashkilotda** (`Organization`) yashaydi,
alohida bozorda emas. Sabab: admin hisobotlarining qamrovi rol biriktirmasidan
chiqadi (`apps/reports/scope.py::_full_market_ids`) — tashkilot darajasidagi
grant **faqat o'sha tashkilotning** bozorlarini beradi. Ya'ni real tashkilotga
biriktirilgan admin test hisoblanma, to'lov va qarzini hisobotlarida
**umuman ko'rmaydi**. Alohida bozor bunday kafolat bermaydi.

Bu xususiyat test bilan qotirilgan:
`apps/markets/tests/test_smoke_test_fixtures.py::test_test_data_stays_out_of_the_real_organization_scope`.

> Tekshirildi (2026-09-23): productionda **qamrovi belgilanmagan (global) admin
> roli yo'q**, ya'ni izolyatsiya to'liq ishlaydi. `--status` bunday rollar
> paydo bo'lsa ogohlantiradi.

Yaratiladigan obyektlar (hammasi `SMOKE_TEST` belgisi bilan):

| Obyekt | Qiymat |
|---|---|
| Organization | `SMOKE_TEST ORG` (slug `smoke-test`) |
| Market | `SMOKE_TEST MARKET` (kod `ZZSMOKE`) |
| Sector | `SMOKE_TEST SEKTOR` (kod `ZZ`) |
| MarketPlace | `TEST-001` |
| Seller | `SMOKE_TEST SELLER` |
| Collector | `SMOKE_TEST COLLECTOR` |
| Kunlik ijara | **1 000 so'm** (standart) |

---

## Himoyalar

Buyruq `smoke-test` tashkiloti **tashqarisidagi** biror obyektni yaratmaydi va
o'zgartirmaydi. Bundan tashqari:

1. Berilgan telefon allaqachon **haqiqiy** ijarachi yoki xodimga tegishli
   bo'lsa — ish **rad etiladi** («HAQIQIY tizim hisobi»). Haqiqiy sotuvchini
   test hisobiga aylantirib yuborish mumkin emas.
2. Berilgan Telegram id boshqa hisobda band bo'lsa — rad etiladi.
3. `TEST-001` da begona amaldagi shartnoma bo'lsa — rad etiladi.
4. `--create` **idempotent**: qayta ishga tushirish dublikat yaratmaydi.
5. Hech narsa **o'chirilmaydi** (F-3): `--teardown` shartnomani yopadi, pul
   yozuvlari esa auditda qoladi va reversal — admin qaroriga havola qilinadi.

---

## 1-qadam — holatni tekshirish

```bash
cd /root/MiniAppTelegram/BoyTerakProect/BoyTerakPay/BackendBoyTerakPay
DJANGO_SETTINGS_MODULE=config.settings.prod ./venv/bin/python manage.py smoke_test_fixtures --status
```

## 2-qadam — test ma'lumotlarini yaratish

Sizdan **ikkita telefon raqami** kerak — **siz boshqaradigan** Telegram
hisoblari (haqiqiy bozor sotuvchisi/pattachisi BO'LMASIN):

```bash
DJANGO_SETTINGS_MODULE=config.settings.prod ./venv/bin/python manage.py smoke_test_fixtures \
  --create \
  --seller-phone    +998XXXXXXXXX \
  --collector-phone +998YYYYYYYYY \
  --daily-rate 1000
```

Telegram id'larini bilsangiz darhol ulash mumkin (`--seller-telegram N
--collector-telegram N`). Bilmasangiz — bo'sh qoldiring: ikkala hisob botga
`/start` yuborib, kontaktini ulashadi va o'zi ulanadi (odatdagi yo'l).

## 3-qadam — bugungi hisoblanmani FAQAT test bozori uchun yaratish

Kunlik billing timer'i har kuni 19:15 UTC da ishlaydi, ya'ni bugungi yugurish
test bozori yaratilishidan **oldin** o'tgan. Shuning uchun qo'lda:

```bash
DJANGO_SETTINGS_MODULE=config.settings.prod ./venv/bin/python manage.py smoke_test_fixtures --generate-charge
```

Buyruq bozorni **o'zi** smoke-test tashkilotidan topadi, avval quruq yugurish
qiladi, keyin yozadi va natijani ko'rsatadi (`Hisoblanma: UNPAID · 1 000 so'm`).

> Nima uchun `generate_daily_charges --market-id NN` emas: raqamni xato tersa
> **haqiqiy bozorga** hisoblanma yaratiladi. `--generate-charge` da bozorni
> ko'rsatish imkoni yo'q, ya'ni xato bozorni tanlab bo'lmaydi. Bu test bilan
> qotirilgan: `test_generate_charge_only_touches_the_test_market`.

> Shartnoma sanasi `business_today()` bo'yicha qo'yiladi (Asia/Tashkent).
> UTC bo'yicha kech soatlarda ertangi sana ko'rinishi normal — hisoblanma ham
> shu biznes kuniga yaratiladi va sotuvchining «Bugungi to'lov» summasi
> shunga mos keladi.

## 4-qadam — jurnallarni kuzatishni yoqish

Uchta oynada (yoki bittasida birlashtirib):

```bash
journalctl -u boyterakpay-api -f
journalctl -u boyterakpay-notification-worker -f
journalctl -u boyterakpay-bot -f

# yoki uchalasi birga:
journalctl -u boyterakpay-api -u boyterakpay-notification-worker -u boyterakpay-bot -f
```

### Nima ko'rinishi kerak

| Qadam | Jurnalda |
|---|---|
| Sotuvchi «Naqd berdim» bosdi | `api`: `POST /api/v1/seller/cash-declarations/ 201` |
| Xabar navbatga tushdi | `api`: `cash_declared` / audit yozuvi |
| Telegram'ga yuborildi | `notification-worker`: yetkazib berish yozuvi (token/matn **hech qachon** jurnalga tushmaydi) |
| Pattachi tugmani bosdi | `bot`: callback qabul qilindi |
| TASDIQLASH | `api`: `POST /collector/cash-confirmations/<id>/confirm/ 200` + `cash_confirmed` |
| BEKOR QILISH | `api`: `POST .../reject/ 200` + `cash_disputed` |

## 5-qadam — oqimni bajarish

**Sotuvchi (test hisob, Telegram):**
1. Botga `/start` → «Sotuvchi kabineti».
2. «Naqd berdim» → summa: **bugungi to'lov (1 000 so'm)** → tasdiqlash.
3. Ekranda «TO'LOV sifatida tasdiqlanmadi — pattachi tasdig'i kutilmoqda»
   chiqishi kerak. Qarz **o'zgarmasligi** kerak.
4. Mini App'da ham tekshirish mumkin: tugma «So'rov yuborildi» ga o'tadi va
   bosilganda yuborilgan so'rovlar ro'yxati ochiladi.

**Pattachi (test hisob, Telegram):** xabar keladi —

```
📱 ILOVADA KO'RISH
❌ BEKOR QILISH        ✅ TASDIQLASH
```

- **TASDIQLASH** → «Ha, tasdiqlayman» → e'lon `COLLECTOR_CONFIRMED`,
  1 000 so'm to'lov yaratiladi, test sotuvchining qarzi 1 000 so'mga kamayadi.
- **BEKOR QILISH** → sabab tanlanadi → «Ha, bekor qilish» → e'lon `DISPUTED`,
  **to'lov yaratilmaydi**, qarz o'zgarmaydi.

Ikkinchi oqimni sinash uchun 5-qadamni qaytaring (`additional` belgisi bilan
yangi so'rov yuboriladi).

## 6-qadam — natijani tekshirish

```bash
DJANGO_SETTINGS_MODULE=config.settings.prod ./venv/bin/python manage.py smoke_test_fixtures --status
```

Chiqishda e'lonlar holati va to'lovlar ko'rinadi.

## 7-qadam — TOZALASH (majburiy)

```bash
DJANGO_SETTINGS_MODULE=config.settings.prod ./venv/bin/python manage.py smoke_test_fixtures --teardown
```

Bu:
- shartnomani yopadi (`ENDED`) → **keyingi kunlik hisoblanmalar to'xtaydi**;
- kutilayotgan e'lonlarni bekor qiladi (pattachi navbatida osilib qolmasin);
- pattachi biriktirmasini bekor qiladi;
- **tasdiqlangan test to'lovlari ro'yxatini chiqaradi** — ularni o'chirmaydi.

Agar TASDIQLASH oqimini sinagan bo'lsangiz, to'lovni admin panelda bekor
qilish mumkin (majburiy emas — test tashkilotining qarzi real hisobotlarga
kirmaydi):

`/payments/<public_id>` → «Reversal qilish» (sabab + to'lov ID sini kiritish).

> `payment.reverse` ruxsati **faqat OWNER va FINANCE_ADMIN** da bor —
> SUPER_ADMIN da ataylab yo'q (vazifalar ajratilishi).

Nizoli e'lonni yopish: `/cash/<public_id>` → «Nizoni hal qilish» → REJECT
(`cash.dispute_resolve`: OWNER, SUPER_ADMIN, MARKET_ADMIN, FINANCE_ADMIN).

---

## Eslatmalar

- `--teardown` dan keyin qayta sinash kerak bo'lsa, `--create` ni yana ishga
  tushiring — u yopilgan shartnoma o'rniga yangisini yaratadi.
- Test tashkilotini **o'chirmaslik** tavsiya etiladi: audit va moliyaviy
  yozuvlar append-only; yopilgan holatda u hech narsaga xalaqit bermaydi.
- Buyruqning o'zi 14 ta test bilan qoplangan (parametrlar bilan 15 ta holat):
  `apps/markets/tests/test_smoke_test_fixtures.py`. Shu jumladan harfli
  shablon raqam (`+998XXXXXXXXX`) `--create` darajasida rad etilishi:
  `test_template_phone_with_letters_is_refused`.
