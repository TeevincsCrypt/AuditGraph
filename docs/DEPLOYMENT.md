# Deployment

**Live:** frontend https://auditgraph.vercel.app · API https://auditgraph-api-production.up.railway.app/api/health
(Railway project `auditgraph`, service `auditgraph-api`, volume `auditgraph-data` on `/data`; Vercel project
`auditgraph`).

```
Browser ──► Next.js frontend (Vercel) ──HTTPS──► FastAPI + HydraDB (one container, persistent volume /data)
                                                   └─► Groq API (server-side key)
```

HydraDB is a stateful database process, so the backend needs a **container host with a persistent disk**: Render,
Railway, Fly.io or any VM with Docker. Vercel and Netlify functions cannot run it.

## What has been verified, and what has not
| Check | Status |
|---|---|
| Backend image builds and runs; HydraDB starts inside it; `/api/health` reports it connected | ✅ locally (sandbox build variant that adds the sandbox's TLS CA) |
| `X-API-Key` enforced on writes (401 without, 200 with) | ✅ locally |
| Private workspaces: demo writes refused for visitors (403), a workspace created in the UI can create an investigation and ingest a document into its own HydraDB namespace, its data is invisible to the demo and other workspaces, delete drops the namespace (0 nodes left) | ✅ locally (pytest + `make e2e`, 38/38); ✅ public 2026-12-14: `make e2e` 38/38 against Vercel + Railway |
| Filing routing (shared engine): uploads register Company → FILED → Filing; the investigator routes "auditor in 2024 vs 2025" to the right annual reports and shows the route | ✅ locally against HydraDB; ✅ public 2026-12-14 after a forced demo reload (all 8 jobs completed, 4 filings registered); public `make e2e` 38/38 |
| All 8 demo files ingest through SelfGraph + Groq into the container's HydraDB | ✅ locally |
| Data survives a container restart (volume on `/data`) | ✅ locally (50 entities, 8 jobs kept) |
| Memory with the demo loaded | ~131 MiB (idle, after graph, risk and PDF requests) |
| `deploy/Dockerfile` builds HydraDB from source at the tested commit `0deffbc` | Required: the published `ghcr.io/hydra-db/hydradb:0.5.0` predates hydra-db/hydradb#391 ("writes work after a restart" on the local store), which a single-container deployment with a volume depends on |
| Public deployment: Railway backend (HydraDB built from source, health check on `/api/health`) and Vercel frontend | ✅ 2026-12-13: `make e2e` against the public URLs passed 23/23 (every page, graph drawn from the live HydraDB, PDF); 401 on writes without the key; CORS allows the Vercel origin |

## 1. Backend container
Environment variables (set as secrets on the host, never in the repo):

| Variable | Value |
|---|---|
| `GROQ_API_KEY` | your Groq key (required for ingestion of narrative text and for the investigator) |
| `AUDITGRAPH_API_KEY` | a long random string; makes the shared demo workspace read-only for visitors and gates demo load/reset |
| `MAX_WORKSPACE_DOCS`, `MAX_WORKSPACE_INVESTIGATIONS` | optional hosted-beta limits per private workspace (default 20 and 50) |
| `MAX_EXTRACT_CHARS` | optional, largest narrative document (in characters) a private workspace may send to LLM extraction (default 80000) |
| `WORKSPACES_PER_IP_PER_DAY` | optional, how many private workspaces one network may create per day (default 5) |
| `CORS_ORIGINS` | the frontend URL, e.g. `https://auditgraph.vercel.app` |
| `PORT` | the port the host routes to (default 8000) |
| `GRAPH_USAGE_REPORT_ENABLED` | optional, `false` turns off HydraDB's anonymous usage reports |

Build and run anywhere with Docker:
```bash
docker build -f deploy/Dockerfile -t auditgraph-api .   # compiles HydraDB from source (Rust): allow 15-30 min
# To reuse a HydraDB image you already built from the same commit:
#   scripts/build_hydradb_image.sh   # prints the tag, e.g. auditgraph/hydradb:0deffbc91d26
#   docker build -f deploy/Dockerfile --build-arg HYDRADB_IMAGE=auditgraph/hydradb:0deffbc91d26 -t auditgraph-api .
docker run -d --name auditgraph -p 8000:8000 -v auditgraph-data:/data \
  -e GROQ_API_KEY=... -e AUDITGRAPH_API_KEY=... -e CORS_ORIGINS=https://<your-frontend> auditgraph-api
curl -s localhost:8000/api/health
curl -s -X POST -H "X-API-Key: $AUDITGRAPH_API_KEY" localhost:8000/api/demo/load   # synthetic demo data
```

Host notes (choose one):
- **Render:** New → Web Service → this repo, runtime Docker, Dockerfile path `deploy/Dockerfile`, add a persistent disk
  mounted at `/data` (disks need a paid instance), health check path `/api/health`.
- **Railway:** New service from the repo, set `RAILWAY_DOCKERFILE_PATH=deploy/Dockerfile`, add a volume at `/data`,
  and set `RAILWAY_RUN_UID=0` (Railway mounts volumes as root, and the image runs as a non-root user).
- **Fly.io:** `fly launch --dockerfile deploy/Dockerfile --no-deploy`, `fly volumes create data --size 1`, mount it at
  `/data` in `fly.toml`, `fly secrets set GROQ_API_KEY=... AUDITGRAPH_API_KEY=...`, `fly deploy`.
- **VM:** the `docker run` above behind a TLS reverse proxy (Caddy or nginx).

Run a single instance: the container holds the database.

## 2. Frontend on Vercel
Project root `frontend`, framework Next.js, environment variable `NEXT_PUBLIC_API_URL=https://<backend-host>`. The
backend already allows `https://*.vercel.app` origins; add a custom domain to `CORS_ORIGINS` if you use one.
Security note: that rule lets any page hosted on vercel.app call the API from a browser. Without workspace headers it
only reads the (synthetic) demo graph; a private workspace also needs its secret token, which lives only in the browser
that created it. For a deployment that holds private data, still remove the wildcard in `backend/app/main.py` and list
your exact origin in `CORS_ORIGINS`.

## Workspaces
- **Demo** (no headers): the shared fictional dataset in the `auditgraph-demo` namespace. Anyone can read it and ask
  the investigator; writes need the maintainer key (`X-API-Key`, entered once in **Settings → Maintainer key**).
- **Private workspaces**: `POST /api/workspaces` returns an id and a random token (only a SHA-256 hash of the token is
  stored). The browser keeps both in local storage and sends them as `X-Workspace` and `X-Workspace-Token`. Each
  workspace has its own HydraDB namespace (`auditgraph-user-<id>`) and its own investigations, notes, uploads and
  question history; another workspace's ids return 404. `DELETE /api/workspace` drops the namespace and every record.
  Settings shows a portable workspace key (`<id>.<token>`) to open the same workspace in another browser.
- Hosted-beta guards, because every workspace shares one Groq quota: per-workspace document and investigation caps, a
  character cap on narrative documents sent to extraction (structured CSV/JSON registers are mapped without the LLM),
  one extraction at a time across workspaces, a daily question cap per network, and a cap on new workspaces per
  network. The UI tells users not to upload confidential or personal data: documents go to a third-party LLM.

## 3. Verify the deployment
```bash
WEB_URL=https://<frontend> API_URL=https://<backend> make e2e            # every page, graph, PDF
WEB_URL=https://<frontend> API_URL=https://<backend> E2E_LLM=1 make e2e  # plus one investigator question
```
A deployment is reported as working only after this passes against the public URLs.
