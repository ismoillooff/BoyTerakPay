# Telegram sozlash qo'llanmasi

> Bu faylda hech qanday real token saqlanmaydi.

## Joriy bot

| | |
|---|---|
| Username | `@BoyterakPayBot` |
| Bot ID | `8874672424` |
| Nomi | Boyterak Pay |
| Rejim | polling (webhook o'rnatilmagan) |

## 1. Token olish

1. Telegramda [@BotFather](https://t.me/BotFather) ni oching
2. `/newbot` → nom va username kiriting
3. BotFather token beradi

Tokenni **faqat** quyidagi joylarga yozing:

```
BackendBoyTerakPay/.env   TELEGRAM_BOT_TOKEN=...
BotBoyTerakPay/.env       TELEGRAM_BOT_TOKEN=...
```

Ikkala fayl `.gitignore` da va `chmod 600`. Tekshirish:

```bash
git check-ignore -v BotBoyTerakPay/.env   # natija chiqsa — himoyalangan
```

## 2. Tokenni almashtirish (rotation)

```
/mybots → botni tanlang → API Token → Revoke current token
```

Keyin ikkala `.env` ni yangilang va xizmatlarni qayta ishga tushiring.
**Kodga tegilmaydi** — token hech qayerda qattiq yozilmagan.

Tokenni almashtirish zarur bo'lgan holatlar: token biror kanalda ochiq
uzatilgan · repozitoriyga tushgan · logda ko'ringan · xodim ketgan.

## 3. Mini App domenini sozlash

Telegram WebApp tugmasi **faqat HTTPS** manzil bilan ishlaydi.

```
/mybots → bot → Bot Settings → Menu Button → Configure menu button
→ URL: https://pay.boyterak.uz
```

Domen tayyor bo'lgach `.env` da:

```
TELEGRAM_MINI_APP_URL=https://pay.boyterak.uz
```

Rol bo'yicha marshrutlar: `/seller`, `/collector`, `/cashier`.

> Bu marshrutlar **xavfsizlik chegarasi emas**. Ular faqat kerakli ekranni
> ochadi; ruxsat backendda `initData` tekshiruvidan keyin aniqlanadi.

## 4. Webhook (PHASE 18)

Polling development uchun yetarli. Productionda webhook afzal:

```bash
curl -X POST "https://api.telegram.org/bot<TOKEN>/setWebhook" \
  -d "url=https://api.boyterak.uz/telegram/webhook/<MAXFIY_YO'L>" \
  -d "secret_token=<TASODIFIY_SIR>"
```

Talablar: HTTPS · maxfiy yo'l yoki `X-Telegram-Bot-Api-Secret-Token`
sarlavhasini tekshirish · faqat kutilgan `update_id` turlari.

## 5. Sinash

```bash
# Bot ishlayaptimi
curl -s "https://api.telegram.org/bot<TOKEN>/getMe"

# Webhook holati
curl -s "https://api.telegram.org/bot<TOKEN>/getWebhookInfo"
```

Oqimni sinash: Telegramda botni oching → `/start` → «📱 Telefon raqamimni
yuborish» → tizim raqamni topib rolga mos panel beradi.

Telefon bazada bo'lishi kerak:

```bash
cd BackendBoyTerakPay
./venv/bin/python manage.py seed_demo --seller-phone="+998XXXXXXXXX"
```

## 6. Xavfsizlik eslatmalari

* Bot tokeni — **server siri**. U frontend bundle'iga hech qachon tushmaydi.
* `initData` faqat serverda tekshiriladi.
* Bot loglarida token `RedactTokenFilter` bilan olib tashlanadi.
* Bot hech qanday biznes qaror qabul qilmaydi — u faqat backendga murojaat
  qiladi.

## 7. Bot 2.0 (inline operatsiyalar)

Rolga asoslangan inline menyu, arxitektura, xavfsizlik modeli, paritet
matritsasi va deploy tartibi: [telegram-bot-2.md](telegram-bot-2.md).
