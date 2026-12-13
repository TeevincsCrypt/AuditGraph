"""`make eval` entry point: run Vector RAG and Graph RAG on the FinanceBench test set and score them.

Steps: load questions -> (cached) prepare text/chunks/embeddings -> (cached) build HydraDB graph -> for each
question and each system: retrieve, generate with the same Groq LLM, judge -> metrics, raw outputs, tables.

Environment:
  EVAL_LIMIT=N      run a deterministic stratified subset of N questions (default: all 150)
  EVAL_SYSTEMS      comma list (default "vector_rag,graph_rag")
  EVAL_RUN_ID       output folder name (default: UTC timestamp)
  RESUME=1          with EVAL_RUN_ID, keep already-completed (question, system) rows from that run
  EVAL_CONCURRENCY  parallel questions (default 2)
"""

from __future__ import annotations

import asyncio
import json
import os
import random
import re
import statistics
import time
from pathlib import Path

from fbench.common import CACHE, OUTPUTS, RESULTS, load_config, load_questions, read_jsonl, write_jsonl
from fbench.llm import GroqClient, cost_usd
from fbench.scoring import JUDGE_SYSTEM, judge_prompt, numeric_match, parse_verdict

ANSWER_SYSTEM = (
    "You are a meticulous financial analyst. Answer the question using ONLY the numbered context excerpts from "
    "company filings. Each excerpt is labelled with its source document and page. Check that an excerpt belongs to "
    "the company and period the question asks about before using it. Show any calculation briefly, then give the "
    "final answer on the last line as 'Final answer: ...'. If the excerpts do not contain the information needed, "
    "reply 'Final answer: Insufficient information in the provided excerpts.' Do not use outside knowledge."
)


def format_context(chunks: list[dict]) -> str:
    parts = []
    for i, c in enumerate(chunks, 1):
        pages = c["pages"]
        page_label = f"page {pages[0] + 1}" if len(pages) == 1 else f"pages {pages[0] + 1}-{pages[-1] + 1}"
        parts.append(f"[{i}] Source: {c['doc_name']}, {page_label}\n{c['text'].strip()}")
    return "\n\n".join(parts)


def gold_pages(q: dict, docs: dict) -> set[int]:
    """0-based gold evidence pages, located by matching the gold full-page text against our extracted pages."""
    pages: set[int] = set()
    doc = docs.get(q["doc_name"])
    for ev in q["evidence"]:
        target = re.sub(r"\s+", " ", ev.get("evidence_text_full_page") or ev.get("evidence_text") or "").strip()[:400]
        found = None
        if doc and target:
            text = doc["text"]
            for i, (s, e) in enumerate(doc["page_offsets"]):
                if target[:120] and target[:120] in re.sub(r"\s+", " ", text[s:e]):
                    found = i
                    break
        pages.add(found if found is not None else int(ev["evidence_page_num"]))
    return pages


def stratified(questions: list[dict], n: int) -> list[dict]:
    rng = random.Random(13)
    by_type: dict[str, list[dict]] = {}
    for q in questions:
        by_type.setdefault(q["question_type"], []).append(q)
    picked = []
    for qs in by_type.values():
        picked += rng.sample(qs, min(len(qs), round(n * len(qs) / len(questions))))
    order = {q["financebench_id"]: i for i, q in enumerate(questions)}
    return sorted(picked[:n], key=lambda q: order[q["financebench_id"]])


