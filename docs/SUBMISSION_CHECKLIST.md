# Submission checklist

Legend: ✅ done and verified · 🟡 built, verification pending · ⛔ blocked (reason given) · ⬜ not started.
An item is ticked only after it has been tested. The submission portal and deadline time are **not** assumed; confirm
them on HydraDB's official channel.

## Mandatory technology
- ✅ HydraDB is the graph database: a live node is built from source, and every graph read and write goes through it
  (`make proof`, `backend/tests/test_hydradb_integration.py`)
- ✅ SelfGraph does the text-to-graph: LLM extraction on narrative filings, typed facts from registers, all written to
  HydraDB
- ✅ No substitute database, and no mocks presented as integration

## Benchmark (Engineering 50%)
- ✅ Public benchmark with real documents, gold answers and the released split (FinanceBench, 150 questions, 84 PDFs)
- ✅ Same text, chunker, embedder, k, prompt, answer LLM and judge for both systems
- ✅ HydraDB chunk text verified byte-identical to the baseline chunks (1000/1000 sampled)
- ✅ `make eval` runs the whole pipeline; no hand-entered numbers
- ✅ Retrieval-only eval on all 150 questions, zero LLM tokens (`make eval-retrieval`): evidence-page recall@5
  26.3% (vector) vs 65.0% (graph); 3 graph fallbacks
- ✅ Earlier pilot on gpt-oss-120b (`benchmarks/outputs/pilot30b`) stopped at the daily cap; superseded by the
  gpt-oss-20b run below and not reported as a result
- 🟡 Full 150-question run `full-gptoss20b` on Groq's **free tier** (decided): about 33 questions per day before the
  200K tokens/day cap pauses it; resumed daily with `RESUME=1 EVAL_RUN_ID=full-gptoss20b`. Day 1: 34 of 150 questions
  (first 30 stratified), committed and labelled partial. Whatever is finished at the deadline is submitted as partial
- 🟡 Accuracy, cost per question and latency per question reported from that run (partial so far)

## Product
- ✅ Ingestion with stages and history (tested on 8 demo files through the API)
- ✅ Corporate profiles, graph explorer, path discovery, timeline and compare, risk leads, investigator, PDF reports
  (render-tested against the live API with no console errors)
- ✅ Demo dataset is fictional, labelled in every file and in the UI, and kept in a separate namespace
- ✅ Unit tests (parsers, pipeline mapping, risk rules, scoring) and live HydraDB integration tests passing
- ✅ One engine: the investigator runs the benchmark's filing routing (`backend/app/engine`) on uploads; verified on
  the hosted demo after a forced reload (questions about 2024 vs 2025 route to the right annual report)
- ✅ Scaled amounts stored as full numbers (GBP 58 million → 58000000), unit-tested and checked on a real ingest
- ✅ Browser end-to-end smoke test (`make e2e`): every page renders with no uncaught errors or API 5xx, the graph
  draws HydraDB nodes, the PDF report downloads (23/23 passing locally; `E2E_LLM=1` adds an investigator question). It
  caught and we fixed a real Overview crash

## Deployment
- ✅ Container image (HydraDB + API in one container) built and run locally: HydraDB starts inside it, `/api/health`
  reports it connected, `X-API-Key` is enforced (401 without, 200 with), and all 8 demo files ingest through SelfGraph
  + Groq into the container's HydraDB (risk summary identical to the local run: 5 high / 12 medium / 11 low).
  Tested with a sandbox build variant that adds the sandbox's TLS CA; `deploy/Dockerfile` itself still needs a build on
  the real host
- ✅ Public backend on Railway: https://auditgraph-api-production.up.railway.app (HydraDB built from source at the
  tested commit, persistent volume, admin key set)
- ✅ Frontend on Vercel: https://auditgraph.vercel.app (landing) and `/overview` (app); after the light-theme redesign, `make e2e` against both public URLs passed 28/28 (adds landing-page checks)
- ⛔ `GROQ_API_KEY` on Railway: only the user can add it. Until then the live demo holds the four structured files
  (registry, ownership, officers, transactions); the narrative filings and the investigator need the key
- ✅ `AUDITGRAPH_API_KEY` set on the public backend: the demo workspace is read-only for visitors (403)
- ✅ Private workspaces for real users: own HydraDB namespace and records, token-protected, deletable, hosted-beta limits

## Go-to-market (50%)
- ✅ `docs/GO_TO_MARKET.md` (segments, positioning, distribution, validation plan; AuditGraph is free; no invented traction)
- 🟡 Short pitch (`docs/PITCH.md`): written; LLM accuracy slot filled after the full run
- 🟡 X article draft (`docs/X_ARTICLE_DRAFT.md`): written; stays a draft. **Not published; do not publish without the user's approval.**
- 🟡 Demo video script with captions (`docs/DEMO_VIDEO_SCRIPT.md`, `docs/demo_captions.srt`). ⛔ Decided: the
  Nigerian/African male voiceover is recorded by a person (recording guide in the script); not recorded yet; length per
  the organizer's rules, to be confirmed

## Optional
- ⬜ SelfGraph OSS contribution, only if reproducible on a minimal case (candidate: type-alias vs entity-alias prompt
  confusion)
