# AuditGraph — Pitch

**Connect the facts. Uncover the risks.**

> Numbers marked ⟨run⟩ are filled from `BENCHMARK_RESULTS.md` after the full `make eval` run. Every other number here
> comes from a committed result file and can be rerun with `make eval-retrieval`.

## The one-liner
AuditGraph turns filings, registries, ownership records and transaction logs into a time-aware evidence graph in
HydraDB, so analysts can ask "who really controls this company, and what changed?" and get an answer that shows the
graph path and the source sentence behind every claim.

## The problem
Corporate due diligence, KYB and audit work is still done by reading documents one at a time. The risk is rarely in one
document. It is in the connection: a director who sits on both sides of a transaction, an ownership stake that was
quietly restated, a subsidiary that shares an address with a counterparty. Search and vector RAG find similar text.
They do not follow who owns whom, when it changed, or which source says so.

## What AuditGraph does
1. **Ingest:** PDFs, text filings, CSV and JSON registries. SelfGraph turns the text into typed entities and
   relationships, each with evidence spans and an effective date, stored in HydraDB.
2. **Connect:** ownership chains, officer roles, subsidiaries, transactions and addresses are one graph across sources.
3. **Detect:** seven deterministic risk rules run on the graph: shared directors, ownership concentration, possible
   undisclosed related parties (counterparties with a common controller), circular transactions, shared addresses,
   restated stakes (the same holding stated with different percentages) and ended or superseded relationships.
4. **Investigate:** ask a question in plain English. The AI Investigator finds real graph paths and facts in HydraDB,
   then answers only from that numbered evidence, citing each fact and source. Any citation to evidence it was not
   given is removed and reported, and when the graph has nothing relevant it says the evidence is insufficient.
5. **Time travel:** view the graph as of any date and compare two dates to see what changed.
6. **Report:** export a PDF with the findings, paths and sources.

## Why a graph, proved on a public benchmark
FinanceBench (150 questions, 84 real SEC filings, gold answers and evidence pages). Same text, same chunks, same
embedder, same k = 5, same answer LLM, same judge. The only difference is how passages are chosen.

| Retrieval (all 150 questions, zero LLM tokens) | Vector RAG | AuditGraph (SelfGraph + HydraDB) |
|---|---|---|
| Retrieved from the correct filing (hit@5) | 74.0% | **90.0%** |
| Share of passages from the correct filing | 37.2% | **87.7%** |
| Gold evidence pages retrieved (recall@5) | 26.3% | **65.0%** |
| Gold evidence pages, metric questions | 19.0% | **94.0%** |

Answer accuracy, cost and latency per question: ⟨run⟩.

## Who pays first
Compliance, KYB and onboarding teams at African and UK fintechs and payment companies: they screen many corporate
counterparties, regulators expect beneficial-ownership checks, and they do it today with spreadsheets and PDFs.
Next: audit and advisory firms, then banks' financial-crime teams.

## Business model (proposed, not yet validated with customers)
Starter $49 per user per month · Professional $199 per user per month (3-seat minimum) · Enterprise custom
(private HydraDB deployment, SSO, data residency). Details and risks: `docs/GO_TO_MARKET.md`.

## Honest status
- Working: ingestion, graph, risk rules, investigator with cited paths, time travel, reports, benchmark harness.
- Demo data is synthetic and clearly labeled. The benchmark uses only FinanceBench.
- No customers, revenue, partnerships or certifications yet.

## The ask
Feedback from compliance and audit practitioners, and design partners for a 6-week pilot on their own (non-public)
counterparty files.