async def run() -> dict:
    from fbench import build_graph, prepare
    from fbench.retrievers import Embedder, GraphRAG, VectorRAG

    cfg = load_config()
    all_q = load_questions()
    limit = int(os.getenv("EVAL_LIMIT", "0") or 0)
    if limit:
        questions = stratified(all_q, limit)
    else:
        # Full run: the stratified 30-question sample goes first, so a run paused by a daily API cap has answered a
        # representative prefix; the rest follow in dataset order.
        first = stratified(all_q, 30)
        ids = {q["financebench_id"] for q in first}
        questions = first + [q for q in all_q if q["financebench_id"] not in ids]
    systems = [s.strip() for s in os.getenv("EVAL_SYSTEMS", "vector_rag,graph_rag").split(",") if s.strip()]
    run_id = os.getenv("EVAL_RUN_ID") or time.strftime("%Y%m%dT%H%M%SZ", time.gmtime())
    out_dir = OUTPUTS / run_id
    out_dir.mkdir(parents=True, exist_ok=True)
    print(f"[eval] run {run_id}: {len(questions)} questions x {systems}; answer LLM {cfg['answer_llm']['model']}, "
          f"judge {cfg['judge_llm']['model']}, top_k={cfg['top_k']}")

    prep_manifest = prepare.main()  # cached deterministic preprocessing (shared by both systems)
    graph_manifest = await build_graph.build()  # cached HydraDB graph build
    chunks, vecs, docs = prepare.load_prepared()
    embedder = Embedder(cfg["embedding_model"], str(CACHE / "models"))

    from app.graph.store import open_graph

    done: dict[tuple[str, str], dict] = {}
    raw_path = out_dir / "raw_outputs.jsonl"
    if os.getenv("RESUME") == "1" and raw_path.exists():
        for r in read_jsonl(raw_path):
            if not r.get("error"):
                done[(r["financebench_id"], r["system"])] = r
        print(f"[eval] resuming: {len(done)} completed rows kept")

    client = GroqClient()
    rows: list[dict] = list(done.values())
    lock = asyncio.Lock()
    sem = asyncio.Semaphore(int(os.getenv("EVAL_CONCURRENCY", "2")))
    async with open_graph(namespace=cfg["graph_namespace"], schema=build_graph.SCHEMA) as graph:
        retrievers = {"vector_rag": VectorRAG(chunks, vecs, embedder, cfg["top_k"])}
        g = GraphRAG(graph, chunks, vecs, embedder, cfg["top_k"])
        await g.load()
        retrievers["graph_rag"] = g
        a, j = cfg["answer_llm"], cfg["judge_llm"]

        paused = asyncio.Event()  # set when the provider's daily quota is exhausted

        async def one(q: dict, system: str) -> None:
            if (q["financebench_id"], system) in done or paused.is_set():
                return
            async with sem:
                if paused.is_set():
                    return
                ret = await retrievers[system].retrieve(q["question"])
                user = f"CONTEXT EXCERPTS:\n{format_context(ret.chunks)}\n\nQUESTION: {q['question']}"
                ans = await client.chat(a["model"], ANSWER_SYSTEM, user, temperature=a["temperature"],
                                        max_tokens=a["max_completion_tokens"], reasoning_effort=a.get("reasoning_effort"))
                verdict, jres = None, None
                if not ans.error:
                    jres = await client.chat(j["model"], JUDGE_SYSTEM,
                                             judge_prompt(q["question"], q["answer"], q.get("justification", ""), ans.text),
                                             temperature=j["temperature"], max_tokens=j["max_completion_tokens"])
                    verdict = parse_verdict(jres.text) if not jres.error else None
                daily = next((e for e in (ans.error, jres.error if jres else None) if e and e.startswith("daily limit")), None)
                if daily:
                    # Not recorded as a failed answer: RESUME=1 asks this question again once the quota resets.
                    if not paused.is_set():
                        print(f"[eval] PAUSED: provider daily quota reached ({daily[:160]}). Continue later with "
                              f"RESUME=1 EVAL_RUN_ID={run_id}", flush=True)
                    paused.set()
                    return
                gp = gold_pages(q, docs)
                ret_docs = [c["doc_name"] for c in ret.chunks]
                ret_pages = {p for c in ret.chunks if c["doc_name"] == q["doc_name"] for p in c["pages"]}
                row = {
                    "financebench_id": q["financebench_id"], "system": system, "question": q["question"],
                    "question_type": q["question_type"], "question_reasoning": q.get("question_reasoning"),
                    "gold_answer": q["answer"], "gold_doc": q["doc_name"], "gold_pages": sorted(gp),
                    "answer": ans.text, "judge_raw": jres.text if jres else None, "correct": verdict,
                    "numeric_match": numeric_match(q["answer"], ans.text.split("Final answer:")[-1]) if ans.text else None,
                    "retrieved": [{"chunk_id": c["chunk_id"], "doc": c["doc_name"], "pages": c["pages"], "score": round(s, 4)}
                                  for c, s in zip(ret.chunks, ret.scores)],
                    "retrieval_trace": ret.trace,
                    "doc_hit": q["doc_name"] in ret_docs,
                    "doc_precision": sum(d == q["doc_name"] for d in ret_docs) / max(1, len(ret_docs)),
                    "page_recall": len(gp & ret_pages) / max(1, len(gp)),
                    "retrieval_seconds": round(ret.seconds, 4), "llm_seconds": round(ans.latency_s, 3),
                    "latency_seconds": round(ret.seconds + ans.latency_s, 3), "queue_seconds": round(ans.queue_s, 2),
                    "prompt_tokens": ans.prompt_tokens, "completion_tokens": ans.completion_tokens,
                    "reasoning_tokens": ans.reasoning_tokens,
                    "cost_usd": round(cost_usd(cfg, a["model"], ans.prompt_tokens, ans.completion_tokens), 6),
                    "judge_cost_usd": round(cost_usd(cfg, j["model"], jres.prompt_tokens, jres.completion_tokens), 6) if jres else 0,
                    "error": ans.error or (jres.error if jres else None),
                }
                async with lock:
                    rows.append(row)
                    write_jsonl(raw_path, rows)
                mark = {True: "✓", False: "✗", None: "?"}[verdict]
                print(f"[eval] {len(rows)}/{len(questions) * len(systems)} {system:10s} {mark} {q['financebench_id']} "
                      f"ret={ret.seconds:.2f}s llm={ans.latency_s:.1f}s doc_hit={row['doc_hit']}"
                      + (f" ERROR {row['error'][:120]}" if row["error"] else ""), flush=True)

        # Interleave systems per question so both see the same API conditions over time.
        await asyncio.gather(*(one(q, s) for q in questions for s in systems))
    await client.close()

    # Publish only questions every system has answered, so the comparison stays paired.
    answered = {qid for qid in {r["financebench_id"] for r in rows}
                if all(any(r["financebench_id"] == qid and r["system"] == s for r in rows) for s in systems)}
    complete = [q for q in questions if q["financebench_id"] in answered]
    partial = len(complete) < len(questions)
    metrics = summarize(rows, systems, cfg, complete)
    metrics.update({"run_id": run_id, "n_questions": len(complete), "n_planned": len(questions),
                    "partial": partial, "subset": bool(limit) or partial,
                    "prepare_manifest": prep_manifest, "graph_manifest": {k: v for k, v in graph_manifest.items() if k != "documents"},
                    "config": cfg})
    (out_dir / "metrics.json").write_text(json.dumps(metrics, indent=2))
    write_tables(metrics, out_dir)
    RESULTS.mkdir(parents=True, exist_ok=True)
    (RESULTS / f"run_{run_id}.json").write_text(json.dumps(metrics, indent=2))
    # A subset (pilot) run never replaces the published results of a full run.
    prev = json.loads((RESULTS / "latest.json").read_text()) if (RESULTS / "latest.json").exists() else None
    if not metrics["subset"] or prev is None or prev.get("subset"):
        (RESULTS / "latest.json").write_text(json.dumps(metrics, indent=2))
        write_tables(metrics, RESULTS)
    else:
        print("[eval] subset run: kept the full run in results/latest.json; this run is in "
              f"results/run_{run_id}.json and outputs/{run_id}/")
    write_root_results()
    print((out_dir / "results.md").read_text())
    return metrics


