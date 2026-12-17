# Deploy Execution Log — Boyterak Pay

**Sana:** 2026-09-24 · **Boshlandi:** 07:35:41 UTC · **Tugadi:** 07:39:34 UTC
**Asos:** foydalanuvchi tasdig'i (DEPLOY_READY_REPORT.md §4 → §8 A–D → §5 → §8 E)
**Natija:** ✅ **Muvaffaqiyatli.** Hech bir bosqich to'xtatilmadi, rollback **kerak emas**.
**Xom log:** `/var/backups/boyterakpay/release-20260924T0728Z/deploy-execution.log`

Deploy 06:12 UTC dan beri davom etgan **API insidentini yopdi**: aralash kod versiyasi sabab ≈1/3 so'rov 500
bo'layotgan edi (DEPLOY_READY_REPORT §0). Restartdan keyin 500 = 0, traceback = 0.

---

## Bajarilgan amallar

| Vaqt (UTC) | Bosqich | Natija |
|---|---|---|
| 07:35:41 | 4.0 Preflight | `SHA256SUMS` OK; snapshotdan keyin o'zgargan manba fayllar: **0** |
| 07:35:47 | 4.1 Yangi DB backup (restartdan oldin) | `BACKUP_OK` + `BACKUP_HEALTHY`, sha256 `6c649d72…0a0e6` |
| 07:35:56 | 4.2 Tekshiruvlar | `check --deploy` toza; qo'llanmagan migratsiya **0**; `makemigrations --check` → No changes; `IMPORT_OK`. **Migratsiya ishga tushirilmadi** |
| 07:36:14 | 4.3 `systemctl restart boyterakpay-api` | active; health **Cloudflare 12/12 = 200, origin 12/12 = 200**; traceback 0 |
| 07:36:39 | 4.3b Insidentda singan DRF yo'llari (overview, attention, activity, payments, notifications, seller, collector) × 6 | Hammasi **401** (auth talab qilinadi, 500 emas) |
| — | 4.4 `collectstatic` | **O'tkazib yuborildi** — alohida tasdiq talab qiladi (Django admin static; funksional ta'siri yo'q) |
| 07:36:55 | 4.5 `restart boyterakpay-notification-worker` | active, xato 0 |
| 07:36:59 | 4.5 `restart boyterakpay-bot` | active, `Start polling @BoyterakPayBot`, xato 0 |
| 07:37:46 | §8 A–D smoke | Pastda |
| 07:38:36 | §5 admin dist atomik almashtirish | Pastda |
| 07:38:49 | §5 miniapp dist atomik almashtirish | Pastda |
| 07:39:00 | §8 E live responsive smoke | 12/12 OK |
| 07:39:33 | Yakuniy tekshiruv | Barcha servislar active, `NRestarts=0`, 500 = 0, traceback = 0, health 12/12 |

## Backup va snapshot yo'llari

