# Pattachi paneli (Collector Mini App)

Pattachi — bozorda yuradigan, telefonni bir qo'lda ushlab ishlaydigan odam.
Panelning yagona o'lchovi: **u ishni tezlashtiradimi?**

Ekran ochilganda pattachi hech qanday menyuga kirmasdan olti savolga javob
topishi kerak:

1. Bugun qancha yig'ilishi kerak?
2. Qancha yig'ildi?
3. Qancha qoldi?
4. Nechta savdo joyi to'lamadi?
5. Qo'limda qancha naqd bor?
6. Kassaga qancha topshirishim kerak?

Shu sabab bosh sahifa **bitta** so'rov bilan yuklanadi
(`GET /collector/dashboard/`) va oltala raqam shu javobda keladi.

---

## Ko'rish doirasi — yagona manba

Pattachi FAQAT `CollectorAssignment` jadvalidagi sektorlarni ko'radi.

```
User (initData bilan tasdiqlangan)
  → RoleAssignment(role=COLLECTOR, status=ACTIVE)
  → CollectorAssignment(status=ACTIVE)
  → Sector → MarketPlace → RentalContract → DailyCharge
```

* Sektor **URL yoki so'rov parametridan olinmaydi**. `?sector=` faqat
  doirani toraytiradi; biriktirilmagan sektor so'ralsa **404**.
* Rol har so'rovda bazadan qayta hisoblanadi — botdagi eski tugma
  vakolat emas (03-sequences.md, 5-oqim).
* Begona `market_place` yoki `payment` public_id — **404**, «ruxsat yo'q»
  emas: obyekt mavjudligining o'zi ham ma'lumot.

Kod: `apps/collectors/scoping.py`, testlar:
`apps/collectors/tests/test_security.py`.

---

## Moliyaviy va operatsion holatni ARALASHTIRMASLIK

Bu panelning eng muhim arxitektura qarori.

| | Moliyaviy holat | Operatsion holat |
|---|---|---|
| Model | `DailyCharge.status` | `CollectionVisit.result` |
| Kim o'zgartiradi | faqat to'lov taqsimoti | pattachi qo'lda |
| Qiymatlar | UNPAID · PARTIAL · PAID · EXEMPT · CANCELLED | PAID · UNPAID · SELLER_ABSENT · SHOP_CLOSED · REFUSED_TO_PAY · ISSUE_REPORTED · SKIPPED |
| Qarzga ta'siri | bor | **yo'q** |

Pattachi marshrutda «to'ladi» deb belgilasa, qarz **kamaymaydi**. Pul faqat
`apps.payments` orqali harakatlanadi. Aks holda tugma bosish bilan qarzni
yo'q qilish mumkin bo'lardi.

---

## Pul oqimlari

### QR (online)

```
Pattachi: summa tanlaydi (bugungi / jami / boshqa)
  → POST /collector/payment-sessions/   (summa SERVERDA qayta hisoblanadi)
  → bir martalik token; bazada faqat SHA-256 xeshi
Sotuvchi: QR ni skanerlaydi
  → GET  /qr/{token}/           (autentifikatsiyasiz, minimal ma'lumot)
  → POST /qr/{token}/intent/    (PENDING Payment yaratiladi)
Provayder:
  → POST /webhooks/payments/{provider}/   ← YAGONA tasdiqlash manbai (F-9)
      · imzo tekshiriladi
      · UNIQUE(provider, provider_event_id) — idempotent (F-8)
      · summa serverdagi summa bilan solishtiriladi
  → Payment CONFIRMED → FIFO taqsimlash → sessiya PAID
Pattachi ekrani: har 3 soniyada holatni so'raydi va O'ZI yangilanadi.
```

Ekran hech qachon «to'landi» deb o'zi qaror qilmaydi. Taymer tugashi,
provayder ilovasidan qaytish yoki brauzer redirect'i tasdiq emas.

### Naqd — pattachi qabul qiladi

```
POST /collector/cash-payments/
  → CashDeclaration(source=COLLECTOR) + darhol tasdiq
  → Payment(CASH, CONFIRMED) → FIFO taqsimlash
  → pattachi qo'lidagi naqd oshadi (hisoblanadi, saqlanmaydi)
```

Ekranda ikki bosqich: summa → «Naqd pulni haqiqatan qabul qildingizmi?».
Tasodifan bosilgan bitta tugma pulni qabul qilingan deb yozmaydi.

### Naqd — sotuvchi e'lon qiladi