def _mean(xs):
    xs = [x for x in xs if x is not None]
    return round(statistics.mean(xs), 4) if xs else None


def _pct(xs, p):
    xs = sorted(x for x in xs if x is not None)
    if not xs:
        return None
    return round(xs[min(len(xs) - 1, int(round(p / 100 * (len(xs) - 1))))], 3)


def summarize(rows: list[dict], systems: list[str], cfg: dict, questions: list[dict]) -> dict:
    out: dict = {"systems": {}}
    qids = {q["financebench_id"] for q in questions}
    for s in systems:
        rs = [r for r in rows if r["system"] == s and r["financebench_id"] in qids]
        judged = [r for r in rs if r["correct"] is not None]
        numeric = [r for r in rs if r["numeric_match"] is not None]
        by_type = {}
        for t in sorted({r["question_type"] for r in rs}):
            sub = [r for r in judged if r["question_type"] == t]
            by_type[t] = {"n": len(sub), "accuracy": _mean([1.0 if r["correct"] else 0.0 for r in sub])}
        out["systems"][s] = {
            "n": len(rs), "judged": len(judged), "errors": sum(1 for r in rs if r.get("error")),
            "accuracy": _mean([1.0 if r["correct"] else 0.0 for r in judged]),
            "correct": sum(1 for r in judged if r["correct"]),
            "numeric_questions": len(numeric),
            "numeric_exact_accuracy": _mean([1.0 if r["numeric_match"] else 0.0 for r in numeric]),
            "doc_hit_rate": _mean([1.0 if r["doc_hit"] else 0.0 for r in rs]),
            "doc_precision_at_k": _mean([r["doc_precision"] for r in rs]),
            "evidence_page_recall_at_k": _mean([r["page_recall"] for r in rs]),
            "latency_mean_s": _mean([r["latency_seconds"] for r in rs]),
            "latency_p50_s": _pct([r["latency_seconds"] for r in rs], 50),
            "latency_p95_s": _pct([r["latency_seconds"] for r in rs], 95),
            "retrieval_latency_mean_s": _mean([r["retrieval_seconds"] for r in rs]),
            "llm_latency_mean_s": _mean([r["llm_seconds"] for r in rs]),
            "cost_per_question_usd": _mean([r["cost_usd"] for r in rs]),
            "judge_cost_per_question_usd": _mean([r.get("judge_cost_usd", 0) for r in rs]),
            "rate_limit_queue_seconds_total": round(sum(r.get("queue_seconds", 0) for r in rs), 1),
            "graph_fallbacks": sum(1 for r in rs if (r.get("retrieval_trace") or {}).get("fallback")),
            "prompt_tokens_mean": _mean([r["prompt_tokens"] for r in rs]),
            "completion_tokens_mean": _mean([r["completion_tokens"] for r in rs]),
            "by_question_type": by_type,
        }
    if {"vector_rag", "graph_rag"} <= set(systems):
        v = {r["financebench_id"]: r for r in rows if r["system"] == "vector_rag"}
        gr = {r["financebench_id"]: r for r in rows if r["system"] == "graph_rag"}
        both = [k for k in v if k in gr and v[k]["correct"] is not None and gr[k]["correct"] is not None and k in qids]
        out["paired"] = {
            "n": len(both),
            "graph_only_correct": sum(1 for k in both if gr[k]["correct"] and not v[k]["correct"]),
            "vector_only_correct": sum(1 for k in both if v[k]["correct"] and not gr[k]["correct"]),
            "both_correct": sum(1 for k in both if v[k]["correct"] and gr[k]["correct"]),
            "both_wrong": sum(1 for k in both if not v[k]["correct"] and not gr[k]["correct"]),
        }
        b, c = out["paired"]["graph_only_correct"], out["paired"]["vector_only_correct"]
        out["paired"]["mcnemar_exact_p"] = _mcnemar(b, c)
    return out


