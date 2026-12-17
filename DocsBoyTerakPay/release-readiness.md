# Release readiness manifest

Updated: 2026-09-15. This manifest contains no credential values.

| Gate | Result |
|---|---|
| Revision/worktree | `330a374a2adb`, `feat/payments-payme-click`; reviewed dirty worktree, release commit not created |
| Production migrations | PASS — 55 applied, including audit `0008/0009`, cashbox `0002`, payments `0004`, notifications `0002` |
| Fresh database | PASS — migrate from zero and SQLite integrity check |
| Migration drift | PASS — no model changes detected |
| Django deploy check | PASS — one documented HSTS-preload silence |
| Backend | PASS — 618 tests, zero failures; 92% coverage (critical payment paths 87–95%) |
| Mini App | PASS — typecheck, lint gate, 9 unit tests, build, 6 Playwright tests; 12/12 repeated browser run |
| Admin | PASS — typecheck, lint gate, 17 unit tests, build, 4 Playwright tests |
| Bot | PASS — compile/import, dependency consistency, `/start` and binding cases in backend suite |
| Production dependencies | PASS — both frontend `npm audit --omit=dev`: zero vulnerabilities; Python `pip check`: clean |
| Local backup | PASS — online snapshot, checksum, integrity, retention/locking tests, active timer |
| Restore drill | PASS — isolated restored DB, migrations, Django boot, representative reads, health HTTP 200 |
| Off-host backup | EXTERNAL INFRA BLOCKER — age-encrypted adapter is tested; destination and public recipient are not configured |
| Notifications | PARTIAL OPERATIONAL — durable worker active; 0 pending/stuck, 16 stale skipped, 5 recent deliveries dead due Telegram HTTP 400 across two linked users |
| Reminders | PASS — idempotent engine installed; timer active, next run scheduled in Asia/Tashkent |
| Monitoring | PARTIAL OPERATIONAL — public/internal health and external probe implemented; probe passes, but independent off-host scheduler is not configured |
| CLICK | PASS — frozen production flow, automated regression, callback/DNS/TLS/reachability checks |
| Payme | INTERNAL PASS / EXTERNAL BLOCKER — fiscal merchant values and controlled production authorization unavailable |
| Nginx/systemd | PASS — `nginx -t`, unit verification, core services/timers active |

Full platform launch remains **NO-GO** until the explicit external/operational gates
above are closed. The CLICK-backed financial core remains deployed and healthy.
