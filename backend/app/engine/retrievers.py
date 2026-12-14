"""AuditGraph's retrieval engine and the dense baseline it is measured against.

The two retrieval systems under test. Both return the same object: a ranked list of chunk records.

VectorRAG  — conventional dense retrieval: embed the question, exact cosine kNN over every chunk of the corpus.
GraphRAG   — AuditGraph: resolve the company and period in HydraDB through SelfGraph, walk
             Company -FILED-> Filing, route the question to statements via the metric ontology
             (FinancialMetric -REPORTED_IN-> StatementType) and Filing -HAS_SECTION-> FinancialStatement, then rank
             ONLY that filing's passages with the same embedder, reserving some of the same k slots for the routed
             statements. The passage text is served from the Chunk nodes in HydraDB.

Same chunks, same embedder, same k, same prompt, same LLM. The only difference is how candidates are scoped.
"""

from __future__ import annotations

import re
import time
from dataclasses import dataclass, field

import numpy as np

from app.engine.filings import SECTION_QUERY, filing_source, norm as _norm, question_periods
from app.engine.filings import company_filings, select_filings as _select_filings

STATEMENT_SLOTS = 3  # of the k passages, up to this many are reserved for the statement(s) the graph routes to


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
        self.metrics: list[tuple[str, str]] = []  # (normalised metric name or alias, metric entity id)
        self.metric_kinds: dict[str, list[str]] = {}  # metric id -> statement kinds, from REPORTED_IN
        self.fallback = VectorRAG(chunks, vecs, embedder, k)

    async def load(self) -> None:
        """Read the Company entities (names + aliases) from HydraDB for entity linking."""
        self.tickers: dict[str, str] = {}
        async for ent in self.graph.entities.iterate(type="Company"):
            for name in [ent.name, *(ent.aliases or [])]:
                if len(name) >= 2:
                    self.companies.append((_norm(name), ent.id))
            if (ent.properties or {}).get("ticker"):
                self.tickers[ent.properties["ticker"]] = ent.id
        self.companies.sort(key=lambda x: -len(x[0]))  # longest match first
        # The financial-metric ontology: FinancialMetric -REPORTED_IN-> StatementType, read from HydraDB.
        async for m in self.graph.entities.iterate(type="FinancialMetric"):
            for name in [m.name, *(m.aliases or [])]:
                self.metrics.append((_norm(name), m.id))
            res = await self.graph.neighbors(m.id, depth=1, direction="out", types=["REPORTED_IN"], limit=10)
            self.metric_kinds[m.id] = [(nb.entity.properties or {}).get("kind") for nb in res.neighbors]

    def link_metrics(self, question: str) -> tuple[list[str], set[str]]:
        qn = _norm(question)
        ids = sorted({mid for name, mid in self.metrics if name in qn})
        return ids, {k for mid in ids for k in self.metric_kinds.get(mid, []) if k}

    def link_company(self, question: str) -> str | None:
        qn = _norm(question)
        for name, eid in self.companies:
            if name in qn:
                return eid
        for tok in re.findall(r"\b[A-Z]{2,5}\b", question):  # tickers only as written in uppercase
            if tok in self.tickers:
                return self.tickers[tok]
        return None

    async def _filings(self, company_id: str) -> list[tuple[dict, str]]:
        return await company_filings(self.graph, company_id)

    @staticmethod
    def select_filings(filings: list[dict], years: list[int], quarter: int | None, question: str) -> list[dict]:
        return _select_filings(filings, years, quarter, question)

    async def _section_chunks(self, filing_id: str, kinds: set[str]) -> dict[str, set[int]]:
        """Filing -HAS_SECTION-> FinancialStatement (of the routed kinds), then the chunk ids its evidence cites."""
        if not kinds:
            return {}
        res = await self.graph.neighbors(filing_id, depth=1, direction="out", types=["HAS_SECTION"], limit=20)
        hits: dict[str, set[int]] = {}
        rel_by_target = {r.to_entity: r.id for r in res.relations if r.from_entity == filing_id}
        for nb in res.neighbors:
            kind = (nb.entity.properties or {}).get("kind")
            if kind not in kinds or nb.entity.id not in rel_by_target:
                continue
            page = await self.graph.relations.evidence(rel_by_target[nb.entity.id], limit=200)
            for ev in page.items:
                if ev.chunk_id:
                    idx = int(ev.chunk_id.rsplit(":", 1)[1])
                    if (ev.source_id, idx) in self.pos:
                        hits.setdefault(kind, set()).add(self.pos[(ev.source_id, idx)])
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
        sv_by_source: dict[str, str] = {}
        for f in chosen:
            # The FILED relation's evidence names the source document (and version) the filing was ingested from.
            source, version = await filing_source(self.graph, f, rel_ids.get(f["id"]))
            if version:
                sv_by_source[source] = version
            sources.append(source)
            cand.extend(self.by_doc.get(source, []))
        kinds = {k for k, pat in SECTION_QUERY.items() if pat.search(question)}
        metric_ids, metric_kinds = self.link_metrics(question)
        kinds |= metric_kinds
        by_kind: dict[str, set[int]] = {}
        for f in chosen:
            for kind, hits in (await self._section_chunks(f["id"], kinds)).items():
                by_kind.setdefault(kind, set()).update(hits)
        trace.update({"sources": sources, "metrics": metric_ids, "sections": sorted(kinds),
                      "section_chunks": sum(len(v) for v in by_kind.values()), "candidates": len(cand)})
        if not cand:
            r = await self.fallback.retrieve(question)
            r.trace = {**trace, "fallback": "no filing chunks; plain dense retrieval"}
            r.seconds = time.perf_counter() - t0
            return r
        q = self.embedder.query(question)
        idx = np.array(cand)
        sims = self.vecs[idx] @ q
        score = {int(i): float(v) for i, v in zip(idx, sims)}
        ranked = [int(i) for i in idx[np.argsort(-sims)]]
        # Reserve up to STATEMENT_SLOTS of the k slots for the routed statements (round-robin over kinds, best chunk
        # first by the same embedder), then fill the rest by similarity. Same k as the baseline.
        chosen_idx: list[int] = []
        queues = [sorted((i for i in by_kind[k] if i in score), key=lambda i: -score[i]) for k in sorted(by_kind)]
        while len(chosen_idx) < min(STATEMENT_SLOTS, self.k) and any(queues):
            for qu in queues:
                while qu and qu[0] in chosen_idx:
                    qu.pop(0)
                if qu and len(chosen_idx) < min(STATEMENT_SLOTS, self.k):
                    chosen_idx.append(qu.pop(0))
        for i in ranked:
            if len(chosen_idx) >= self.k:
                break
            if i not in chosen_idx:
                chosen_idx.append(i)
        order = chosen_idx
        picked = [self.chunks[i] for i in order]
        # The passages handed to the LLM are read back from the Chunk nodes SelfGraph stored in HydraDB.
        served = []
        from_db = 0
        for c in picked:
            sv = sv_by_source.get(c["doc_name"])
            node = await self.graph.store.get_node(self.graph.namespace, "Chunk", f"{sv}:chunk:{c['index']}") if sv else None
            if node and node.get("text"):
                served.append({**c, "text": node["text"], "hydradb_chunk_id": f"{sv}:chunk:{c['index']}"})
                from_db += 1
            else:
                served.append(c)
        trace["context_from_hydradb"] = f"{from_db}/{len(picked)}"
        return Retrieval(served, [score[i] for i in order], time.perf_counter() - t0, trace)
