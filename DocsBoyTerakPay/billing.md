# Kunlik hisoblash (Billing)

## Nima uchun shunday qurilgan

Kunlik ijara — tizimdagi yagona **daromad manbai**. Uning eng katta xavfi
xato hisoblash emas, balki **jimgina ishlamay qolish**: scheduler to'xtasa,
hech qanday xato chiqmaydi, hech kim sezmaydi, daromad esa shunchaki yo'qoladi.

Shu sabab bu modul uch qatlamdan iborat:

1. **Yaratish** — `generate_daily_charges` (idempotent);
2. **Jurnal** — har bir yugurish `BillingRun` da qayd etiladi;
3. **Nazorat** — `reconcile_daily_charges` yo'qolgan hisoblanmalarni izlaydi.

Uchinchi qatlamsiz birinchi ikkitasi yetarli emas.

## Modellar

| Model | Vazifasi |
|---|---|
| `DailyCharge` | Bir shartnoma × bir kun ijara hisoblanmasi. **O'zgarmas** |
| `RentalRate` | Shartnoma bo'yicha stavka davri (tarixiy) |
| `BillingPolicy` | Bozor bo'yicha siyosat (hisoblanmaydigan hafta kunlari) |
| `BillingCalendarException` | Muayyan sana: bayram, yopilish, boshqa stavka |
| `ContractBillingPause` | Shartnoma bo'yicha vaqtincha to'xtatish |
| `BillingRun` | Har bir yugurishning natijasi (audit) |

## Stavka qanday tanlanadi

`apps/billing/rates.py` → `get_effective_rate(contract, billing_date)`

```mermaid
flowchart TD
    A[billing_date] --> B{Kalendar istisnosi<br/>ALTERNATE_RATE?}
    B -->|ha| C[Istisno stavkasi]
    B -->|yo'q| D{Shartnomada stavka<br/>jadvali bormi?}
    D -->|yo'q| E[Shartnomaning bazaviy<br/>daily_rate qiymati]
    D -->|ha| F{Nechta davr<br/>bu kunni qoplaydi?}
    F -->|1| G[O'sha davr stavkasi]
    F -->|0| H[RateNotFound XATOSI]
    F -->|2+| I[AmbiguousRate XATOSI]

    style H fill:#dc2626,color:#fff
    style I fill:#dc2626,color:#fff
```

**Eng muhim nuqta.** «Jadval bor, lekin bu kunni qoplamaydi» holati XATO
bo'lib chiqadi, bazaviy stavkaga qaytilmaydi. Sabab: bunday holatda jim
fallback noto'g'ri summali hisoblanma yaratardi, uni esa keyinchalik topish
deyarli imkonsiz. Xato esa darhol ko'rinadi va tuzatiladi.

`RentalContract.daily_rate` ga qaytish **fallback emas** — jadval umuman
bo'lmaganda bu shartnomaning o'z, aniq belgilangan stavkasidir.

## Kun hisoblanadimi

`apps/billing/billing_calendar.py` → `evaluate(contract, day)`

Ketma-ketlik: shartnoma ACTIVE mi → kun oraliqqa kiradimi → hisoblash
to'xtatilganmi → kalendar istisnosi bormi → hafta kuni siyosati.

Sukut xatti-harakat: **har kuni hisoblanadi**. Dam olish kunlari va bayramlar
uchun kengaytirish nuqtalari tayyor, lekin ular yoqilmaguncha natija
o'zgarmaydi.

## Pul

Barcha summalar **butun son, tiyinda** (`1 UZS = 100 tiyin`). Maydon nomida
birlik ataylab ko'rsatilgan: `payable_amount_tiyin`.

`float` ishlatilmaydi. `DecimalField` ham ishlatilmaydi — SQLite'da haqiqiy
`NUMERIC` turi yo'q, shuning uchun DB darajasidagi `CHECK` va taqqoslashlar
ishonchsiz bo'lardi (ADR-0002).

Arifmetika DB darajasida majburlanadi:

```
payable_amount_tiyin = original_amount_tiyin − discount_amount_tiyin
```

## Qarz

Hech qanday o'zgaruvchan `debt` maydoni **yo'q**. Qarz har doim hisoblanadi:

```
qarz = Σ(hisoblanma payable) − Σ(taqsimlangan to'lov) − Σ(qo'llanilgan avans)
```

`CANCELLED` va `EXEMPT` hisoblanmalar hisobga kirmaydi.

`apps/billing/debt.py` → `compute_debt(tenant_id, as_of=...)` quyidagini
qaytaradi:

