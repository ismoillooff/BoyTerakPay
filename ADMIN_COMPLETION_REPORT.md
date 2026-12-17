# Boyterak Pay — Admin panel: yakuniy hisobot

Sana: 2026-09-21. Bo'limlar xaritasi va 13 savolga javoblar — `ADMIN_COMPLETION_AUDIT.md`.

## 1. Deploy holati (alohida)

| Qism | Holat |
|---|---|
| Backend (`boyterakpay-api`) | **Jonli.** Foydalanuvchi ruxsati bilan 07:05 UTC da deploy qilindi (zaxira → migratsiya `audit.0010–0014`, `reports.0001`, `support.0002` → restart). Deploydan keyin backend kodi o'zgarmagan. |
| `boyterakpay-notification-worker`, `boyterakpay-bot` | **Eski kodda** — foydalanuvchi faqat admin backend'ni tasdiqlagan. Restart qilinmagan. |
| Admin frontend (`admin/dist`) | **Jonli EMAS.** `npm run build` ishga tushirilmagan; `dist/` 06:12 dagi holatda. Tekshiruv build'i scratchpad papkasiga yozildi. Yangi sahifalarni chiqarish uchun alohida ruxsat bilan `npm run build` kerak. |

## 2. Yangi backend endpointlar (`/api/v1/admin/…`)

| Endpoint | Ruxsat | Vazifa |
|---|---|---|
| `GET collectors/<uuid>/overview/` | report.view (+cashbox.view summalar uchun) | Pattachi profili, KPI, ogohlantirishlar |
| `GET collectors/<uuid>/cash-ledger/` | cashbox.view | Qo'ldagi naqd jurnali, `balance_after`, formula bilan mosligi; CSV |
| `GET collectors/<uuid>/cash-collected/` | payment.view + cashbox.view | Qabul qilingan naqd + FIFO taqsimot; CSV |
| `GET collectors/<uuid>/visits/` | report.view | Kunlik marshrut va tashrif tarixi |
| `GET collectors/<uuid>/assignments/list/` | report.view | Sektor biriktirmalari tarixi |
| `POST handovers/<uuid>/accept|dispute|cancel/` | handover.confirm / cash.dispute_resolve | Topshiriq amallari (domen servislari orqali) |
| `GET cash-chain/board/`, `GET cash-chain/ledger/` | cashbox.view | Naqd zanjiri bosqichlari va umumiy jurnal (≤93 kun); CSV |
| `GET users/<uuid>/audit/` | audit.view | Shaxsga bog'liq barcha audit |
| `GET sellers/<uuid>/debt-trace/`, `GET contracts/<uuid>/debt-trace/` | billing.view | Qarz izi: kun → to'lov → kim; aging; hisoblanmagan kunlar; CSV |
| `GET work-queue/` | report.view | Ish navbati |
| `GET risk/overview/`, `POST risk/events/<key>/review/` | report.view / cash.dispute_resolve | Risklar va qaror |
| `GET activity/` | report.view (xavfsizlik turi audit.view bilan) | Faollik lentasi |
| `GET providers/overview/`, `GET payments/provider-events/transactions/<id>/` | payment.view | Provayder holati; niqoblangan xom so'rov |
| `GET maintenance/`, `POST maintenance/backup/`, `POST maintenance/notes/` | billing.health_view (+Egasi/Bosh admin yozish uchun) | Zaxira va texnik jurnal |
| `GET/POST billing/calendar-exceptions/`, `POST …/<id>/remove/` | billing.view / billing.rate_manage | Kalendar istisnolari |
| `POST rates/bulk-change/` | billing.rate_manage | Ommaviy tarif: preview → atomik qo'llash |
| `?export=csv` | ro'yxat ruxsati | payments, charges, handovers, cashbox, support |

Yangi modellar: `reports.RiskReview`, `reports.MaintenanceNote`; `SupportTicket.priority`.

## 3. Frontend o'zgarishlari

Yangi fayllar:
- `components/ExportButton.tsx` — joriy filtrlar bilan server CSV eksporti.
- `features/collectors/Collector360.tsx` — Pattachi 360 (10 tab).
- `features/cashchain/HandoverActions.tsx`, `labels.tsx` — Qabul / Nizo / Bekor qilish modallari.
- `features/center/CashChainPage.tsx` — `/cash-chain`.
- `features/center/CenterPages.tsx` — `/work-queue`, `/risk`, `/activity`.
- `features/system/SystemPages.tsx` — `/providers`, `/maintenance`, `/calendar`, tranzaksiya drawer'i.
- `features/finance/DebtTrace.tsx` — qarz izi paneli va oylik to'lov kalendari.
- `features/structure/BulkRateModal.tsx` — ommaviy tarif.
- `features/operations/EmbeddedList.tsx` — 360 sahifalar ichidagi qat'iy filtrli ro'yxat.
- `features/audit/UserAuditPanel.tsx` — shaxs auditi.
- `features/__tests__/controlCenter.test.tsx` — 17 test.

O'zgartirilgan: `app/App.tsx`, `app/nav.ts` (7 yangi menyu bandi), `lib/types.ts`,
`features/collectors/CollectorPages.tsx`, `features/cashiers/CashierPages.tsx` (Kassir 360 tablari),
`features/people/UserDetailPage.tsx` (Qarz izi, Kalendar, Bildirishnomalar, to'liq audit),
`features/structure/StructurePages.tsx` (shartnoma tablari, ommaviy tarif),
`features/operations/{config,OperationsPages}.tsx` (CSV, murojaat muhimligi, 4 turdagi nizolar, topshiriq amallari),
`features/payments/PaymentPages.tsx` (tranzaksiya drawer'i), `features/audit/AuditPage.tsx` (`AuditTable` ajratildi),
`features/dashboard/{operations,DashboardPage}.tsx` (ish navbati, naqd zanjiri, faollik vidjetlari).

## 4. QA natijalari

| Tekshiruv | Natija |
|---|---|
| `npm run typecheck` | ✅ xatosiz |
| `npm run test` (vitest) | ✅ 63 / 63 (6 fayl) |
| Build (`vite build --outDir <scratchpad>`) | ✅ muvaffaqiyatli; jonli `dist/` o'zgarmagan |
| `pytest` | ✅ 780 passed |
| `ruff check .` | ✅ All checks passed |
| `manage.py check --deploy` (`config.settings.prod`) | ✅ no issues (1 silenced) |
| `makemigrations --check` | ✅ No changes detected |

## 5. Qolgan ishlar va cheklovlar

- Frontend deploy — foydalanuvchi ruxsatini kutmoqda (`npm run build`).
- Worker va bot restart — alohida qaror (Bot 2.0 kodi diskda).
- GPS saqlanmaydi; «Pattachilar qo'lida» birinchi 100 pattachini ko'rsatadi; ledger va risklar so'rov paytida hisoblanadi.
