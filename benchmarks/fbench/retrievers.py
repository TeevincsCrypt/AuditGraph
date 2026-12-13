"""The two retrieval systems under test. Both return the same object: a ranked list of chunk records.

VectorRAG  — conventional dense retrieval: embed the question, exact cosine kNN over every chunk of the corpus.
GraphRAG   — AuditGraph: resolve the company and period in HydraDB through SelfGraph, walk
             Company -FILED-> Filing (-HAS_SECTION-> FinancialStatement), pull the source passages those graph
             facts cite, then rank ONLY those passages with the same embedder and take the same top-k.

Same chunks, same embedder, same k, same prompt, same LLM. The only difference is how candidates are scoped.
"""

from __future__ import annotations

import re
import time
from dataclasses import dataclass, field

import numpy as np

SECTION_QUERY = {
    "cash_flow_statement": re.compile(r"cash\s*flows?\s+statement|statement\s+of\s+cash\s+flows?|cash\s+flow", re.I),
    "balance_sheet": re.compile(r"balance\s+sheet|statement\s+of\s+financial\s+position", re.I),
    "income_statement": re.compile(r"income\s+statement|p\s*&\s*l|statement\s+of\s+(income|operations)|profit\s+and\s+loss", re.I),
    "segment_note": re.compile(r"\bsegments?\b", re.I),
}
SECTION_BOOST = 0.05


@dataclass
class Retrieval:
    chunks: list[dict]
    scores: list[float]
    seconds: float
    trace: dict = field(default_factory=dict)


class Embedder:
    def __init__(self, model_name: str, cache_dir: str) -> None:
        from fastembed import TextEmbedding

        self.model = TextEmbedding(model_name, cache_dir=cache_dir)

    def query(self, text: str) -> np.ndarray:
        # bge models recommend this instruction prefix for short retrieval queries
        v = np.array(next(iter(self.model.query_embed([text]))), dtype=np.float32)
        return v / (np.linalg.norm(v) + 1e-12)


class VectorRAG:
    name = "vector_rag"

    def __init__(self, chunks: list[dict], vecs: np.ndarray, embedder: Embedder, k: int) -> None:
        self.chunks, self.vecs, self.embedder, self.k = chunks, vecs, embedder, k

    async def retrieve(self, question: str) -> Retrieval:
        t0 = time.perf_counter()
        q = self.embedder.query(question)
        sims = self.vecs @ q
        top = np.argsort(-sims)[: self.k]
        return Retrieval([self.chunks[i] for i in top], [float(sims[i]) for i in top], time.perf_counter() - t0,
                         {"candidates": len(self.chunks)})


def _norm(text: str) -> str:
    return " " + re.sub(r"[^a-z0-9&]+", " ", text.lower()).strip() + " "


def question_periods(question: str) -> tuple[list[int], int | None]:
    years = [int(y) for y in re.findall(r"(?<!\d)((?:19|20)\d{2})(?!\d)", question)]
    years += [2000 + int(y) for y in re.findall(r"\bFY\s?'?(\d{2})\b", question, re.I)]
    q = re.search(r"\bQ([1-4])\b|\b(first|second|third|fourth)\s+quarter\b", question, re.I)
    quarter = None
    if q:
        quarter = int(q.group(1)) if q.group(1) else ["first", "second", "third", "fourth"].index(q.group(2).lower()) + 1
    return sorted(set(years)), quarter


