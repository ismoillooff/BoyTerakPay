# Test strategiyasi

## Qatlamlar

| Qatlam | Nima tekshiriladi | Vosita |
|---|---|---|
| Birlik | `core` yordamchilari (pul, telefon, initData) | pytest |
| Servis | biznes qoidalari — HTTPsiz, to'g'ridan-to'g'ri servis chaqiruvi | pytest + django_db |
| API | ruxsat, xato konverti, throttling | DRF `APIClient` |
| Oqim | uchdan-uchgacha stsenariylar | pytest |

Testlar HTTP orqali emas, **servis qatlami** orqali yoziladi: biznes qoidasi
u yerda yashaydi, view esa yupqa.

## Hozirgi qamrov

```
core/tests/test_money.py                 pul arifmetikasi, yaxlitlash
core/tests/test_phone.py                 normalizatsiya, niqoblash
core/tests/test_telegram_init_data.py    imzo, muddat, replay, buzilgan user
apps/users/tests/test_bot_start_flow.py  /start va bog'lanishning 23 ta holati
```

Ishga tushirish:

```bash
cd BackendBoyTerakPay && ./venv/bin/python -m pytest -q
```

## Telegram bo'yicha majburiy testlar

| Holat | Holat |
|---|---|
| `/start` — noma'lum foydalanuvchi | ✅ |
| `/start` — bog'langan sotuvchi / pattachi | ✅ |
| to'g'ri kontakt qabul qilinadi | ✅ |
| **begona kontakt rad etiladi** | ✅ |
| `contact.user_id` yo'q — rad etiladi | ✅ |
| telefon normalizatsiyasi (4 xil format) | ✅ |
| noma'lum telefon — hisob yaratilmaydi | ✅ |
| SUSPENDED / TERMINATED hisob | ✅ |
| **rebind himoyasi** | ✅ |
| Telegram ID boshqada band | ✅ |
| ko'p rolli foydalanuvchi | ✅ |
| **rol bekor qilingandan keyin panel yo'qoladi** | ✅ |
| shartnomasiz sotuvchi | ✅ |
| admin unlink → telefon qayta so'raladi | ✅ |
| `initData` yaroqli / buzilgan / eskirgan / takroriy | ✅ |

## Moliya bo'yicha rejalashtirilgan testlar ⏳

kunlik hisoblanma idempotentligi · qisman to'lov · FIFO taqsimlash ·
ortiqcha to'lov va avans · takroriy webhook · naqd tasdig'i va nizo ·
pattachi qoldig'i · ikki marta topshirish · reversal · parallel to'lov ·
QR muddati va qayta ishlatish · sessiya buzib ko'rish

## Uchdan-uchgacha stsenariylar ⏳

1. **Online:** admin sotuvchi yaratadi → bot → kontakt → Mini App →
   online to'lov → webhook → `PAID` → admin ko'radi.
2. **QR:** pattachi QR yaratadi → sotuvchi skanerlaydi → to'lov → webhook →
   `PAID` → audit izi.
3. **Naqd:** «naqd berdim» → pattachi tasdiqlaydi → qoldiq +50 000 →
   kassaga topshirish → kassir tasdiqlaydi → qoldiq 0, kassa +50 000.
