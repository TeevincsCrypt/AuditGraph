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
- 🟡 Pilot run (30 questions, stratified, seed 13)
- ⬜ Full 150-question run → `BENCHMARK_RESULTS.md` (may need a paid Groq tier; see the blockers below)
- ⬜ Accuracy, cost per question and latency per question reported from that run

## Product
- ✅ Ingestion with stages and history (tested on 8 demo files through the API)
- ✅ Corporate profiles, graph explorer, path discovery, timeline and compare, risk leads, investigator, PDF reports
  (render-tested against the live API with no console errors)
- ✅ Demo dataset is fictional, labelled in every file and in the UI, and kept in a separate namespace
- ✅ Unit tests (parsers, pipeline mapping, risk rules, scoring) and live HydraDB integration tests passing
- 🟡 Investigator retest after the demo reload
- ⬜ Browser end-to-end test script for the main flows

## Deployment
- 🟡 `deploy/Dockerfile` (HydraDB + API in one container); local image build and run in progress
- ⛔ Public backend host: needs a persistent container host (Render / Railway / Fly.io / a VM) with an account from the
  user. Vercel and Netlify functions cannot run HydraDB.
- ⬜ Frontend on Vercel with `NEXT_PUBLIC_API_URL` pointing at the backend; then test from a fresh browser
- ⬜ Set `AUDITGRAPH_API_KEY` on the public backend so uploads and resets need a key

## Go-to-market (50%)
- ✅ `docs/GO_TO_MARKET.md` (segments, positioning, proposed pricing, validation plan; no invented traction)
- ⬜ Short pitch (`docs/PITCH.md`)
- ⬜ X article draft (`docs/X_ARTICLE_DRAFT.md`). **Do not publish without the user's approval.**
- ⬜ Demo video (captions; Nigerian/African male voiceover; length per the organizer's rules, to be confirmed)

## Optional
- ⬜ SelfGraph OSS contribution, only if reproducible on a minimal case (candidate: type-alias vs entity-alias prompt
  confusion)
