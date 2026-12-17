# SQLite backup va restore runbook

Bu runbook production moliyaviy bazasini WAL rejimida xavfsiz saqlash va
tekshirilgan snapshotdan tiklash uchun. Oddiy `cp db.sqlite3` backup sifatida
ishlatilmaydi: faol WAL yozuvlari paytida u consistent snapshot bermasligi
mumkin.

## Arxitektura

`manage.py backup_database` SQLite Online Backup API'dan foydalanadi. API faol
bo'lsa ham snapshot bitta consistent database holatini beradi. Jarayon:

1. private backup katalogi yaratadi yoki `0700`ga keltiradi;
2. non-blocking file lock bilan parallel backupni rad etadi;
3. shu katalogda vaqtinchalik snapshot yaratadi;
   snapshot yopilganda aynan shu temporary faylning WAL/SHM sidecarlarini
   ham tozalaydi;
4. `PRAGMA integrity_check`, non-zero size va critical tablelarni tekshiradi;
5. snapshotni atomik final nomga o'tkazadi (`0600`);
6. SHA-256 sidecar yaratadi;
7. configured bo'lsa `age` public recipient bilan shifrlaydi va faqat `.age`
   faylini off-host mountga atomik chiqaradi;
8. faqat tanilgan `boyterakpay-YYYYMMDDTHHMMSS+ZZZZ.sqlite3` fayllariga
   retention qo'llaydi.

Environment:

```dotenv
BACKUP_DIR=/var/backups/boyterakpay
BACKUP_RETENTION_DAYS=30
BACKUP_MAX_AGE_HOURS=36
BACKUP_OFFSITE_DIR=
OFFSITE_BACKUP_ENABLED=false
BACKUP_OFFSITE_ENCRYPTION=age
BACKUP_AGE_RECIPIENT=
BACKUP_AGE_BINARY=age
```

`OFFSITE_BACKUP_ENABLED=false` bo'lsa local backup ishlaydi, ammo host
yo'qolishidan himoya qilmaydi. Yoqilganda `BACKUP_OFFSITE_DIR` encrypted remote
filesystem, Storage Box mount yoki tasdiqlangan object-storage sync katalogiga
yo'naltiriladi. Ilova avval established `age` CLI bilan public recipientga
shifrlaydi; private decryption key ilova serverida turmaydi. Transport ham
TLS/SSH/SFTP yoki provider-managed encryption ishlatishi shart. Credential
repositoryga yozilmaydi. Hozir tashqi destination credentiali konfiguratsiya
qilinmagan, shuning uchun bu production infratuzilma blockeri bo'lib qoladi.

Off-host yuklash muvaffaqiyatsiz bo'lsa command non-zero chiqadi, lekin tekshirilgan
local snapshot va uning checksum'i saqlanadi. Retention off-host muvaffaqiyatidan
oldin bajarilmaydi, shu sabab eski sog'lom nusxalar upload xatosi tufayli
o'chirilmaydi.

## Backup operatsiyalari

Qo'lda yaratish:

```bash
cd /root/MiniAppTelegram/BoyTerakProect/BoyTerakPay/BackendBoyTerakPay
DJANGO_SETTINGS_MODULE=config.settings.prod ./venv/bin/python manage.py backup_database
```

Freshness, checksum va integrity:

```bash
DJANGO_SETTINGS_MODULE=config.settings.prod ./venv/bin/python \
  manage.py check_database_backup --max-age-hours 36
```

Scheduled unitlar:

```bash
systemctl status boyterakpay-backup.timer
journalctl -u boyterakpay-backup.service -n 100
```

Backup xatosida command non-zero chiqadi. `BACKUP_OK` yoki `BACKUP_HEALTHY`
chiqmaguncha job muvaffaqiyatli deb hisoblanmaydi.

## Production restore

Restore faqat incident commander tasdig'i va aniq tanlangan backup bilan
bajariladi. Quyidagi qiymatlarni avval tekshiring; wildcard ishlatmang:

```bash
BT_ROOT=/root/MiniAppTelegram/BoyTerakProect/BoyTerakPay/BackendBoyTerakPay
BT_BACKUP=/var/backups/boyterakpay/boyterakpay-YYYYMMDDTHHMMSS+0500.sqlite3
BT_STAMP=$(date +%Y%m%dT%H%M%S%z)
test -f "$BT_BACKUP"
test -f "$BT_BACKUP.sha256"
```

1. Barcha writerlarni to'xtating:

```bash
systemctl stop boyterakpay-billing.timer boyterakpay-reconcile.timer \
  boyterakpay-payments-reconcile.timer boyterakpay-backup.timer \
  boyterakpay-reminders.timer
systemctl stop boyterakpay-billing.service boyterakpay-reconcile.service \
  boyterakpay-payments-reconcile.service boyterakpay-backup.service \
  boyterakpay-reminders.service || true
systemctl stop boyterakpay-api.service boyterakpay-bot.service \
  boyterakpay-notification-worker.service
```

