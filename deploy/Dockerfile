# AuditGraph backend: HydraDB graph-node + FastAPI in one container, for hosts that run one Docker service with a
# persistent disk mounted at /data (Render, Railway, Fly.io, a VM...).
#
#   docker build -f deploy/Dockerfile -t auditgraph-api .
#   docker run -p 8000:8000 -v auditgraph-data:/data -e GROQ_API_KEY=... -e AUDITGRAPH_API_KEY=... auditgraph-api
#
# HYDRADB_IMAGE is the official HydraDB image (graph-node at /usr/local/bin/graph-node, Ubuntu 24.04 runtime).
# Override it only with an image built from hydra-db/hydradb source, e.g. scripts/build_hydradb_image.sh.
ARG HYDRADB_IMAGE=ghcr.io/hydra-db/hydradb:0.5.0
FROM ${HYDRADB_IMAGE} AS hydradb

FROM ubuntu:24.04
ENV DEBIAN_FRONTEND=noninteractive PYTHONUNBUFFERED=1 RUST_MIN_STACK=33554432 \
    HYDRADB_DIR=/data/hydradb HYDRADB_TOKEN_FILE=/data/hydradb/auth-token AUDITGRAPH_DATA_DIR=/data/app \
    HYDRADB_BIN=/usr/local/bin/graph-node PORT=8000
RUN apt-get update && apt-get install -y --no-install-recommends \
      ca-certificates curl git libcypher-parser-dev libgraphblas-dev python3 python3-venv && \
    rm -rf /var/lib/apt/lists/*
COPY --from=hydradb /usr/local/bin/graph-node /usr/local/bin/graph-node
WORKDIR /app
COPY backend/requirements-api.txt backend/requirements-api.txt
RUN python3 -m venv /opt/venv && /opt/venv/bin/pip install --no-cache-dir -r backend/requirements-api.txt
COPY backend/app backend/app
COPY datasets/demo datasets/demo
COPY benchmarks/results benchmarks/results
COPY scripts/hydradb_local.sh scripts/hydradb_local.sh
COPY deploy/start.sh deploy/start.sh
RUN useradd --uid 10001 --create-home app && mkdir -p /data && chown -R app:app /data /app
USER app
VOLUME ["/data"]
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s --start-period=60s CMD curl -fsS "http://127.0.0.1:${PORT}/api/health" || exit 1
CMD ["bash", "deploy/start.sh"]
