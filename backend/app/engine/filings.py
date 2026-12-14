"""Filing routing: the part of AuditGraph's retrieval engine that walks the graph to the right document.

Used by the product (the AI Investigator, over a workspace's uploads) and by the FinanceBench benchmark (over SEC
filings): link the company named in a question to its Company entity, walk Company -FILED-> Filing in HydraDB through
SelfGraph, pick the filing(s) the question's period and document type point at, and read from the FILED relation's
evidence which source document each filing was ingested from. Retrieval is then scoped to those documents.
"""

from __future__ import annotations

import re

SECTION_QUERY = {
    "cash_flow_statement": re.compile(r"cash\s*flows?\s+statement|statement\s+of\s+cash\s+flows?|cash\s+flow", re.I),
    "balance_sheet": re.compile(r"balance\s+sheet|statement\s+of\s+financial\s+position", re.I),
    "income_statement": re.compile(r"income\s+statement|p\s*&\s*l|statement\s+of\s+(income|operations)|profit\s+and\s+loss", re.I),
    "segment_note": re.compile(r"\bsegments?\b", re.I),
}

DOC_TYPE_HINTS = {"10q": r"10-?q|quarter", "8k": r"8-?k", "earnings": r"earnings|press release", "10k": r"10-?k|annual report"}


def norm(text: str) -> str:
    return " " + re.sub(r"[^a-z0-9&]+", " ", text.lower()).strip() + " "


def question_periods(question: str) -> tuple[list[int], int | None]:
    years = [int(y) for y in re.findall(r"(?<!\d)((?:19|20)\d{2})(?!\d)", question)]
    years += [2000 + int(y) for y in re.findall(r"\bFY\s?'?(\d{2})\b", question, re.I)]
    q = re.search(r"\bQ([1-4])\b|\b(first|second|third|fourth)\s+quarter\b", question, re.I)
    quarter = None
    if q:
        quarter = int(q.group(1)) if q.group(1) else ["first", "second", "third", "fourth"].index(q.group(2).lower()) + 1
    return sorted(set(years)), quarter


def select_filings(filings: list[dict], years: list[int], quarter: int | None, question: str) -> list[dict]:
    """Choose among a company's filings by the period and document type the question asks about."""
    if not filings:
        return []
    ql = question.lower()
    pool = filings
    if years:
        target = max(years)
        same = [f for f in pool if int(f.get("fiscal_year", 0) or 0) == target]
        if not same:  # a later filing also reports earlier years
            later = sorted({int(f.get("fiscal_year", 0) or 0) for f in pool if int(f.get("fiscal_year", 0) or 0) > target})
            same = [f for f in pool if later and int(f.get("fiscal_year", 0) or 0) == later[0]]
        pool = same or pool
    if quarter:
        qf = [f for f in pool if int(f.get("quarter", 0) or 0) == quarter]
        pool = qf or pool
    typed = [f for f in pool if re.search(DOC_TYPE_HINTS.get(f.get("doc_type", ""), r"$^"), ql)]
    if typed:
        pool = typed
    elif not quarter and len(pool) > 1 and not any(re.search(h, ql) for h in DOC_TYPE_HINTS.values()):
        annual = [f for f in pool if f.get("doc_type") == "10k"]
        pool = annual or pool
    return pool


async def company_filings(graph, company_id: str) -> list[tuple[dict, str | None]]:
    """Company -FILED-> Filing, walked in HydraDB. Returns (filing entity props, FILED relation id)."""
    res = await graph.neighbors(company_id, depth=1, direction="out", types=["FILED"], limit=100)
    rel_by_target = {r.to_entity: r.id for r in res.relations if r.from_entity == company_id}
    return [({"id": nb.entity.id, "name": nb.entity.name, **(nb.entity.properties or {})}, rel_by_target.get(nb.entity.id))
            for nb in res.neighbors if nb.entity.type == "Filing"]


