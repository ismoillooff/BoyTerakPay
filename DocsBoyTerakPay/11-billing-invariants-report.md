# Moliyaviy billing invariantlari — himoya hisoboti

Har bir invariant uchun **qaysi qatlam** uni majburlashi ko'rsatilgan.

Belgilar: **DB** = ma'lumotlar bazasi constraint'i · **S** = servis qatlami ·
**T** = avtomatik test

Eng muhim ustun — **DB**. Servis mantig'ini chetlab o'tish mumkin (xom SQL,
migratsiya skripti, admin paneli), bazani esa yo'q.

| # | Invariant | DB | S | T | Qayerda |
|---|---|:--:|:--:|:--:|---|
| **B-1** | Bir shartnoma + kun uchun bitta amaldagi hisoblanma | ✅ | ✅ | ✅ | `uq_daily_charge_contract_date_active` (partial unique, CANCELLED chiqarilgan) |
| **B-2** | `payable = original − discount` | ✅ | ✅ | ✅ | `ck_daily_charge_payable_arithmetic` |
| **B-3** | Summalar manfiy emas | ✅ | ✅ | ✅ | `ck_daily_charge_amounts_non_negative` |
| **B-4** | Chegirma asosiy summadan oshmaydi | ✅ | ✅ | ✅ | `ck_daily_charge_discount_within_original` |
| **B-5** | Stavka snapshot'i musbat | ✅ | ✅ | ✅ | `ck_daily_charge_rate_positive` |
| **B-6** | Bekor qilingan yozuvda sabab va vaqt majburiy | ✅ | ✅ | ✅ | `ck_daily_charge_cancel_requires_reason` |
| **B-7** | Qo'lda hisoblanmada sabab majburiy | ✅ | ✅ | ✅ | `ck_daily_charge_manual_requires_reason` |
| **B-8** | Shartnoma stavkasi musbat | ✅ | ✅ | ✅ | `ck_contract_rate_positive` (PHASE 3) |
| **B-9** | Stavka davri musbat | ✅ | ✅ | ✅ | `ck_rental_rate_positive` |
| **B-10** | Bir shartnomada bitta ochiq stavka davri | ✅ | ✅ | ✅ | `uq_rental_rate_single_open_period` |
| **B-11** | Stavka davrlari kesishmaydi | ⚠️ qisman | ✅ | ✅ | `rates.assert_no_overlap()` + `AmbiguousRate` |
| **B-12** | Stavka o'zgarishi o'tmish hisoblanmasiga ta'sir qilmaydi | — | ✅ | ✅ | `rate_snapshot_tiyin` nusxasi |
| **B-13** | Hisoblanma summasi hech qachon qayta yozilmaydi | — | ✅ | ✅ | servisda o'zgartiruvchi metod YO'Q; admin `has_change_permission=False` |
| **B-14** | Tasdiqlangan yozuv o'chirilmaydi | ✅ | ✅ | ✅ | `on_delete=PROTECT`; admin `has_delete_permission=False` |
| **B-15** | Qarz o'zgaruvchan maydonda saqlanmaydi | ✅ | ✅ | ✅ | `debt` maydoni umuman **mavjud emas**; `debt.compute_debt()` |
| **B-16** | CANCELLED va EXEMPT qarzga kirmaydi | — | ✅ | ✅ | `DailyChargeStatus.counts_toward_debt()` |
| **B-17** | Holat to'lovdan hosil qilinadi | — | ✅ | ✅ | `services.recalculate_status()` |
| **B-18** | EXEMPT/CANCELLED to'lov bilan o'zgarmaydi | — | ✅ | ✅ | `recalculate_status()` erta qaytish |
| **B-19** | Yaratish idempotent (takroriy yugurish) | ✅ | ✅ | ✅ | B-1 indeksi + `IntegrityError` ushlanishi |
| **B-20** | Parallel jarayonlar dublikat yaratmaydi | ✅ | ⚠️ maslahat | ✅ | B-1 indeksi (yagona kafolat) + `RunLock` |
| **B-21** | Stavka topilmasa jim fallback yo'q | — | ✅ | ✅ | `RateNotFound` / `AmbiguousRate` / `InvalidRate` |
| **B-22** | Qarz ijarachiga bog'langan, savdo joyiga emas | ✅ | ✅ | ✅ | `DailyCharge.contract_id` FK |
| **B-23** | `billing_date` bozor mintaqasida | — | ✅ | ✅ | `core.dates.business_today()` |
| **B-24** | Pul faqat butun son, tiyinda | ✅ | ✅ | ✅ | `MoneyField(BigInteger)`; `float` va `Decimal` saqlanmaydi |
| **B-25** | Qisman muvaffaqiyatsizlik boshqa yozuvlarni buzmaydi | — | ✅ | ✅ | har bir hisoblanma o'z `atomic` blokida |
| **B-26** | Har bir moliyaviy amal auditga tushadi | — | ✅ | ✅ | `apps/audit/services.record()` |
| **B-27** | Har bir yugurish jurnalga tushadi | ✅ | ✅ | ✅ | `BillingRun` modeli |
| **B-28** | Dry-run bazani o'zgartirmaydi | — | ✅ | ✅ | `BillingRun` ham yaratilmaydi |
| **B-29** | Qamrov URL parametri bilan kengaymaydi | — | ✅ | ✅ | `billing/scoping.py` |
| **B-30** | Rol bekor qilinsa eski token darhol kuchsiz | — | ✅ | ✅ | `core/authentication.py` har so'rovda qayta hisoblaydi |

## Qisman himoyalangan ikkita nuqta

**B-11 · Stavka davrlari kesishuvi.** SQLite'da `EXCLUDE` constraint yo'q,
shuning uchun to'liq oraliq kesishuvini DB darajasida bloklab bo'lmaydi.
Mavjud himoya:

* DB: `uq_rental_rate_single_open_period` + `uq_rental_rate_contract_from`
  (eng keng tarqalgan ikki holatni bloklaydi);
* Servis: `assert_no_overlap()` → `IMMEDIATE` tranzaksiya ichida tekshiradi,
  ya'ni tekshiruv bilan yozuv orasiga boshqa jarayon kira olmaydi;
* O'qishda: `resolve_rate()` ikkita mos davr topsa `AmbiguousRate` ko'taradi —
  ya'ni kesishuv baribir hisoblanmaga aylanmaydi, xato bo'lib chiqadi.

PostgreSQL'ga o'tilsa bu `EXCLUDE USING gist (contract_id WITH =, daterange
WITH &&)` bilan to'liq DB darajasiga ko'chiriladi.

**B-20 · Parallel jarayon.** `RunLock` faqat **maslahat** xarakterida —
u behuda ishni kamaytiradi, dublikatni bloklamaydi. Yagona kafolat B-1
indeksi. Bu 4 ta parallel jarayon bilan sinalgan: 1000 hisoblanma, 0 dublikat.

## Qamrov jadvali

| Qatlam | Invariantlar soni |
|---|---|
| DB constraint bilan | 14 |
| Servis qatlami bilan | 29 |
| Avtomatik test bilan | **30 / 30** |

Har bir invariant kamida bitta test bilan qulflangan.
