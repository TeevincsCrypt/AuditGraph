# FinanceBench results — run `full-gptoss20b`

Questions: **34 of 150** answered by both systems (**partial run**: paused by the API's daily quota; `RESUME=1 EVAL_RUN_ID=full-gptoss20b` continues it; the first 30 form a stratified sample) · answer LLM `openai/gpt-oss-20b` (Groq) · judge `qwen/qwen3.8-27b` · top-k 5 · embeddings `BAAI/bge-small-en-v1.5`

| Metric | Vector RAG (baseline) | AuditGraph Graph RAG (SelfGraph + HydraDB) |
|---|---|---|
| Answer accuracy (LLM judge) | 8.8% | 41.2% |
| Correct / judged | 3 / 34 | 14 / 34 |
| Numeric exact-match accuracy (numeric-gold subset) | 16.7% | 83.3% |
| Gold document retrieved (hit@k) | 82.3% | 97.1% |
| Retrieved chunks from gold doc (precision@k) | 40.0% | 97.1% |
| Gold evidence page recall@k | 13.2% | 61.8% |
| Cost per question (answer LLM) | $0.00020 | $0.00030 |
| Judge cost per question (evaluation only, not part of the system) | $0.00010 | $0.00010 |
| Latency per question, mean | 0.75s | 0.91s |
| Latency per question, p50 | 0.75s | 0.87s |
| Latency per question, p95 | 0.98s | 1.29s |
|   of which retrieval (mean) | 0.03s | 0.10s |
|   of which LLM (mean) | 0.73s | 0.81s |
| Prompt tokens per question (mean) | 2885.8529 | 2904.0294 |
| Completion tokens per question (mean) | 76.7941 | 193.5588 |
| Errors (excluded from accuracy) | 0 | 0 |
| Client-side rate-limit queueing, total (excluded from latency) | 3516.20s | 3688.90s |
| Graph RAG fell back to the vector path | 0 | 0 |

## Accuracy by FinanceBench question type

| Type | Vector RAG (baseline) | AuditGraph Graph RAG (SelfGraph + HydraDB) |
|---|---|---|
| domain-relevant | 8.3% (n=12) | 25.0% (n=12) |
| metrics-generated | 16.7% (n=12) | 75.0% (n=12) |
| novel-generated | 0.0% (n=10) | 20.0% (n=10) |

## Paired comparison (same questions)

Both correct 3 · graph only 11 · vector only 0 · both wrong 20 · exact McNemar p = 0.00098
