# Release Gate QA — Boyterak Pay

**Sana:** 2026-09-23 (yangilandi 2026-09-24 07:20 UTC — G-M1 yopildi) · **Snapshot:** 23:44 UTC · **Rol:** mustaqil release gate / integration QA
**Qamrov:** Backend (`BackendBoyTerakPay`) + Admin (`FrontBoyTerakPay/admin`, `/kassir`) + Mini App
(`FrontBoyTerakPay/miniapp`) + Bot (`BotBoyTerakPay`), hamda ikki parallel agent ishining mustaqil tekshiruvi:
`ADMIN_SECURITY_AND_CONTROL_AUDIT.md` (security) va `FRONTEND_RESPONSIVE_QA_REPORT.md` (responsive).

Productionga tegilmadi: deploy, servis restart, migratsiya va production DB yozuvi yo'q. Production bazasi faqat
`mode=ro` bilan **o'qildi** (dual-rol tekshiruvi). Build'lar faqat scratchpad'ga; jonli `admin/dist` va
`miniapp/dist` 15:11 / 15:13 dan beri o'zgarmagan. Bot↔backend jonli E2E vaqtinchalik SQLite va vaqtinchalik
18015 portda (servis porti emas, 8000–8099 ro'yxatiga ta'sir qilmaydi).

---

## 1. Xulosa

# ✅ GO with conditions (minimal — faqat deploy tartibi)

| Daraja | Ochiq (kod) | Izoh |
|---|---|---|
| Critical | **0** | — |
| High | **0** | Gate davomida 3 ta High topildi/tasdiqlandi — hammasi yopildi (2 tasini security agenti gate testlari asosida, 1 tasini gate o'zi) |
| Medium | **0** | Gate'ning o'z Medium'i **G-M1 yopildi** (2026-09-24, §4.2). Security hisobotidagi M-8/M-9 (nginx/firewall/CSP — infra ruxsatini kutmoqda) va M-10 (ruxsat modeli, arxitektura) kod release'ini to'xtatmaydi — kuzatiladigan risk sifatida qabul qilinadi (§4.2) |
| Low | bir nechta | §5, backlog |

Kod bo'yicha ochiq Critical/High/Medium yo'q. Qolgan shartlar faqat deploy jarayoniga oid (§7 checklist):
1. **Daraxt muzlatilgan** — ikkala agent to'xtagan (09-23 23:45 dan beri frontend/bot fayllari o'zgarmagan;
   backenddagi yagona keyingi o'zgarish — G-M1 tuzatishi). Deploy qilinadigan holat shu hisobotdagi testlar
   o'tgan holat bo'lishi shart.
2. **Deploy tartibi: avval backend, keyin admin SPA.** Frontend hisobotidagi «tartib muhim emas» — admin uchun
   **noto'g'ri** (§4.3).
3. Release snapshot'i saqlansin (git HEAD 3 hafta eski, 420 ta commit qilinmagan o'zgarish — rollback uchun bazasiz).

---

## 2. Tekshirilgan oqimlar

| Oqim | Qanday tekshirildi | Natija |
|---|---|---|
| **Sotuvchi:** qarz/bugungi to'lov, «Naqd berdim», pending, so'rovlar ro'yxati, bekor qilish, QR sahifa | Kod o'qish (`seller_api.py`, `cash/services.py`), Mini App e2e (dublikat bosish → 1 so'rov, pending varag'i, 8 breakpoint), bot live E2E | ✅ Bir joyda bitta pending (409 `PendingCashDeclaration`), idempotency kaliti, pattachi biriktirilmagan bo'lsa e'lon yaratilmaydi, faqat WAITING bekor qilinadi (idempotent) |
| **Pattachi:** sotuvchilar, naqd so'rovlari, Telegram callback va Mini App'da tasdiqlash/rad etish, kassaga topshirish, qoldiq | `collector_api.py` scope (`collector=request.user`), bot `confirmations.py` → shu API, bot live E2E | ✅ Begona pattachi e'loni 404; tasdiq idempotent; nizoli e'lonni pattachi keyin tasdiqlay olmaydi; topshiriq summasi server tomonda qoldiqdan tekshiriladi |
| **Kassir:** qabul qilish, jurnal, tarix, role guard | `cashier_web_api.py` / `cashier_api.py` (market scope, `IsCashier`+`HANDOVER_CONFIRM`), admin e2e «kassir paneli: role guard» 8 breakpoint | ✅ + SoD endi majburiy (G-H2) |
| **Admin:** 360'lar, naqd zanjiri, e'lonlar, topshirishlar, solishtirish, nizolar, audit, xavfsizlik/sessiya/rollar | Admin e2e (operatsiyalar, smoke, 16 sahifa × 8 breakpoint), 104 frontend API yo'li ↔ Django URL resolver kontrakt tekshiruvi | ✅ Barcha yo'llar mos (0 ta mos kelmaydigan endpoint) |
| **Bot ↔ backend** | `scripts/e2e/run.sh` (izolyatsiyalangan): sotuvchi e'loni → pattachi tasdiq/rad → topshiriq → kassa | ✅ 3 passed + `DB INVARIANTS: OK` |

