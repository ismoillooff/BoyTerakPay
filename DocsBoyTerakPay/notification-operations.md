# Notification va reminder operatsiyalari

## Arxitektura

Moliyaviy servis Telegram API'ga bevosita chiqmaydi. U faqat idempotent
`Notification` outbox qatorini yaratadi. `boyterakpay-notification-worker`
alohida jarayonda backenddagi `User.telegram_user_id` manziliga yuboradi.
Frontend yuborgan chat ID hech qachon ishlatilmaydi.

Holatlar: `PENDING → PROCESSING → SENT`; vaqtinchalik xatoda `RETRYING`,
cheklangan urinish tugasa `DEAD`, Telegram ulanmagan user uchun `SKIPPED`.
Worker uzilib qolgan `PROCESSING` qatorlarni configurable timeoutdan keyin
qayta navbatga oladi. 429 javobidagi `retry_after` eksponensial backoff bilan
birga hurmat qilinadi. Token, chat ID va xabar matni logga yozilmaydi.
24 soatdan eski, avval yuborilmagan backlog default bo'yicha `SKIPPED`
qilinadi; bu deploydan keyin tarixiy xabarlar bo'ronini oldini oladi.

## Operatsiya

```bash
systemctl status boyterakpay-notification-worker
journalctl -u boyterakpay-notification-worker --since today
DJANGO_SETTINGS_MODULE=config.settings.prod ./venv/bin/python \
  manage.py deliver_notifications --once
DJANGO_SETTINGS_MODULE=config.settings.prod ./venv/bin/python \
  manage.py run_reminders
```

Admin health: `GET /api/v1/admin/operations/notification-health/`.
U faqat aggregate `pending`, `processing`, `sent_today`, `failed_today`,
`dead`, `stuck_processing` va oldest age qiymatlarini qaytaradi.

## Incident

- Telegram outage/5xx/network: moliyaviy ishlov davom etadi; `RETRYING`
  navbati va oldest age kuzatiladi.
- 429: worker provider bergan kutish muddatidan oldin qayta urinmaydi.
- Worker stopped: xizmatni tekshirib restart qiling; stuck qatorlar avtomatik
  qayta olinadi.
- DEAD > 0: sabab kodini tekshiring, account/config muammosini tuzating.
  Moliyaviy yozuvni o'zgartirmang va yangi Notification yaratib dublikat
  qilmang; operator uchun boshqariladigan requeue amali alohida audit bilan
  bajarilishi kerak.
- Katta queue: worker instance'larini ko'paytirishdan oldin SQLite writer
  bosimini tekshiring. Bir worker odatiy yuk uchun xavfsiz default.

Kunlik reminder timeri 09:00 Asia/Tashkent da ishlaydi. Kalitlar recipient,
reminder turi va biznes sanasidan tuzilgan, shu sabab timer yoki command qayta
ishlasa bir xil oynada dublikat biznes xabari yaratilmaydi.
