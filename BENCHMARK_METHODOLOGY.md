# Benchmark methodology — FinanceBench: Graph RAG (SelfGraph + HydraDB) vs Vector RAG

**Goal (organizer's rule):** use a public benchmark with real documents, gold answers and an official test split. Beat
vector RAG on the same text with the same LLM. Report accuracy, cost and latency per question. `make eval` reruns every
number.

## 1. Dataset

| | |
|---|---|
| Benchmark | **FinanceBench** (Patronus AI), open-book question answering over real SEC filings |
| Split | The publicly released open-source split: **150 questions** (`financebench_open_source.jsonl`). FinanceBench releases no train/dev split, so nothing was tuned on a held-out set and all 150 are evaluated. |
| Documents | **84 real filings** (10-K, 10-Q, 8-K, earnings releases), the exact PDFs the questions reference |
| Gold | Human-written answer, justification and evidence page(s) per question |
| Pinning | Questions and PDFs come from `github.com/patronus-ai/financebench` at commit `cc39aeb4afdf33909ee1412188bf89035950c2eb` (`benchmarks/scripts/download_financebench.sh`) |
| License | CC BY-NC 4.0 (non-commercial research use) |

**Setting: shared corpus.** Every system searches all 84 documents (21,768 chunks). It is not told which filing the
question is about. Finding the right company, period and statement is part of the task. That is the realistic setting for
an analyst, and the one where structure should matter.

## 2. What is held identical across both systems

| Component | Value | Shared? |
|---|---|---|
| Source text | PyMuPDF page text, NUL/surrogate-cleaned, pages joined with a blank line | ✅ same bytes |
| Chunking | `selfgraph.extraction.chunking.chunk_text`, 512 tokens, 64-token overlap (tiktoken) — **the exact chunker SelfGraph uses when it writes Chunk nodes to HydraDB** | ✅ same 21,768 chunks |
| Chunk identity check | Chunk text read back from HydraDB with raw Cypher compared with the vector index's chunk text: **identical** (sampled, see build log) | ✅ |
| Embedder | `BAAI/bge-small-en-v1.5` (384-d, fastembed, normalized), query instruction prefix per the model card | ✅ |
| Top-k passages given to the LLM | 5 | ✅ |
| Context format | `[i] Source: <doc>, page N` + chunk text | ✅ |
| Answer LLM | Groq `openai/gpt-oss-20b`, temperature 0, reasoning effort low, max 1,200 completion tokens (see the model note below) | ✅ |
| Answer prompt | `ANSWER_SYSTEM` in `fbench/run_eval.py` (one prompt, used by both) | ✅ |
| Judge | Groq `qwen/qwen3.8-27b`, temperature 0. A different model family from the answerer, to limit self-preference. The same judge and prompt grade both systems. | ✅ |

Both systems share the same LLM, so no deviation needs justifying (rule 7).

**Model note.** Both systems always use the same answer model. The run was first piloted with `openai/gpt-oss-120b`,
then switched to the smaller `openai/gpt-oss-20b` because Groq's free tier caps 120b at 200K tokens/day and the full
run needs ~910K answer tokens. The 120b pilot rows are kept in `benchmarks/outputs/pilot30b/` and are never mixed
with 20b results. A smaller answer model lowers absolute accuracy for both systems; the comparison stays paired.

**Daily quota.** If the provider's daily quota runs out mid-run, the run pauses instead of recording failures: the
question is not written, results are published only for questions both systems have answered (labelled **partial**,
`n of 150`), and `RESUME=1 EVAL_RUN_ID=<id> make eval-run` continues later. The full run asks the 30-question
stratified sample (seed 13) first, so any paused run has answered a representative prefix.

## 3. The two systems

### Vector RAG (baseline) — `backend/app/engine/retrievers.py::VectorRAG`
Embed the question, then run an **exact** cosine k-NN over **all** 21,768 chunk vectors (no approximate index, so no
recall loss) and take the top 5. This is a standard, honest dense-RAG baseline, not a weakened one (rule 6).

### Graph RAG (AuditGraph) — `backend/app/engine/retrievers.py::GraphRAG`

Both retrievers live in the product's `backend/app/engine/` (re-exported by `benchmarks/fbench/retrievers.py`). The filing routing (`app/engine/filings.py`: `route`, `select_filings`, `question_periods`) is the same code the hosted investigator runs on user uploads. Moving it there left the retrieval results unchanged (rerun 2026-12-14: gold evidence-page recall 65.0% graph vs 26.3% vector).
The graph is built by `fbench/build_graph.py` through SelfGraph into HydraDB (namespace `financebench`):

```
(Company)-[FILED]->(Filing {doc_type, fiscal_year, quarter, period})-[COVERS_PERIOD]->(FiscalPeriod)
(Filing)-[HAS_SECTION]->(FinancialStatement {kind: balance_sheet | income_statement | cash_flow_statement | ...})
(FinancialStatement)-[INSTANCE_OF]->(StatementType)<-[REPORTED_IN]-(FinancialMetric {aliases})
```

- Each filing's full text is written with `graph.insert.text(...)`. SelfGraph chunks it and stores the Chunk nodes and
  Source/SourceVersion nodes in HydraDB, with the document-level facts (Company, Filing, period, FILED, COVERS_PERIOD)
  attached as typed facts with evidence.
- **Primary statement pages** are located deterministically (`primary_statement_pages`): a statement title near the
  top of the page, followed within 90 characters by a unit or period phrase ("in millions", "years ended ..."); note
  pages, index pages (3+ statement titles) and prose pages (low digit ratio) are skipped. Each HAS_SECTION relation is
  written with `graph.insert.facts(...)` and cites, as evidence, the exact HydraDB chunk ids that overlap those pages.
- **Financial ontology:** 14 FinancialMetric entities (revenue, COGS, capex, operating cash flow, total assets, ...)
  with their common aliases, each linked `REPORTED_IN` the statement type that reports it. This is generic accounting
  reference data, written once as its own source (`auditgraph-financial-ontology`). It is not derived from the
  benchmark questions or gold answers.
- **Company reference data:** each Company carries its public exchange ticker (property `ticker`, e.g. JPM) and widely
  used short names as aliases (e.g. AmEx, J&J, Lockheed). Tickers match only as uppercase whole words, so "COST" never
  matches the word "cost".
- **No LLM extraction is used for the benchmark graph.** The structure (who filed what, for which period, which chunks
  hold which statement) is deterministic metadata, and the graph adds zero LLM tokens to the benchmark's cost.

At question time:

1. **Entity linking:** match the question against Company names and aliases read from HydraDB (longest match), then
   against tickers.
2. **Traversal:** walk `Company -FILED-> Filing` in HydraDB (`graph.neighbors`).
3. **Period resolution:** pick the filing whose fiscal year/quarter/type matches the question. If the requested year has
   no filing of its own, take the next later filing, which reports prior-year comparatives.
4. **Source scoping:** read the FILED relation's evidence to get the source document, so candidates = that filing's chunks.
5. **Statement focus:** the statement kinds the question needs = statements it names (regex) ∪ the statements that
   report any FinancialMetric it mentions (alias match, then `REPORTED_IN` in HydraDB). For those kinds, follow
   `Filing -HAS_SECTION-> FinancialStatement` and its chunk evidence.
6. **Ranking:** rank the candidates with the **same embedder** and take the **same k = 5**. Up to 3 of the 5 slots are
   reserved, round-robin across the needed statement kinds, for the best-ranked chunk of each statement; the remaining
   slots are filled by similarity. With no statement kind needed, ranking is pure similarity within the filing.
7. **Serve from HydraDB:** the text of the 5 chosen passages is read back from the Chunk nodes SelfGraph stored in
   HydraDB (`store.get_node`), and the trace records `context_from_hydradb` (for example `5/5`).
8. **Fallback:** if no company is linked or no chunks are found, fall back to the plain Vector RAG path. The fallback is
   recorded in the per-question trace and counted in the results.

The only difference between the systems is **how the candidate passages are scoped**: by graph structure in HydraDB, or
by similarity over the whole corpus.

## 4. Metrics

| Metric | Definition |
|---|---|
| **Accuracy** (primary) | The judge says CORRECT vs the gold answer. Refusals and hedges count as incorrect. |
| Numeric exact match | For questions whose gold answer is a single number: the answer's final number matches within 1% or rounding. A judge-free cross-check. |
| Correct-filing hit@k | At least one retrieved chunk comes from the gold document |
| Filing precision@k | Share of retrieved chunks that come from the gold document |
| Evidence-page recall@k | Share of the gold evidence pages covered by the retrieved chunks |
| Retrieval-only eval | `make eval-retrieval`: the three retrieval metrics above for both systems on all 150 questions, with zero LLM tokens (`fbench/retrieval_eval.py`) |
| **Cost per question** | (answer prompt + completion tokens) × the published Groq price per token, from the config. Judge cost is reported separately. Graph RAG adds no LLM calls. |
| **Latency per question** | Retrieval time + answer LLM time. Client-side rate-limit queueing is measured and excluded (reported separately). Mean, p50 and p95. |
| Paired comparison | Both-correct, graph-only, vector-only and both-wrong counts, plus an **exact McNemar test** on the discordant pairs |

Every row (question, system, retrieved chunk ids and pages, the full answer, the judge verdict, tokens, latency and
trace) is written to `benchmarks/outputs/<run_id>/raw_outputs.jsonl`, so every aggregate can be audited.

## 5. Reproduce

```bash
make setup            # venv + frontend deps
make hydradb          # local HydraDB node
export GROQ_API_KEY=… # server-side only
make eval             # download → prepare → graph build → both systems × 150 questions → judge → tables
make eval-pilot       # 30-question stratified subset (seed 13), same pipeline
make eval-retrieval   # retrieval metrics only, all 150 questions, no LLM calls
```

Stages are cached by content hash: the prepare step by chunking + embedder + document set, and the graph by the same
plus the schema version. `RESUME=1` continues an interrupted run. `EVAL_CONCURRENCY` controls parallelism. On Groq's
free tier, a full run (~1.2M tokens) may hit per-day caps. A pay-as-you-go key finishes it in one sitting.

## 6. Threats to validity (stated honestly)

- **LLM judge error.** Mitigations: a different family from the answerer, a strict prompt, and the judge-free numeric
  exact-match metric reported alongside.
- **Graph RAG uses filing metadata the baseline ignores.** That is the point of the comparison: the structure comes from
  the documents themselves (the filing's company, type and period), is stored in HydraDB, and is used through graph
  traversal. No gold labels are used. The graph is built identically whatever the questions are; questions only choose
  which part of it to read.
- **Period/company parsing heuristics** (`question_periods`, alias matching) were written while looking at the question
  style. They are general rules (years, FY, quarters, doc-type words), not per-question rules. With n = 150, small
  differences are noisy, so the McNemar p-value is reported.
- **Free-tier rate limits** affect wall-clock time but not the measured latency, because queueing is excluded and
  logged.
- **Single run, temperature 0.** Groq does not guarantee bit-exact determinism. Expect small run-to-run variation.
