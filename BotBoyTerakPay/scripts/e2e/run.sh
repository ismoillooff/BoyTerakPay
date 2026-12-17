#!/usr/bin/env bash
# Bot 2.0 — izolyatsiyalangan jonli E2E (122–123-bo'limlar).
#
# Production bazaga, .env ga va servislarga TEGMAYDI:
#   * vaqtinchalik SQLite (mktemp), test sirlari (config.settings.test);
#   * backend vaqtincha 127.0.0.1:$PORT da ko'tariladi va oxirida to'xtatiladi.
#
# Foydalanish:  BE_PY=/path/backend-venv/bin/python BOT_PY=/path/bot-venv/bin/python \
#               PORT=8015 scripts/e2e/run.sh
# Ikkala venv'da dev bog'liqliklari (pytest, pytest-django / pytest-asyncio) bo'lishi kerak.
set -euo pipefail

HERE="$(cd "$(dirname "$0")" && pwd)"
BOT_DIR="$(cd "$HERE/../.." && pwd)"
BE_DIR="$(cd "$BOT_DIR/../BackendBoyTerakPay" && pwd)"
PORT="${PORT:-8015}"
BE_PY="${BE_PY:?backend venv python kerak}"
BOT_PY="${BOT_PY:?bot venv python kerak}"

if ss -ltn | grep -q ":$PORT "; then echo "Port $PORT band" >&2; exit 1; fi

WORK="$(mktemp -d)"
export E2E_DB="$WORK/e2e.sqlite3" DJANGO_SETTINGS_MODULE=e2e_settings PYTHONPATH="$HERE:$BE_DIR"
cleanup() { [[ -n "${SERVER:-}" ]] && kill "$SERVER" 2>/dev/null || true; rm -rf "$WORK"; }
trap cleanup EXIT

cd "$BE_DIR"
"$BE_PY" manage.py migrate -v0
"$BE_PY" "$HERE/seed.py"
"$BE_PY" manage.py runserver "127.0.0.1:$PORT" --noreload >"$WORK/server.log" 2>&1 &
SERVER=$!
for _ in $(seq 1 40); do curl -sf "http://127.0.0.1:$PORT/api/v1/health/" >/dev/null && break; sleep 0.5; done

cd "$BOT_DIR"
E2E_API_ROOT="http://127.0.0.1:$PORT/api/v1" E2E_INTERNAL_TOKEN="test-internal-bot-token" \
  "$BOT_PY" -m pytest tests/test_live_e2e.py -v

cd "$BE_DIR"
"$BE_PY" "$HERE/verify.py"