| Artefakt | Yo'l |
|---|---|
| Restartdan oldingi DB backup | `/var/backups/boyterakpay/boyterakpay-20260924T123547+0500.sqlite3` (+`.sha256`); nusxasi release katalogida |
| Oldingi DB backup (snapshot vaqti) | `…/boyterakpay-20260924T122813+0500.sqlite3` (bir xil sha256 — oralig'ida yozuv bo'lmagan) |
| Release snapshot | `/var/backups/boyterakpay/release-20260924T0728Z/` (source, git patch, systemd/nginx, jonli dist arxivlari, candidate'lar) |
| Oldingi jonli frontend | `FrontBoyTerakPay/admin/dist.prev`, `FrontBoyTerakPay/miniapp/dist.prev` + `admin-dist-live.tar.gz`, `miniapp-dist-live.tar.gz` |

## Servis PID'lari

| Servis | Oldin | Keyin |
|---|---|---|
| `boyterakpay-api` | MainPID 830111 (09-23 21:53), worker'lar 830112 (singan) / 830113 / 830114 | MainPID **899229** (07:36:15), worker'lar 899230 / 899232 / 899233 |
| `boyterakpay-notification-worker` | 795565 (09-23 15:10) | **899447** (07:36:55) |
| `boyterakpay-bot` | 613861 (09-21 10:40) | **899458** (07:36:59) |
| Timer'lar (billing, reconcile, payments-reconcile, backup) | o'zgarmadi | o'zgarmadi (har ishga tushishda yangi jarayon); `reminders.timer` disabled qoldi |

## Smoke natijalari

| # | Tekshiruv | Natija |
|---|---|---|
| A | Health: lokal (`X-Forwarded-Proto: https` bilan) `{"status":"ok","database":true}`; Cloudflare 12/12, origin 12/12 → 200 | ✅ |
| B | Admin SPA `/` va `/login` 200; `/auth/admin/refresh/` tokensiz → 400; `/django-admin/login/` soxta login bilan 5 xato → 6-urinish **429** | ✅ (real admin login va dashboard — **qo'lda**, menda admin paroli yo'q) |
| C | Ichki bot API tashqaridan 404; loopback'da service token'siz 401; bot xatolari 0; notification navbatida kutayotgan xabar yo'q | ✅ read-only. To'liq «Naqd berdim → TASDIQLASH/BEKOR» oqimi **bajarilmadi**: `smoke_test_fixtures --create` prod DBga test yozuvi — alohida tasdiq talab qiladi |
| D | B dagi 7 ta rad etilgan urinish auditda saqlandi (`ADMIN_LOGIN_FAILED` ×6, `ADMIN_LOGIN_LOCKED`), `channel=django_admin`, login niqoblangan, parol/token yo'q | ✅. Reversal checkbox'ini ko'rish — qo'lda (admin login kerak) |
| E | Headless Chromium, jonli sayt: `/login`, `/app/`, `/pay/<token>`, `/payment/result` × 360/390/1366px — HTTP 200, gorizontal scroll 0, JS xatosi 0, asset 404 0 | ✅ 12/12. Telegram ichidagi autentifikatsiyali ekranlar — qo'lda |

### Frontend almashtirish tafsiloti

| | Admin | Mini App |
|---|---|---|
| `index.html` sha (oldin → keyin) | `43158a27…` → `bc3a0de6…` | `d6945550…` → `8e208710…` |
| Asset'lar | 58 yangi + 47 eski saqlangan = 105 | 49 yangi + 2 eski saqlangan = 51 |
| Yangi asset'lar / eski asset namunasi | 200 / 200 | 200 / 200 |
| Cloudflare yangi `index.html` ni beradi | ha (`cf-cache-status: DYNAMIC`, purge kerak emas) | ha |
| nginx reload | kerak bo'lmadi | kerak bo'lmadi |

## Kuzatuvlar (deployni to'xtatmagan)

- Runbook §4.3 dagi lokal health buyrug'i `X-Forwarded-Proto` siz 301 qaytaradi (prod `SECURE_SSL_REDIRECT`) —
  DEPLOY_READY_REPORT.md da tuzatildi.
- `ADMIN_LOGIN_LOCKED` audit yozuvida `channel` maydoni yo'q (Low, kosmetik).
- Notification jadvalida 30 ta `DEAD` xabar — deploydan oldingi tarixiy yozuvlar (oxirgi yuborilgan 09-21);
  ehtimol botni ishga tushirmagan foydalanuvchilar. Alohida ko'rib chiqish tavsiya etiladi.
- Deploydan keyingi birinchi daqiqalarda BoyTerak'ka real foydalanuvchi trafigi kelmadi — kun davomida
  `journalctl -u boyterakpay-api | grep '" 500 '` ni kuzatish tavsiya etiladi.

## Rollback holati

**Rollback kerak emas.** Tayyor turgan yo'llar:

```bash
F=/root/MiniAppTelegram/BoyTerakProect/BoyTerakPay/FrontBoyTerakPay
# Frontend (soniyalarda, nginx reload'siz):
for app in admin miniapp; do mv $F/$app/dist $F/$app/dist.bad && mv $F/$app/dist.prev $F/$app/dist; done
# Backend: roll-forward afzal (DEPLOY_READY_REPORT §7). Migratsiya bo'lmagani uchun DB rollback kerak emas.
```

`dist.prev` papkalari kamida bir necha kun saqlansin, keyin o'chirilishi mumkin. Eski asset'lar yangi `dist/assets`
ichida qoldi — ular zararsiz; keyingi deployda tozalash mumkin.

## Qolgan ishlar (alohida tasdiq bilan)

1. Qo'lda: real admin login → Dashboard, 360 sahifalar, reversal dialogidagi checkbox (bosmasdan).
2. §8-C to'liq naqd oqimi — `smoke_test_fixtures` (prod DBga test tashkiloti yozuvi) uchun tasdiq.
3. `collectstatic --noinput` (ixtiyoriy).
4. Infra: DEPLOY_READY_REPORT §9 (firewall/Cloudflare real-IP, CSP, `/django-admin/` cheklovi,
   `INITIAL_ADMIN_PASSWORD` ni `.env` dan olib tashlash, offsite backup, root foydalanuvchi).
5. Release'ni `git commit` bilan versiyalash va jonli katalogni tahrir katalogidan ajratish (I-1).

---

# Deploy — «Kunlik to'lov» bo'limi (2026-10-05, 23:37–23:40 UTC)

**Asos:** foydalanuvchi tasdig'i. **Natija:** ✅ muvaffaqiyatli, rollback kerak emas.

| Vaqt (UTC) | Bosqich | Natija |
|---|---|---|
| 23:39:03 | DB backup (restartdan oldin) | `BACKUP_OK boyterakpay-20261006T043904+0500.sqlite3`, sha256 `c3c97b27…629f3` |
| 23:39 | Tekshiruvlar | `check --deploy` toza; `migrate --plan` → yo'q; `makemigrations --check` → No changes; backend to'liq pytest ✅; admin vitest 84/84, Playwright 30/30 + `daily-payments.spec.ts` |
| 23:39 | `restart boyterakpay-api` → `notification-worker` → `bot` | active, `NRestarts=0`; HTTPS health 200; yangi `admin/daily-payments/` va `…/report/` → 401 (auth); 500/Traceback 0 |
| 23:39 | Admin dist atomik almashtirish | `index.html` `bc3a0de6…` → `ebbe219b…`; 59 yangi + eski asset'lar saqlandi (153); Cloudflare `DYNAMIC` |

**Restart bilan birga chiqqan boshqa (oldin deploy qilinmagan) backend fayllar:** `apps/reports/admin_operations.py`,
`apps/payments/management/commands/import_daily_reports.py` (2026-10-04 dagi o'zgarishlar) — to'liq test to'plami bilan tekshirildi.

**Yangi:** `apps/reports/daily_payments.py`, `daily_payments_views.py`, `tests/test_daily_payments.py`; `metrics.channel_expression(prefix)`;
admin `features/payments/{DailyPaymentsPage,DailyReport}.tsx`, menyu «Asosiy → Kunlik to'lov», print (A4 landshaft) qoidalari.

**Rollback:**
```bash
F=/root/MiniAppTelegram/BoyTerakProect/BoyTerakPay/FrontBoyTerakPay/admin
mv $F/dist $F/dist.bad && mv $F/dist.prev $F/dist      # frontend, nginx reload'siz
# 09-24 dagi build: $F/dist.prev-20260924
```

---

# Deploy — Mini App Telegram'siz (brauzerda telefon + parol) (2026-12-01, 05:09–05:13 UTC)

**Asos:** foydalanuvchi tasdig'i («Hammasini deploy qil»). **Natija:** ✅ muvaffaqiyatli, rollback kerak emas.

| Vaqt (UTC) | Bosqich | Natija |
|---|---|---|
| 05:09:44 | DB backup | `BACKUP_OK boyterakpay-20261201T100944+0500.sqlite3`, sha256 `b47da7e4…c86c496` |
| 05:09 | Kod snapshot | `/var/backups/boyterakpay/release-20261201-telegramless/code-before.tar.gz` (o'zgarishdan KEYIN olingan; asl `views_auth.py` alohida — `views_auth.py.orig`) |
| 05:09 | Tekshiruvlar | prod `check --deploy` toza; `migrate --plan` → yo'q; `makemigrations --check` → No changes; backend to'liq pytest ✅ (+18 yangi); miniapp vitest 76/76; admin vitest 88/88; ikkala `tsc` toza |
| 05:10:00 | `restart boyterakpay-api` → `notification-worker` → `bot` | hammasi active; api/app health 200; `POST /auth/miniapp/login/` → 401 (to'g'ri konvert) |
| 05:12 | Admin + Mini App dist atomik almashtirish | admin `ebbe219b…` → `6782b889…`; miniapp `9b598a95…` → `701d582e…`; eski asset'lar saqlandi |
| 05:13 | Jonli tekshiruv (Playwright, 390px) | `https://app.boyterak.uz/` → `/app/` kirish oynasi, «Telegram orqali oching» yo'q, noto'g'ri parolda xabar, page error 0 |

**Mazmuni:**
- Backend: `POST /api/v1/auth/miniapp/login/` (telefon + parol → `miniapp` token, `amr=pwd` + parol barmoq izi `pwh`);
  `MiniAppJWTAuthentication` parol tokeni uchun Telegram bog'lanishini emas, parol o'zgarmaganini talab qiladi;
  `POST /api/v1/admin/users/{id}/set-password/` (`user.update`, ierarxiya darvozasi, Django validatorlari, INVITED→ACTIVE, auditda parol yo'q);
  `has_password` admin foydalanuvchi javoblarida; `reactivate_user` paroli bor hisobni ACTIVE qiladi.
  Yangi: `apps/users/services_miniapp_auth.py`, `tests/test_miniapp_password_login.py`.
- Mini App: brauzerda kirish oynasi (`features/auth/LoginPage.tsx`), sessiya `sessionStorage` da (tab), 401/muddat → kirish oynasi,
  profillarda «Hisobdan chiqish». Telegram ichidagi oqim o'zgarmagan.
- Admin: foydalanuvchi sahifasida «Parol o'rnatish / almashtirish» (`features/people/SetPasswordModal.tsx`).

**Birga chiqqan, oldin deploy qilinmagan fayllar:** miniapp `src/` dagi 38 ta fayl (2026-09-24 20:45–21:44: pattachi paneli, toast, shell, CSS);
admin `src/lib/filters.ts` (2026-10-05 23:44). Testlar bilan tekshirildi.

**Ochiq muammo (bu deploy'dan oldin ham bor edi):** `boyterak.nyrosoft.uz` uchun DNS yozuvi yo'q — admin panel tashqaridan ochilmaydi.

**Rollback:**
```bash
F=/root/MiniAppTelegram/BoyTerakProect/BoyTerakPay/FrontBoyTerakPay
for app in admin miniapp; do mv $F/$app/dist $F/$app/dist.bad && mv $F/$app/dist.prev $F/$app/dist; done
# backend: views_auth.py.orig + code-before.tar.gz dan qaytarish, so'ng restart api
```

## Qo'shimcha — demo sotuvchi `user` + «Login bilan kirish» (2026-12-01, 05:14–05:17 UTC)

- **Foydalanuvchi so'rovi:** login `user`, oddiy parol (foydalanuvchi qarori bilan parol validatorlari ataylab chetlab o'tildi; parol bu yerga yozilmaydi).
- DB backup: `boyterakpay-20261201T101444+0500.sqlite3`.
- Yaratildi (bitta tranzaksiya): Market #3 «DEMO bozor (test)» (`is_active=False`), «Demo sektor», joy `DEMO-001`,
  User #39 «Demo sotuvchi» (`phone_normalized="user"`, ACTIVE), Tenant «Demo do'kon», shartnoma 1 tiyin/kun (DB 0 ga ruxsat bermaydi), SELLER roli; audit `USER_CREATED`.
- Mini App: kirish oynasida «Login bilan kirish» rejimi (telefon bo'lmagan login). miniapp dist `701d582e…` → `7e171d58…`; oldingi `dist.prev`, 09-24 build `dist.prev-20260924-live`.
- Backend kodi o'zgarmadi (faqat test qo'shildi) — restart yo'q.
- Jonli tekshiruv: `user` bilan kirish → `/app/seller`, seller API'lar 200, reload'da sessiya saqlanadi.
- **O'chirish:** User #39 → SUSPENDED (admin panel «Bloklash») yoki shartnomani TERMINATED.
- **2026-12-01 (keyin):** foydalanuvchi so'rovi bilan User #39 logini `user` → telefon `+998950000005` (audit `USER_UPDATED`). Jonli tekshiruv: telefon bilan kirish 200, eski `user` logini 401.
- **2026-12-01 (keyin):** Mini App — mobil sarlavha skrollda qotib turadi. Sabab: `#root { height: 100% }` ota blokni viewport balandligida ushlab, sticky sarlavhalarni chiqarib yuborardi → `#root { min-height: 100% }` (umumiy; pattachidagi lokal tuzatish olib tashlandi). Sotuvchi `.seller-home-header`, pattachi `.col-header--home`, kassir `HomeHeader` — `position: sticky`. miniapp dist `7e171d58…` → `46626798…`; oldingi `dist.prev`, undan oldingisi `dist.prev-before-sticky`. Jonli tekshiruv 390px: sarlavha top=0, page error 0.
- **2026-12-01 (keyin):** Mini App — chetga tortganda cho'zilish/rezina effekti o'chirildi: `overscroll-behavior: none` endi `html` (+`body`) da, ikkala o'qda (avval faqat `body` da `-y` — viewport'ga ta'sir qilmagan); sheet kontenti `overscroll-none`, ChipRow `overscroll-x-none`. Gorizontal toshib chiqish skani: 8 sotuvchi sahifasi, 0 ta element. dist `46626798…` → `9187505d…`; oldingi `dist.prev`, undan oldingisi `dist.prev-before-overscroll`.
