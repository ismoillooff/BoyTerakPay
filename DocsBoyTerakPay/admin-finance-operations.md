# Admin Finance & Operations

Admin SPA — moliyaviy haqiqatni ko‘rsatadigan va faqat nazorat qilinadigan
amallarni ishga tushiradigan operations console. U database editor emas.

## Modullar

| UI | API | Mutatsiya |
|---|---|---|
| Dashboard | `GET /api/v1/admin/dashboard/` | yo‘q |
| Payments | `GET /api/v1/admin/payments/`, `GET /{uuid}/` | permission bilan atomik reversal |
| QR | `GET /api/v1/admin/qr/`, `GET /{uuid}/` | yo‘q; token qaytarilmaydi |
| Cash | `GET /api/v1/admin/cash/`, `GET /{uuid}/` | nizoni confirm/reject |
| Handovers | `GET /api/v1/admin/handovers/`, `GET /{uuid}/` | nizoni confirm/cancel |
| Cashbox | `GET /api/v1/admin/cashbox/`, `GET /{uuid}/` | append-only adjustment |
| Disputes | `GET /api/v1/admin/disputes/` | manba obyektida yechiladi |
| Support | list/detail/action | reply/status/close |
| Collector issues | list/detail/resolve | review/resolve |
| Reconciliation | `GET /api/v1/admin/payments/health/` | read-only |
| Reports | `GET /api/v1/admin/reports/`, `GET /export.csv` | scope-cheklangan eksport |
| Audit | `GET /api/v1/admin/audit/` | append-only/read-only |

Barcha katta ro‘yxatlar server pagination, sana/status/qidiruv filtrlari va
foydalanuvchining market/sector scope’i bilan ishlaydi. Bevosita URL orqali
begona UUID yuborilsa ham scope ichidan topilmagani uchun xavfsiz 404 qaytadi.

## Moliyaviy himoya

- `CONFIRMED` holatini admin qo‘lda o‘rnata olmaydi.
- Reversal faqat `payment.reverse` huquqi, sabab va payment UUID tasdig‘i bilan
  mavjud payment service orqali bajariladi.
- Cash/cash-handover nizolari original yozuvni o‘chirmaydi; qaror auditda qoladi.
- Cashbox “set balance” qilmaydi. Har bir tuzatish signed append-only entry,
  sabab, operator va `(market, idempotency_key)` unique himoyasi bilan yoziladi.
- Pul frontendda float orqali hisoblanmaydi; deterministik so‘m→tiyin parseri
  ishlatiladi. Backend faqat butun tiyin qabul qiladi.
- Provider secretlari, Authorization headerlari va QR token plaintext APIga
  chiqmaydi.

## Rollar

`OWNER` va `SUPER_ADMIN` keng tashkiliy ko‘rish huquqiga ega.
`FINANCE_ADMIN` reversal/adjustment kabi moliyaviy amallarni mavjud permission
orqali bajaradi. `MARKET_ADMIN` o‘z bozoridagi operatsion ishlarni ko‘radi.
`AUDITOR` read-only. `CASHIER`, `COLLECTOR` va `SELLER` asosiy admin console
o‘rniga o‘z Mini App oqimlaridan foydalanadi. Server permission tekshiruvi UI
tugmasini yashirishdan mustaqil ishlaydi.

## Reconciliation va report ta’riflari

Reconciliation stale pending, provider/internal status, duplicate reference,
provider amount, allocation/credit va naqd conservation nomuvofiqliklarini
ko‘rsatadi; avtomatik `Force Paid` yo‘q. Reportlarda billed — billable
`DailyCharge`, collected — aynan shu charge’larga tushgan confirmed allocation,
advance — credit journal, cashbox — signed ledger yig‘indisi.

## Deployment tartibi

Deployment bu o‘zgarish doirasida bajarilmagan. Productionda:

```bash
cd BackendBoyTerakPay
./venv/bin/python manage.py database_backup
./venv/bin/python manage.py migrate --plan
./venv/bin/python manage.py migrate
./venv/bin/python manage.py check --deploy

cd ../FrontBoyTerakPay/admin
npm ci
npm run build
```

Avval backup checksum/integrity va freshness holatini tekshirish shart. Keyin
servislarni mavjud systemd yo‘riqnomasi bo‘yicha reload qilib, faqat read-only
smoke: health, login, payment trace, cashbox va reports bajariladi. Real Click
yoki Payme to‘lovi smoke-test sifatida yuborilmaydi.

