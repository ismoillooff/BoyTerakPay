# Oqim diagrammalari

## 1. Sotuvchi ro'yxatga olinishi (admin tomonidan)

Ochiq ro'yxatdan o'tish **yo'q**. Hisobni faqat vakolatli operator yaratadi.

```mermaid
sequenceDiagram
    autonumber
    actor Admin
    participant UI as Admin SPA
    participant API as Backend
    participant DB as SQLite

    Admin->>UI: F.I.SH, telefon, bozor, sektor,<br/>savdo joyi, stavka, pattachi
    UI->>API: POST /admin/sellers/
    API->>API: normalize_phone() → E.164
    API->>DB: BEGIN IMMEDIATE
    API->>DB: User(status=INVITED, telegram=UNLINKED)
    API->>DB: Tenant(user, market)
    API->>DB: RentalContract(daily_rate, start_date)
    API->>DB: RoleAssignment(role=SELLER)
    API->>DB: AuditLog(USER_CREATED)
    API->>DB: COMMIT
    API-->>UI: 201 {public_id}
    Note over UI,Admin: Hisob yaratildi, lekin hali Telegramga ulanmagan.
```

Pattachi uchun ham xuddi shu oqim — farqi: `RoleAssignment(role=COLLECTOR,
sector=…)` va `CollectorAssignment(sector=…)`.

---

## 2. `/start` — bog'lanmagan foydalanuvchi (asosiy identity oqimi)

```mermaid
sequenceDiagram
    autonumber
    actor U as Foydalanuvchi
    participant TG as Telegram
    participant BOT as Bot (aiogram)
    participant API as Backend
    participant DB as SQLite

    U->>TG: /start
    TG->>BOT: Update
    BOT->>API: POST /internal/bot/start/<br/>{telegram_user_id}
    API->>DB: AuditLog(BOT_START)
    API->>DB: telegram_user_id bo'yicha qidirish
    DB-->>API: topilmadi
    API-->>BOT: {state: NEED_CONTACT}
    BOT-->>U: Xush kelibsiz + ReplyKeyboard<br/>[📱 request_contact=True]

    U->>TG: kontakt ulashadi
    TG->>BOT: message.contact
    BOT->>BOT: contact.user_id == from_user.id ?
    alt mos kelmadi
        BOT-->>U: «Faqat o'zingizning raqamingiz»
    else mos keldi
        BOT->>API: POST /internal/bot/link-contact/
        API->>API: 1. kontakt egaligini QAYTA tekshirish
        API->>API: 2. normalize_phone()
        API->>DB: AuditLog(CONTACT_RECEIVED, telefon niqoblangan)

        API->>DB: BEGIN IMMEDIATE
        API->>DB: phone_normalized bo'yicha qidirish

        alt topilmadi
            API->>DB: AuditLog(PHONE_NOT_FOUND)
            API-->>BOT: {state: PHONE_NOT_FOUND}
            BOT-->>U: «Administrator bilan bog'laning»<br/>(hisob YARATILMAYDI)
        else SUSPENDED / TERMINATED
            API->>DB: AuditLog(ACCESS_DENIED_SUSPENDED)
            API-->>BOT: {state: BLOCKED}
            BOT-->>U: «Akkaunt faol emas»
        else boshqa Telegramga ulangan
            API->>DB: AuditLog(ACCOUNT_REBIND_ATTEMPT)
            API-->>BOT: {state: REBIND_BLOCKED}
            BOT-->>U: «Administratorga murojaat qiling»<br/>(AVTOMATIK ko'chirilmaydi)
        else topildi va ruxsat bor
            API->>DB: telegram_user_id biriktirish<br/>INVITED → ACTIVE
            API->>DB: TelegramLinkEvent(LINKED)
            API->>DB: AuditLog(TELEGRAM_LINKED)
            API->>DB: rolni BAZADAN hisoblash
            API->>DB: AuditLog(ROLE_RESOLVED)
            API->>DB: COMMIT
            API-->>BOT: {state: LINKED, panels:[…]}
            BOT-->>U: ReplyKeyboardRemove
            BOT-->>U: Inline [WebApp tugmasi]
        end
    end
```

**Bu oqimdan olib tashlab bo'lmaydigan qadamlar:** kontakt egaligini
tekshirish · normalizatsiya · faqat mavjud registrdan qidirish · holat
darvozasi · avtomatik rebind taqiqi · audit · klaviaturani olib tashlash.

---

## 3. `/start` — allaqachon bog'langan foydalanuvchi

```mermaid
sequenceDiagram
    autonumber
    actor U as Foydalanuvchi
    participant BOT as Bot
    participant API as Backend

    U->>BOT: /start
    BOT->>API: POST /internal/bot/start/
    API->>API: telegram_user_id → User
    API->>API: holat darvozasi
    API->>API: rolni QAYTA hisoblash (kesh yo'q)
    alt rol bekor qilingan
        API-->>BOT: {state: NO_ROLE}
        BOT-->>U: «Vazifa biriktirilmagan»
    else bir nechta rol
        API-->>BOT: {panels: [seller, collector]}
        BOT-->>U: [🏪 Sotuvchi] [💼 Pattachi]
    end
    Note over BOT,U: Telefon QAYTA so'ralmaydi.
```

