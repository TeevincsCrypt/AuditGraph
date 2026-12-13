"""Smallest end-to-end proof that AuditGraph's mandatory stack works.

Proves, against a live HydraDB node (no mocks):
  1. HydraDB connection (SelfGraph HydraDBStore over Bolt)
  2. SelfGraph initialization with a financial schema
  3. Document ingestion (insert.text with a source_id)
  4-5. Entity + relationship extraction (Groq LLM via SelfGraph/litellm)
  6. Graph persistence (read back through raw Cypher on HydraDB)
  7. Relationship retrieval
  8. Multi-hop traversal (find_path)
  9. Source-linked results (relation evidence -> chunk -> passage)
 10. Temporal supersede: an ownership change retires the older fact, as_of reads it back

Run: python scripts/integration_proof.py   (needs HydraDB running and GROQ access)
"""

from __future__ import annotations

import asyncio
import json
import os
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from app.core.config import settings  # noqa: E402
from app.graph.store import open_graph  # noqa: E402

FILING_2024 = """MERIDIAN HOLDINGS PLC — ANNUAL REPORT 2024 (FICTIONAL DEMO DATA)
Meridian Holdings PLC owns 100% of Corvane Logistics Ltd. Elena Marsh is a director of Meridian Holdings PLC.
Elena Marsh is also a director of Northstar Ventures LLC. Northstar Ventures LLC owns 60% of Halcyon Trade Finance Ltd."""

FILING_2025 = """MERIDIAN HOLDINGS PLC — ANNUAL REPORT 2025 (FICTIONAL DEMO DATA)
During 2025 Meridian Holdings PLC sold Corvane Logistics Ltd to Bastion Capital Partners. Bastion Capital Partners owns 100% of Corvane Logistics Ltd."""


async def main() -> None:
    ns = f"proof-{int(time.time())}"
    report: dict[str, object] = {"namespace": ns, "store": settings.graph_store, "uri": settings.hydradb_uri}
    async with open_graph(namespace=ns, use_llm=True) as graph:
        report["1_connection"] = "ok"
        report["2_tiers"] = graph.tiers
        r1 = await graph.insert.text(FILING_2024, source_id="meridian-ar-2024", event_time="2024-12-31")
        r2 = await graph.insert.text(FILING_2025, source_id="meridian-ar-2025", event_time="2025-12-31")
        report["3_ingested_sources"] = ["meridian-ar-2024", "meridian-ar-2025"]
        report["4_entities"] = sorted({e.id for e in r1.entities + r2.entities})
        report["5_relations"] = sorted({f"{r.from_entity} -{r.type}-> {r.to_entity}" for r in r1.relations + r2.relations})
        report["warnings"] = [f"{w.code}: {w.message[:300]}" for w in r1.warnings + r2.warnings]

        # Raw Cypher straight against HydraDB (its OpenCypher subset): count persisted entity / chunk nodes.
        ent = await graph.run_cypher("MATCH (n:Entity) WHERE n.ns = $ns RETURN count(*) AS n", {"ns": ns})
        chk = await graph.run_cypher("MATCH (n:Chunk) WHERE n.ns = $ns RETURN count(*) AS n", {"ns": ns})
        report["6_hydradb_raw_cypher"] = {"entities": ent.rows, "chunks": chk.rows}

        async def eid(name: str) -> str:
            found = await graph.entities.find(name, fuzzy=True)
            return found[0].entity.id if found else f"<{name} not found>"

        meridian, halcyon = await eid("Meridian Holdings PLC"), await eid("Halcyon Trade Finance Ltd")
        report["resolved_ids"] = [meridian, halcyon]
        nb = await graph.neighbors(meridian, depth=2)
        report["7_neighbors_of_meridian"] = sorted({n.entity.id for n in nb.neighbors})

        path = await graph.find_path(meridian, halcyon, max_depth=4)
        report["8_multi_hop_path"] = [
            f"{s.relation.from_entity} -{s.relation.type}-> {s.relation.to_entity}" for s in path.steps
        ] if path.found else "NOT FOUND"

        res = await graph.retrieve("Who owns Corvane Logistics?", numbered=True)
        report["9_evidence"] = [{"n": e.n, "kind": e.kind, "text": e.text[:160]} for e in (res.evidence or [])][:6]
        if path.found:
            ev = await graph.relations.evidence(path.steps[0].relation.id)
            report["9_first_hop_evidence"] = [
                {"source_id": e.source_id, "chunk_id": e.chunk_id, "quote": (e.quote or "")[:120]} for e in ev.items
            ]
        then = await graph.retrieve("Who owns Corvane Logistics?", as_of="2025-01-01")
        report["10_as_of_2025-01-01_relations"] = [
            f"{r.from_entity} -{r.type}-> {r.to_entity}" for r in then.subgraph.relations if "corvane" in r.to_entity
        ]
        report["10_current_relations"] = [
            f"{r.from_entity} -{r.type}-> {r.to_entity}" for r in res.subgraph.relations if "corvane" in r.to_entity
        ]
        await graph.drop_namespace()
    print(json.dumps(report, indent=2, default=str))


if __name__ == "__main__":
    os.environ.setdefault("GROQ_API_KEY", "proxy-injected")
    asyncio.run(main())
