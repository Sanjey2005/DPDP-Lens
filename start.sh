#!/usr/bin/env bash
# Start DPDP-Lens on this laptop: database and proxy in Docker, one scan worker and the
# web app here. Open http://127.0.0.1:8000/ when it says so. Ctrl+C stops the worker and
# the web app; `docker compose down` stops the database and proxy (data is kept).
set -euo pipefail
cd "$(dirname "$0")"

[ -f .env ] || { echo "No .env file. Copy .env.example to .env and fill it in."; exit 1; }
set -a; source .env; set +a
: "${POSTGRES_PASSWORD:?add POSTGRES_PASSWORD to .env}"
: "${DPDP_APP_DB_PASSWORD:?add DPDP_APP_DB_PASSWORD to .env}"
export DPDP_DATABASE_URL="postgresql+psycopg://dpdp_app:${DPDP_APP_DB_PASSWORD}@127.0.0.1:${DPDP_DB_PORT:-5433}/${POSTGRES_DB:-dpdp}"

touch data/deny-list.txt
docker compose up -d --wait db proxy
docker compose run --rm --build migrate
uv run playwright install chromium

mkdir -p results/raw
uv run dpdp worker --proxy "http://127.0.0.1:${DPDP_PROXY_PORT:-3128}" > results/raw/worker.log 2>&1 &
trap 'kill %1 2>/dev/null' EXIT

echo
echo "Invite code for sign-up (one use; run ./start.sh again for another):"
uv run dpdp invite create
echo
echo "Open http://127.0.0.1:${DPDP_API_PORT:-8000}/   (worker log: results/raw/worker.log)"
uv run dpdp serve
