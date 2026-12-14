"""AI Investigator: graph retrieval first, then a grounded answer.

Pipeline
 1. Interpret the question (Groq, JSON): entity names, intent, relation types, dates.
 2. Link entities against the graph (exact name/alias match, then SelfGraph fuzzy `entities.find`).
 3. Traverse HydraDB through SelfGraph: shortest paths between named entities (`find_path`), the connected
    network around one entity (`neighbors`, filtered to control relations), time-aware reads (`as_of`).
 4. Collect evidence: every relation on a path carries its own source evidence (document, chunk, passage).
    SelfGraph `retrieve(numbered=True)` adds budgeted source passages around the linked entities.
 5. Ask Groq to answer ONLY from the numbered evidence and graph facts, as JSON with citation ids.
 6. Drop any citation that does not exist; report what is missing.

The paths shown to the user are the graph's own paths — the LLM never invents them.
"""

from __future__ import annotations

import json
import re
import time
from itertools import combinations

from app.core.config import settings
from app.engine.filings import best_window, filing_passages, rank_passages, route
from app.graph.ontology import CONTROL_TYPES, PEOPLE_ROLE_TYPES
from app.graph.service import ent_dict, rel_dict, relation_evidence
from app.services.groq_client import GroqClient

_client: GroqClient | None = None


def client() -> GroqClient:
    global _client
    if _client is None:
        _client = GroqClient()
    return _client


INTERPRET_SYSTEM = (
    "You parse questions for a corporate-intelligence graph. Return JSON with keys: entities (list of company/person/"
    "account names exactly as written in the question), intent (one of: connections, path, ownership, people, history, "
    "conflicts, transactions, risk, general), relation_types (subset of OWNS, SUBSIDIARY_OF, BENEFICIAL_OWNER_OF, "
    "DIRECTOR_OF, OFFICER_OF, CHAIR_OF, CEO_OF, CFO_OF, RELATED_PARTY_OF, TRANSFERRED_TO, HOLDS_ACCOUNT, AUDITED_BY, "
    "REGISTERED_AT, REGISTERED_IN, LENDS_TO; empty for any), as_of (ISO date or null), compare_dates (list of two ISO "
    "dates or empty), hops (1-4; use 3 unless the question states otherwise). Return only JSON."
)

ANSWER_SYSTEM = (
    "You are AuditGraph's investigation assistant for financial investigators. Answer ONLY from the evidence given: "
    "graph facts (ids F1, F2, ...), graph paths (P1, P2, ...) and source passages (S1, S2, ...). Every factual claim must "
    "cite ids in square brackets, e.g. [F3][S2]. Never invent entities, relationships, numbers, dates or sources. Clearly "
    "separate what the documents state from your interpretation. If the evidence is insufficient, say so. A relationship "
    "extracted from a document is a disclosed/extracted fact, not independently verified. Risk observations are leads, "
    "not proof of wrongdoing. Return JSON with keys: direct_answer (string, 2-5 sentences, with citations), "
    "key_findings (list of {finding, citations (list of ids), basis: 'source-stated' | 'graph-derived' | 'interpretation'}), "
    "historical_context (string, may be empty), confidence ('high'|'medium'|'low'), confidence_reason (string), "
    "limitations (list of strings: missing or unverified evidence), follow_up_questions (list of 3 strings)."
)

TIME_WORDS = re.compile(r"\b(as of|in|during|at)\s+((?:19|20)\d{2})\b", re.I)


def _json(text: str) -> dict:
    try:
        return json.loads(text)
    except Exception:  # noqa: BLE001
        m = re.search(r"\{.*\}", text or "", re.S)
        if m:
            try:
                return json.loads(m.group(0))
            except Exception:  # noqa: BLE001
                return {}
        return {}


async def _entity_index(graph) -> list[tuple[str, str]]:
    idx = []
    async for e in graph.entities.iterate():
        if e.type in ("Company", "Person", "BankAccount", "FinancialInstitution", "Jurisdiction"):
            for n in [e.name, *(e.aliases or [])]:
                if n and len(n) > 2:
                    idx.append((n.lower(), e.id))
    idx.sort(key=lambda x: -len(x[0]))
    return idx