2. Tanlangan snapshot checksumini tekshiring:

```bash
cd "$(dirname "$BT_BACKUP")"
sha256sum -c "$(basename "$BT_BACKUP").sha256"
```

3. Restore candidate'ni productiondan alohida joyda tekshiring:

```bash
install -m 600 "$BT_BACKUP" /tmp/boyterakpay-restore-candidate.sqlite3
cd "$BT_ROOT"
./venv/bin/python -c \
  "from pathlib import Path; from core.database_backup import validate_database; print(validate_database(Path('/tmp/boyterakpay-restore-candidate.sqlite3')))"
SQLITE_PATH=/tmp/boyterakpay-restore-candidate.sqlite3 \
PAYME_ENABLED=false CLICK_ENABLED=false \
DJANGO_SETTINGS_MODULE=config.settings.prod ./venv/bin/python manage.py showmigrations --plan
SQLITE_PATH=/tmp/boyterakpay-restore-candidate.sqlite3 \
PAYME_ENABLED=false CLICK_ENABLED=false \
DJANGO_SETTINGS_MODULE=config.settings.prod ./venv/bin/python manage.py check
```

4. Joriy DBni o'chirmasdan, aniq rollback nomiga saqlang:

```bash
cd "$BT_ROOT"
mv db.sqlite3 "db.pre-restore-$BT_STAMP.sqlite3"
test ! -e db.sqlite3-wal || mv db.sqlite3-wal "db.pre-restore-$BT_STAMP.sqlite3-wal"
test ! -e db.sqlite3-shm || mv db.sqlite3-shm "db.pre-restore-$BT_STAMP.sqlite3-shm"
install -m 600 /tmp/boyterakpay-restore-candidate.sqlite3 db.sqlite3
```

5. Production pathdagi nusxani yana tekshiring va migration state'ni ko'ring:

```bash
DJANGO_SETTINGS_MODULE=config.settings.prod ./venv/bin/python -c \
  "from pathlib import Path; from core.database_backup import validate_database; print(validate_database(Path('db.sqlite3')))"
DJANGO_SETTINGS_MODULE=config.settings.prod ./venv/bin/python manage.py showmigrations --plan
DJANGO_SETTINGS_MODULE=config.settings.prod ./venv/bin/python manage.py check
```

`showmigrations` unapplied migration ko'rsatsa, shu release migration runbook'i
bo'yicha alohida qaror qiling. Restore jarayonining o'zi ko'r-ko'rona `migrate`
qilmaydi.

6. Xizmatlarni ishga tushiring va smoke-check qiling:

```bash
systemctl start boyterakpay-api.service boyterakpay-bot.service \
  boyterakpay-notification-worker.service
systemctl start boyterakpay-billing.timer boyterakpay-reconcile.timer \
  boyterakpay-payments-reconcile.timer boyterakpay-backup.timer \
  boyterakpay-reminders.timer
curl --fail --silent https://boyterak.nyrosoft.uz/api/v1/health/
```

Read-only financial smoke-check: admin orqali oxirgi Payment, DailyCharge va
ProviderTransaction soni/sanalari restore nuqtasiga mosligini tekshiring. Billing,
callback yoki notificationni qo'lda trigger qilmang.

7. Rollback zarur bo'lsa writerlarni yana to'xtating, restore qilingan DB va uning
WAL/SHM fayllarini alohida incident nomiga ko'chiring, so'ng aniq
`db.pre-restore-$BT_STAMP.sqlite3` faylini `db.sqlite3` qilib qaytaring. Hech bir
variantni o'chirmang; incident yakunigacha saqlang.

## Izolyatsiyalangan restore drill

Production DB ustiga restore qilish taqiqlanadi. Drill yangi snapshotni `/tmp`
yoki boshqa vaqtinchalik katalogga ko'chirib, yuqoridagi validation,
`showmigrations`, Django `check`, core table read va `/health/`ni alohida portda
tekshiradi. Schedulerlar, bot va provider outbound chaqiruvlari ishga tushirilmaydi.

## SQLite writer matrix

| Process | DB access | Izoh |
|---|---|---|
| Gunicorn API, 3 worker | Read/write | Callback, auth, business operations |
| Billing timer | Read/write | Idempotent DailyCharge generation |
| Billing reconciliation | Read; anomaly audit bo'lsa write | Moliyaviy holatni tuzatmaydi |
| Payment reconciliation scheduled unit | Read-only | `--no-audit`, journald output |
| Notification worker | Read/write | Outbox holati/attempt; moliyaviy yozuvlarga tegmaydi |
| Reminder timer | Read/write | Dedupe-keyli Notification intent yaratadi |
| Backup service | Read-only source | Online Backup API destinationga yozadi |
| Aiogram bot | DBga bevosita kirmaydi | Loopback API ishlatadi |
| Manual correction commands | Read/write | Operator permission/reason bilan |
