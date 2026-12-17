# Ma'lumotlar modeli (ERD)

`✅` — PHASE 1–3 da qurilgan va migratsiya qilingan
`⏳` — keyingi fazada quriladi (shakli shu yerda qat'iylashtirilgan)

PHASE 8–11 da moliyaviy yadro va naqd zanjiri qurildi. Amaldagi sxemada
quyidagi qo'shimchalar bor: `Payment.market` va `business_date` (hisobot
uchun), `Payment.idempotency_key` (ikki marta bosishdan himoya),
`CashHandover.payment_count_snapshot` (ko'rsatish uchun nusxa),
`MarketPlace.collection_order` (pattachi marshruti) va pattachining
operatsion modellari: `CollectorIssue`, `CollectionVisit`,
`CollectorDayClose`.

## Identity va tuzilma ✅

```mermaid
erDiagram
    ORGANIZATION ||--o{ MARKET : "ega"
    MARKET       ||--o{ SECTOR : "bo'linadi"
    SECTOR       ||--o{ MARKET_PLACE : "saqlaydi"
    MARKET       ||--o{ TENANT : "ro'yxatga oladi"

    USER ||--o{ ROLE_ASSIGNMENT : "vakolat oladi"
    USER ||--o{ TENANT : "biznes shaxsi"
    USER ||--o{ TELEGRAM_LINK_EVENT : "bog'lanish tarixi"
    USER ||--o{ COLLECTOR_ASSIGNMENT : "pattachi sifatida"

    ROLE_ASSIGNMENT }o--o| ORGANIZATION : "qamrov"
    ROLE_ASSIGNMENT }o--o| MARKET : "qamrov"
    ROLE_ASSIGNMENT }o--o| SECTOR : "qamrov"
    COLLECTOR_ASSIGNMENT }o--|| SECTOR : "hudud"

    TENANT       ||--o{ RENTAL_CONTRACT : "shartnoma"
    MARKET_PLACE ||--o{ RENTAL_CONTRACT : "shartnoma"

    USER {
        bigint   id PK
        uuid     public_id UK
        string   full_name
        string   phone_normalized UK "E.164"
        string   status "INVITED|ACTIVE|SUSPENDED|TERMINATED"
        bigint   telegram_user_id UK "nullable"
        string   telegram_link_status "UNLINKED|LINKED|REVOKED"
        datetime telegram_linked_at
    }
    ROLE_ASSIGNMENT {
        bigint   id PK
        bigint   user_id FK
        string   role
        string   status "ACTIVE|REVOKED"
        datetime valid_from
        datetime valid_to
    }
    RENTAL_CONTRACT {
        bigint  id PK
        bigint  tenant_id FK
        bigint  market_place_id FK
        bigint  daily_rate "TIYIN"
        date    start_date
        date    end_date "nullable"
        string  status "ACTIVE|ENDED|CANCELLED"
    }
```

**Eng muhim ajratish.** `USER` ≠ `TENANT` ≠ `MARKET_PLACE`.
`RENTAL_CONTRACT` — ular orasidagi **vaqtga bog'langan** yagona ko'prik.
Shu sabab «A-024» savdo joyi egasi almashganda yangi shartnoma ochiladi va
eski qarz yangi ijarachiga o'tmaydi.

## Moliyaviy yadro ✅

```mermaid
erDiagram
    RENTAL_CONTRACT ||--o{ DAILY_CHARGE : "har kuni hisoblaydi"
    DAILY_CHARGE    ||--o{ PAYMENT_ALLOCATION : "yopiladi"
    PAYMENT         ||--o{ PAYMENT_ALLOCATION : "taqsimlanadi"
    TENANT          ||--o{ CREDIT_ENTRY : "avans jurnali"
    PAYMENT         ||--o| PROVIDER_TRANSACTION : "online bo'lsa"
    PAYMENT         ||--o| CASH_DECLARATION : "naqd bo'lsa"
    PAYMENT_SESSION ||--o| PAYMENT : "QR orqali"

    DAILY_CHARGE {
        bigint id PK
        bigint contract_id FK
        date   billing_date
        bigint rate_snapshot "TIYIN — o'zgarmas nusxa"
        bigint payable_amount "TIYIN"
    }
    PAYMENT {
        bigint id PK
        uuid   public_id UK
        bigint tenant_id FK
        bigint amount "TIYIN"
        string method "ONLINE|CASH"
        string status "PENDING|CONFIRMED|REVERSED|FAILED"
    }
    PAYMENT_ALLOCATION {
        bigint id PK
        bigint payment_id FK
        bigint daily_charge_id FK
        bigint amount "TIYIN"
    }
    PROVIDER_TRANSACTION {
        bigint id PK
        string provider "CLICK|PAYME|MOCK"
        string provider_event_id UK "idempotentlik kaliti"
        string status
    }
```

**Nega `rate_snapshot`.** Kunlik stavka kelajakda o'zgarsa, o'tgan kunlarning
hisoblanmasi **o'zgarmasligi** kerak. Shu sabab stavka hisoblanma yaratilgan
paytda nusxalanadi va shartnomadan qayta o'qilmaydi.

## Naqd zanjiri ✅

```mermaid
erDiagram
    CASH_DECLARATION ||--o| PAYMENT : "tasdiqlangach"
    USER             ||--o{ CASH_DECLARATION : "pattachi tasdiqlaydi"
    USER             ||--o{ CASH_HANDOVER : "pattachi topshiradi"
    CASH_HANDOVER    ||--o{ CASHBOX_ENTRY : "kassaga tushadi"

    CASH_DECLARATION {
        bigint id PK
        bigint tenant_id FK
        bigint collector_id FK
        bigint amount "TIYIN"
        string status "WAITING|CONFIRMED|REJECTED|DISPUTED"
    }
    CASH_HANDOVER {
        bigint id PK
        bigint collector_id FK
        bigint cashier_id FK
        bigint amount "TIYIN"
        string status "PENDING|CONFIRMED|REJECTED"
    }
    CASHBOX_ENTRY {
        bigint id PK
        string entry_type "HANDOVER|DEPOSIT|ADJUSTMENT|REVERSAL"
        bigint amount "TIYIN — belgili"
    }
```

**Pattachi qo'lidagi naqd** hech qanday o'zgaruvchan maydonda saqlanmaydi.
U doim hisoblanadi:

```
qo'ldagi naqd = Σ(tasdiqlangan qabul) − Σ(tasdiqlangan topshiriq)
```

## Ko'ndalang kesim ✅

```mermaid
erDiagram
    AUDIT_LOG {
        bigint   id PK
        datetime created_at
        string   action
        string   outcome "SUCCESS|FAILURE"
        bigint   actor_user_id "FK EMAS — ataylab"
        string   actor_label "yozuv paytidagi nusxa"
        bigint   telegram_user_id
        string   entity_type
        string   entity_id
        json     before
        json     after
        string   request_id
    }
```

`AUDIT_LOG` **append-only**: `save()` mavjud yozuvda va `delete()` umuman
`RuntimeError` ko'taradi. Foreign key ataylab yo'q — jurnal hech qanday
yozuvni o'chirishga to'sqinlik qilmasligi va bog'langan obyekt keyin
o'zgarganda ham hodisa paytidagi haqiqatni saqlashi kerak.
