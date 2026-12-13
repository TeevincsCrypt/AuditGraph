# Demo video script (about 3 minutes)

**Voice:** Nigerian / West African male voiceover, calm and confident. The voiceover has to be recorded by a person or
a text-to-speech voice the team chooses. It has not been recorded yet.
**Captions:** burn in the caption lines below (they match the narration, shortened for reading).
**Data:** the Meridian / Halden / Greyline companies are synthetic and fictional. Keep the "Synthetic demo data"
banner visible. Benchmark figures are on screen only on the Benchmarks page and come from the committed result files.

| Time | Screen | Narration | Caption |
|---|---|---|---|
| 0:00–0:12 | Overview page | "Risk in a company rarely sits in one document. It hides in the connections between them. This is AuditGraph." | Risk hides in the connections. |
| 0:12–0:30 | Data Sources: drop a PDF, watch the stage stepper | "I upload a filing. SelfGraph reads it and turns it into entities and relationships, each with its source sentence and its date, and stores them in HydraDB." | SelfGraph → HydraDB, with evidence and dates |
| 0:30–0:50 | Graph Explorer, focus Meridian Holdings, 2 hops | "Here is the graph: who owns whom, who sits on which board, which money moved where. Every edge links back to its source." | Every edge has a source |
| 0:50–1:10 | Graph Explorer: as-of date slider, then Timeline compare | "Now time travel. On the 2024 date Greyline holds 22 percent. The 2025 report restates it as 9 percent. AuditGraph keeps both and flags the change." | Time travel: 22% → 9% restated |
| 1:10–1:35 | Investigations / risk list | "Seven risk rules run on the graph itself: shared directors, circular transactions, restated stakes, possible related parties." | 7 graph risk rules, no guesswork |
| 1:35–2:10 | AI Investigator: ask "How is Meridian connected to Bastion Capital?" | "I ask in plain English. The investigator finds real paths in HydraDB and answers only from that evidence. Each claim cites a fact and a source. If it cannot prove something, it says so." | Answers cite graph paths and sources |
| 2:10–2:40 | Benchmarks page | "Does the graph actually help? On FinanceBench, 150 questions over real SEC filings, with the same text, embedder and model, graph retrieval finds the gold evidence pages 65 percent of the time against 26 for vector RAG." | FinanceBench: 65% vs 26% evidence recall |
| 2:40–2:55 | Reports: download PDF | "And the findings export as a report your compliance team can file." | One-click evidence report |
| 2:55–3:05 | Logo + tagline | "AuditGraph. Connect the facts. Uncover the risks." | Connect the facts. Uncover the risks. |

After the full LLM run, add one line to the 2:10 segment with the answer-accuracy result from `BENCHMARK_RESULTS.md`,
whatever it shows.
