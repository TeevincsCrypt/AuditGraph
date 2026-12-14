# FinanceBench results — run `full-gptoss20b`

Questions: **69 of 150** answered by both systems (**partial run**: paused by the API's daily quota; `RESUME=1 EVAL_RUN_ID=full-gptoss20b` continues it; the first 30 form a stratified sample) · answer LLM `openai/gpt-oss-20b` (Groq) · judge `qwen/qwen3.8-27b` · top-k 5 · embeddings `BAAI/bge-small-en-v1.5`

| Metric | Vector RAG (baseline) | AuditGraph Graph RAG (SelfGraph + HydraDB) |
|---|---|---|
| Answer accuracy (LLM judge) | 10.1% | 44.9% |
| Correct / judged | 7 / 69 | 31 / 69 |
| Numeric exact-match accuracy (numeric-gold subset) | 16.7% | 66.7% |
| Gold document retrieved (hit@k) | 81.2% | 95.7% |
| Retrieved chunks from gold doc (precision@k) | 42.3% | 94.8% |
| Gold evidence page recall@k | 16.7% | 59.4% |
| Cost per question (answer LLM) | $0.00020 | $0.00030 |
| Judge cost per question (evaluation only, not part of the system) | $0.00010 | $0.00010 |
| Latency per question, mean | 0.76s | 0.88s |
| Latency per question, p50 | 0.73s | 0.83s |
| Latency per question, p95 | 1.12s | 1.42s |
|   of which retrieval (mean) | 0.03s | 0.09s |
|   of which LLM (mean) | 0.73s | 0.79s |
| Prompt tokens per question (mean) | 2889.6377 | 2909.6087 |
| Completion tokens per question (mean) | 79.0725 | 175.3188 |
| Errors (excluded from accuracy) | 0 | 0 |
| Client-side rate-limit queueing, total (excluded from latency) | 6971.20s | 7318.80s |
| Graph RAG fell back to the vector path | 0 | 0 |

## Accuracy by FinanceBench question type

| Type | Vector RAG (baseline) | AuditGraph Graph RAG (SelfGraph + HydraDB) |
|---|---|---|
| domain-relevant | 10.3% (n=29) | 37.9% (n=29) |
| metrics-generated | 13.0% (n=23) | 65.2% (n=23) |
| novel-generated | 5.9% (n=17) | 29.4% (n=17) |

## Paired comparison (same questions)

Both correct 6 · graph only 25 · vector only 1 · both wrong 37 · exact McNemar p = 0.0
