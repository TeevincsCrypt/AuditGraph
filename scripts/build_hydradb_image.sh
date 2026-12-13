#!/usr/bin/env bash
# Build a HydraDB image from source when ghcr.io/hydra-db/hydradb cannot be pulled, using HydraDB's own Dockerfile
# at a pinned commit. Produces a local image tag to pass to deploy/Dockerfile as --build-arg HYDRADB_IMAGE=...
#
# Alternative for a machine that already built graph-node from source (see docs/TECHNICAL_RESEARCH.md): pass
# HYDRADB_BIN=/path/to/graph-node to package that binary on the same Ubuntu 24.04 runtime base instead.
set -euo pipefail
COMMIT="${HYDRADB_COMMIT:-0deffbc91d262b34048e55af75ed08c80fab4449}"
TAG="auditgraph/hydradb:${COMMIT:0:12}"
WORK="$(mktemp -d)"
if [ -n "${HYDRADB_BIN:-}" ]; then
  cp "$HYDRADB_BIN" "$WORK/graph-node"
  cat > "$WORK/Dockerfile" <<'EOF'
FROM ubuntu:24.04
RUN apt-get update && apt-get install -y --no-install-recommends ca-certificates libcypher-parser-dev libgraphblas-dev && rm -rf /var/lib/apt/lists/*
COPY graph-node /usr/local/bin/graph-node
ENTRYPOINT ["/usr/local/bin/graph-node"]
EOF
else
  git clone --filter=blob:none https://github.com/hydra-db/hydradb "$WORK/src"
  git -C "$WORK/src" checkout --quiet "$COMMIT"
  docker build --target runtime --build-arg GIT_SHA="$COMMIT" -t "$TAG" "$WORK/src"
  echo "Built $TAG from hydra-db/hydradb@$COMMIT"; exit 0
fi
docker build -t "$TAG" "$WORK"
echo "Built $TAG (graph-node from $HYDRADB_BIN, $( "$HYDRADB_BIN" --version 2>/dev/null | head -1 ))"