```
Sotuvchi: POST /seller/cash-declarations/  → WAITING_COLLECTOR_CONFIRMATION
Pattachi: GET  /collector/cash-confirmations/
          POST .../confirm/  → Payment yaratiladi
          POST .../reject/   → DISPUTED (sabab majburiy, yozuv qoladi)
```

F-10: naqdni faqat uni QABUL QILGAN odam tasdiqlaydi.

### Kassaga topshirish

```
qo'ldagi naqd = Σ(tasdiqlangan naqd qabul) − Σ(tasdiqlangan topshiriq)

POST /collector/handovers/     → PENDING (qoldiq HALI kamaymaydi)
POST /cashier/handovers/{id}/confirm/
  → CashboxEntry(+summa) → endi qoldiq kamayadi
POST /cashier/handovers/{id}/dispute/
  → DISPUTED: pul kassaga tushmaydi, qayta topshirib ham bo'lmaydi
```

Kutilayotgan topshiriq summasi «topshirish mumkin» hisobidan chiqariladi —
bir pulni ikki marta topshirib bo'lmaydi.

---

## Nima uchun «bugungi yig'im» ba'zan o'zgarmaydi

Taqsimlash **FIFO**: eng eski ochiq kun birinchi yopiladi. Uch kunlik
qarzi bor sotuvchi bugungi 50 000 ni to'lasa, pul uch kun oldingi kunga
tushadi va bugungi hisoblanma ochiq qoladi.

Bu ataylab: qarzdorlik yoshi («3 kun qarzdor») asosiy operatsion
ko'rsatkich, agar to'lov ixtiyoriy kunga tushsa u ma'nosini yo'qotardi.

Shu sabab bosh sahifada ikkinchi raqam ham bor:

```
Yig'ildi              — bugungi hisoblanmalarga tushgan pul
Eski qarzdan undirildi — bugun kelgan, lekin oldingi kunlarni yopgan pul
```

`expected − collected = remaining` arifmetikasi doim to'g'ri qoladi.

---

## Ikki marta bosishdan himoya

Har bir moliyaviy amalda uch qatlam:

1. Tugma `loading` holatida bloklanadi (`useAction`).
2. Mijoz `idempotency_key` yuboradi — u amal boshlanganda BIR MARTA
   yaratiladi va qayta urinishlarda o'zgarmaydi.
3. Serverda `UNIQUE(actor, idempotency_key)`; takroriy so'rov MAVJUD
   yozuvni qaytaradi.

Muhim tafsilot: takroriy so'rov tekshiruvi summani qayta hisoblashdan
**oldin** bajariladi. Aks holda birinchi so'rov qarzni yopgani uchun
ikkinchisi «qarz yo'q» degan chalg'ituvchi xato berardi.

---

## Endpointlar

| Yo'l | Mazmun |
|---|---|
| `GET /collector/me/` | profil · sektorlar · bugungi xulosa |
| `GET /collector/assignments/` | sektor almashtirgich uchun |
| `GET /collector/dashboard/` | bosh sahifaning HAMMA raqami |
| `GET /collector/shops/` | qidiruv · filtr · saralash · sahifalash |
| `GET /collector/shops/{id}/` | savdo joyi kartasi |
| `POST /collector/shops/{id}/visit/` | tashrif natijasi (operatsion) |
| `GET /collector/debtors/` | qarzdorlar · yosh bo'yicha filtr |
| `GET /collector/route/` | yig'im marshruti |
| `GET · POST /collector/payment-sessions/` | QR ro'yxati va yaratish |
| `GET /collector/payment-sessions/{id}/` | QR holati (polling) |
| `POST /collector/payment-sessions/{id}/cancel/` | QR ni bekor qilish |
| `POST /collector/cash-payments/` | naqd qabul qilish |
| `GET /collector/cash-confirmations/` | tasdiq kutayotgan e'lonlar |
| `POST /collector/cash-confirmations/{id}/confirm/` | qabul qildim |
| `POST /collector/cash-confirmations/{id}/reject/` | olmadim (sabab bilan) |
| `GET /collector/collections/` | yig'im tarixi · davr · usul |
| `GET /collector/collections/{id}/` | to'lov va uning taqsimoti |
| `GET /collector/cash-balance/` | qo'ldagi naqd (F-5) |
| `GET · POST /collector/handovers/` | kassaga topshirish |
| `GET /collector/handovers/{id}/` | topshiriq · nizo tafsiloti |
| `GET · POST /collector/issues/` | muammo bildirish |
| `GET /collector/issues/meta/` | forma uchun ro'yxatlar |
| `GET /collector/notifications/` | bildirishnomalar markazi |
| `GET · POST /collector/day-close/` | kun yakuni (operatsion) |
| `GET /collector/performance/` | bugun · hafta · oy |

