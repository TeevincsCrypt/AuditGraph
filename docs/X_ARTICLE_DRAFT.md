# X article — DRAFT (not published; needs the owner's approval before posting)

> Status: draft for review. Numbers marked ⟨run⟩ are filled from `BENCHMARK_RESULTS.md` once the full LLM run finishes.
> All other numbers are from `benchmarks/results/retrieval_latest.json` (rerun: `make eval-retrieval`).

---

**Title:** Vector search finds similar text. Due diligence needs the connections. I built AuditGraph to prove it.

Most "chat with your filings" tools embed every page and hope the nearest chunks hold the answer. That works for
"what does this paragraph say". It breaks on the questions analysts actually ask: which filing, which period, which
statement, which entity, and what changed.

For the HydraDB "Prove It" hackathon I built **AuditGraph**: corporate intelligence and financial-risk investigation on
a time-aware evidence graph.

**How it works**
- SelfGraph turns filings, registries and transaction logs into typed entities and relationships. Every fact keeps
  its evidence span and its effective date.
- HydraDB stores and traverses the graph: ownership chains, officers, subsidiaries, transactions and filings.
- Seven deterministic risk rules run on the graph (shared directors, restated stakes, circular transactions, ...).
- An AI investigator answers questions only from graph paths and evidence it retrieved, and cites each one. Citations
  to anything else are stripped and reported.
- Time travel: view the graph as of any date, or diff two dates.

**Proving it on a public benchmark**
The organizers asked for a public benchmark with real documents, gold answers and an official split, beating vector
RAG on the same text with the same LLM. I used FinanceBench: 150 questions over 84 real SEC filings.

Held identical: chunks, embedder, k = 5, answer model, judge model, prompt. The only difference is how passages are
chosen. Vector RAG searches the whole corpus by similarity. AuditGraph links the company, walks Company → Filing →
Statement in HydraDB, picks the right period, and ranks only inside that filing with the same embedder.

Retrieval on all 150 questions (no LLM involved):
- Correct filing in the top 5: 74.0% → **90.0%**
- Passages from the correct filing: 37.2% → **87.7%**
- Gold evidence pages retrieved: 26.3% → **65.0%** (metric questions: 19.0% → **94.0%**)

Answer accuracy, cost and latency per question: ⟨run⟩.

**What it does not do (yet)**
- The demo company data is synthetic and labeled as such.
- The graph's financial ontology and statement detection are rule-based. Novel, open-ended questions gain less
  (page recall 42% → 46%).
- No customers yet. I am looking for compliance and audit teams to pilot it.

Every number reruns with one command: `make eval`. Code, methodology and raw per-question outputs: ⟨repo link⟩.

#HydraDB #SelfGraph #GraphRAG #FinTech
