#!/usr/bin/env bash
# Container entrypoint: start HydraDB (loopback only, token auth), wait until ready, then serve the API.
set -euo pipefail
cd /app
mkdir -p "$HYDRADB_DIR" "$AUDITGRAPH_DATA_DIR"
./scripts/hydradb_local.sh
cd backend
exec /opt/venv/bin/uvicorn app.main:app --host 0.0.0.0 --port "${PORT:-8000}" --proxy-headers --forwarded-allow-ips='*'
