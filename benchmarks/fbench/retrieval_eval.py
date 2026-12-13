"""Retrieval-only evaluation (no LLM calls, zero tokens): for every question, does each system put the gold filing and
the gold evidence pages into its top-k context? Run with `make eval-retrieval`.

This complements run_eval.py (which needs the LLM for answers and judging). It is also how retrieval changes were
assessed without spending the answer-LLM budget.
"""

from __future__ import annotations

import asyncio
import json
import time
from collections import defaultdict

from fbench.common import CACHE, RESULTS, load_config, load_questions
from fbench.run_eval import gold_pages


async def run() -> dict:
    from app.graph.store import open_graph
    from fbench import build_graph, prepare
    from fbench.retrievers import Embedder, GraphRAG, VectorRAG

    cfg = load_config()
    questions = load_questions()
    prepare.main()
    await build_graph.build()
    chunks, vecs, docs = prepare.load_prepared()
    embedder = Embedder(cfg["embedding_model"], str(CACHE / "models"))
    rows = []
    async with open_graph(namespace=cfg["graph_namespace"], schema=build_graph.SCHEMA) as graph:
        g = GraphRAG(graph, chunks, vecs, embedder, cfg["top_k"])
        await g.load()
        systems = {"vector_rag": VectorRAG(chunks, vecs, embedder, cfg["top_k"]), "graph_rag": g}
        for q in questions:
            gp = gold_pages(q, docs)
            for name, sys_ in systems.items():
                r = await sys_.retrieve(q["question"])
                pages = {p for c in r.chunks if c["doc_name"] == q["doc_name"] for p in c["pages"]}
                rows.append({"id": q["financebench_id"], "system": name, "type": q["question_type"],
                             "doc_hit": any(c["doc_name"] == q["doc_name"] for c in r.chunks),
                             "doc_precision": sum(c["doc_name"] == q["doc_name"] for c in r.chunks) / max(1, len(r.chunks)),
                             "page_recall": len(gp & pages) / max(1, len(gp)), "seconds": r.seconds,
                             "fallback": bool(r.trace.get("fallback")), "trace": r.trace})
    out: dict = {"n_questions": len(questions), "top_k": cfg["top_k"], "embedding_model": cfg["embedding_model"],
                 "llm_tokens": 0, "systems": {}}
    for name in ("vector_rag", "graph_rag"):
        rs = [r for r in rows if r["system"] == name]
        by_type = defaultdict(list)
        for r in rs:
            by_type[r["type"]].append(r["page_recall"])
        out["systems"][name] = {
            "doc_hit_rate": round(sum(r["doc_hit"] for r in rs) / len(rs), 4),
            "doc_precision_at_k": round(sum(r["doc_precision"] for r in rs) / len(rs), 4),
            "evidence_page_recall_at_k": round(sum(r["page_recall"] for r in rs) / len(rs), 4),
            "any_gold_page_rate": round(sum(r["page_recall"] > 0 for r in rs) / len(rs), 4),
            "retrieval_seconds_mean": round(sum(r["seconds"] for r in rs) / len(rs), 4),
            "fallbacks": sum(r["fallback"] for r in rs),
            "page_recall_by_type": {t: round(sum(v) / len(v), 4) for t, v in by_type.items()},
        }
    out["generated_at"] = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
    RESULTS.mkdir(parents=True, exist_ok=True)
    (RESULTS / "retrieval_latest.json").write_text(json.dumps(out, indent=2))
    (RESULTS / "retrieval_rows.jsonl").write_text("\n".join(json.dumps(r) for r in rows) + "\n")
    from fbench.run_eval import write_root_results
    write_root_results()
    print(json.dumps(out, indent=2))
    return out


def main() -> None:
    asyncio.run(run())


if __name__ == "__main__":
    main()
