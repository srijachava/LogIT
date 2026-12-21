#!/usr/bin/env bash
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"
mkdir -p .local
PG_BIN="${PG_BIN:-/opt/homebrew/opt/postgresql@17/bin}"
test -f .env && test -d .local/postgres && test -x .venv/bin/uvicorn || {
  echo "Initialize PostgreSQL, the project environment, and dependencies first. See README.md."
  exit 1
}
if ! "$PG_BIN/pg_ctl" -D .local/postgres status >/dev/null 2>&1; then
  "$PG_BIN/pg_ctl" -D .local/postgres -l .local/postgres.log -o "-p 55432 -h 127.0.0.1 -k $ROOT/.local" start
fi
if ! redis-cli -p 56379 ping >/dev/null 2>&1; then
  redis-server --bind 127.0.0.1 --port 56379 --dir "$ROOT/.local" --appendonly yes --daemonize yes --pidfile "$ROOT/.local/redis.pid" --logfile "$ROOT/.local/redis.log"
fi
if grep -q '^OPENAI_BASE_URL=http://127.0.0.1:11435/v1' .env && ! curl -fsS http://127.0.0.1:11435/api/tags >/dev/null 2>&1; then
  OLLAMA_MODELS="$ROOT/.local/models" OLLAMA_HOST=127.0.0.1:11435 nohup ollama serve >.local/ollama.log 2>&1 &
fi
if ! curl -fsS http://127.0.0.1:8000/api/health >/dev/null 2>&1; then
  (cd backend; nohup ../.venv/bin/python -m uvicorn app.main:app --host 127.0.0.1 --port 8000 >../.local/api.log 2>&1 &)
fi
for attempt in {1..20}; do
  if curl -fsS http://127.0.0.1:8000/api/health >/dev/null 2>&1; then break; fi
  sleep 1
done
curl -fsS http://127.0.0.1:8000/api/health >/dev/null || { echo "API startup failed; see .local/api.log"; exit 1; }
if [[ -s .local/backend-ingest.key ]]; then
  nohup .venv/bin/python scripts/monitor-local.py >>.local/backend-monitor.log 2>&1 &
fi
if ! (cd backend; ../.venv/bin/python -m celery -A app.worker:celery inspect ping --timeout=2 >/dev/null 2>&1); then
  (cd backend; nohup ../.venv/bin/python -m celery -A app.worker:celery worker --pool=solo --beat --schedule=../.local/celerybeat-schedule --loglevel=INFO >../.local/worker.log 2>&1 &)
fi
if ! curl -fsS http://127.0.0.1:3001/api/health >/dev/null 2>&1; then
  (cd frontend; npm run build && nohup npm start -- --hostname 127.0.0.1 --port 3001 >../.local/web.log 2>&1 &)
fi
for attempt in {1..30}; do
  if curl -fsS http://127.0.0.1:3001/api/health >/dev/null 2>&1; then echo "IncidentIQ: http://localhost:3001/"; exit 0; fi
  sleep 1
done
echo "Frontend startup failed; see .local/web.log"
exit 1
