# Deploy Ready Report — Boyterak Pay

**Sana:** 2026-09-24 · 07:25–07:45 UTC · **Muallif:** release/integration QA
**Bajarilmagan (ataylab):** service restart, migratsiya, jonli `dist` almashtirish, production DB yozuvi,
nginx/firewall/systemd o'zgarishi. **Bajarilgan:** faqat o'qish, read-only DB backup va release snapshot.

---

## 0. 🚨 Hozirgi jonli insident (deployni shoshilinch qiladi)

**Production API qisman ishlamayapti — 2026-09-24 06:12:40 UTC dan beri.**

| | |
|---|---|
| Belgi | `https://boyterak.nyrosoft.uz/api/...` so'rovlarining bir qismi **HTTP 500**. 06:00–07:30: gunicorn'da 22 so'rovdan 9 tasi 500 (2 tasi gate probe'i). Zarar ko'rgan yo'llar: admin dashboard (`analytics/overview`, `attention`, `activity`, `payments`, `notifications`), `health`, **bot orqali pattachi «Naqd tasdiqlari»** (`/internal/bot/api/collector/cash-confirmations/`, bot logi 06:12:40 `status=500`) |
| Sabab | `boyterakpay-api` 21:53 UTC da eski kod bilan ishga tushgan (3 worker). Keyin agentlar **aynan jonli katalogdagi** manba kodni tahrirlashdi. Worker `830112` 06:12 da DRF'ni birinchi marta lazy-import qildi: yangi `core/authentication.py` xotiradagi **eski** `core/context.py` dan `CHANNEL_ADMIN` ni so'raydi → `ImportError` → shu worker'dagi har bir DRF so'rovi 500. Qolgan 2 worker hozircha izchil eski kodda, lekin ular ham istalgan yangi lazy-import'da xuddi shunday sinishi mumkin |
| Ta'sir | ≈1/3 so'rov (random worker) 500. Moliyaviy yozuv buzilmagan: xato import bosqichida, view ishga tushmaydi. Click/Payme callback'lari 06:12 dan beri kelmagan (kelsa ≈1/3 ehtimol bilan 500 → provayder qayta urinadi) |
| Yechim | **Backend restart** (= shu hisobotdagi backend deploy, §4). Yangi kod to'liq import bo'lishi prod sozlamalari bilan tekshirildi: `WSGI_IMPORT_OK routes=465`, `BOT_IMPORT_OK` |
| Nega faqat bitta worker'ni o'ldirish yetarli emas | Qayta tug'ilgan worker **yangi** kodni oladi, qolgan ikkitasi **eski**. Yangi kod admin access tokenida `sid` talab qiladi, eski worker `sid` siz token beradi → admin panelda 401 → refresh → yana 401 sikli. Barcha worker'lar bir vaqtda yangilanishi kerak |
| Deploygacha | Timer'lar (billing 19:15, reconcile 20:00, payments-reconcile 20:30, backup 21:13 UTC) har safar yangi jarayon — ular **allaqachon yangi kodni** ishlatadi. Migratsiya yo'q, shuning uchun sxema mos |

Ildiz sabab (jarayon): **jonli servis katalogi = ishchi (tahrir) katalogi.** Manba faylni saqlash — bu yarim deploy.
Bu §6 da deploydan oldingi majburiy qoida sifatida qayd etilgan.

---

## 1. Xulosa

# ✅ BAJARILDI — 2026-09-24 07:35–07:39 UTC (qarang: DEPLOY_EXECUTION_LOG.md). §0 insidenti yopildi.

- Kod bo'yicha ochiq Critical/High/Medium **yo'q** (RELEASE_GATE_QA_REPORT.md; backend 975 passed, 0 xfail).
- Deploydan oldingi majburiy blocker **yo'q**. Yagona majburiy shart — deploy davomida katalogda hech kim kod
  tahrirlamasligi (§6-A1).
- Release snapshot, DB backup va frontend candidate artefaktlar **tayyor va checksum qilingan** (§3).
- Deploy tartibi: **backend → worker → bot → smoke → admin → miniapp → final smoke** (§4–5).
- Kod rollback'i cheklangan (§7): 21:53 dagi ishlagan versiyaning toza nusxasi yo'q. Asosiy strategiya —
  roll-forward; frontend va DB to'liq qaytariladi.

