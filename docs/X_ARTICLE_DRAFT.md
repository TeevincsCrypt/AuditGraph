# X article — approved by the owner for publication (2026-12-15)

> Numbers come from `BENCHMARK_RESULTS.md` (answer run, 69 of 150 questions so far) and
> `benchmarks/results/retrieval_latest.json` (retrieval, all 150 questions; rerun with `make eval-retrieval`).

---

**Title:** Vector search finds similar text. Due diligence needs the connections. I built AuditGraph to prove it.

Most "chat with your filings" tools embed every page and hope the nearest chunks hold the answer. That works for
"what does this paragraph say". It breaks on the questions analysts actually ask: which filing, which period, which
statement, which entity, and what changed.

For the @HydraDB "Prove It" hackathon I built **AuditGraph**: corporate intelligence and financial-risk investigation
on a time-aware evidence graph.

**How it works**
- SelfGraph turns filings, registries and transaction logs into typed entities and relationships. Every fact keeps
  its evidence span and its effective date.
- HydraDB stores and traverses the graph: ownership chains, officers, subsidiaries, transactions and filings.
- Seven deterministic risk rules run on the graph: shared directors, restated stakes, circular transactions, and
  others.
- An AI investigator answers questions only from graph paths and evidence it retrieved, and cites each one. Citations
  to anything else are stripped and reported.
- Time travel: view the graph as of any date, or compare two dates.
- Upload your own documents into a private workspace. AuditGraph is free.

**Proving it on a public benchmark**
The organizers asked for a public benchmark with real documents, gold answers and an official split, beating vector
RAG on the same text with the same LLM. I used FinanceBench: 150 questions over 84 real SEC filings.

Held identical: chunks, embedder, k = 5, answer model (gpt-oss-20b), judge model, prompt. The only difference is how
passages are chosen. Vector RAG searches the whole corpus by similarity. AuditGraph links the company, walks
Company → Filing → Statement in HydraDB, picks the right period, and ranks only inside that filing with the same
embedder. The product's investigator runs the same routing code on your uploads.

Retrieval on all 150 questions (no LLM involved):
- Correct filing in the top 5: 74.0% → **90.0%**
- Passages from the correct filing: 37.2% → **87.7%**
- Gold evidence pages retrieved: 26.3% → **65.0%**

Answer accuracy on the 69 questions run so far (the free LLM quota limits each day's run; the rest resumes):
- Judged correct: 10.1% → **44.9%**
- Exact numeric answers: 16.7% → **66.7%**
- Same questions side by side: the graph alone was right 25 times, vector alone once (McNemar p < 0.001)
- Cost per question: $0.0002 vs $0.0003. Mean latency: 0.76 s vs 0.88 s.

One example: "Amazon's revenue change from FY2016 to FY2017?" The gold answer is 30.8%. Vector RAG answered 21.7%,
because it pulled figures from the wrong years. AuditGraph walked Amazon → its 2017 10-K → income statement and
answered 30.8%.

**What it does not do (yet)**
- The demo company data is fictional and labelled as such.
- The financial ontology and statement detection are rule-based. Novel, open-ended questions gain less.
- The answer-accuracy run is partial: 69 of 150 questions so far.
- No customers yet. I'd like to hear from compliance and audit teams who want to try it.

Try it: https://auditgraph.vercel.app
Code, methodology and raw per-question outputs: https://github.com/TeevincsCrypt/AuditGraph
Every number reruns with `make eval`.

#HydraDB #SelfGraph #GraphRAG #FinTech