### Backend invariantlar

| Invariant | Holat | Dalil |
|---|---|---|
| Bitta naqd e'lon → bitta haqiqiy CASH payment | ✅ | `confirm_declaration` faqat WAITING dan; nizo faqat DISPUTED dan (boshqa kalit); `payment` OneToOne; live E2E: DISPUTED → 0 payment, CONFIRMED → 1 |
| Tasdiqlash idempotent | ✅ | `select_for_update` + SQLite `IMMEDIATE` + `decl:{public_id}` idempotency; `confirm_handover` stripe-lock |
| Bekor/nizo qarz va pattachi qoldig'ini o'zgartirmaydi | ✅ | CANCELLED/DISPUTED/REJECTED to'lov yaratmaydi; PENDING/DISPUTED topshiriq qoldiqni kamaytirmaydi, faqat «available» dan band qiladi |
| Kassaga topshirilgan pul reversal'ida manfiy qoldiq yo'q | ✅ (admin API) / ⚠️ (server konsoli) | G-H1, G-H3 yopildi. Istisno: `reverse_payment` servisi va `apply_payment_correction` buyrug'i hali ham pattachini manfiy qiladi (security M-11, ataylab; risk monitoringida `COLLECTOR_BALANCE_NEGATIVE`) |
| Audit yozuvlari saqlanadi | ✅ | Append-only (QuerySet update/delete bloklangan). Rad etilgan urinishlar auditi endi rollbackdan omon qoladi — G-M1 yopildi (`audit.record_denied`) |
| Object-level permission | ✅ | Pattachi/sotuvchi/kassir so'rovlari foydalanuvchiga/market'ga scope qilingan; security H-3/H-4/M-1…M-12 tuzatishlari testlar bilan |

---

## 3. Testlar (frontend: 09-23 23:26–23:44; backend/bot: 09-24 07:20 qayta o'tkazildi)

| To'plam | Natija |
|---|---|
| Backend `pytest` (to'liq) | **975 passed, 0 xfail** (09-24; +10 ta G-M1 testi) |
| Backend `ruff check .` | All checks passed |
| `makemigrations --check` | No changes detected |
| `showmigrations` (prod sozlamalari, faqat o'qish) | 0 qo'llanmagan — **migratsiya kerak emas** |
| `check --deploy` (prod) | no issues |
| Bot `pytest` | **205 passed, 3 skipped** |
| Bot ↔ backend live E2E (izolyatsiyalangan) | **3 passed + DB INVARIANTS OK** (09-24, middleware o'zgarishidan keyin qayta) |
| Admin `tsc -b --noEmit` / Vitest | toza / **84/84** |
| Admin Playwright (mock, `_probe/_debug` dan tashqari) | **30/30** (1440×900 dagi 3 ta yiqilish `ERR_CONNECTION_REFUSED` — boshqa agentning run'i umumiy dev-serverni o'chirgan; alohida qayta ishga tushirishda 3/3) |
| Mini App `tsc` / Vitest | toza / **62/62** |
| Mini App Playwright | **51/51** |
| Admin / Mini App `vite build --outDir <scratchpad>` | muvaffaqiyatli |

> Eslatma: security hisobotidagi «admin Playwright jonli backend talab qiladi» — noto'g'ri; spec'lar
> `page.route("**/api/v1/**")` bilan to'liq mock'langan va xavfsiz ishga tushadi.

---

## 4. Gate topilmalari

### 4.1 High — hammasi yopildi

| # | Muammo | Isbot | Holat |
|---|---|---|---|
| **G-H1** | Kassaga topshirilgan naqd to'lov reversal qilinsa pattachi qoldig'i manfiy bo'ladi va uning **keyingi haqiqiy naqdi** kassaga topshirib bo'lmaydigan bo'lib qoladi (400 000 qo'lda, `available_to_hand_over = 0`). Kassa tuzatishi buni tuzatmaydi — u pattachi formulasiga kirmaydi | `apps/cashbox/tests/test_release_gate_reversal_jam.py` (avval strict xfail) | ✅ Security agenti tuzatdi (M-2): ack + reversal bilan bir tranzaksiyada `CashboxEntry.REVERSAL`, formula uni hisobga oladi. Gate mustaqil tekshirdi: formula izchil, takroriy so'rov idempotent (`rev:{payment}`), PENDING/DISPUTED topshiriqda 409 `cash_in_transit` |
| **G-H2** | SoD yo'q: COLLECTOR+CASHIER rolli foydalanuvchi o'z topshirig'ini `/api/v1/cashier/handovers/{id}/accept/` orqali 200 bilan qabul qiladi | `apps/cashbox/tests/test_release_gate_sod.py` (avval strict xfail). Production'da hozir dual-rolli foydalanuvchi **yo'q** (o'qib tekshirildi) | ✅ Security agenti tuzatdi (H-5): confirm/dispute/resolve'da `_ensure_not_own_handover` |
| **G-H3** | G-H1 tuzatishidan keyin: kassa pulni **bankka topshirgan** bo'lsa, ack-reversal `REVERSAL` yozuvi kassa qoldig'ini **−400 000** qiladi (200 OK). `create_deposit` dagi «kassada yo'q pulni chiqarib bo'lmaydi» qoidasi bu yo'lda yo'q edi | `apps/cashbox/tests/test_release_gate_cashbox_negative.py` | ✅ **Gate tuzatdi:** `record_reversed_cash_return` kassa qoldig'ini tekshiradi → 409 `cashbox_insufficient_for_return`; reversal ham shu tranzaksiyada orqaga qaytadi (to'lov CONFIRMED qoladi). Admin UI bu kodni umumiy xato sifatida ko'rsatadi |

