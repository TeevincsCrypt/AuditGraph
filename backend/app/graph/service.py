"""Read-side graph operations over SelfGraph + HydraDB used by the API, analytics and the investigator."""

from __future__ import annotations

import asyncio
from collections import Counter
from datetime import datetime, timedelta, timezone
from typing import Any

from selfgraph import SelfGraph


def ent_dict(e) -> dict:
    return {"id": e.id, "type": e.type, "name": e.name, "aliases": list(e.aliases or []),
            "properties": dict(e.properties or {}), "source_count": getattr(e, "source_count", None),
            "placeholder": bool(getattr(e, "placeholder", False))}


def rel_dict(r) -> dict:
    def iso(v):
        return v.isoformat() if hasattr(v, "isoformat") else v

    return {"id": r.id, "type": r.type, "from": r.from_entity, "to": r.to_entity, "properties": dict(r.properties or {}),
            "event_time": iso(getattr(r, "event_time", None)), "created_at": iso(getattr(r, "created_at", None)),
            "invalidated_at": iso(getattr(r, "invalidated_at", None)), "invalidated_by": getattr(r, "invalidated_by", None),
            "revision": getattr(r, "revision", None), "is_current": getattr(r, "is_current", None),
            "source_count": getattr(r, "source_count", None), "certified": bool(getattr(r, "certified_at", None))}


async def all_entities(graph: SelfGraph) -> dict[str, dict]:
    out = {}
    async for e in graph.entities.iterate():
        out[e.id] = ent_dict(e)
    return out


def point_in_time(as_of: str) -> tuple[datetime, datetime]:
    """A one-second [from, to) window at the end of the given day: 'as of 2025-01-15' = what held at 23:59:59 that day.

    SelfGraph's relations.list reads versions valid in a [valid_from, valid_to) range; it rejects an empty range."""
    d = datetime.fromisoformat(as_of[:10]).replace(tzinfo=timezone.utc) if len(as_of) <= 10 else datetime.fromisoformat(as_of)
    if d.tzinfo is None:
        d = d.replace(tzinfo=timezone.utc)
    end = d + timedelta(days=1) if len(as_of) <= 10 else d + timedelta(seconds=1)
    return end - timedelta(seconds=1), end


async def all_relations(graph: SelfGraph, *, include_invalidated: bool = False, as_of: str | None = None) -> list[dict]:
    rels, cursor = [], None
    kw: dict[str, Any] = {"include_invalidated": include_invalidated, "limit": 500}
    if as_of:
        kw["valid_from"], kw["valid_to"] = point_in_time(as_of)
    while True:
        page = await graph.relations.list(cursor=cursor, **kw)
        rels += [rel_dict(r) for r in page.items]
        cursor = page.next_cursor
        if not cursor:
            break
    if as_of:  # a version boundary inside the window could yield two versions of one relation: keep the later one
        best: dict[str, dict] = {}
        for r in rels:
            if r["id"] not in best or (str(r["event_time"] or ""), r["revision"] or 0) > (str(best[r["id"]]["event_time"] or ""), best[r["id"]]["revision"] or 0):
                best[r["id"]] = r
        rels = list(best.values())
    return rels


def is_active(rel: dict) -> bool:
    return (rel.get("properties") or {}).get("status") != "ended"


async def snapshot(graph: SelfGraph, *, as_of: str | None = None, include_history: bool = False) -> dict:
    entities, relations = await asyncio.gather(all_entities(graph), all_relations(graph, include_invalidated=include_history, as_of=as_of))
    return {"entities": entities, "relations": relations}


async def stats(graph: SelfGraph) -> dict:
    snap = await snapshot(graph)
    ents, rels = snap["entities"], snap["relations"]
    by_type = Counter(e["type"] for e in ents.values())
    rel_types = Counter(r["type"] for r in rels)
    ns = graph.namespace
    raw: dict[str, Any] = {}
    for label in ("Entity", "Chunk", "Source"):
        try:
            res = await graph.run_cypher(f"MATCH (n:{label}) WHERE n.ns = $ns RETURN count(*) AS n", {"ns": ns})
            raw[label] = res.rows[0]["n"]
        except Exception as exc:  # noqa: BLE001
            raw[label] = f"error: {exc}"
    return {"namespace": ns, "entities": len(ents), "relations": len(rels), "entity_types": dict(by_type),
            "relation_types": dict(rel_types), "companies": by_type.get("Company", 0), "people": by_type.get("Person", 0),
            "hydradb_raw_counts": raw}


async def passage(graph: SelfGraph, chunk_id: str | None) -> dict | None:
    """Fetch a source chunk straight from HydraDB through the SelfGraph store primitive."""
    if not chunk_id:
        return None
    node = await graph.store.get_node(graph.namespace, "Chunk", chunk_id)
    if not node:
        return None
    return {"chunk_id": chunk_id, "text": node.get("text"), "index": node.get("index")}


async def relation_evidence(graph: SelfGraph, rel_id: str, limit: int = 10) -> list[dict]:
    page = await graph.relations.evidence(rel_id, limit=limit)
    out = []
    for ev in page.items:
        p = await passage(graph, ev.chunk_id)
        out.append({"source_id": ev.source_id, "source_version": ev.source_version, "chunk_id": ev.chunk_id,
                    "quote": ev.quote, "confidence": ev.confidence, "passage": (p or {}).get("text")})
    return out