Kassir tomoni: `/cashier/me/` · `/cashier/handovers/` ·
`/cashier/handovers/{id}/confirm/` · `/cashier/handovers/{id}/dispute/` ·
`/cashier/cashbox/`.

---

## Mobil kirish nuqtalari (discoverability)

«Route mavjud» yetarli emas — foydalanuvchi uni UI orqali topishi kerak
(53-bo'lim). Har bir bo'lim uchun ko'rinadigan kirish nuqtasi:

| Bo'lim | Kirish nuqtasi | Tap |
|---|---|---|
| QR yaratish | Bosh → Tezkor amallar · Yig'im → katta tugma · Savdo joyi kartasi | 1 |
| Naqd qabul qilish | Bosh → Tezkor amallar · Yig'im → katta tugma · Savdo joyi kartasi | 1 |
| Qarzdorlar | Bosh → Tezkor amallar · Bugungi holat · Yig'im → menyu | 1 |
| Naqd tasdiqlar | Bosh → banner (kutayotgan bo'lsa) va Tezkor amallar · Yig'im → menyu | 1 |
| Yig'im marshruti | Bosh → marshrut kartasi «Davom ettirish» · Tezkor amallar | 1 |
| Kassaga topshirish | Bosh → «Qo'limdagi naqd» kartasi · pastki navigatsiya | 1 |
| Yig'im tarixi | Bosh → «Barchasi» · Yig'im → menyu | 1 |
| Kunni yakunlash | Bosh → pastki karta · Profil → menyu | 1 |
| Bildirishnomalar | Sarlavhadagi qo'ng'iroq (o'qilmagan belgisi bilan) | 1 |
| Savdo joyi kartasi | Sotuvchilar ro'yxati · Marshrut | 2 |
| Topshiriq tafsiloti | Kassa → ochiq topshiriq kartasi yoki tarix | 2 |
| Mening natijam | Profil → menyu | 2 |
| Murojaatlarim | Profil → menyu | 2 |

Bosh sahifadagi tartib ataylab shunday (41-bo'lim): moliyaviy holat →
shoshilinch ish (tasdiq kutayotgan naqd) → javobgarlikdagi pul → kun
rejasi (marshrut) → statistika → amallar → tarix.

## Frontend tuzilishi

```
src/features/collector/
├── CollectorApp.tsx         marshrutlar + qobiq
├── CollectorContext.tsx     profil · tanlangan sektor · belgilar
├── api.ts / types.ts        yagona API qatlami
├── usePagedList.ts          sahifalash + qidiruv debounce
├── components/              hero · KPI · shop card · to'lov oynasi · QR
└── pages/                   15 ta ekran
```

Umumiy qatlam: `shared/ui/` (Sheet · Money · StatusChip · skeletonlar),
`shared/lib/useResource.ts` (yuklash · xato · qayta urinish · polling),
`shared/lib/idempotency.ts`.

Qoidalar:

* summalar TIYINda keladi va faqat FORMATLANADI — mijozda hech qanday
  moliyaviy hisob-kitob yo'q;
* har bir amalda `loading · success · failure · retry` holatlari bor;
* server javobi kelmaguncha hech narsa «bajarildi» deb ko'rsatilmaydi
  (optimistik yangilash ataylab yo'q);
* QR kutubxonasi dinamik yuklanadi — bosh sahifa uchun ortiqcha
  kilobayt bo'lmasin.

---

## Kun yakuni

`/collector/day-close/` — **operatsion** tasdiq. Hech qanday to'lov, qarz
yoki kassa yozuvi o'zgarmaydi. Maqsad: kun oxirida pattachi qo'lida pul
qolganini, tasdiqlanmagan e'lon yoki nizo borligini ko'rishi.

Ogohlantirishlar: `cash_in_hand` · `pending_cash_confirmations` ·
`disputed_handovers` · `remaining_collection`.

---

## Hali qilinmagan

* **Shop QR skaneri** (46-bo'lim). Arxitektura tayyor — savdo joyi
  `public_id` bo'yicha ochiladi — lekin kamera integratsiyasi yo'q.
  Soxta tugma qo'yilmadi.
* **Debt alert / kunlik eslatma** bildirishnomalari: model va chuqur
  havolalar tayyor, ularni yuboradigan rejalashtirilgan buyruq yo'q.
* **Click/Payme adapterlari** (PHASE 12) — ulanmaguncha panel QR
  tugmasini o'chiradi va sababini yozadi.
