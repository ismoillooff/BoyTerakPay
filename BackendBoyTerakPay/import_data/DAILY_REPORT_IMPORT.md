# Historical cash reports: 3–4 October 2026

Production: `boyterak.nyrosoft.uz`, market ID 2 (`BOYTERAK EKO BOZORI`).
Source: `daily_reports_2026_10.json`, supplied 33-row reports. Existing 1 October receipts establish the approved place/tenant mappings and thousand-UZS scale.

Applied through `create_payment` / `confirm_payment`, with existing collector ID 35 (Primov Laziz Toshmurodovich), administrative actor ID 5. Source `ADMIN_MANUAL` records retrospective entry. `paid_at` is local noon on the report date because exact collection times were not supplied; audit explicitly records date-only precision. Creation and confirmation timestamps remain actual import times.

- 2026-10-03: 32 confirmed cash payments, 7,365,000 UZS.
- 2026-10-04: 30 confirmed cash payments, 6,865,000 UZS.
- 2026-10-01: already present, 32 confirmed cash payments, 7,115,000 UZS; not imported again.

Monthly-payment and day-off rows create no payment; their original statuses are retained in the JSON and report import audit metadata. Contractual charges/rates are not inferred from receipt amounts; FIFO allocation uses the existing payment service. No handover or cashbox receipt is fabricated from a daily collection report.

Known existing identity discrepancy: row 22 is named Султонов Обид Юлдошевич in the source, but places 32/33 currently belong to the tenant account Султонов Дониёр Юлдошевич. Imported receipts retain the previous 1 October place/tenant mapping; the exact source trader name is retained in payment notes and audit. Resolving this ownership requires a separate verified business decision; user credentials and contract ownership were not changed by the import.

Pre-import backup: `boyterakpay-20261005T031856+0500.sqlite3`, SHA256 `47b41e2f62b043b00ae0dcae95a073a2ccdfb71f90d892e2f28f62f1bcdc9617`.

Command (backup first):

```sh
DJANGO_SETTINGS_MODULE=config.settings.prod venv/bin/python manage.py import_daily_reports \
  import_data/daily_reports_2026_10.json --date 2026-10-03 --date 2026-10-04 \
  --market-id 2 --collector-id 35 --actor-id 5 --reference-date 2026-10-01 \
  --source-unit thousand-uzs --dry-run
```

Use `--apply` instead of `--dry-run` to commit. The whole batch is transactional. Repeated import verifies existing receipts and creates none. Conflicting source digests, amounts or mappings fail rather than overwrite financial history.

Validation: isolated production snapshot import; repeated import preserved payment/allocation/credit counts; changed source rejected with rollback; each new payment conserved amount = allocation + credit. Production repeat created 0 payments. Live authenticated Reports API returned exact totals for all three report dates. Reports and report CSV now filter `business_date` rather than entry `created_at`; regression suite: 15 tests passed. Backend gracefully reloaded after checks.

The accidentally published report section was removed from the unrelated `boyterak.uz` marketing site.
