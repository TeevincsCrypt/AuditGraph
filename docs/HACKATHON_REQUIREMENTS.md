# Hackathon requirements — Prove It: The HydraDB Hackathon

This page traces each event requirement to where AuditGraph meets it. It only records facts given in the event brief. **No
submission portal, form or deadline time is assumed.** Confirm those on the organizer's official channel before submitting.

## Event facts (from the brief)

| Item | Value |
|---|---|
| Organizer | HydraDB |
| Dates | 13–15 December 2026, starting 09:00 IST (04:30 WAT), 48-hour window |
| Prizes | $500 / $250 / $150; $50 best SelfGraph OSS contribution; $50 best X article |
| Track chosen | **Finance** |
| Judging | **Engineering 50%**, **Go-to-market 50%** |
| Mandatory technology | **HydraDB** as the graph database; **SelfGraph** to turn text into the graph |

## The benchmark rule

> Pick a public benchmark for your use case, with real documents, gold answers and an official test split. Beat vector RAG
> on the same text with the same LLM. Report accuracy, plus cost and latency per question. `make eval` should rerun every
> number.

| Requirement | How AuditGraph meets it | Where |
|---|---|---|
| Public benchmark for the use case | FinanceBench (Patronus AI): questions about real SEC filings | `BENCHMARK_METHODOLOGY.md` |
| Real documents | 84 real 10-K, 10-Q, 8-K and earnings PDFs, pinned to upstream commit `cc39aeb` | `benchmarks/scripts/download_financebench.sh` |
| Gold answers | 150 human-written gold answers with evidence pages | `fb_repo/data/financebench_open_source.jsonl` |
| Official test split | The released open-source split (150 questions). FinanceBench publishes no train/dev split, so all 150 are the test set. | Methodology |
| Same text | Both systems read the same 21,768 token-exact chunks. The graph's Chunk nodes in HydraDB were verified byte-identical to the vector index chunks. | `fbench/build_graph.py` |
| Same LLM | The same answer model, prompt, temperature, context budget (top-k) and judge for both systems | `benchmarks/configurations/financebench.json` |
| Accuracy | LLM-judged correctness vs gold, numeric exact match, filing hit rate and evidence-page recall | `results/latest.json` |
| Cost per question | Token counts × the provider's published prices | same |
| Latency per question | Mean, p50 and p95, with retrieval and generation split; rate-limit queueing excluded and reported separately | same |
| `make eval` reruns every number | `make eval` downloads, prepares, builds the graph, runs both systems, judges and writes the tables. No number is hand-entered. | `Makefile` |

## Mandatory technology — genuine use

| Requirement | Evidence |
|---|---|
| HydraDB is the graph database | HydraDB 0.5.0 is built from source (`hydra-db/hydradb`) and runs as `graph-node` (Bolt 7687). Every graph read and write in the app and the benchmark goes through `selfgraph.HydraDBStore`. There is no other graph database in the code path; SQLite appears only in isolated unit tests. |
| Verifiable | `scripts/integration_proof.py` runs a live 10-point proof (`docs/integration_proof_output.json`), including raw Cypher counts read back from HydraDB. `backend/tests/test_hydradb_integration.py` exercises a live node with no mocks. |
| SelfGraph performs the text-to-graph work | Narrative filings go through `graph.insert.text(...)`: SelfGraph chunks, extracts entities and relations with the LLM, resolves, applies contradiction handling, and writes evidence-linked facts. Registers go through `graph.insert.facts(...)`. |
| SelfGraph features used for real | Typed schema and ontology, entity resolution, supersession (`max_count`), time-travel (`as_of`, `relations.versions`), `neighbors`, `find_path`, `retrieve`, and evidence back to chunks |

## Product requirements (from the brief) → status

The **Status** column is updated only after a feature is tested. See `docs/SUBMISSION_CHECKLIST.md` for the live checklist.

| Requirement | Implementation |
|---|---|
| Document ingestion (PDF/CSV/JSON/TXT) with stages and history | `POST /api/ingest`; stages Uploaded → Validating → Extracting → Processing → Resolving entities → Building graph → Persisting → Completed/Failed; Data Sources page |
| Corporate relationship intelligence | `/api/corporate/{id}` (owners, holdings tree, board/officers current & former); Corporate Intelligence page |
| Filing analysis, historical relationships, contradiction detection | SelfGraph supersession and version history; `stake_conflicts` rule; Timeline page |
| Multi-hop path discovery from real graph paths | `/api/path` uses SelfGraph `find_path` over HydraDB; Graph Explorer path finder |
| Risk intelligence (8 indicator families) | `backend/app/analytics/risk.py`; rules are documented in each indicator |
| AI Investigator (Groq) with answer, entities, path, sources, history, confidence, follow-ups | `backend/app/investigation/investigator.py`; citations are validated against the retrieved evidence |
| Graph Explorer on real data | React Flow over `/api/graph` and `/api/entities/{id}/subgraph` |
| Timeline + two-date compare | `/api/timeline`, `/api/compare` |
| Evidence / source attribution | Every relation links to `source_id` and the exact chunk text stored in HydraDB |
| PDF reports | `/api/report.pdf`, `/api/investigations/{id}/report.pdf` |
| Benchmarks page, Settings | Benchmarks reads `benchmarks/results/latest.json`; Settings shows live health |
| Synthetic demo data kept separate from the benchmark | Demo namespace `auditgraph-demo`, every file stamped "FICTIONAL"; benchmark namespace `financebench` |

## Non-negotiable rules we hold ourselves to

- No fabricated integrations, benchmark numbers, financial facts, sources, customers, revenue or testimonials.
- Vector RAG is not weakened: same chunks, same embedder, exact cosine search over all chunks, same k, same prompt and LLM.
- Mocks are used only in isolated unit tests and are never presented as proof of the HydraDB integration.
- The X article is a draft and will **not** be published without the user's approval.