def _mcnemar(b: int, c: int) -> float | None:
    """Exact two-sided McNemar test on discordant pairs."""
    from math import comb

    n = b + c
    if n == 0:
        return None
    k = min(b, c)
    p = sum(comb(n, i) for i in range(0, k + 1)) / 2**n
    return round(min(1.0, 2 * p), 5)


def write_tables(m: dict, folder: Path) -> None:
    S = m["systems"]
    names = {"vector_rag": "Vector RAG (baseline)", "graph_rag": "AuditGraph Graph RAG (SelfGraph + HydraDB)"}
    cols = list(S)

    def fmt(v, kind=""):
        if v is None:
            return "–"
        if kind == "pct":
            return f"{v * 100:.1f}%"
        if kind == "usd":
            return f"${v:.5f}"
        if kind == "s":
            return f"{v:.2f}s"
        return str(v)

    lines = [f"# FinanceBench results — run `{m.get('run_id')}`", "",
             (f"Questions: **{m.get('n_questions')} of {m.get('n_planned')}** answered by both systems (**partial run**: "
              f"paused by the API's daily quota; `RESUME=1 EVAL_RUN_ID={m.get('run_id')}` continues it; the first 30 form "
              "a stratified sample) · " if m.get('partial') else
              f"Questions: **{m.get('n_questions')}**{' (stratified subset)' if m.get('subset') else ' (full open-source test set)'} · ") +
             f"answer LLM `{m['config']['answer_llm']['model']}` (Groq) · judge `{m['config']['judge_llm']['model']}` · "
             f"top-k {m['config']['top_k']} · embeddings `{m['config']['embedding_model']}`", "",
             "| Metric | " + " | ".join(names.get(c, c) for c in cols) + " |", "|---|" + "---|" * len(cols)]
    rows = [("Answer accuracy (LLM judge)", "accuracy", "pct"), ("Correct / judged", None, None),
            ("Numeric exact-match accuracy (numeric-gold subset)", "numeric_exact_accuracy", "pct"),
            ("Gold document retrieved (hit@k)", "doc_hit_rate", "pct"), ("Retrieved chunks from gold doc (precision@k)", "doc_precision_at_k", "pct"),
            ("Gold evidence page recall@k", "evidence_page_recall_at_k", "pct"),
            ("Cost per question (answer LLM)", "cost_per_question_usd", "usd"),
            ("Judge cost per question (evaluation only, not part of the system)", "judge_cost_per_question_usd", "usd"), ("Latency per question, mean", "latency_mean_s", "s"),
            ("Latency per question, p50", "latency_p50_s", "s"), ("Latency per question, p95", "latency_p95_s", "s"),
            ("  of which retrieval (mean)", "retrieval_latency_mean_s", "s"), ("  of which LLM (mean)", "llm_latency_mean_s", "s"),
            ("Prompt tokens per question (mean)", "prompt_tokens_mean", ""), ("Completion tokens per question (mean)", "completion_tokens_mean", ""),
            ("Errors (excluded from accuracy)", "errors", ""),
            ("Client-side rate-limit queueing, total (excluded from latency)", "rate_limit_queue_seconds_total", "s"),
            ("Graph RAG fell back to the vector path", "graph_fallbacks", "")]
    for label, key, kind in rows:
        if key is None:
            lines.append(f"| {label} | " + " | ".join(f"{S[c]['correct']} / {S[c]['judged']}" for c in cols) + " |")
        else:
            lines.append(f"| {label} | " + " | ".join(fmt(S[c].get(key), kind) for c in cols) + " |")
    lines += ["", "## Accuracy by FinanceBench question type", "", "| Type | " + " | ".join(names.get(c, c) for c in cols) + " |", "|---|" + "---|" * len(cols)]
    types = sorted({t for c in cols for t in S[c]["by_question_type"]})
    for t in types:
        lines.append(f"| {t} | " + " | ".join(
            f"{fmt(S[c]['by_question_type'].get(t, {}).get('accuracy'), 'pct')} (n={S[c]['by_question_type'].get(t, {}).get('n', 0)})" for c in cols) + " |")
    if "paired" in m:
        p = m["paired"]
        lines += ["", "## Paired comparison (same questions)", "",
                  f"Both correct {p['both_correct']} · graph only {p['graph_only_correct']} · vector only {p['vector_only_correct']} · "
                  f"both wrong {p['both_wrong']} · exact McNemar p = {p['mcnemar_exact_p']}"]
    (folder / "results.md").write_text("\n".join(lines) + "\n")