### 4.2 Medium

| # | Muammo | Holat |
|---|---|---|
| **G-M1** | `audit.record()` chaqiruvchi tranzaksiyasida yozilardi. `@transaction.atomic` servisi FAILURE audit yozib, keyin istisno ko'tarsa, audit ham **rollback** bo'lardi: begona pattachining tasdiqlash urinishi, SoD buzish urinishi (confirm/dispute/resolve) va Click/Payme'dagi **summa soxtalashtirish** signali jurnalda qolmasdi | ✅ **Yopildi (2026-09-24).** Tafsilot quyida |
| Security M-8, M-9 | Cloudflare real-IP / firewall; CSP sarlavhasi | ⏸ Infra, alohida ruxsat bilan (nginx/ufw — bu gate doirasidan tashqarida). Hisob darajasidagi qulf va `sid` sessiya bog'lash zararni kamaytiradi. **Release'ni to'xtatmaydi** |
| Security M-10 | Ruxsat grant'lar bo'yicha birlashtiriladi | ⏸ Arxitektura. Production'da aralash rollar yo'q (09-23 da o'qib tekshirildi); aralash rollarni bermaslik. **Release'ni to'xtatmaydi** |

#### G-M1 tuzatishi

**Nega boshqa variantlar emas:** `transaction.on_commit` rollbackda umuman chaqirilmaydi; ikkinchi DB ulanishi
SQLite `IMMEDIATE` rejimida birinchi ulanish ushlab turgan yozuv qulfini `busy_timeout` (15 s) gacha kutib
yiqilardi (deadlock). Migratsiya kerak emas.

**Mexanizm** (`apps/audit/services.py`):
- `record_denied(...)` — outcome doim `FAILURE`. Biznes-tranzaksiyadan tashqarida darhol yoziladi; ichida esa
  navbatga qo'yiladi (`contextvars`, so'rovga xos). `request_id` va kanal urinish paytida olinadi.
- `flush_denied()` — navbatni faqat biznes-tranzaksiyadan **tashqarida** yozadi (Django `durable` tekshiruvi kabi
  test freymvorki tranzaksiyasi hisobga olinmaydi). Hech qachon istisno ko'tarmaydi — audit yozilmasa ham asl
  403/409 javobi o'zgarmaydi (xato logga yoziladi).
- Flush nuqtalari: `@audit.persist_denials` servis chegarasi (`confirm_declaration`, `collect_cash`,
  `confirm_handover`, `dispute_handover`, `resolve_handover_dispute`, Click/Payme `handle_callback`),
  DRF `api_exception_handler` (javobdan oldin) va `RequestIDMiddleware` (so'rov oxiri — istisnoni o'zi ushlab
  200 qaytaradigan Click/Payme uchun). Ichma-ich chaqiruvda ichki chegara no-op, tashqi bitta marta yozadi.
