# DailyCharge hayot sikli

## Holatlar

```mermaid
stateDiagram-v2
    [*] --> UNPAID: yaratildi

    UNPAID --> PARTIAL: qisman to'lov
    PARTIAL --> PAID: to'liq to'landi
    UNPAID --> PAID: to'liq to'landi
    PAID --> PARTIAL: to'lov qaytarildi
    PARTIAL --> UNPAID: to'lov qaytarildi

    UNPAID --> EXEMPT: ozod qilindi
    PARTIAL --> EXEMPT: ozod qilindi

    UNPAID --> CANCELLED: bekor qilindi
    PARTIAL --> CANCELLED: bekor qilindi

    PAID --> [*]: yopiq
    EXEMPT --> [*]: qarzga kirmaydi
    CANCELLED --> [*]: yo'q hisoblanadi

    note right of PAID
        UNPAID / PARTIAL / PAID — HOSILA holatlar.
        Ular to'lov taqsimotidan hisoblanadi,
        qo'lda o'rnatilmaydi.
    end note

    note right of CANCELLED
        EXEMPT va CANCELLED — ANIQ biznes qarori.
        Sabab MAJBURIY (DB constraint bilan).
        To'lov kelgani ularni o'zgartirmaydi.
    end note
```

## Holatlar ma'nosi

| Holat | Ma'nosi | Qarzga kiradi | Kim o'rnatadi |
|---|---|---|---|
| `UNPAID` | To'lanmagan | ✅ | tizim (hosila) |
| `PARTIAL` | Qisman to'langan | ✅ | tizim (hosila) |
| `PAID` | To'liq to'langan | ✅ (payable sifatida) | tizim (hosila) |
| `EXEMPT` | To'lash shart emas | ❌ | odam + sabab |
| `CANCELLED` | Xato, yo'q hisoblanadi | ❌ | odam + sabab |

## O'zgarmaslik qoidasi

Yaratilgan hisoblanmaning **summasi hech qachon o'zgartirilmaydi**.

```mermaid
flowchart LR
    A["Xato hisoblanma<br/>50 000"] -->|cancel + sabab| B["CANCELLED<br/>50 000<br/>bazada QOLADI"]
    B -->|yangi yozuv| C["Yangi hisoblanma<br/>40 000<br/>replaces=eski"]

    style B fill:#6b7280,color:#fff
    style C fill:#059669,color:#fff
```

**Nima uchun.** Moliyaviy yozuvni qayta yozish tarixni yo'q qiladi:
«bu summa qachon va nima uchun o'zgardi?» degan savolga javob qolmaydi.
Bekor qilish + yangi yozuv esa butun zanjirni saqlaydi.

Buni majburlaydigan qatlamlar:

* `DailyChargeAdmin` — `has_change_permission = False`;
* `ck_daily_charge_payable_arithmetic` — DB CHECK;
* `ck_daily_charge_cancel_requires_reason` — DB CHECK;
* servis qatlamida summa o'zgartiradigan metod umuman yo'q.

## Yagona indeks nuanslari

```sql
UNIQUE (contract_id, billing_date) WHERE status != 'CANCELLED'
```

`CANCELLED` ataylab chiqarilgan. Aks holda bekor qilingan yozuv o'sha kunni
abadiy band qilib turardi va to'g'rilangan hisoblanma yaratib bo'lmasdi.

Indeks quyidagilarni kafolatlaydi:

* takroriy yugurish dublikat yaratmaydi;
* **bir vaqtda ishlayotgan ikkita jarayon** dublikat yaratmaydi;
* servis mantig'i chetlab o'tilsa ham (xom `INSERT`) dublikat kirmaydi.

## Manba (`source`)

| Qiymat | Qachon |
|---|---|
| `AUTO_DAILY` | Scheduler yaratdi (asosiy yo'l) |
| `ADMIN_MANUAL` | Odam yaratdi — **sabab majburiy** |
| `IMPORT` | Tashqi tizimdan ko'chirildi |

`ADMIN_MANUAL` uchun sabab DB CHECK bilan majburlanadi
(`ck_daily_charge_manual_requires_reason`).

## Tarixiy nusxalar (snapshot)

`DailyCharge` — tarixiy yozuv, shuning uchun u o'z-o'zidan tushunarli
bo'lishi kerak:

| Maydon | Nima uchun nusxalanadi |
|---|---|
| `rate_snapshot_tiyin` | Stavka keyin o'zgarsa, bu yozuv o'zgarmaydi |
| `market_place_code_snapshot` | Savdo joyi kodi o'zgarsa ham chek to'g'ri qoladi |
| `tenant_name_snapshot` | Ijarachi nomi o'zgarsa ham |
| `contract_id` | Qaysi shartnomaga tegishli — qarz merosini oldini oladi |

## Ijarachi almashishi

```mermaid
gantt
    dateFormat YYYY-MM-DD
    title A-024 savdo joyi
    section Ali
    Shartnoma 1 (50 000/kun) :done, 2026-01-01, 2026-08-31
    section Hasan
    Shartnoma 2 (60 000/kun) :active, 2026-09-01, 2026-12-31
```

Har bir hisoblanma **shartnomaga** bog'langan, savdo joyiga emas. Shuning
uchun Alining to'lanmagan kunlari Hasanning qarziga aylanmaydi — ular turli
`contract_id` va turli `tenant_id` ga tegishli.

Bu F-12 invarianti va u test bilan qulflangan
(`test_new_tenant_does_not_inherit_previous_debt`).