---

## 2. Release holati (o'qilgan hisobotlar)

| Manba | Holat |
|---|---|
| `RELEASE_GATE_QA_REPORT.md` | GO with conditions (minimal). G-H1/H2/H3, G-M1 yopilgan |
| `ADMIN_SECURITY_AND_CONTROL_AUDIT.md` | High 5/5 tuzatilgan; ochiq: M-8/M-9 (infra), M-10 (arxitektura) |
| `FRONTEND_RESPONSIVE_QA_REPORT.md` | High 7 / Medium 8 / Low 10 tuzatilgan; Mini App 51/51, admin 30/30 Playwright |
| `DocsBoyTerakPay/production-smoke-test.md` | Izolyatsiyalangan `SMOKE_TEST ORG` bilan «Naqd berdim» smoke yo'riqnomasi — §8 da ishlatiladi |

**Git:** HEAD `330a374` (2026-09-01) — release'ni ifodalamaydi. Ishchi daraxtda **194 o'zgargan, 226 yangi,
3 o'chirilgan** fayl (`197 files changed, +19248 / −6181` tracked). Taqsimot: backend apps 154, miniapp 83,
admin 82, deploy docs 21, bot 18, backend core 16, config 5.

**Dependency'lar:** `requirements/base.txt` ga `gunicorn==23.0.0` qo'shilgan (venv'da bor; `pip install --dry-run`
→ o'rnatiladigan narsa yo'q; `pip check` toza, bot ham). Frontend `package.json` (react-router 7, vite, test
kutubxonalari) — `node_modules` mos, build o'tadi. Deployda `pip install` / `npm ci` **kerak emas**.

**Migratsiya:** kerak emas — prod'da qo'llanmagan migratsiya 0, `makemigrations --check` → No changes.
**`check --deploy` (prod):** no issues. **collectstatic:** dry-run 163 faylni yangilaydi (Django admin static) —
ixtiyoriy qadam §4.

---

## 3. Snapshot / backup — BAJARILDI

Katalog: **`/var/backups/boyterakpay/release-20260924T0728Z/`** (`700`, root; hammasi `SHA256SUMS` da)