- Middleware so'rov boshida navbatni tozalaydi — oqim qayta ishlatilganda eski so'rov yozuvi keyingisiga o'tmaydi.
- **Maxfiylik:** metadata rekursiv tozalanadi — `token/secret/password/authorization/cookie/initData/signature/
  hash/otp/pin/sign` kalitlarining qiymati `[redacted]`, `phone` kalitlari `mask_phone` bilan niqoblanadi, satrlar
  300 belgigacha, ro'yxatlar 50 elementgacha. Provayder yozuvlarida faqat `provider, reason, expected_tiyin,
  reported_tiyin, channel` — imzo va xom payload yo'q.

**O'tkazilgan joylar** (FAILURE + `raise` atomic ichida): `cash/services.py` (begona pattachi),
`cashbox/services.py` (`_ensure_not_own_handover`), `payments/providers/click.py` va `payme.py`
(`_assert_amount`), `payments/webhooks.py` (bir xillik uchun). Atomic tashqarisidagi login/view rad etishlari
avvaldan saqlanardi — o'zgartirilmadi.

**Testlar:** `apps/audit/tests/test_release_gate_failure_audit.py` (8 — xfail olib tashlandi: servis va HTTP 403
yo'li, `X-Request-ID` bog'lanishi, ichma-ich yagona yozuv, rollbackdan omon qolish, darhol yozish, navbat
oqmasligi, sanitizatsiya) va `apps/payments/tests/test_denied_attempt_audit.py` (2 — Click/Payme summa
mosmasligi). Tuzatish o'chirilgan holatda (monkeypatch bilan eski xatti-harakat) **9/10 yiqiladi**, tuzatish bilan
**10/10 o'tadi** — testlar regressiyani haqiqatan ushlaydi.

### 4.3 Integratsiya: deploy tartibi (frontend hisobotiga zid)

Frontend hisoboti «backend kontrakti o'zgarmagan, tartib muhim emas» deydi. Bu faqat **Mini App** uchun to'g'ri.
Joriy admin daraxtida security agentining backendga bog'liq o'zgarishlari ham bor: reversal dialogidagi
`acknowledge_handed_over_cash` checkbox, Sotuvchi/Pattachi 360 «Nazorat» bloklari, audit kanal filtri,
sotuvchilar CSV eksporti. Admin avval chiqsa bu qismlar eski backendda bo'sh yoki xato qaytaradi
(2026-09-21 dagi 404 hodisasi aynan shunday bo'lgan). **Admin SPA faqat backend deploy va smoke'dan keyin.**

### 4.4 Boshqa agentlar Critical/High'lariga gate bahosi

| Manba | Topilma | Gate bahosi |
|---|---|---|
| Security H-1 | Admin access token `sid` orqali `AdminSession` ga bog'landi | ✅ Tasdiqlandi. Deploydan keyin eski tokenlar 401 → admin `api.ts` refresh qiladi (jim). `/kassir` ham shu auditoriya, CASHIER `ADMIN_PANEL_ROLES` da — refresh ishlaydi. Kichik kamchilik: `api.download` 401'da refresh qilmaydi (Low) |
| Security H-2 | `/django-admin/login/` throttle + qulf | ✅ Testlar bilan tasdiqlandi |
| Security H-3, H-4 | Sotuvchi/pattachi yaratishda scope; telefon orqali begona hisobni tortib olish | ✅ Testlar yashil; frontend yo'llari resolver bilan mos |
| Security H-5 | SoD | ✅ = G-H2 |
| Security M-2 | Reversal jam | ⚠️→✅ To'liq emas edi (G-H3); gate tuzatdi |
| Security (bot) | `BotDelegatedJWTAuthentication`: proxy sarlavhasi bo'lsa rad, loopback + servis tokeni | ✅ Bot `.env` → `http://127.0.0.1:8002/api/v1/internal/bot` (nginx'siz) — mos. Live E2E yashil |
| Security L-1 | `require_tiyin` (qat'iy butun tiyin) | ✅ Barcha chaqiruvchilar int uzatadi (model maydoni, serializer, frontend `uzsToTiyin` butun son) |
| Security L-2 | Global `ValueError/OverflowError → 400` | ⚠️ Qabul qilinadi; haqiqiy dasturiy xatolar 400 bo'lib yashirinishi mumkin — `invalid_input_value` warning'ini monitoring qilish |
| Frontend H1–H7 | Sotuvchi bosh sahifasi qirqilishi, «Naqd berdim» tasdiq ekranining yo'qolishi/eski kesh, admin gorizontal scroll | ✅ Mini App 51/51, admin 30/30, Vitest regressiya testlari bilan tasdiqlandi. H2/H3 da backend 409 himoyasi alohida tasdiqlandi (`seller_api.py`) |

---

## 5. Low (backlog, release'ni to'xtatmaydi)

- `declare_cash` / `create_handover`: IntegrityError'dan keyingi qidiruv `idempotency_key[:64]` emas, to'liq kalit
  bilan — 64 belgidan uzun kalitda mavjud yozuv o'rniga `DuplicateDeclaration` qaytadi.
- Sotuvchi «bitta pending» tekshiruvi (`exists()`) atomic blokdan tashqarida — ikki parallel so'rov ikkita pending
  yaratishi mumkin (ikkalasi ham pattachi tasdig'ini talab qiladi, moliyaviy zarar yo'q).
- `cancel_handover` auditi `HANDOVER_CREATED` + FAILURE sifatida yoziladi (semantik chalkashlik).
- `PaymentReverseView` da `cash_reversal_shortfall` atomic blokdan oldin hisoblanadi (tor TOCTOU oynasi; G-H3
  tekshiruvi atomic ichida bo'lgani uchun kassa baribir manfiyga tushmaydi).
- Admin `api.download` 401'da token yangilamaydi.
- `REVERSAL` yozuvi to'lov kirgan topshiriqqa emas, pattachining **oxirgi** tasdiqlangan topshirig'iga bog'lanadi
  (hisob to'g'ri, iz kosmetik).

---

## 6. Gate tomonidan kiritilgan o'zgarishlar

| Fayl | O'zgarish |
|---|---|
| `BackendBoyTerakPay/apps/cashbox/services.py` | `CashboxInsufficientForReturn` + `record_reversed_cash_return` da kassa qoldig'i tekshiruvi (G-H3) |
| `BackendBoyTerakPay/apps/cashbox/tests/test_release_gate_cashbox_negative.py` | yangi — G-H3 regressiyasi |
| `BackendBoyTerakPay/apps/cashbox/tests/test_release_gate_sod.py` | yangi (strict xfail) — keyin security agenti tuzatib, kengaytirdi |
| `BackendBoyTerakPay/apps/cashbox/tests/test_release_gate_reversal_jam.py` | yangi (strict xfail) — keyin security agenti tuzatdi |
| `BackendBoyTerakPay/apps/audit/tests/test_release_gate_failure_audit.py` | G-M1 — xfail olib tashlandi, 8 ta oddiy test |
| `BackendBoyTerakPay/apps/audit/services.py` | G-M1: `record_denied`, `flush_denied`, `reset_denied`, `persist_denials`, metadata sanitizatsiyasi |
| `BackendBoyTerakPay/apps/cash/services.py`, `apps/cashbox/services.py` | G-M1: rad etish auditi `record_denied` ga; servis chegaralarida `@audit.persist_denials` |
| `BackendBoyTerakPay/apps/payments/providers/click.py`, `payme.py`, `webhooks.py` | G-M1: summa mosmasligi auditi `record_denied` ga; `handle_callback` da `@audit.persist_denials` |
| `BackendBoyTerakPay/core/middleware.py`, `core/errors.py` | G-M1: so'rov oxirida / exception handler'da flush, so'rov boshida navbatni tozalash |
| `BackendBoyTerakPay/apps/payments/tests/test_denied_attempt_audit.py` | yangi — G-M1 provayder testlari (2) |
| `FrontBoyTerakPay/admin/e2e/admin-operations.spec.ts` | `/admin/analytics/debt/` mock'i (smoke `/debtors` yiqilishi — mock kamchiligi, prod xatosi emas). Frontend agenti ham xuddi shu mock'ni qo'shgani uchun takror olib tashlandi |

Boshqa agentlarning o'zgarishlari **revert qilinmadi**. Konflikt: yo'q (gate testlari ikkala agent tomonidan
ko'rilib, ular asosida tuzatildi).

---

## 7. Deploydan oldingi checklist

**A. Tayyorgarlik**
- [ ] Ikkala agent ishini to'xtatgan; daraxt muzlatilgan.
- [ ] Release snapshot: `git add -A && git commit` (yoki tarball) — rollback nuqtasi.
- [ ] Muzlatilgan daraxtda qayta ishga tushirish, hammasi yashil:
  ```bash
  cd BackendBoyTerakPay && ./venv/bin/python -m pytest && ./venv/bin/ruff check . \
    && ./venv/bin/python manage.py makemigrations --check --dry-run
  cd ../BotBoyTerakPay && ./venv/bin/python -m pytest
  BE_PY=../BackendBoyTerakPay/venv/bin/python BOT_PY=./venv/bin/python PORT=18015 scripts/e2e/run.sh
  cd ../FrontBoyTerakPay/admin   && npm run typecheck && npx vitest run && npx playwright test --workers=2
  cd ../miniapp                  && npm run typecheck && npx vitest run && npx playwright test --workers=2
  ```
  (Ikki Playwright run'ni bir vaqtda boshlamang — umumiy dev-server o'chadi; serverda OOM tarixi bor.)
- [ ] Production DB zaxirasi: `systemctl start boyterakpay-backup.service` → yangi backup fayli va
  `check_database_backup` OK.
- [ ] Jonli `admin/dist` va `miniapp/dist` ni tarball'ga zaxiralash.
- [ ] Production'da COLLECTOR+CASHIER / SELLER+COLLECTOR dual-rolli foydalanuvchi yo'qligini qayta tekshirish
  (2026-09-23 da: yo'q).

**B. Backend (1-bosqich)**
- [ ] Migratsiya: **kerak emas** (prod'da 0 qo'llanmagan, drift yo'q).
- [ ] `systemctl restart boyterakpay-api boyterakpay-bot boyterakpay-notification-worker` (bot va worker umumiy
  kodni import qiladi). Timer'lar keyingi ishga tushishda yangi kodni oladi.
- [ ] `ss -ltnp | grep 8002` → gunicorn; `curl -s http://127.0.0.1:8002/api/v1/health/` → 200.
- [ ] Bot: `/start` → pattachi «Naqd tasdiqlari» ro'yxati ochiladi (bot tokeni loopback yo'li ishlayapti).

**C. Backend smoke (admin UI chiqishidan oldin)**
- [ ] Eski admin sessiyasi: sahifa yangilanadi, qayta login so'ramaydi (401 → refresh).
- [ ] `/django-admin/login/` — 5 marta noto'g'ri parol → 429.
- [ ] Sinov sotuvchi: «Naqd berdim» → pending → takroriy bosish 409 → pattachi Telegram tugmasi bilan tasdiqlaydi
  → to'lov bitta, qarz kamaydi → sotuvchiga bildirishnoma.
- [ ] Sinov topshiriq → kassir qabul qiladi → kassa jurnalida bitta HANDOVER yozuvi.

**D. Frontend (2-bosqich, faqat B/C yashil bo'lsa)**
- [ ] Mini App: `cd FrontBoyTerakPay/miniapp && npm run build` (jonli deploy).
- [ ] Admin: `cd FrontBoyTerakPay/admin && npm run build` (jonli deploy) — **backenddan keyin**.
- [ ] Telegram ichida 320–390px telefonda: sotuvchi bosh sahifasi qirqilmagan, «Naqd berdim» tasdiq ekrani
  saqlanadi; admin 360 sahifalar va `/audit?channel=admin` ochiladi; reversal dialogi topshirilgan naqd uchun
  checkbox so'raydi.

**E. Rollback**
- [ ] Backend: snapshot'dan oldingi kod → `restart boyterakpay-api/bot/worker` (migratsiya yo'q — DB rollback
  kerak emas).
- [ ] Frontend: `dist` tarball'ini qaytarish.

**F. Deploydan keyingi kuzatuv (24 soat)**
- [ ] `invalid_input_value` warning'lari (global ValueError → 400).
- [ ] Risk monitoringi: `COLLECTOR_BALANCE_NEGATIVE` paydo bo'lmasligi.
- [ ] Admin loglarida `cashbox_insufficient_for_return` / `cash_in_transit` 409'lari — operator jarayoni
  bo'yicha tushuntirish kerakmi.

**F qo'shimcha (G-M1):** deploydan keyin bitta rad etilgan urinish (masalan, noto'g'ri summa bilan Click test
callback yoki staging'da SoD) `/audit?outcome=FAILURE` da ko'rinishini tekshirish; loglarda
`audit_denied_write_failed` bo'lmasligi.

**Backlog (release'dan keyin):** security M-8/M-9 (infra ruxsati bilan), M-10 (arxitektura), §5 Low'lar.