async def link_entities(graph, question: str, names: list[str]) -> list[dict]:
    found: dict[str, dict] = {}
    q = question.lower()
    taken = q
    for name, eid in await _entity_index(graph):
        if name in taken and eid not in found:
            e = await graph.entities.get(eid)
            if e:
                found[eid] = {**ent_dict(e), "matched": name, "how": "exact name/alias match"}
                taken = taken.replace(name, " ")
    for n in names or []:
        if any(n.lower() in (f["name"].lower(), f.get("matched", "")) for f in found.values()):
            continue
        matches = await graph.entities.find(n, fuzzy=True, limit=3)
        if matches:
            e = matches[0].entity
            if e.id not in found:
                found[e.id] = {**ent_dict(e), "matched": n, "how": "SelfGraph fuzzy resolution"}
    return list(found.values())


async def investigate(graph, question: str, *, as_of: str | None = None) -> dict:
    t0 = time.perf_counter()
    timings: dict[str, float] = {}
    llm = client()
    usage = {"prompt_tokens": 0, "completion_tokens": 0}

    # 1. interpret
    interp_res = await llm.chat("openai/gpt-oss-20b", INTERPRET_SYSTEM, question, max_tokens=600, json_mode=True,
                                reasoning_effort="low")
    interp = _json(interp_res.text) if not interp_res.error else {}
    usage["prompt_tokens"] += interp_res.prompt_tokens
    usage["completion_tokens"] += interp_res.completion_tokens
    m = TIME_WORDS.search(question)
    as_of = as_of or interp.get("as_of") or (f"{m.group(2)}-12-31" if m else None)
    intent = interp.get("intent") or "general"
    types = [t for t in (interp.get("relation_types") or []) if isinstance(t, str)]
    hops = max(1, min(4, int(interp.get("hops") or (3 if intent in ("connections", "ownership", "risk", "general") else 2))))
    timings["interpret_s"] = round(time.perf_counter() - t0, 3)

    # 2. link entities
    t1 = time.perf_counter()
    entities = await link_entities(graph, question, interp.get("entities") or [])
    timings["entity_linking_s"] = round(time.perf_counter() - t1, 3)

    # 3. traverse
    t2 = time.perf_counter()
    facts: dict[str, dict] = {}  # relation id -> relation dict
    paths: list[dict] = []
    nodes: dict[str, dict] = {e["id"]: e for e in entities}
    follow = types or (CONTROL_TYPES + ["TRANSFERRED_TO", "HOLDS_ACCOUNT"] if intent in ("transactions",) else
                       CONTROL_TYPES + ["REGISTERED_AT", "AUDITED_BY", "LENDS_TO"])
    if intent == "people":
        follow = PEOPLE_ROLE_TYPES
    if len(entities) >= 2:
        for a, b in list(combinations(entities, 2))[:6]:
            res = await graph.find_path(a["id"], b["id"], max_depth=4, as_of=as_of)
            if res.found:
                paths.append({"from": a["id"], "to": b["id"], "steps": res.steps})
    elif len(entities) == 1:
        start = entities[0]["id"]
        nb = await graph.neighbors(start, depth=min(hops, 3), direction="both", types=follow, limit=120, as_of=as_of)
        for n in nb.neighbors:
            nodes[n.entity.id] = ent_dict(n.entity)
        for r in nb.relations:
            facts[r.id] = rel_dict(r)
        targets = [n.entity for n in sorted(nb.neighbors, key=lambda n: n.distance)
                   if n.entity.type == "Company" and n.distance >= 2][:10]
        for t in targets:
            res = await graph.find_path(start, t.id, max_depth=min(hops + 1, 4), types=follow, as_of=as_of)
            if res.found:
                paths.append({"from": start, "to": t.id, "steps": res.steps})
    path_out = []
    for i, p in enumerate(paths, 1):
        steps = []
        for s in p["steps"]:
            rd = rel_dict(s.relation)
            facts[rd["id"]] = rd
            nodes[s.entity.id] = ent_dict(s.entity)
            steps.append({"relation_id": rd["id"], "type": rd["type"], "from": rd["from"], "to": rd["to"],
                          "direction": s.direction, "entity": s.entity.id})
        path_out.append({"id": f"P{i}", "from": p["from"], "to": p["to"], "steps": steps})
    timings["traversal_s"] = round(time.perf_counter() - t2, 3)

    # 4. evidence
    t3 = time.perf_counter()
    sources: list[dict] = []
    fact_list = list(facts.values())[:60]
    for i, f in enumerate(fact_list, 1):
        f["fid"] = f"F{i}"
        ev = await relation_evidence(graph, f["id"], limit=2)
        f["evidence"] = ev
        for e in ev:
            sources.append({"sid": None, "source_id": e["source_id"], "chunk_id": e["chunk_id"],
                            "text": (e.get("passage") or e.get("quote") or "")[:900], "supports": f["fid"]})
    # 4b. filing routing (the retrieval engine shared with the FinanceBench benchmark, app.engine.filings): walk
    # Company -FILED-> Filing in HydraDB to the document(s) the question's company and period point at, and put the
    # best passages of those documents first.
    routes = []
    for comp in [e for e in entities if e.get("type") == "Company"][:2]:
        rt = await route(graph, question, comp["id"])
        if not rt["sources"]:
            continue
        picked = []
        for src in rt["sources"][:2]:
            sv = rt["source_versions"].get(src)
            if sv:
                picked += [{**c, "source_id": src} for c in rank_passages(question, await filing_passages(graph, sv), 2)]
        rt["passages"] = [c["chunk_id"] for c in picked]
        routes.append({**rt, "company_name": comp.get("name")})
        sources[:0] = [{"sid": None, "source_id": c["source_id"], "chunk_id": c["chunk_id"], "text": best_window(question, c["text"]),
                        "supports": None, "routed": True} for c in picked]
    timings["filing_routing_s"] = round(time.perf_counter() - t3, 3)
    ret = None
    if entities:
        ret = await graph.retrieve(entity_ids=[e["id"] for e in entities][:5], numbered=True, budget_tokens=2200,
                                   depth=2, as_of=as_of)
    elif question.strip():
        ret = await graph.retrieve(question, numbered=True, budget_tokens=2200, as_of=as_of)
    if ret and ret.evidence:
        for ev in ret.evidence:
            if ev.kind == "passage":
                sources.append({"sid": None, "source_id": None, "chunk_id": ev.id, "text": ev.text[:900], "supports": None})
    dedup, seen = [], set()
    for s in sources:
        key = (s["chunk_id"], s["text"][:80])
        if key in seen or not s["text"]:
            continue
        seen.add(key)
        dedup.append(s)
    sources = dedup[:24]
    chunk_source: dict[str, str] = {}
    for f in fact_list:
        for e in f.get("evidence", []):
            if e.get("chunk_id"):
                chunk_source[e["chunk_id"]] = e["source_id"]
    for i, s in enumerate(sources, 1):
        s["sid"] = f"S{i}"
        if not s["source_id"]:
            s["source_id"] = chunk_source.get(s["chunk_id"]) or await _source_of_chunk(graph, s["chunk_id"])
    timings["evidence_s"] = round(time.perf_counter() - t3, 3)

    name = {i: n.get("name", i) for i, n in nodes.items()}

    def fact_line(f):
        props = {k: v for k, v in (f["properties"] or {}).items() if k not in ("source_record",)}
        state_ = "ENDED" if props.get("status") == "ended" else ("SUPERSEDED" if f.get("invalidated_at") else "current")
        srcs = sorted({e["source_id"] for e in f.get("evidence", []) if e.get("source_id")})
        return (f"{f['fid']}: {name.get(f['from'], f['from'])} -[{f['type']}]-> {name.get(f['to'], f['to'])} "
                f"{json.dumps(props) if props else ''} (effective {f.get('event_time') or 'n/a'}; {state_}; sources: {', '.join(srcs) or 'n/a'})")

    path_lines = []
    fid_of = {f["id"]: f["fid"] for f in fact_list if "fid" in f}
    for p in path_out:
        hops_txt = " ".join(f"-[{s['type']}]{'->' if s['direction'] == 'out' else '<-'} {name.get(s['entity'], s['entity'])} ({fid_of.get(s['relation_id'], '?')})"
                            for s in p["steps"])
        path_lines.append(f"{p['id']}: {name.get(p['from'], p['from'])} {hops_txt}")

    if not fact_list and not sources:
        return {"question": question, "direct_answer": "The knowledge graph holds no evidence for this question. "
                "Upload the relevant filings or records, or rephrase with an entity name that exists in the graph.",
                "insufficient_evidence": True, "entities": entities, "paths": [], "facts": [], "sources": [],
                "key_findings": [], "historical_context": "", "confidence": "low",
                "confidence_reason": "No matching entities or passages.", "limitations": ["No graph evidence found."],
                "follow_up_questions": [], "subgraph": {"nodes": list(nodes.values()), "edges": []},
                "interpretation": interp, "as_of": as_of, "timings": timings, "usage": usage}

    user = (f"QUESTION: {question}\n" + (f"TIME CONSTRAINT: as of {as_of}\n" if as_of else "")
            + "\nGRAPH FACTS (from HydraDB, extracted by SelfGraph):\n" + "\n".join(fact_line(f) for f in fact_list)
            + "\n\nGRAPH PATHS (shortest paths computed by the graph):\n" + ("\n".join(path_lines) or "(none)")
            + "\n\nSOURCE PASSAGES:\n" + "\n\n".join(f"{s['sid']} ({s['source_id'] or 'source'}): {s['text']}" for s in sources))
    t4 = time.perf_counter()
    ans = await llm.chat(settings.llm_model, ANSWER_SYSTEM, user, max_tokens=2200, json_mode=True, reasoning_effort="low")
    usage["prompt_tokens"] += ans.prompt_tokens
    usage["completion_tokens"] += ans.completion_tokens
    timings["generation_s"] = round(time.perf_counter() - t4, 3)
    out = _json(ans.text) if not ans.error else {}
    valid = {f["fid"] for f in fact_list} | {s["sid"] for s in sources} | {p["id"] for p in path_out}
    cited = set(re.findall(r"\[((?:F|S|P)\d+)\]", json.dumps(out)))
    invalid = sorted(cited - valid)
    for k in out.get("key_findings", []) if isinstance(out.get("key_findings"), list) else []:
        if isinstance(k, dict):
            k["citations"] = [c for c in (k.get("citations") or []) if c in valid]
    for bad in invalid:
        for key in ("direct_answer", "historical_context"):
            if isinstance(out.get(key), str):
                out[key] = out[key].replace(f"[{bad}]", "[citation removed: not in evidence]")
    edges = [{k: v for k, v in f.items() if k != "evidence"} for f in fact_list]
    timings["total_s"] = round(time.perf_counter() - t0, 3)
    return {
        "question": question, "as_of": as_of, "interpretation": interp,
        "direct_answer": out.get("direct_answer") or ("The model did not return an answer." + (f" ({ans.error[:200]})" if ans.error else "")),
        "key_findings": out.get("key_findings") or [], "historical_context": out.get("historical_context") or "",
        "confidence": out.get("confidence") or "low", "confidence_reason": out.get("confidence_reason") or "",
        "limitations": out.get("limitations") or [], "follow_up_questions": out.get("follow_up_questions") or [],
        "invalid_citations_removed": invalid, "entities": entities,
        "paths": [{**p, "names": [name.get(p["from"], p["from"])] + [name.get(s["entity"], s["entity"]) for s in p["steps"]]} for p in path_out],
        "facts": [{**{k: v for k, v in f.items()}, "from_name": name.get(f["from"], f["from"]), "to_name": name.get(f["to"], f["to"])} for f in fact_list],
        "sources": sources, "subgraph": {"nodes": list(nodes.values()), "edges": edges},
        "insufficient_evidence": False, "timings": timings, "usage": usage, "model": settings.llm_model,
        "retrieval": {"tiers": getattr(ret, "tiers", None), "reason": getattr(ret, "reason", None),
                      "filing_routes": [{k: r[k] for k in ("company", "company_name", "years", "filings_available",
                                                            "filings_selected", "sources", "passages")} for r in routes]},
    }


async def _source_of_chunk(graph, chunk_id: str | None) -> str | None:
    if not chunk_id or ":chunk:" not in chunk_id:
        return None
    sv = chunk_id.rsplit(":chunk:", 1)[0]
    node = await graph.store.get_node(graph.namespace, "SourceVersion", sv)
    return (node or {}).get("source_id")