---

## 4. Mini App autentifikatsiyasi

```mermaid
sequenceDiagram
    autonumber
    participant MA as Mini App
    participant TG as Telegram SDK
    participant API as Backend
    participant DB as SQLite

    MA->>TG: WebApp.initData
    MA->>API: POST /auth/telegram/miniapp/ {init_data}

    API->>API: secret = HMAC(key="WebAppData", bot_token)
    API->>API: hash = HMAC(secret, data_check_string)
    alt imzo mos emas
        API-->>MA: 401 init_data_invalid
    end
    API->>API: auth_date yoshi ≤ 300s ?
    API->>API: cache.add(hash) — replay himoyasi
    alt allaqachon ishlatilgan
        API-->>MA: 401 «sessiya ishlatilgan»
    end

    API->>DB: verified user.id → User
    API->>API: holat darvozasi
    API->>DB: rolni BAZADAN hisoblash
    alt faol rol yo'q
        API->>DB: AuditLog(MINI_APP_AUTH_FAILED)
        API-->>MA: 403
    else
        API->>DB: AuditLog(MINI_APP_AUTH_OK)
        API-->>MA: {access_token (aud=miniapp), panels, …}
    end
```

Mijoz yuborgan `telegram_user_id`, `tenant_id`, `role` **hech qachon**
qabul qilinmaydi — faqat imzosi tasdiqlangan `initData` ichidagi `user.id`.

---

## 5. Rol bekor qilinganidan keyingi eski tugma

```mermaid
sequenceDiagram
    autonumber
    actor Admin
    actor C as Pattachi
    participant API as Backend

    Admin->>API: COLLECTOR rolini bekor qilish
    API->>API: RoleAssignment.status = REVOKED

    Note over C: Botdagi ESKI xabar hali ham tugmani ko'rsatadi
    C->>API: eski tugma orqali Mini App → GET /collector/…
    API->>API: token yaroqli, LEKIN rol bazadan qayta o'qiladi
    API-->>C: 403 permission_denied
    Note over API: Tugma mavjudligi vakolat EMAS.
```

---

## 6. QR to'lov ⏳

```mermaid
sequenceDiagram
    autonumber
    actor C as Pattachi
    actor S as Sotuvchi
    participant API as Backend
    participant P as Provayder

    C->>API: savdo joyini qidirish (A-024)
    API-->>C: bugungi 50 000 + qarz 100 000 = 150 000
    C->>API: POST /qr/sessions/ {market_place, amount}
    API->>API: token = secrets.token_urlsafe(32)
    API->>API: DBda faqat token_hash saqlanadi
    API-->>C: opaque URL (summa/ID QR ichida YO'Q)

    S->>API: QR skanerlash → GET /qr/{token}
    API->>API: hash bo'yicha qidirish, muddat, status, qamrov
    API-->>S: A-024 · Ali · 50 000 so'm · [CLICK] [PAYME]

    S->>API: POST /payments/intent {session_token, provider}
    API->>P: create_payment(amount — SERVERDAN)
    P-->>S: to'lov sahifasi / deep-link
    S->>P: to'laydi
    P->>API: webhook (yagona tasdiqlash manbai)
    API->>API: provider_event_id UNIQUE → idempotent
    API->>API: Payment=CONFIRMED, FIFO taqsimlash
    API-->>S: PAID
```

Brauzer redirect'i **hech qachon** to'lovni tasdiqlamaydi.

---

## 7. Naqd to'lov va kassaga topshirish ⏳

```mermaid
sequenceDiagram
    autonumber
    actor S as Sotuvchi
    actor C as Pattachi
    actor K as Kassir
    participant API as Backend

    S->>API: «NAQD BERDIM» 50 000
    API->>API: CashDeclaration = WAITING_COLLECTOR_CONFIRMATION
    API-->>C: bildirishnoma [QABUL QILDIM] [OLMADIM]

    alt qabul qildi
        C->>API: CONFIRMED
        API->>API: Payment(CASH, CONFIRMED) + FIFO taqsimlash
        Note over API: pattachi qoldig'i +50 000 (hisoblanadi)
    else olmadim
        C->>API: DISPUTED
        API-->>API: Admin nizolar markazi (tarix O'CHIRILMAYDI)
    end

    C->>API: kassaga topshirish 50 000
    API->>API: CashHandover = PENDING
    K->>API: [QABUL QILDIM]
    API->>API: CONFIRMED → CashboxEntry(+50 000)
    Note over API: pattachi qoldig'i 0 ga qaytadi
```
