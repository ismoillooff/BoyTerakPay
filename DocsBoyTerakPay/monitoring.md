# Production monitoring

Public `/api/v1/health/` faqat liveness/readiness va DB holatini qaytaradi;
ichki topologiya yoki navbat tafsilotlarini oshkor qilmaydi. Authenticated
`/api/v1/admin/operations/system-health/` quyidagilarni bir joyda beradi:

- DB;
- local backup freshness/checksum/integrity va offsite configured holati;
- billing freshness/missing charges;
- stale pending payments;
- notification queue/dead-letter/stuck processing;
- disk free bytes va threshold.

Default thresholdlar: disk warning 85%, critical 95%; backup 36 soat;
payment pending 30 daqiqa; notification pending/stuck 10 daqiqa. Barchasi
environment orqali boshqariladi.

## Off-host uptime probe

`deploy/scripts/external-monitor.py` production serverning o'zida emas,
alohida monitoring hostida cron, systemd yoki mavjud monitoring agent orqali
ishga tushiriladi:

```bash
python3 external-monitor.py
```

U public frontend, API health, CLICK/Payme callback route reachability va TLS
expiry'ni tekshiradi. Provider endpointlariga GET yuboradi va xavfsiz
auth/method rejectionni kutadi; soxta callback yoki moliyaviy mutatsiya yo'q.
Exit 1 alert manbai. TLS 21 kundan kam qolsa check yiqiladi.

Infra monitoring quyidagilarni ham kuzatishi kerak:

```text
systemctl is-active boyterakpay-api boyterakpay-bot
systemctl is-active boyterakpay-notification-worker
systemctl is-failed boyterakpay-billing boyterakpay-reconcile
systemctl is-failed boyterakpay-payments-reconcile boyterakpay-backup
systemctl list-timers boyterakpay-*
```

External runner/alert destination credentiali repositoryga kiritilmaydi.
Uptime service hali ulanmagan bo'lsa bu deployment infratuzilma blockeri,
BoyTerakPay kodi ichidagi yashirin muvaffaqiyat deb belgilanmaydi.
