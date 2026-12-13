#!/usr/bin/env bash
# Start a single local HydraDB development node (plaintext, loopback only).
# Uses the graph-node binary (HYDRADB_BIN) built from https://github.com/hydra-db/hydradb
# (v0.5.0, `cargo build --release --features server-runtime --bin graph-node`),
# or falls back to the official Docker image ghcr.io/hydra-db/hydradb:0.5.0.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
DATA="${HYDRADB_DIR:-$ROOT/.hydradb}"
PORT="${HYDRADB_BOLT_PORT:-7687}"
HTTP_PORT="${HYDRADB_HTTP_PORT:-8443}"
ADMIN_PORT="${HYDRADB_ADMIN_PORT:-9090}"
BIN="${HYDRADB_BIN:-$(command -v graph-node || echo /opt/hydradb/bin/graph-node)}"
mkdir -p "$DATA/store" "$DATA/cache"
if [ ! -s "$DATA/auth-token" ]; then
  head -c 32 /dev/urandom | od -An -tx1 | tr -d ' \n' > "$DATA/auth-token"
  chmod 600 "$DATA/auth-token"
fi
if curl -fsS "http://127.0.0.1:$ADMIN_PORT/readyz" >/dev/null 2>&1; then echo "HydraDB already ready"; exit 0; fi
if [ -x "$BIN" ]; then
  export CLOUD_PROVIDER=local LOCAL_PATH="$DATA/store"
  export GRAPH_NAMESPACE=default GRAPH_ID=default GRAPH_CELL_ID=cell-0 GRAPH_CELLS=cell-0
  export GRAPH_NODE_ID=node-0 GRAPH_BOLT_NODE_ADDRESSES="node-0=127.0.0.1:$PORT"
  export GRAPH_ADVERTISED_BOLT_ADDR="127.0.0.1:$PORT"
  export GRAPH_BOLT_ADDR="127.0.0.1:$PORT" GRAPH_HTTP_ADDR="127.0.0.1:$HTTP_PORT" GRAPH_ADMIN_ADDR="127.0.0.1:$ADMIN_PORT"
  export GRAPH_DATA_CACHE_DIR="$DATA/cache"
  export GRAPH_AUTH_TOKEN_FILE="$DATA/auth-token" GRAPH_ALLOW_PLAINTEXT=true
  export GRAPH_WAL_FLUSH_INTERVAL_MS="${GRAPH_WAL_FLUSH_INTERVAL_MS:-1}"
  export RUST_MIN_STACK=33554432
  nohup "$BIN" > "$DATA/node.log" 2>&1 &
  echo $! > "$DATA/node.pid"
else
  docker run -d --name auditgraph-hydradb \
    -p 127.0.0.1:$PORT:7687 -p 127.0.0.1:$HTTP_PORT:8443 -p 127.0.0.1:$ADMIN_PORT:9090 \
    -v "$DATA/store:/data" -v "$DATA/auth-token:/run/secrets/auth-token:ro" \
    -e CLOUD_PROVIDER=local -e LOCAL_PATH=/data -e GRAPH_NAMESPACE=default -e GRAPH_ID=default \
    -e GRAPH_CELL_ID=cell-0 -e GRAPH_CELLS=cell-0 -e GRAPH_NODE_ID=node-0 \
    -e GRAPH_ADVERTISED_BOLT_ADDR=127.0.0.1:$PORT -e GRAPH_BOLT_NODE_ADDRESSES=node-0=127.0.0.1:$PORT \
    -e GRAPH_AUTH_TOKEN_FILE=/run/secrets/auth-token -e GRAPH_ALLOW_PLAINTEXT=true \
    -e GRAPH_WAL_FLUSH_INTERVAL_MS=1 -e RUST_MIN_STACK=33554432 \
    ghcr.io/hydra-db/hydradb:0.5.0
fi
for i in $(seq 1 60); do
  if curl -fsS "http://127.0.0.1:$ADMIN_PORT/readyz" >/dev/null 2>&1; then echo "HydraDB READY on bolt://127.0.0.1:$PORT"; exit 0; fi
  sleep 1
done
echo "HydraDB did not become ready; see $DATA/node.log" >&2; tail -20 "$DATA/node.log" >&2 || true; exit 1
