# AuditGraph backend: HydraDB graph-node + FastAPI in one container, for hosts that run one Docker service with a
# persistent disk mounted at /data (Railway, Render, Fly.io, a VM...).
#
#   docker build -f deploy/Dockerfile -t auditgraph-api .
#   docker run -p 8000:8000 -v auditgraph-data:/data -e GROQ_API_KEY=... -e AUDITGRAPH_API_KEY=... auditgraph-api
#
# HydraDB is built from source at the commit AuditGraph is tested against (HydraDB's own build steps: Rust 1.99.0,
# LAGraph 1.0.2 static, `cargo build --locked --release --features server-runtime --bin graph-node`). The published
# ghcr.io/hydra-db/hydradb:0.5.0 image predates a fix this deployment needs: "Support conditional updates on the local
# store so writes work after a restart" (hydra-db/hydradb#391). To skip the source build, pass an image that contains
# that fix (graph-node at /usr/local/bin/graph-node, Ubuntu 24.04), e.g. one from scripts/build_hydradb_image.sh:
#   docker build -f deploy/Dockerfile --build-arg HYDRADB_IMAGE=auditgraph/hydradb:0deffbc91d26 -t auditgraph-api .
ARG HYDRADB_IMAGE=hydradb-source

FROM ubuntu:24.04 AS hydradb-source
ARG HYDRADB_COMMIT=0deffbc91d262b34048e55af75ed08c80fab4449
ARG RUST_VERSION=1.99.0
ENV DEBIAN_FRONTEND=noninteractive CARGO_HOME=/usr/local/cargo RUSTUP_HOME=/usr/local/rustup \
    PATH=/usr/local/cargo/bin:${PATH} LAGRAPH_LIB_DIR=/opt/lagraph/lib GIT_SHA=${HYDRADB_COMMIT} GIT_BRANCH=main
RUN apt-get update && apt-get install -y --no-install-recommends \
      build-essential ca-certificates clang cmake curl git libclang-dev \
      libcypher-parser-dev libffi-dev libgraphblas-dev pkg-config && \
    curl --proto '=https' --tlsv1.2 -sSf https://sh.rustup.rs | \
      sh -s -- -y --profile minimal --default-toolchain "${RUST_VERSION}" && \
    rm -rf /var/lib/apt/lists/*
WORKDIR /src
RUN git init -q && git remote add origin https://github.com/hydra-db/hydradb.git && \
    git fetch -q --depth 1 origin "${HYDRADB_COMMIT}" && git checkout -q FETCH_HEAD && \
    bash scripts/install_lagraph.sh /opt/lagraph
RUN cargo build --locked --release --features server-runtime --bin graph-node && \
    strip --strip-debug target/release/graph-node && \
    install -m 0755 target/release/graph-node /usr/local/bin/graph-node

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
# /data is the persistent volume (mounted by the host; no VOLUME line, which some hosts reject).
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s --start-period=60s CMD curl -fsS "http://127.0.0.1:${PORT}/api/health" || exit 1
CMD ["bash", "deploy/start.sh"]
