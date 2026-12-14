# FinanceBench results — run `full-gptoss20b`

Questions: **43 of 150** answered by both systems (**partial run**: paused by the API's daily quota; `RESUME=1 EVAL_RUN_ID=full-gptoss20b` continues it; the first 30 form a stratified sample) · answer LLM `openai/gpt-oss-20b` (Groq) · judge `qwen/qwen3.8-27b` · top-k 5 · embeddings `BAAI/bge-small-en-v1.5`

| Metric | Vector RAG (baseline) | AuditGraph Graph RAG (SelfGraph + HydraDB) |
|---|---|---|
| Answer accuracy (LLM judge) | 9.3% | 39.5% |
| Correct / judged | 4 / 43 | 17 / 43 |
| Numeric exact-match accuracy (numeric-gold subset) | 16.7% | 66.7% |
| Gold document retrieved (hit@k) | 81.4% | 95.3% |
| Retrieved chunks from gold doc (precision@k) | 41.9% | 95.3% |
| Gold evidence page recall@k | 18.6% | 65.1% |
| Cost per question (answer LLM) | $0.00020 | $0.00030 |
| Judge cost per question (evaluation only, not part of the system) | $0.00010 | $0.00010 |
| Latency per question, mean | 0.74s | 0.89s |
| Latency per question, p50 | 0.75s | 0.84s |
| Latency per question, p95 | 1.04s | 1.42s |
|   of which retrieval (mean) | 0.03s | 0.11s |
|   of which LLM (mean) | 0.71s | 0.78s |
| Prompt tokens per question (mean) | 2889.3953 | 2901.3721 |
| Completion tokens per question (mean) | 71.0233 | 178.3953 |
| Errors (excluded from accuracy) | 0 | 0 |
| Client-side rate-limit queueing, total (excluded from latency) | 4411.20s | 4581.00s |
| Graph RAG fell back to the vector path | 0 | 0 |

## Accuracy by FinanceBench question type

| Type | Vector RAG (baseline) | AuditGraph Graph RAG (SelfGraph + HydraDB) |
|---|---|---|
| domain-relevant | 14.3% (n=14) | 21.4% (n=14) |
| metrics-generated | 11.8% (n=17) | 64.7% (n=17) |
| novel-generated | 0.0% (n=12) | 25.0% (n=12) |

## Paired comparison (same questions)

Both correct 3 · graph only 14 · vector only 1 · both wrong 25 · exact McNemar p = 0.00098