async def filing_source(graph, filing: dict, filed_rel_id: str | None) -> tuple[str, str | None]:
    """The source document (and version) a filing was ingested from, read from its FILED relation's evidence."""
    source, version = filing["name"], filing.get("source_version")
    if filed_rel_id and not version:
        ev = await graph.relations.evidence(filed_rel_id, limit=5)
        if ev.items:
            source, version = ev.items[0].source_id, ev.items[0].source_version
    return source, version


async def route(graph, question: str, company_id: str) -> dict:
    """Walk from a company to the filing(s) a question is about. Returns a trace with the chosen source documents."""
    filings = await company_filings(graph, company_id)
    years, quarter = question_periods(question)
    chosen = select_filings([f for f, _ in filings], years, quarter, question)
    rel_ids = {f["id"]: rid for f, rid in filings}
    sources, versions = [], {}
    for f in chosen:
        s, v = await filing_source(graph, f, rel_ids.get(f["id"]))
        sources.append(s)
        if v:
            versions[s] = v
    return {"company": company_id, "years": years, "quarter": quarter,
            "filings_available": [f["name"] for f, _ in filings], "filings_selected": [f["name"] for f in chosen],
            "filing_ids": [f["id"] for f in chosen], "sources": sources, "source_versions": versions}


async def filing_passages(graph, source_version: str, max_chunks: int = 400) -> list[dict]:
    """The Chunk nodes SelfGraph stored for one source version, read back from HydraDB in order."""
    out = []
    for i in range(max_chunks):
        cid = f"{source_version}:chunk:{i}"
        node = await graph.store.get_node(graph.namespace, "Chunk", cid)
        if not node:
            break
        if node.get("text"):
            out.append({"chunk_id": cid, "index": i, "text": node["text"]})
    return out


_WORD = re.compile(r"[a-z0-9]+")
_STOP = set("the a an of to in on for and or is was were be by with what which who how did does do at as from that this "
            "it its their there between any has have had".split())


def rank_passages(question: str, passages: list[dict], k: int) -> list[dict]:
    """BM25 over the routed filing's passages. (The benchmark ranks the same routed candidates with a dense embedder;
    the hosted API ranks lexically so it needs no embedding model in memory.)"""
    import math

    q = [w for w in _WORD.findall(question.lower()) if w not in _STOP]
    docs = [_WORD.findall(p["text"].lower()) for p in passages]
    if not q or not docs:
        return passages[:k]
    n, avg = len(docs), sum(map(len, docs)) / len(docs)
    df = {w: sum(1 for d in docs if w in d) for w in set(q)}
    scored = []
    for p, d in zip(passages, docs):
        s = 0.0
        for w in q:
            tf = d.count(w)
            if tf:
                idf = math.log(1 + (n - df[w] + 0.5) / (df[w] + 0.5))
                s += idf * tf * 2.2 / (tf + 1.2 * (0.25 + 0.75 * len(d) / avg))
        scored.append((s, p))
    return [p for s, p in sorted(scored, key=lambda x: -x[0]) if s > 0][:k]


def best_window(question: str, text: str, width: int = 900) -> str:
    """The `width`-character span of a passage that best matches the question (whole lines, BM25-ish term overlap),
    so a long routed chunk is shown at the part that answers, not just its first characters."""
    if len(text) <= width:
        return text
    q = {w for w in _WORD.findall(question.lower()) if len(w) > 2}
    lines = text.splitlines(keepends=True)
    best, best_score = (0, 0), -1.0
    for i in range(len(lines)):
        span, score, j = 0, 0.0, i
        while j < len(lines) and span + len(lines[j]) <= width:
            score += len(q & set(_WORD.findall(lines[j].lower())))
            span += len(lines[j])
            j += 1
        if score > best_score:
            best, best_score = (i, max(j, i + 1)), score
    out = "".join(lines[best[0]:best[1]])
    return (out if out.strip() else text)[:width]