| Maydon | Ma'nosi |
|---|---|
| `total_payable_tiyin` | Jami hisoblangan |
| `total_paid_tiyin` | Jami to'langan |
| `total_remaining_tiyin` | Qoldiq |
| `today_due_tiyin` | **Bugungi** to'lov |
| `previous_debt_tiyin` | **Oldingi** qarz |
| `total_due_tiyin` | Jami to'lanishi kerak |
| `available_credit_tiyin` | Avans |
| `unpaid_charge_count` | Yopilmagan hisoblanmalar soni |
| `oldest_unpaid_date` | Eng eski to'lanmagan kun |
| `overdue_days` | Kechikish kunlari |

`today_due` va `previous_debt` ataylab ajratilgan — Sotuvchi Mini App aynan
shu uchtasini ko'rsatadi.

### PHASE 8 ulanish nuqtasi

To'lov modeli hali yo'q, lekin qarz xizmati allaqachon «qancha to'langan?»
degan savolga muhtoj. Shu sabab `apps/billing/allocations.py` da **port**
belgilangan:

```python
class AllocationSource(Protocol):
    def paid_amounts(self, charge_ids) -> dict[int, int]: ...
    def available_credit(self, tenant_id) -> int: ...
```

Hozir `NullAllocationSource` ishlatiladi — u «hech narsa to'lanmagan» deydi.
Bu ataylab xato tomonga: qarz **kam emas, ko'p** ko'rsatiladi.

PHASE 8 da faqat sozlama o'zgaradi, qarz kodiga tegilmaydi:

```
BILLING_ALLOCATION_SOURCE=apps.payments.allocations.PaymentAllocationSource
```

## Buyruqlar

```bash
# Bugungi kun
manage.py generate_daily_charges

# Aniq sana (recovery)
manage.py generate_daily_charges --date=2026-08-31

# Backfill (idempotent, maksimal 366 kun)
manage.py generate_daily_charges --from-date=2026-08-01 --to-date=2026-08-31

# Hech narsa yozmasdan tekshirish
manage.py generate_daily_charges --dry-run

# Faqat bitta bozor
manage.py generate_daily_charges --market-id=1

# Nazorat (HECH NARSANI TUZATMAYDI)
manage.py reconcile_daily_charges --date=2026-08-31
manage.py reconcile_daily_charges --from-date=2026-08-01 --to-date=2026-08-31
manage.py reconcile_daily_charges --fail-on-anomaly   # monitoring uchun
```

## API

Barcha ro'yxatlar sahifalanadi (sukut 25, maksimal 200).

| Endpoint | Ruxsat |
|---|---|
| `GET /api/v1/billing/charges/` | `billing.view` |
| `GET /api/v1/billing/charges/today/` | `billing.view` |
| `GET /api/v1/billing/charges/unpaid/` | `billing.view` |
| `GET /api/v1/billing/tenants/{id}/charges/` | `billing.view` |
| `GET /api/v1/billing/market-places/{id}/charges/` | `billing.view` |
| `GET /api/v1/billing/debt/{tenant_id}/` | `billing.view` |
| `GET /api/v1/billing/debtors/` | `billing.view` |
| `GET /api/v1/billing/health/` | `billing.health_view` |
| `POST /api/v1/billing/charges/manual/` | `billing.charge_manual` |
| `POST /api/v1/billing/charges/{id}/cancel/` | `billing.charge_cancel` |
| `POST /api/v1/billing/charges/{id}/exempt/` | `billing.charge_cancel` |

`billing.charge_manual` faqat **FINANCE_ADMIN** va **SUPER_ADMIN** da.
`MARKET_ADMIN` da ataylab yo'q.

Qamrov: har bir so'rov foydalanuvchining sektorlari bilan cheklanadi.
So'rovdagi `market_id` parametri qamrovni **kengaytira olmaydi** — u faqat
allaqachon ruxsat etilgan to'plamni toraytiradi.

## Unumdorlik (o'lchangan)

1000 ta faol shartnoma, SQLite, bitta mashina:

| Amal | Vaqt |
|---|---|
| 1000 ta hisoblanma yaratish | 2.57s (~390/s) |
| `compute_debt()` bitta ijarachi | 0.003s |
| `debtors(limit=100)` | 0.002s |
| `billing_health()` | 0.069s |
| `find_missing_charges()` 1000 shartnoma | 0.545s |

4 ta parallel jarayon bir vaqtda ishga tushirilganda: **1000 ta hisoblanma,
0 ta dublikat**. Bittasi yaratdi, uchtasi «allaqachon mavjud» deb o'tkazdi.
