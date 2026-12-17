# systemd bilan hisoblashni rejalashtirish

## O'rnatish

```bash
cp DocsBoyTerakPay/deploy/systemd/boyterakpay-*.{service,timer} /etc/systemd/system/
systemctl daemon-reload
systemctl enable --now boyterakpay-billing.timer
systemctl enable --now boyterakpay-reconcile.timer
systemctl enable --now boyterakpay-payments-reconcile.timer
systemctl enable --now boyterakpay-backup.timer
systemctl enable --now boyterakpay-notification-worker.service
systemctl enable --now boyterakpay-reminders.timer
```

| Timer | Vaqt | Nima qiladi |
|---|---|---|
| `boyterakpay-billing` | 00:15 | kunlik hisoblanmalarni yaratadi |
| `boyterakpay-reconcile` | 01:00 | hisoblanmalar nazorati |
| `boyterakpay-payments-reconcile` | 01:30 | to'lovlarni provayder bilan solishtiradi (READ-ONLY) |
| `boyterakpay-backup` | 02:10 (+ 0–5 min) | WAL-safe snapshot, integrity, checksum va retention |
| `boyterakpay-reminders` | 09:00 (+ 0–2 min) | idempotent seller/collector/cashier/finance eslatmalari |

`boyterakpay-notification-worker` doimiy xizmat bo'lib, DB outboxni Telegram
Bot API'ga moliyaviy tranzaksiyadan tashqarida yuboradi. 429 `retry_after`,
eksponensial backoff, cheklangan urinish va DEAD holati qo'llanadi. Ishga
tushirishdan oldin `.env` da `NOTIFICATIONS_TELEGRAM_ENABLED=true` va bot
tokeni o'rnatilgan bo'lishi shart; token logga chiqarilmaydi.

`boyterakpay-payments-reconcile` scheduled unitda `--no-audit` ishlatadi:
DBga yozmaydi, natija journald'da qoladi. Jiddiy nomuvofiqlik topsa xizmat
**FAILED** bo'ladi — monitoring aynan shuni kuzatadi. Buyruq hech qanday
moliyaviy yozuvni o'zgartirmaydi; tuzatish alohida amal orqali
(`manage.py apply_payment_correction`, sabab + audit majburiy).

## Tekshirish

```bash
systemctl list-timers 'boyterakpay-*'      # keyingi yugurish qachon
systemctl status boyterakpay-billing       # oxirgi natija
systemctl status boyterakpay-notification-worker
journalctl -u boyterakpay-billing -n 50    # loglar
journalctl -u boyterakpay-billing --since today
```

Qo'lda ishga tushirish:

```bash
systemctl start boyterakpay-billing
```

## Dublikat jarayondan himoya — uch qatlam

1. **`Type=oneshot`** — systemd bir xil xizmatning ikkinchi nusxasini
   ishga tushirmaydi; oldingisi tugamaguncha yangisi navbatda turadi.

2. **Maslahat qulfi** (`services.RunLock`, DatabaseCache) — boshqa yo'ldan
   (qo'lda `manage.py`) ishga tushirilgan jarayon behuda ish qilmasligi
   uchun. Qulf `--no-lock` bilan chetlab o'tiladi.

3. **DB yagona indeksi** (`uq_daily_charge_contract_date_active`) —
   **yagona haqiqiy kafolat**. Yuqoridagi ikkisi optimizatsiya; dublikatning
   mumkin emasligini faqat indeks ta'minlaydi.

> 4 ta parallel jarayon bilan sinalgan: 1000 ta hisoblanma, 0 ta dublikat.

## Qayta urinish strategiyasi

| Sozlama | Qiymat | Nima uchun |
|---|---|---|
| `Restart=on-failure` | | vaqtinchalik nosozlik tufayli kun tashlanmasin |
| `RestartSec=120` | 2 daqiqa | baza bandligi o'tishiga vaqt |
| `StartLimitBurst=3` | 3 urinish | doimiy xatoda cheksiz aylanmasin |
| `TimeoutStartSec=600` | 10 daqiqa | osilgan jurnal ertangi yugurishni bloklamasin |
| `Persistent=true` (timer) | | server o'chgan bo'lsa, o'tkazib yuborilgan yugurish darhol bajariladi |

Buyruq **idempotent** bo'lgani uchun har qanday qayta urinish xavfsiz.

## Nima uchun Celery emas

Redis ishlatilmaydi (ADR-0004), Celery esa broker talab qiladi. Bu yerdagi
vazifalar navbat semantikasiga muhtoj emas — ular **jadval bo'yicha**
ishlaydi. systemd timer bu ish uchun soddaroq va ishonchliroq: qayta ishga
tushirishdan omon qoladi, `Persistent=true` o'tkazib yuborilgan yugurishni
tiklaydi va loglar journald da markazlashgan.

## Monitoring

`boyterakpay-reconcile` xizmati anomaliya topilsa **FAILED** holatga o'tadi.
Monitoring shuni kuzatsa yetarli:

```bash
systemctl is-failed boyterakpay-reconcile
```

Yoki API orqali: `GET /api/v1/billing/health/` → `healthy: false`.

Notification navbati: `GET /api/v1/admin/operations/notification-health/`.
`dead > 0`, `stuck_processing > 0` yoki `oldest_pending_age_seconds` threshold'dan
katta bo'lsa operator tekshirishi kerak. Xabar yetkazishdagi nosozlik moliyaviy
amalni bekor qilmaydi.