| Artefakt | Mazmuni |
|---|---|
| `boyterakpay-20260924T122813+0500.sqlite3` (+`.sha256`) | Production DB — SQLite online backup API, manba `mode=ro` (DBga yozmaydi); `integrity_check` + `check_database_backup` → `BACKUP_HEALTHY`. Nusxasi `/var/backups/boyterakpay/` da ham |
| `admin-dist-live.tar.gz`, `miniapp-dist-live.tar.gz` | Hozirgi jonli `dist` (09-23 15:11 / 15:13) — frontend rollback |
| `admin-dist-candidate.tar.gz`, `miniapp-dist-candidate.tar.gz` (+ `candidate/`) | Joriy daraxtdan build qilingan va typecheck'dan o'tgan **deploy qilinadigan** artefaktlar |
| `source-release-candidate.tar.gz` | Deploy qilinadigan manba (venv, node_modules, dist, `.env`, DB, .git'siz). Maxfiy fayl yo'qligi tekshirildi |
| `source-baseline-20260923T2236Z.tar.gz` | Eng eski mavjud nusxa (09-23 22:36; qisman security o'zgarishlarini o'z ichiga oladi) — faqat ma'lumot uchun, §7 |
| `git-status.txt`, `git-diff-stat.txt`, `git-tracked.patch`, `git-untracked-list.txt` | HEAD ref, holat, to'liq tracked diff |
| `etc/` | `boyterakpay-*` systemd unit'lari, ikkala nginx vhost, security-headers snippet |
| `services-status.txt` | API/worker/bot holati, MainPID, worker PID'lari (API 830111 → 830112/3/4; bot 613861; worker 795565) |
| `env-keys-backend.txt`, `env-keys-bot.txt` | Faqat kalit nomlari (qiymatsiz) |

Kunlik backup'lar sog'lom (30 kun retention), lekin **offsite yo'q** — hammasi shu diskda (§9).

---

## 4. Backend deploy — buyruqlar (TASDIQDAN KEYIN bajariladi)

```bash
set -euo pipefail
P=/root/MiniAppTelegram/BoyTerakProect/BoyTerakPay
B=$P/BackendBoyTerakPay
R=/var/backups/boyterakpay/release-20260924T0728Z
export DJANGO_SETTINGS_MODULE=config.settings.prod

# 4.0 Preflight — kod snapshotdan keyin o'zgarmaganmi? (bo'sh chiqishi SHART; aks holda testlarni qayta o'tkazing)
cd $R && sha256sum -c SHA256SUMS
find $P/BackendBoyTerakPay $P/BotBoyTerakPay $P/FrontBoyTerakPay -type f \
  \( -name '*.py' -o -name '*.ts' -o -name '*.tsx' -o -name '*.css' \) \
  -newer $R/source-release-candidate.tar.gz -not -path '*/node_modules/*' -not -path '*/venv/*'

# 4.1 Yangi DB backup (read-only manba) — deploy lahzasiga eng yaqin nuqta
cd $B
./venv/bin/python manage.py backup_database --no-offsite
./venv/bin/python manage.py check_database_backup          # BACKUP_HEALTHY bo'lishi shart

# 4.2 Tekshiruvlar
./venv/bin/python manage.py check --deploy                  # no issues
test "$(./venv/bin/python manage.py showmigrations | grep -c '\[ \]')" = 0   # migratsiya YO'Q
./venv/bin/python -c "import django;django.setup();from config.wsgi import application;import core.authentication;print('IMPORT_OK')"

# 4.3 API restart (insidentni ham yopadi). ~2–5 s uzilish.
systemctl restart boyterakpay-api
sleep 3
systemctl is-active boyterakpay-api
curl -fsS -H 'X-Forwarded-Proto: https' http://127.0.0.1:8002/api/v1/health/   # {"status":"ok",...}; sarlavhasiz 301 (SSL redirect)
for i in $(seq 1 12); do curl -s -o /dev/null -w '%{http_code} ' https://boyterak.nyrosoft.uz/api/v1/health/; done; echo   # hammasi 200
journalctl -u boyterakpay-api --since "-2 min" --no-pager | grep -E 'ImportError|Traceback' && echo "STOP: xato" || echo "API_OK"

# 4.4 (ixtiyoriy) Django admin static
./venv/bin/python manage.py collectstatic --noinput

# 4.5 Notification worker, keyin bot (bot API'ga tayanadi — API'dan keyin)
systemctl restart boyterakpay-notification-worker && sleep 2 && systemctl is-active boyterakpay-notification-worker
systemctl restart boyterakpay-bot && sleep 3 && systemctl is-active boyterakpay-bot
journalctl -u boyterakpay-notification-worker -u boyterakpay-bot --since "-2 min" --no-pager | grep -E 'Traceback|ERROR' || echo "WORKER_BOT_OK"
```

Timer'lar (`billing`, `reconcile`, `payments-reconcile`, `backup`) restart talab qilmaydi — har ishga tushishda
yangi jarayon. `boyterakpay-reminders.timer` **o'chirilgan (disabled)** — yangi eslatma funksiyasini yoqish
alohida biznes qarori, bu release'ga kirmaydi.

Restartdan keyingi kutilgan xatti-harakat: ochiq admin sessiyalari `sid` siz eski token bilan bitta 401 oladi va
frontend jimgina refresh qiladi (qayta login so'ralmaydi). Eski admin UI (15:11 build) reversal dialogida ack
checkbox'ini yubormaydi → topshirilgan naqd uchun 409 xabari ko'rinadi (xavfsiz); admin deploydan keyin checkbox
paydo bo'ladi.

**Backend smoke (§8-A…D) yashil bo'lmaguncha frontendga o'tilmaydi.**

---

## 5. Frontend deploy — buyruqlar (backend smoke'dan keyin)

Ikkalasi ham deploy qilinadi: admin (security/360/audit o'zgarishlari yangi backendga bog'liq) va Mini App
(responsive H1–H7 tuzatishlari, backendga bog'liq emas, lekin tartib bir xil bo'lsin).

`npm run build` **ishlatilmaydi**: u jonli `dist` ni build davomida bo'shatadi (bir necha soniya 404) va
tekshirilmagan holatni chiqarishi mumkin. O'rniga tekshirilgan candidate **atomik almashtiriladi**:

```bash
set -euo pipefail
F=/root/MiniAppTelegram/BoyTerakProect/BoyTerakPay/FrontBoyTerakPay
R=/var/backups/boyterakpay/release-20260924T0728Z

for app in admin miniapp; do
  rm -rf $F/$app/dist.new $F/$app/dist.prev
  mkdir $F/$app/dist.new
  tar -xzf $R/$app-dist-candidate.tar.gz -C $F/$app/dist.new
  # Stale-asset himoyasi: eski hashli chunk'larni saqlaymiz — ochiq tab/Telegram WebView
  # eski index.html bilan lazy-chunk so'rasa 404 olmasin (admin'da 58 chunk'dan 47 tasi yangi).
  cp -n $F/$app/dist/assets/* $F/$app/dist.new/assets/
  chmod -R a+rX $F/$app/dist.new
  mv $F/$app/dist $F/$app/dist.prev && mv $F/$app/dist.new $F/$app/dist
done
curl -s -o /dev/null -w 'admin %{http_code}\n'   https://boyterak.nyrosoft.uz/
curl -s -o /dev/null -w 'miniapp %{http_code}\n' https://boyterak.nyrosoft.uz/app/
```

nginx reload **kerak emas** (vhost `dist` yo'lini to'g'ridan-to'g'ri beradi). Keshlash to'g'ri sozlangan:
`index.html` → `no-store`, `/assets/` → `immutable` (hashli nomlar). Cloudflare `index.html` ni keshlasa —
Cloudflare'da `/` va `/app/` uchun purge (`Purge by URL`) tavsiya etiladi.

---

## 6. Deploydan oldin majburiy shartlar

| # | Shart | Holat |
|---|---|---|
| A1 | Deploy davomida (va umuman) jonli katalogda hech kim manba tahrirlamasin; har qanday tahrir = deploy | ⏳ Foydalanuvchi/agentlar tomonidan kafolatlanadi. §4.0 `find` tekshiruvi buni aniqlaydi |
| A2 | Release snapshot + DB backup | ✅ §3 |
| A3 | Migratsiya kerak emasligi | ✅ 0 qo'llanmagan |
| A4 | Yangi kod to'liq import bo'ladi (prod sozlamalari) | ✅ `WSGI_IMPORT_OK`, `BOT_IMPORT_OK` |
| A5 | Testlar yashil | ✅ backend 975/0 xfail, bot 205, E2E 3, admin 84+30, miniapp 62+51 (frontend/bot kodi o'shandan beri o'zgarmagan) |

---

## 7. Rollback

| Qism | Rollback | Izoh |
|---|---|---|
| Admin / Mini App | `mv $F/$app/dist $F/$app/dist.bad && mv $F/$app/dist.prev $F/$app/dist` (yoki `tar -xzf $R/$app-dist-live.tar.gz`) | To'liq, soniyalarda |
| Backend kod | **Roll-forward afzal.** 21:53 dagi ishlagan versiyaning toza nusxasi yo'q (git HEAD 3 hafta eski; `source-baseline-20260923T2236Z` qisman security o'zgarishlarini o'z ichiga oladi va yaxlit sinovdan o'tmagan). Backend jiddiy nosozlikda: xato logini olish → minimal tuzatish → testlar → restart | Hozirgi jonli holat ham aralash (insident), ya'ni «eski holatga qaytish» amalda mavjud emas |
| DB | Migratsiya yo'q → sxema rollback kerak emas. Ma'lumot buzilishi aniqlangan taqdirdagina: API/bot/worker/timer'larni to'xtatish → `db.sqlite3*` ni zaxiraga olish → §3 backup'ni tiklash (`DocsBoyTerakPay/backup-restore.md`) | Backup'dan keyingi tranzaksiyalar yo'qoladi — faqat oxirgi chora, alohida tasdiq bilan |
| Servislar | `systemctl restart boyterakpay-api boyterakpay-notification-worker boyterakpay-bot` + §4.3 health | |

---

## 8. Smoke checklist

**A. Backend health**
- [ ] `curl 127.0.0.1:8002/api/v1/health/` → 200; tashqi health 12/12 → 200; journal'da `ImportError` yo'q.

**B. Admin**
- [ ] Mavjud sessiya: sahifa yangilanadi, qayta login so'ralmaydi.
- [ ] Login → Dashboard (overview/attention/activity vidjetlari xatosiz — insidentda singanlar shular).
- [ ] Sotuvchi 360, Pattachi 360, `/cash-chain`, `/handovers`, `/disputes`, `/audit?channel=admin` ochiladi.
- [ ] `/django-admin/login/` ga 5 marta noto'g'ri parol → 429.

**C. Naqd oqimi** — faqat `SMOKE_TEST ORG` bilan (`production-smoke-test.md`, haqiqiy sotuvchi qarziga tegmaydi)
- [ ] `smoke_test_fixtures --status` (fixture'lar bo'lmasa `--create` va `--generate-charge` — bu **prod DB
  yozuvi**, alohida tasdiq bilan).
- [ ] Test sotuvchi «Naqd berdim» → «So'rov yuborildi» saqlanadi; takroriy bosish 409.
- [ ] Test pattachiga Telegram xabari (notification worker) → **TASDIQLASH** callback → bitta CASH to'lov, qarz
  kamayadi, sotuvchiga xabar.
- [ ] Ikkinchi e'lon → **BEKOR QILISH** → DISPUTED, qarz o'zgarmaydi.
- [ ] Bot: pattachi «Naqd tasdiqlari» ekrani ochiladi (insidentda sinagan yo'l).

**D. Kassa / reversal / denied audit**
- [ ] Test topshiriq → kassir qabul qiladi → kassa jurnalida bitta HANDOVER.
- [ ] `/audit?outcome=FAILURE`: SoD yoki begona urinish yozuvi ko'rinadi (staging/test hisob bilan);
  loglarda `audit_denied_write_failed` yo'q.
- [ ] Haqiqiy to'lovni **reversal qilmang**; reversal dialogida topshirilgan naqd uchun checkbox so'ralishini
  faqat ko'rib tekshiring (bekor qilish tugmasini bosmasdan).

**E. Frontend (deploydan keyin)**
- [ ] Telegram ichida 360–390px: sotuvchi bosh sahifasi qirqilmagan, «Naqd berdim» tasdiq ekrani yo'qolmaydi.
- [ ] Pattachi: savdo joyi tafsiloti, QR varag'i; kassir: topshirish kartasi.
- [ ] Admin 1366px va mobil: dashboard gorizontal scroll yo'q, sana filtri o'raladi.
- [ ] `/pay/<token>` ochiq QR sahifasi ochiladi.

---

## 9. Infra risklari (faqat o'qib tekshirildi, hech narsa o'zgartirilmadi)

| # | Topilma (dalil) | Guruh |
|---|---|---|
| I-1 | **Jonli katalog = ishchi katalog** → tahrir yarim deploy (hozirgi insident sababi). Tavsiya: `releases/<ts>/` + `current` symlink, deploy = symlink almashtirish + restart | **a) deploydan oldin** — bu deploy uchun A1 qoidasi bilan; strukturaviy yechim — c) |
| I-2 | Firewall o'chiq (`ufw inactive`, INPUT ACCEPT, nft bo'sh). Ochiq portlar: 22, 80, 443, 10050 | b) tez orada |
| I-3 | **Origin Cloudflare'ni chetlab ochiq** — `click.nyrosoft.uz` DNS-only bo'lgani uchun origin IP (132.243.242.210) ma'lum. `--resolve` bilan to'g'ridan-to'g'ri so'rov 200 qaytardi, soxta `CF-Connecting-IP` qabul qilindi. nginx `X-Forwarded-For` ni `$http_cf_connecting_ip` dan oladi → IP asosidagi throttle va audit IP'lari soxtalashtiriladi (security M-8). Hisob qulfi baribir ishlaydi. Tavsiya: 443'ni faqat Cloudflare diapazonlariga + Click IP'lariga ochish yoki `set_real_ip_from <CF ranges>; real_ip_header CF-Connecting-IP;` | b) tez orada |
| I-4 | CSP yo'q (snippet'da faqat nosniff, Referrer-Policy, HSTS). Admin refresh token `localStorage` da (security M-9). Tavsiya: admin uchun `Content-Security-Policy: default-src 'self'; connect-src 'self'; frame-ancestors 'none'; object-src 'none'; base-uri 'self'`; Mini App uchun `frame-ancestors` Telegram domenlari bilan | b) tez orada (Report-Only bilan boshlash) |
| I-5 | `/django-admin/` ommaviy ochiq (endi throttle + qulf bor, H-2). Tavsiya: IP cheklovi yoki o'chirish | b) |
| I-6 | Barcha servislar `User=root` (hardening: NoNewPrivileges, PrivateTmp; worker/backup'da ProtectSystem=full) | c) arxitektura (alohida tizim foydalanuvchisi, kod `/root` dan ko'chiriladi) |
| I-7 | `.env` da `INITIAL_ADMIN_PASSWORD` hali saqlanib turibdi (qiymat o'qilmadi; fayl `600`) | b) — admin mavjudligini tasdiqlab, kalitni olib tashlash va parolni almashtirish |
| I-8 | Offsite backup sozlanmagan — backup'lar DB bilan bir diskda (`BACKUP_OFFSITE_DIR` bo'sh) | b) / c) (`age` shifrlash bilan offsite) |
| I-9 | Click callback'lari uchun backend IP allowlist yo'q (faqat imzo) | b) (nginx'da Click IP'lari) |
| I-10 | Zabbix agent 10050 hamma interfeysda (agent `Server=` bilan cheklangan) | b) firewall bilan |
| I-11 | `boyterakpay-reminders.timer` disabled | c) biznes qarori |
| ✅ | `DJANGO_DEBUG=0`, `ALLOWED_HOSTS` aniq ro'yxat, CORS/CSRF faqat `https://boyterak.nyrosoft.uz`, `.env` `600`, `/api/v1/internal/` tashqaridan 404, bot backendga loopback orqali, Click endpoint'lari faqat `click.nyrosoft.uz` vhost'ida, HSTS bor, admin/`/pay` `X-Frame-Options: DENY`, `index.html` `no-store` | — |