class GraphRAG:
    name = "graph_rag"

    def __init__(self, graph, chunks: list[dict], vecs: np.ndarray, embedder: Embedder, k: int) -> None:
        self.graph, self.embedder, self.k = graph, embedder, k
        self.chunks, self.vecs = chunks, vecs
        self.by_doc: dict[str, list[int]] = {}
        self.pos: dict[tuple[str, int], int] = {}
        for i, c in enumerate(chunks):
            self.by_doc.setdefault(c["doc_name"], []).append(i)
            self.pos[(c["doc_name"], c["index"])] = i
        self.companies: list[tuple[str, str]] = []  # (normalised name or alias, entity id)
        self.fallback = VectorRAG(chunks, vecs, embedder, k)

    async def load(self) -> None:
        """Read the Company entities (names + aliases) from HydraDB for entity linking."""
        async for ent in self.graph.entities.iterate(type="Company"):
            for name in [ent.name, *(ent.aliases or [])]:
                if len(name) >= 2:
                    self.companies.append((_norm(name), ent.id))
        self.companies.sort(key=lambda x: -len(x[0]))  # longest match first

    def link_company(self, question: str) -> str | None:
        qn = _norm(question)
        for name, eid in self.companies:
            if name in qn:
                return eid
        return None

    async def _filings(self, company_id: str) -> list[tuple[dict, str]]:
        """Company -FILED-> Filing, walked in HydraDB. Returns (filing entity props, FILED relation id)."""
        res = await self.graph.neighbors(company_id, depth=1, direction="out", types=["FILED"], limit=100)
        rel_by_target = {r.to_entity: r.id for r in res.relations if r.from_entity == company_id}
        return [({"id": nb.entity.id, "name": nb.entity.name, **(nb.entity.properties or {})}, rel_by_target.get(nb.entity.id))
                for nb in res.neighbors]

    @staticmethod
    def select_filings(filings: list[dict], years: list[int], quarter: int | None, question: str) -> list[dict]:
        if not filings:
            return []
        ql = question.lower()
        pool = filings
        if years:
            target = max(years)
            same = [f for f in pool if int(f.get("fiscal_year", 0)) == target]
            if not same:  # a later filing also reports earlier years
                later = sorted({int(f.get("fiscal_year", 0)) for f in pool if int(f.get("fiscal_year", 0)) > target})
                same = [f for f in pool if later and int(f.get("fiscal_year", 0)) == later[0]]
            pool = same or pool
        if quarter:
            qf = [f for f in pool if int(f.get("quarter", 0)) == quarter]
            pool = qf or pool
        hints = {"10q": r"10-?q|quarter", "8k": r"8-?k", "earnings": r"earnings|press release", "10k": r"10-?k|annual report"}
        typed = [f for f in pool if re.search(hints.get(f.get("doc_type", ""), r"$^"), ql)]
        if typed:
            pool = typed
        elif not quarter and len(pool) > 1 and not any(re.search(h, ql) for h in hints.values()):
            annual = [f for f in pool if f.get("doc_type") == "10k"]
            pool = annual or pool
        return pool

    async def _section_chunks(self, filing_id: str, kinds: set[str]) -> set[int]:
        """Filing -HAS_SECTION-> FinancialStatement, then the chunk ids its evidence cites."""
        if not kinds:
            return set()
        res = await self.graph.neighbors(filing_id, depth=1, direction="out", types=["HAS_SECTION"], limit=20)
        hits: set[int] = set()
        rel_by_target = {r.to_entity: r.id for r in res.relations if r.from_entity == filing_id}
        for nb in res.neighbors:
            if (nb.entity.properties or {}).get("kind") not in kinds or nb.entity.id not in rel_by_target:
                continue
            page = await self.graph.relations.evidence(rel_by_target[nb.entity.id], limit=200)
            for ev in page.items:
                if ev.chunk_id:
                    idx = int(ev.chunk_id.rsplit(":", 1)[1])
                    if (ev.source_id, idx) in self.pos:
                        hits.add(self.pos[(ev.source_id, idx)])
        return hits

    async def retrieve(self, question: str) -> Retrieval:
        t0 = time.perf_counter()
        trace: dict = {}
        company = self.link_company(question)
        trace["company"] = company
        if not company:
            r = await self.fallback.retrieve(question)
            r.trace = {**trace, "fallback": "no company linked; plain dense retrieval", **r.trace}
            r.seconds = time.perf_counter() - t0
            return r
        filings = await self._filings(company)
        years, quarter = question_periods(question)
        chosen = self.select_filings([f for f, _ in filings], years, quarter, question)
        trace.update({"years": years, "quarter": quarter, "filings_available": [f["name"] for f, _ in filings],
                      "filings_selected": [f["name"] for f in chosen]})
        rel_ids = {f["id"]: rid for f, rid in filings}
        cand: list[int] = []
        sources = []
        for f in chosen:
            # The FILED relation's evidence names the source document (and version) the filing was ingested from.
            source = f["name"]
            if rel_ids.get(f["id"]):
                ev = await self.graph.relations.evidence(rel_ids[f["id"]], limit=5)
                if ev.items:
                    source = ev.items[0].source_id
            sources.append(source)
            cand.extend(self.by_doc.get(source, []))
        kinds = {k for k, pat in SECTION_QUERY.items() if pat.search(question)}
        boosted: set[int] = set()
        for f in chosen:
            boosted |= await self._section_chunks(f["id"], kinds)
        trace.update({"sources": sources, "sections": sorted(kinds), "section_chunks": len(boosted), "candidates": len(cand)})
        if not cand:
            r = await self.fallback.retrieve(question)
            r.trace = {**trace, "fallback": "no filing chunks; plain dense retrieval"}
            r.seconds = time.perf_counter() - t0
            return r
        q = self.embedder.query(question)
        idx = np.array(cand)
        sims = self.vecs[idx] @ q
        sims = sims + np.array([SECTION_BOOST if i in boosted else 0.0 for i in cand], dtype=np.float32)
        order = np.argsort(-sims)[: self.k]
        return Retrieval([self.chunks[idx[o]] for o in order], [float(sims[o]) for o in order], time.perf_counter() - t0, trace)