ROOT_RESULTS = Path(__file__).resolve().parents[2] / "BENCHMARK_RESULTS.md"


def write_root_results() -> None:
    """Regenerate the repository's BENCHMARK_RESULTS.md from the committed result files. Never hand-edited."""
    parts = ["<!-- Generated by benchmarks/fbench (run_eval / retrieval_eval). Do not edit by hand. -->", ""]
    latest = RESULTS / "latest.json"
    if (RESULTS / "results.md").exists() and latest.exists():
        m = json.loads(latest.read_text())
        parts += [(RESULTS / "results.md").read_text().strip(), "",
                  f"Raw per-question rows: `benchmarks/outputs/{m['run_id']}/raw_outputs.jsonl`. "
                  "Method: [BENCHMARK_METHODOLOGY.md](BENCHMARK_METHODOLOGY.md).", ""]
        if m.get("partial"):
            parts += [f"> **Partial run:** {m['n_questions']} of {m['n_planned']} questions answered so far. Not the final result.", ""]
        elif m.get("subset"):
            parts += ["> This is a **stratified subset** run, not the full 150-question test set.", ""]
    else:
        parts += ["# FinanceBench results", "", "No LLM run has been published yet. Run `make eval`.", ""]
    retr = RESULTS / "retrieval_latest.json"
    if retr.exists():
        r = json.loads(retr.read_text())
        v, g = r["systems"]["vector_rag"], r["systems"]["graph_rag"]
        pct = lambda x: "–" if x is None else f"{x * 100:.1f}%"  # noqa: E731
        parts += ["## Retrieval-only evaluation (all questions, zero LLM tokens)", "",
                  f"n = {r['n_questions']} · top-k {r['top_k']} · generated {r.get('generated_at')} · `make eval-retrieval`", "",
                  "| Metric | Vector RAG (baseline) | AuditGraph Graph RAG (SelfGraph + HydraDB) |", "|---|---|---|",
                  f"| Gold document retrieved (hit@k) | {pct(v['doc_hit_rate'])} | {pct(g['doc_hit_rate'])} |",
                  f"| Retrieved chunks from gold doc (precision@k) | {pct(v['doc_precision_at_k'])} | {pct(g['doc_precision_at_k'])} |",
                  f"| Gold evidence page recall@k | {pct(v['evidence_page_recall_at_k'])} | {pct(g['evidence_page_recall_at_k'])} |",
                  f"| Any gold page retrieved | {pct(v['any_gold_page_rate'])} | {pct(g['any_gold_page_rate'])} |"]
        for t in sorted(set(v["page_recall_by_type"]) | set(g["page_recall_by_type"])):
            parts.append(f"| Page recall@k · {t} | {pct(v['page_recall_by_type'].get(t))} | {pct(g['page_recall_by_type'].get(t))} |")
        parts += [f"| Mean retrieval time | {v['retrieval_seconds_mean']:.3f}s | {g['retrieval_seconds_mean']:.3f}s |",
                  f"| Fell back to the vector path | – | {g['fallbacks']} |", ""]
    ROOT_RESULTS.write_text("\n".join(parts) + "\n")


def main() -> None:
    asyncio.run(run())


if __name__ == "__main__":
    main()
