# AuditGraph: answers for the submission form

Copy and paste into the form. Every number comes from committed result files in this repository.

## Links

| Field | Value |
|---|---|
| Project name | AuditGraph |
| Tagline | Connect the facts. Uncover the risks. |
| Track / industry | Finance |
| Live app | https://auditgraph.vercel.app |
| Backend API (health) | https://auditgraph-api-production.up.railway.app/api/health |
| GitHub repository | https://github.com/TeevincsCrypt/AuditGraph |
| Benchmark results (live) | https://auditgraph.vercel.app/benchmarks |
| Benchmark results (repo) | `BENCHMARK_RESULTS.md`, method in `BENCHMARK_METHODOLOGY.md`, rerun with `make eval` |
| Demo video | upload `demo/out/auditgraph-demo.mp4` (YouTube unlisted or Drive), then paste that link |

## Short description (one or two sentences)

AuditGraph turns filings, company registries, ownership records and transaction logs into a time-aware evidence graph
in HydraDB, built by SelfGraph. Analysts ask "who really controls this company, and what changed?" and get answers
that show the graph path and the source passage behind every claim.

## Long description

Corporate due diligence, KYB and audit work is still done by reading documents one at a time, but the risk usually
sits in the connections between documents: a director on both sides of a deal, a stake that was quietly restated, money
that flows in a circle. AuditGraph ingests PDFs, text filings, CSV and JSON. SelfGraph extracts typed entities and
relationships (ownership, directorships, transfers, filings) into HydraDB, where every fact keeps its source passage and
effective date.

On top of that graph you get:
- company profiles
- an interactive graph explorer with time travel
- multi-hop path discovery
- a timeline of every relationship version
- rule-based risk leads (shared directors, circular transactions, related parties, restated stakes), each with its rule
  text attached
- PDF reports
- a cited AI investigator

The investigator answers only from graph paths and passages it retrieved, and shows them. Visitors can explore a
fictional demo workspace or create a private workspace and upload their own documents. AuditGraph is free.

## How HydraDB and SelfGraph are used

- **HydraDB** (graph-node, built from source) is the only graph store, for the app and for the benchmark: entities,
  relationships, version history, evidence links and source chunks all live there.
- **SelfGraph** does the text-to-graph work: LLM extraction with a financial ontology (`insert.text`), entity
  resolution, contradiction handling, evidence links, and the graph reads (`neighbors`, `find_path`, `as_of`,
  `relations.versions`, `retrieve`).
- **One engine.** The retriever that wins the benchmark is the same code the product runs, in `backend/app/engine/`.
  Every upload is registered as Company → FILED → Filing, and the investigator routes each question to the right
  company and period before reading passages.
- **Proof:** `make proof` runs live checks (raw Cypher counts, a multi-hop path, evidence back to chunks, an `as_of`
  read). `backend/tests/test_hydradb_integration.py` has the live tests, with no mocks.

## Benchmark: FinanceBench, graph RAG vs vector RAG

Both systems got the same 84 real SEC filings, the same chunks, the same embedder, the same top-k, the same prompt,
the same answer LLM (`gpt-oss-20b` on Groq) and the same judge.

**Retrieval, all 150 questions:**

| | Vector RAG | Graph RAG (SelfGraph + HydraDB) |
|---|---|---|
| Correct filing retrieved | 74.0% | 90.0% |
| Passages from the correct filing | 37.2% | 87.7% |
| Gold evidence pages found | 26.3% | 65.0% |

**Answer accuracy, LLM judge, 69 of 150 questions answered so far:**

| | Vector RAG | Graph RAG |
|---|---|---|
| Answers judged correct | 10.1% | 44.9% |
| Exact numeric answers | 16.7% | 66.7% |
| Cost per question | $0.0002 | $0.0003 |
| Mean latency | 0.76 s | 0.88 s |

- **Paired on the same questions:** graph RAG alone was right on 25, vector RAG alone on 1. Exact McNemar test:
  p < 0.001.
- **Why partial:** the full run is limited by Groq's free daily token quota. `RESUME=1` continues it, and no result is
  hardcoded.

## Go-to-market

- **Who it's for:** compliance and KYB teams, due-diligence analysts, internal audit, forensic accountants, and
  investigative journalists.
- **The wedge:** a free hosted beta for individual investigators, then self-hosted team deployments for firms that
  can't send documents to a shared service.
- **Details:** `docs/GO_TO_MARKET.md`.
- **Status:** honestly stated as a hackathon prototype. There are no customers, revenue, partnerships or
  certifications yet.

## Tech stack

- Frontend: Next.js on Vercel.
- Backend: FastAPI on Railway, with HydraDB graph-node and a persistent volume.
- Graph: SelfGraph 0.3.1 over HydraDB.
- LLMs: Groq open-weight models (`gpt-oss-120b` for extraction and answers, `gpt-oss-20b` for benchmark answers,
  `qwen` as judge).
- Video: Playwright recording.

## Limitations (stated honestly)

- **Hosted beta on a free LLM tier:** it has document, size and daily-question limits.
- **Extraction can miss things:** LLM extraction can miss or mistype entities. Each upload shows its extraction
  warnings.
- **Risk leads need review:** they are leads for human review, not findings of wrongdoing.
- **The demo dataset is fictional,** and it is labelled as fictional everywhere.
- **The answer-accuracy run is partial** (69 of 150 questions), because of the free quota.
