# Rivojlanish fazalari

| Faza | Mazmun | Holat |
|---|---|---|
| **0** | Audit · arxitektura · ERD · tahdid modeli · invariantlar | ✅ **tugadi** |
| **1** | Poydevor: Django, `core`, sozlamalar, xato konverti, log, testlar | ✅ **tugadi** |
| **2** | `users` · `roles` · `markets` · `sectors` · `shops` | ✅ **tugadi** |
| **3** | `tenants` · `contracts` · `collectors` | ✅ **tugadi** |
| **4** | Telefon normalizatsiyasi · Telegram bog'lash · audit | ✅ **tugadi** |
| **5** | Bot `/start` · kontakt · rol yo'naltirish · Mini App tugmasi | ✅ **tugadi** |
| **6** | `initData` auth · sotuvchi/pattachi avtorizatsiyasi | ✅ **tugadi** |
| **7** | Billing: `DailyCharge`, qarz hisoblash | ✅ **tugadi** |
| **8** | To'lov yadrosi: `Payment`, FIFO taqsimlash, avans | ✅ **tugadi** |
| **9** | Naqd oqimi: e'lon, pattachi tasdig'i, nizolar | ✅ **tugadi** |
| **10** | Pattachi qoldig'i · kassaga topshirish · kassa jurnali | ✅ **tugadi** |
| **11** | QR to'lov sessiyalari | ✅ **tugadi** |
| **12** | Click/Payme abstraksiyasi · webhook · reconciliation | ⏳ |
| **13** | Sotuvchi Mini App — to'liq UI | ✅ **tugadi** |
| **14** | Pattachi Mini App — to'liq UI | ✅ **tugadi** |
| **15** | Admin dashboard (login, 2FA-ready) | ⏳ |
| **16** | Bildirishnomalar · hisobotlar · audit ko'rinishi | ⏳ |
| **17** | Xavfsizlik qattiqlashtirish · konkurentlik · E2E | ⏳ |
| **18** | Deploy (systemd + nginx) · zaxira · monitoring | ⏳ |

## PHASE 8–11, 13 va 14 — bajarildi

**To'lov yadrosi (8).** `Payment` · `PaymentAllocation` · `CreditEntry` ·
`ProviderTransaction`. Taqsimlash FIFO: eng eski ochiq kun birinchi
yopiladi, ortiqchasi avans jurnaliga tushadi (F-1). Bekor qilish yozuvni
o'chirmaydi — taqsimotlar bazada qoladi, lekin `paid_amounts()` ularni
sanamaydi (F-3).

**Naqd oqimi (9).** `CashDeclaration` holat mashinasi bilan. Sotuvchining
«berdim» degani to'lov emas: `Payment` faqat pattachi tasdiqlagan lahzada
yaratiladi (F-10). Pattachi «olmadim» desa yozuv `DISPUTED` bo'ladi va
admin hal qiladi.

**Kassa (10).** `CashHandover` · `CashboxEntry`. Pattachi qoldig'i
saqlanmaydi, hisoblanadi (F-5). Kassir tasdiqlamaguncha qoldiq
kamaymaydi; kutilayotgan topshiriqni ikkinchi marta topshirib bo'lmaydi.

**QR (11).** `PaymentSession` — bir martalik token, bazada faqat SHA-256
xeshi. Sessiyani FAQAT provayder webhook'i yopadi (F-9).

**Pattachi Mini App (14).** `/api/v1/collector/` (25 endpoint) va
`FrontBoyTerakPay/miniapp/src/features/collector/` — 16 ta ekran.
Batafsil: [collector-panel.md](collector-panel.md).

**Sotuvchi Mini App (13).** `/api/v1/seller/` ustida 12 ta ekran:
`FrontBoyTerakPay/miniapp/src/features/seller/`. Batafsil:
[seller-panel.md](seller-panel.md).

**Mobil qobiq.** Ikkala panel ham `shared/ui/shell.tsx` dagi bir xil
sarlavha, pastki navigatsiya va menyu komponentlaridan foydalanadi.
Har bir imkoniyat ko'rinadigan kirish nuqtasiga ega: 390px brauzerda
click-through bilan tekshirilgan (pattachi 22 qadam, sotuvchi 16 qadam).

## Keyingi qadam — PHASE 12

**Maqsad.** Click va Payme adapterlarini ulash: `checkout` havolasi,
imzo tekshiruvi, `GetStatement` bo'yicha solishtirish.

**Nima tayyor:** `apps/payments/providers/` interfeysi, `ProviderTransaction`
dagi `UNIQUE(provider, provider_event_id)` idempotentlik kaliti va
webhook zanjiri. Adapter ulanmaguncha panel «online to'lov hozircha
ulanmagan» deb ko'rsatadi va QR tugmasini o'chiradi — soxta tugma
ko'rsatilmaydi (79-bo'lim).