**a)** guruhidagi yagona band — I-1 — deploy blockeri emas: A1 qoidasi bajarilsa deploy xavfsiz.

---

## 10. Foydalanuvchidan kerakli yakuniy tasdiq

Deploy **faqat** quyidagi matn (yoki aniq ekvivalenti) bilan boshlanadi:

> **«Tasdiqlayman: Boyterak Pay deployni DEPLOY_READY_REPORT.md bo'yicha bajar — §4 backend (yangi backup,
> api → notification-worker → bot restart, migratsiyasiz), §8 A–D smoke, so'ng §5 admin va miniapp dist
> almashtirish, §8 E smoke. Deploy davomida kod tahrirlanmaydi. Smoke yiqilsa to'xta va xabar ber.»**

Alohida (ixtiyoriy) tasdiq talab qiladiganlar — shu matnga kirmaydi:
- §8-C uchun `smoke_test_fixtures --create/--generate-charge` (prod DBga test tashkiloti yozuvi);
- §4.4 `collectstatic`;
- §9 dagi har qanday nginx / firewall / systemd / Cloudflare o'zgarishi;
- `git commit` (release'ni versiyalash — tavsiya etiladi).

**Shoshilinchlik:** §0 insidenti sabab backend qismini (§4.0–4.5) iloji boricha tezroq bajarish tavsiya etiladi;
u frontend deploysiz ham mustaqil ravishda insidentni yopadi.
