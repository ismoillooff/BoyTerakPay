# Hisoblashni tiklash (recovery)

## Eng katta xavf

Scheduler **jimgina** ishlamay qolishi. Xato chiqmaydi, log bo'sh, hech kim
sezmaydi — daromad esa yo'qoladi. Shu sabab tiklash jarayoni «xato bo'lganda»
emas, **muntazam** ishlaydi.

## 1. Tekshirish: hammasi joyidami?

```bash
manage.py reconcile_daily_charges --date=2026-08-31
```

Yoki API orqali:

```
GET /api/v1/billing/health/
```

```json
{
  "today_expected_contracts": 120,
  "today_generated_charges": 118,
  "missing_charges_count": 2,
  "healthy": false,
  "last_successful_run": {"billing_date": "2026-08-30", "charges_created": 120}
}
```

`healthy: false` va `missing_charges_count > 0` — aralashuv kerak.

## 2. Yo'qolgan kunni tiklash

```bash
manage.py generate_daily_charges --date=2026-08-31
```

Idempotent — mavjud hisoblanmalarga tegilmaydi, faqat yetishmayotgani
yaratiladi.

## 3. Bir necha kun tushib qolgan bo'lsa

Avval **nima bo'lishini ko'ring**:

```bash
manage.py generate_daily_charges \
  --from-date=2026-08-25 --to-date=2026-08-31 --dry-run
```

Natija to'g'ri bo'lsa, `--dry-run` ni olib tashlang.

Backfill ham idempotent: har kun uchun mavjud hisoblanma bo'lsa o'tkazib
yuboriladi. Maksimal oraliq — 366 kun.

## 4. Anomaliya turlari va nima qilish kerak

| Anomaliya | Ma'nosi | Harakat |
|---|---|---|
| **Yo'qolgan hisoblanma** | Faol shartnoma bor, hisoblanma yo'q | `generate_daily_charges --date=…` |
| **Dublikat** | Bir shartnoma+kun uchun 2+ amaldagi yozuv | **Qo'lda tekshiring.** DB indeksi buni bloklaydi, ya'ni indeksdan oldingi ma'lumot yoki qo'lda aralashuv |
| **Noto'g'ri summa** | `payable ≠ original − discount` | **Qo'lda tekshiring.** DB CHECK buni bloklaydi |
| **Sababsiz holat** | CANCELLED, lekin sabab yo'q | **Qo'lda tekshiring.** DB CHECK buni bloklaydi |

Oxirgi uchtasi normal ishlayotgan tizimda **paydo bo'lmasligi kerak**. Ular
chiqsa — bu ma'lumot bazasiga tashqaridan aralashuv belgisi.

## 5. Nima uchun avtomatik tuzatilmaydi

`reconcile_daily_charges` hech narsani tuzatmaydi. Bu ataylab.

Yo'qolgan hisoblanmaning sababi turlicha bo'lishi mumkin:

* scheduler ishlamagan → hisoblanma yaratish **kerak**;
* shartnoma noto'g'ri kiritilgan (sana xato) → hisoblanma yaratish **kerak emas**, shartnomani tuzatish kerak;
* bozor yopilgan, lekin kalendar istisnosi kiritilmagan → istisno qo'shish kerak.

Uchala holatda ham «yetishmayotganini yaratish» to'g'ri javob emas. Shuning
uchun buyruq faqat hisobot beradi va tavsiya ko'rsatadi; qaror odamniki.

## 6. Xato hisoblanmani tuzatish

Summa **o'zgartirilmaydi**. Ketma-ketlik:

```bash
# 1. Bekor qilish (sabab majburiy)
POST /api/v1/billing/charges/{public_id}/cancel/
     {"reason": "Stavka noto'g'ri kiritilgan"}

# 2. To'g'ri summa bilan yangisini yaratish
POST /api/v1/billing/charges/manual/
     {"contract_public_id": "...", "billing_date": "2026-08-31",
      "amount_tiyin": 4000000, "reason": "To'g'rilangan stavka",
      "replaces_public_id": "..."}
```

Ikkala yozuv ham bazada qoladi va `replaces` orqali bog'lanadi.

## 7. Zaxira nusxa

SQLite fayli uchun ishlaydigan jarayonni to'xtatmasdan:

```bash
sqlite3 db.sqlite3 "VACUUM INTO '/backup/boyterakpay-$(date +%F).sqlite3'"
```

`VACUUM INTO` — WAL rejimida xavfsiz, chunki u izchil nusxa oladi.
Oddiy `cp` **ishlatilmasin**: WAL fayli bilan birga ko'chirilmasa, nusxa
buzilgan bo'lishi mumkin.

## 8. Kundalik nazorat ro'yxati

| Tekshiruv | Qanday |
|---|---|
| Kecha hisoblash ishladimi? | `GET /billing/health/` → `last_successful_run` |
| Bugun hamma hisoblanma yaratildimi? | `missing_charges_count == 0` |
| Xatolar bormi? | `generation_errors == 0` |
| Anomaliya bormi? | `reconcile_daily_charges --fail-on-anomaly` |