async def entity_detail(graph: SelfGraph, entity_id: str) -> dict | None:
    e = await graph.entities.get(entity_id)
    if not e:
        return None
    out_rels = await graph.relations.list(from_entity=entity_id, include_invalidated=True, limit=500)
    in_rels = await graph.relations.list(to_entity=entity_id, include_invalidated=True, limit=500)
    rels = [rel_dict(r) for r in out_rels.items + in_rels.items]
    ids = {r["from"] for r in rels} | {r["to"] for r in rels}
    names = {}
    for i in ids:
        x = await graph.entities.get(i)
        if x:
            names[i] = {"name": x.name, "type": x.type}
    ev = await graph.entities.evidence(entity_id, limit=20)
    sources = sorted({x.source_id for x in ev.items})
    for r in rels:
        r["from_name"] = names.get(r["from"], {}).get("name", r["from"])
        r["to_name"] = names.get(r["to"], {}).get("name", r["to"])
        r["active"] = r["invalidated_at"] is None and is_active(r)
    return {"entity": ent_dict(e), "relations": rels, "sources": sources}


async def subgraph(graph: SelfGraph, entity_id: str, depth: int = 2, types: list[str] | None = None,
                   as_of: str | None = None, limit: int = 150) -> dict:
    res = await graph.neighbors(entity_id, depth=depth, direction="both", types=types or None, limit=limit, as_of=as_of)
    nodes = {res.start.id: {**ent_dict(res.start), "distance": 0}}
    for n in res.neighbors:
        nodes[n.entity.id] = {**ent_dict(n.entity), "distance": n.distance}
    edges = [rel_dict(r) for r in res.relations if r.from_entity in nodes and r.to_entity in nodes]
    return {"nodes": list(nodes.values()), "edges": edges, "truncated": res.truncated}


async def full_graph(graph: SelfGraph, as_of: str | None = None, limit: int = 400) -> dict:
    snap = await snapshot(graph, as_of=as_of)
    rels = snap["relations"][:limit * 3]
    used = {r["from"] for r in rels} | {r["to"] for r in rels}
    nodes = [e for i, e in snap["entities"].items() if i in used][:limit]
    keep = {n["id"] for n in nodes}
    return {"nodes": nodes, "edges": [r for r in rels if r["from"] in keep and r["to"] in keep]}


async def find_path(graph: SelfGraph, a: str, b: str, max_depth: int = 4, types: list[str] | None = None, as_of: str | None = None) -> dict:
    res = await graph.find_path(a, b, max_depth=max_depth, types=types or None, as_of=as_of)
    steps = []
    for s in res.steps:
        steps.append({"relation": rel_dict(s.relation), "direction": s.direction, "entity": ent_dict(s.entity),
                      "evidence": await relation_evidence(graph, s.relation.id, limit=3)})
    return {"found": res.found, "start": ent_dict(res.start), "end": ent_dict(res.end), "steps": steps}


async def timeline(graph: SelfGraph, entity_id: str | None = None) -> list[dict]:
    """Every relation version (including retired ones) ordered by effective time."""
    rels = await all_relations(graph, include_invalidated=True)
    if entity_id:
        rels = [r for r in rels if entity_id in (r["from"], r["to"])]
    events = []
    ents = await all_entities(graph)
    for r in rels:
        versions = await graph.relations.versions(r["id"])
        for v in versions:
            d = rel_dict(v)
            when = d["event_time"]  # None = the source gave no effective date (shown as undated, not as ingestion time)
            label = "ended" if (d["properties"] or {}).get("status") == "ended" else ("superseded" if d["invalidated_at"] else "asserted")
            events.append({**d, "when": when, "kind": label,
                           "from_name": ents.get(d["from"], {}).get("name", d["from"]),
                           "to_name": ents.get(d["to"], {}).get("name", d["to"])})
            if d["invalidated_at"] and d["invalidated_at"] != (when or d["created_at"]):
                events.append({**d, "when": d["invalidated_at"], "kind": "retired",
                               "from_name": ents.get(d["from"], {}).get("name", d["from"]),
                               "to_name": ents.get(d["to"], {}).get("name", d["to"])})
    seen, out = set(), []
    for e in sorted(events, key=lambda x: (x["when"] is None, str(x["when"] or ""))):
        key = (e["id"], e["revision"], e["kind"])
        if key not in seen:
            seen.add(key)
            out.append(e)
    return out


async def compare_dates(graph: SelfGraph, date_a: str, date_b: str, entity_id: str | None = None) -> dict:
    """Relations valid at date_a vs date_b (SelfGraph as_of reads): added, removed, changed."""
    a, b = await all_relations(graph, as_of=date_a), await all_relations(graph, as_of=date_b)
    if entity_id:
        a = [r for r in a if entity_id in (r["from"], r["to"])]
        b = [r for r in b if entity_id in (r["from"], r["to"])]
    a_act = {r["id"]: r for r in a if is_active(r)}
    b_act = {r["id"]: r for r in b if is_active(r)}
    ents = await all_entities(graph)

    def named(r):
        return {**r, "from_name": ents.get(r["from"], {}).get("name", r["from"]), "to_name": ents.get(r["to"], {}).get("name", r["to"])}

    changed = []
    for rid in set(a_act) & set(b_act):
        pa, pb = a_act[rid]["properties"], b_act[rid]["properties"]
        diffs = {k: [pa.get(k), pb.get(k)] for k in set(pa) | set(pb) if pa.get(k) != pb.get(k) and k not in ("status",)}
        if diffs:
            changed.append({**named(b_act[rid]), "changes": diffs})
    return {"date_a": date_a, "date_b": date_b,
            "added": [named(b_act[i]) for i in set(b_act) - set(a_act)],
            "removed": [named(a_act[i]) for i in set(a_act) - set(b_act)],
            "changed": changed,
            "unchanged": len(set(a_act) & set(b_act)) - len(changed)}
