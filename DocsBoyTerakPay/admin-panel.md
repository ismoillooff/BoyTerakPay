# Admin paneli

## Ikkita admin — farqi muhim

| | Django admin | Admin SPA |
|---|---|---|
| Manzil | `/django-admin/` | `/panel/` |
| Kirish | Django sessiyasi (`is_staff`) | parol → JWT (`aud=admin`) |
| Qamrov | **hamma narsani ko'radi** | **rol bo'yicha cheklangan** |
| Uchun | texnik xizmat, ma'lumot tuzatish | kundalik operatsion ish |

Django admin qoladi — u xom ma'lumot bilan ishlash uchun qulay. Lekin
kundalik ish SPA'da bajarilishi kerak, chunki u RBAC ni hurmat qiladi:
`MARKET_ADMIN` faqat o'z bozorini ko'radi.

## Kirish

Login identifikatori — **telefon raqami** (`USERNAME_FIELD = phone_normalized`).
Har qanday formatda kiritilishi mumkin, backend uni normalizatsiya qiladi.

Admin panelga kirish uchun **boshqaruv roli talab qilinadi**. Faqat
`SELLER` yoki `COLLECTOR` bo'lgan foydalanuvchi parol bilan ham kira olmaydi:

```
OWNER · SUPER_ADMIN · MARKET_ADMIN · FINANCE_ADMIN
SECTOR_MANAGER · AUDITOR · CASHIER
```

## Sessiya modeli

```mermaid
sequenceDiagram
    autonumber
    participant UI as Admin SPA
    participant API as Backend
    participant DB as SQLite

    UI->>API: POST /auth/admin/login/ {login, password}
    API->>API: parol tekshiruvi (Argon2)
    API->>API: holat darvozasi + boshqaruv roli
    API->>DB: AdminSession(jti, expires_at)
    API->>DB: AuditLog(ADMIN_LOGIN_OK)
    API-->>UI: access (30 daq) + refresh (24 soat)

    Note over UI: access xotirada, refresh localStorage'da

    UI->>API: har qanday so'rov + access token
    API->>DB: rol va ruxsatlarni QAYTA hisoblash
    API-->>UI: natija

    UI->>API: access eskirdi → POST /auth/admin/refresh/
    API->>DB: AdminSession faolmi?
    alt bekor qilingan
        API-->>UI: 401 — qaytadan kiring
    else faol
        API-->>UI: yangi access token
    end
```

**Nima uchun `AdminSession` bazada.** Access token stateless va qisqa
muddatli, lekin refresh token **bekor qilinishi** mumkin bo'lishi shart.
Xodim ishdan bo'shaganda yoki qurilma yo'qolganda sessiya darhol yopiladi —
`suspend_user()` avtomatik ravishda barcha sessiyalarni bekor qiladi.

**Refresh token localStorage'da.** httpOnly cookie xavfsizroq bo'lardi, lekin
u CSRF himoyasini talab qiladi va API'ni cookie'ga bog'laydi. Bu yerdagi
muvozanat: qisqa access TTL + **server tomonda bekor qilish**. O'g'irlangan
refresh token ham admin sessiyani yopgan zahoti foydasiz bo'ladi.

## Sahifalar

| Sahifa | Ruxsat | Mazmun |
|---|---|---|
| Boshqaruv paneli | `report.view` | bugungi kutilgan/yig'ilgan/qarz, 7 kunlik trend, sektor kesimi, odamlar |
| Foydalanuvchilar | `user.view` | qidiruv, rol/holat filtri, bloklash, Telegram uzish |
| Sotuvchi qo'shish | `user.create` | User + Tenant + Shartnoma + Rol — bitta tranzaksiyada |
| Pattachi qo'shish | `user.create` | User + Rol + sektor biriktirmalari |
| Hisoblanmalar | `billing.view` | kun bo'yicha, bekor qilish / ozod qilish |
| Qarzdorlar | `billing.view` | eng kattadan boshlab |
| Hisoblash holati | `billing.health_view` | scheduler ishladimi, yo'qolgan hisoblanmalar |
| Audit jurnali | `audit.view` | o'zgarmas hodisalar tarixi |

Menyu ruxsatlarga qarab yig'iladi. **Yashirilgan menyu xavfsizlik emas** —
u shunchaki ishlamaydigan sahifani ko'rsatmaydi. Haqiqiy cheklov backendda:
har bir so'rovda rol bazadan qayta hisoblanadi.

## Halollik qoidasi

Dashboard hali mavjud bo'lmagan ma'lumotni **nol sifatida ko'rsatmaydi**.
To'lov usullari bo'yicha bo'linish (online / naqd / pattachi qoldig'i /
kassa) PHASE 8 da paydo bo'ladi, hozir API `null` qaytaradi va UI buni
aniq izoh bilan ko'rsatadi.

Soxta «bugun naqd 0 so'm yig'ildi» yozuvi adminni noto'g'ri xulosaga
olib kelardi.

## Qamrov (scoping)

```
OWNER / SUPER_ADMIN / AUDITOR  → barcha bozorlar
MARKET_ADMIN / FINANCE_ADMIN   → o'z bozori va uning sektorlari
SECTOR_MANAGER                 → o'z sektorlari
```

So'rovdagi `market_id` parametri qamrovni **kengaytira olmaydi** — u faqat
allaqachon ruxsat etilgan to'plamni toraytiradi.

## API

```
POST /api/v1/auth/admin/login/       parol → access + refresh
POST /api/v1/auth/admin/refresh/     refresh → yangi access
POST /api/v1/auth/admin/logout/      sessiyani bekor qilish
GET  /api/v1/auth/admin/me/          joriy rol va ruxsatlar

GET  /api/v1/admin/dashboard/
GET  /api/v1/admin/structure/        formalar uchun bozor/sektor/joy
GET  /api/v1/admin/users/            qidiruv + filtr + sahifalash
GET  /api/v1/admin/users/{id}/       tafsilot + Telegram tarixi
POST /api/v1/admin/users/{id}/suspend/          sabab majburiy
POST /api/v1/admin/users/{id}/reactivate/
POST /api/v1/admin/users/{id}/telegram-unlink/  sabab majburiy
POST /api/v1/admin/sellers/          «CREATE SELLER» formasi
POST /api/v1/admin/collectors/
GET  /api/v1/admin/audit/            filtr + sahifalash
```

## Cloudflare bot himoyasi

API Cloudflare orqasida. Standart `python-urllib` User-Agent bilan so'rov
yuborilsa **error 1010** qaytadi. Skript yoki integratsiya yozganda aniq
`User-Agent` sarlavhasini bering.

Bot bu muammoga duch kelmaydi — u backendga loopback orqali murojaat qiladi.
