# Ochiq savollar

Bular ishni to'xtatmaydi — har biri uchun ishonchli sukut qiymati qabul
qilingan. Lekin javob kelganda qaror o'zgarishi mumkin.

## Bloklovchi (productionga chiqishdan oldin javob kerak)

**S-1 · Mini App uchun domen.** Telegram WebApp tugmasi faqat **HTTPS**
manzil bilan ishlaydi. Hozir `TELEGRAM_MINI_APP_URL=http://localhost:3120`,
shuning uchun bot tugma o'rniga «manzil sozlanmagan» izohini ko'rsatadi —
bu ataylab, chunki noto'g'ri manzil bilan Telegram butun xabarni rad etadi.

*Kerak:* domen (masalan `pay.boyterak.uz`) + nginx + Let's Encrypt.

**S-2 · Click / Payme merchant ma'lumotlari.** Ular bo'lmaguncha PHASE 12
`MockPaymentProvider` bilan quriladi. Mock hech qachon «production tayyor»
deb ko'rsatilmaydi.

**S-3 · Bot tokenini rotatsiya qilish.** Joriy token suhbat matnida ochiq
uzatilgan. Productionga chiqishdan oldin BotFather `/revoke`.

## Biznes qoidalari (sukut qiymat bilan davom etilmoqda)

| # | Savol | Qabul qilingan sukut |
|---|---|---|
| S-4 | Dam olish kunlari ijara hisoblanadimi? | **Ha, har kuni.** Bayramlar uchun chegirma mexanizmi `discount_amount` orqali |
| S-5 | Sotuvchi kelmagan kun uchun to'laydimi? | **Ha** — shartnoma amalda bo'lsa hisoblanadi |
| S-6 | Ortiqcha to'lov qaytariladimi? | **Yo'q** — avans jurnaliga tushadi, keyingi kunlarga qo'llaniladi |
| S-7 | Qarz uchun jarima/foiz bormi? | **Yo'q** — model bunga tayyor, lekin yoqilmagan |
| S-8 | Sotuvchi qaysi pattachiga naqd berishi mumkin? | **Sektoriga biriktirilgan har qanday pattachi** |
| S-9 | Nizoni kim hal qiladi? | `MARKET_ADMIN` yoki `FINANCE_ADMIN` |
| S-10 | Pattachi qo'lidagi naqd limiti bormi? | **Yo'q** — ogohlantirish chegarasi PHASE 16 da sozlanadi |
| S-11 | Bir sotuvchi bir nechta savdo joyiga ega bo'la oladimi? | **Ha** — model qo'llaydi, UI birinchisini asosiy qiladi |
| S-12 | Ijara stavkasi savdo joyiga qarab farq qiladimi? | **Ha** — stavka shartnomada, savdo joyida emas |

## Texnik

| # | Savol | Sukut |
|---|---|---|
| S-13 | Bot polling yoki webhook? | **Polling** (dev). Webhook PHASE 18 da, domen bo'lgach |
| S-14 | SQLite zaxirasi qanchalik tez-tez? | Kuniga bir marta `VACUUM INTO` (PHASE 18) |
| S-15 | Admin panel alohida domendami? | Tavsiya: **ha** (masalan `admin.boyterak.uz`) — cookie va CORS chegarasi toza bo'ladi |
| S-16 | Nechta bozor kutilmoqda? | Model ko'p bozorga tayyor. **10+ bozor** bo'lsa PostgreSQL'ga o'tish ko'rib chiqilsin (ADR-0003) |
