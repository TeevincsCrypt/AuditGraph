"""Explainable risk-indicator rules over the HydraDB knowledge graph.

Every indicator states the rule that fired, the entities and relation ids involved, and the sources behind them.
An indicator is a lead for an investigator, never proof of misconduct.
"""

from __future__ import annotations

from collections import defaultdict
from itertools import combinations

from selfgraph import SelfGraph

from app.graph.service import is_active, snapshot

DISCLAIMER = ("Risk indicators are rule-based leads generated from document-derived graph facts. They are not findings "
              "of wrongdoing and must be verified against the cited sources.")
BOARD = {"DIRECTOR_OF", "CHAIR_OF", "CEO_OF", "CFO_OF", "OFFICER_OF"}
CONTROL = {"OWNS", "BENEFICIAL_OWNER_OF", "SUBSIDIARY_OF", "DIRECTOR_OF", "CHAIR_OF", "CEO_OF", "CFO_OF", "OFFICER_OF"}


def _name(ents: dict, i: str) -> str:
    return ents.get(i, {}).get("name", i)


def _pct(r: dict) -> float | None:
    v = (r.get("properties") or {}).get("percentage")
    try:
        return float(str(v).replace("%", "")) if v is not None else None
    except ValueError:
        return None


def shared_directors(ents, rels) -> list[dict]:
    seats = defaultdict(dict)
    for r in rels:
        if r["type"] in BOARD and is_active(r) and ents.get(r["to"], {}).get("type") == "Company":
            seats[r["from"]].setdefault(r["to"], []).append(r)
    out = []
    for person, cos in seats.items():
        if len(cos) >= 2:
            ids = [x["id"] for rs in cos.values() for x in rs]
            out.append({"category": "shared_director", "severity": "medium",
                        "title": f"{_name(ents, person)} holds board or officer roles at {len(cos)} companies",
                        "rule": "A person with active board/officer relations (DIRECTOR_OF, CHAIR_OF, CEO_OF, CFO_OF, OFFICER_OF) to two or more companies.",
                        "entities": [person, *cos.keys()], "relations": ids,
                        "detail": {_name(ents, c): sorted({x["type"] for x in rs}) for c, rs in cos.items()}})
    return out


def ownership_concentration(ents, rels) -> list[dict]:
    holders = defaultdict(list)
    for r in rels:
        if r["type"] in ("OWNS", "BENEFICIAL_OWNER_OF") and is_active(r):
            holders[r["to"]].append(r)
    out = []
    for company, rs in holders.items():
        sig = [r for r in rs if (_pct(r) or 0) >= 25]
        total = sum(_pct(r) or 0 for r in rs if r["type"] == "OWNS")
        if total > 100.5:
            out.append({"category": "disclosure_conflict", "severity": "high",
                        "title": f"Disclosed shareholdings in {_name(ents, company)} add up to {total:.0f}%",
                        "rule": "Sum of active OWNS percentages for one company exceeds 100% — at least one stake is stale or misstated.",
                        "entities": [company, *[r['from'] for r in rs]], "relations": [r["id"] for r in rs], "detail": {}})
        for r in sig:
            if r["type"] == "BENEFICIAL_OWNER_OF" or ents.get(r["from"], {}).get("type") == "Person":
                out.append({"category": "ownership_concentration", "severity": "medium",
                            "title": f"{_name(ents, r['from'])} controls {_pct(r):.0f}% of {_name(ents, company)}",
                            "rule": "An individual holds 25% or more (legal or beneficial), the common significant-control threshold.",
                            "entities": [r["from"], company], "relations": [r["id"]], "detail": {"percentage": _pct(r)}})
    return out


def _controllers(ents, rels) -> dict[str, set[str]]:
    """Map each company to the people who control or direct it, directly or through one owning company."""
    direct = defaultdict(set)
    owns = defaultdict(set)
    for r in rels:
        if not is_active(r):
            continue
        if r["type"] in CONTROL - {"SUBSIDIARY_OF", "OWNS"} and ents.get(r["from"], {}).get("type") == "Person":
            direct[r["to"]].add(r["from"])
        if r["type"] == "OWNS":
            if ents.get(r["from"], {}).get("type") == "Person":
                direct[r["to"]].add(r["from"])
            else:
                owns[r["to"]].add(r["from"])
    out = defaultdict(set)
    for c in set(direct) | set(owns):
        out[c] |= direct[c]
        for parent in owns[c]:
            if (_pct_of(rels, parent, c) or 0) >= 20:
                out[c] |= direct[parent]
    return out


def _pct_of(rels, owner, company):
    for r in rels:
        if r["type"] == "OWNS" and r["from"] == owner and r["to"] == company and is_active(r):
            return _pct(r)
    return None


def related_parties(ents, rels, history) -> list[dict]:
    """Counterparties (money flows or asset transfers) that share a controlling person — potential undisclosed related parties."""
    holder = {}
    for r in rels:
        if r["type"] == "HOLDS_ACCOUNT":
            holder[r["to"]] = r["from"]
    ctrl = _controllers(ents, rels)
    # A company's shareholders also count as parties connected to it (e.g. a 20%+ holder).
    holders_of = defaultdict(set)
    for r in rels:
        if r["type"] == "OWNS" and is_active(r) and (_pct(r) or 0) >= 20:
            holders_of[r["to"]].add(r["from"])
    pairs = defaultdict(list)
    for r in rels:
        if r["type"] == "TRANSFERRED_TO":
            a, b = holder.get(r["from"], r["from"]), holder.get(r["to"], r["to"])
            if a != b:
                pairs[tuple(sorted((a, b)))].append(r)
    # Asset transfers: the same company owned by A earlier and by B later.
    by_target = defaultdict(list)
    for r in history:
        if r["type"] == "OWNS":
            by_target[r["to"]].append(r)
    for target, rs in by_target.items():
        owners = {r["from"] for r in rs}
        for a, b in combinations(sorted(owners), 2):
            pairs[(a, b)].extend([x for x in rs if x["from"] in (a, b)])
    out = []
    for (a, b), evid in pairs.items():
        pa = ctrl.get(a, set()) | {p for h in holders_of.get(a, ()) for p in ctrl.get(h, set()) | ({h} if ents.get(h, {}).get("type") == "Person" else set())}
        pb = ctrl.get(b, set()) | {p for h in holders_of.get(b, ()) for p in ctrl.get(h, set()) | ({h} if ents.get(h, {}).get("type") == "Person" else set())}
        # beneficial owners of the holders themselves
        for h in holders_of.get(a, ()):
            pa |= {r["from"] for r in rels if r["type"] == "BENEFICIAL_OWNER_OF" and r["to"] == h}
        for h in holders_of.get(b, ()):
            pb |= {r["from"] for r in rels if r["type"] == "BENEFICIAL_OWNER_OF" and r["to"] == h}
        common = pa & pb
        if common:
            out.append({"category": "related_party", "severity": "high",
                        "title": f"{_name(ents, a)} and {_name(ents, b)} transacted and share a controlling person: "
                                 f"{', '.join(_name(ents, p) for p in common)}",
                        "rule": "Two counterparties (fund transfers or a change of ownership of the same company) are each controlled, "
                                "directed or ≥20%-held (directly or via a holding company) by the same individual.",
                        "entities": [a, b, *common], "relations": sorted({x["id"] for x in evid}),
                        "detail": {"links": len(evid)}})
    return out


def circular_transactions(ents, rels, max_len: int = 6) -> list[dict]:
    adj = defaultdict(list)
    for r in rels:
        if r["type"] == "TRANSFERRED_TO":
            adj[r["from"]].append(r)
    cycles, seen = [], set()

    def dfs(start, node, path, edges):
        if len(edges) > max_len:
            return
        for e in adj.get(node, []):
            if e["to"] == start and len(edges) >= 1:
                cyc = edges + [e]
                key = frozenset(x["id"] for x in cyc)
                if key not in seen:
                    seen.add(key)
                    cycles.append(cyc)
            elif e["to"] not in path:
                dfs(start, e["to"], path | {e["to"]}, edges + [e])

    for n in list(adj):
        dfs(n, n, {n}, [])
    out = []
    for cyc in cycles:
        amts = [float((e["properties"] or {}).get("amount") or 0) for e in cyc]
        dates = [str((e["properties"] or {}).get("date") or e.get("event_time") or "") for e in cyc]
        ordered = dates == sorted(dates)
        retained = (min(amts) / max(amts)) if amts and max(amts) else 0
        sev = "high" if ordered and retained >= 0.8 else "medium"
        out.append({"category": "circular_transactions", "severity": sev,
                    "title": f"Funds cycle through {len(cyc)} accounts and return to {_name(ents, cyc[0]['from'])}",
                    "rule": "A directed cycle in TRANSFERRED_TO relations. Severity is high when the transfers are in date order and at "
                            "least 80% of the amount returns.",
                    "entities": [e["from"] for e in cyc], "relations": [e["id"] for e in cyc],
                    "detail": {"amounts": amts, "dates": dates, "retained_ratio": round(retained, 3), "chronological": ordered,
                               "path": [_name(ents, e["from"]) for e in cyc] + [_name(ents, cyc[0]["from"])]}})
    return out


def shared_addresses(ents, rels) -> list[dict]:
    at = defaultdict(list)
    for r in rels:
        if r["type"] == "REGISTERED_AT":
            at[r["to"]].append(r)
    return [{"category": "shared_address", "severity": "low",
             "title": f"{len(rs)} entities share the registered address {_name(ents, addr)}",
             "rule": "Two or more companies registered at the same address (common for nominee or formation-agent addresses; also a "
                     "known layering signal).",
             "entities": [addr, *[r["from"] for r in rs]], "relations": [r["id"] for r in rs], "detail": {}}
            for addr, rs in at.items() if len(rs) >= 2]


def historical_changes(ents, history) -> list[dict]:
    out = []
    for r in history:
        ended = (r.get("properties") or {}).get("status") == "ended"
        if r.get("invalidated_at") or ended:
            verb = "ended" if ended else "was superseded"
            out.append({"category": "historical_change", "severity": "low",
                        "title": f"{_name(ents, r['from'])} {r['type']} {_name(ents, r['to'])} {verb}",
                        "rule": "A relationship was superseded by a newer fact (SelfGraph contradiction handling) or recorded as ended.",
                        "entities": [r["from"], r["to"]], "relations": [r["id"]],
                        "detail": {"invalidated_at": r.get("invalidated_at"), "invalidated_by": r.get("invalidated_by"),
                                   "properties": r.get("properties")}})
    return out


async def stake_conflicts(graph: SelfGraph, ents, rels) -> list[dict]:
    """The same shareholding has been stated with different percentages over its version history."""
    out = []
    for r in rels:
        if r["type"] not in ("OWNS", "BENEFICIAL_OWNER_OF"):
            continue
        versions = sorted(await graph.relations.versions(r["id"]), key=lambda v: (str(getattr(v, "event_time", "") or ""), v.revision or 0))
        seq = []
        for v in versions:
            p = (v.properties or {}).get("percentage")
            if p is not None:
                p = str(p).replace("%", "").rstrip("0").rstrip(".") if "." in str(p) else str(p).replace("%", "")
                if not seq or seq[-1][0] != p:
                    when = getattr(v, "event_time", None)
                    seq.append((p, when.date().isoformat() if hasattr(when, "date") else str(when or "")))
        if len({p for p, _ in seq}) < 2:
            continue
        ev = await graph.relations.evidence(r["id"], limit=50)
        sources = sorted({e.source_id for e in ev.items})
        ended = any((v.properties or {}).get("status") == "ended" for v in versions)
        out.append({"category": "disclosure_conflict", "severity": "medium" if ended else "high",
                    "title": f"Stake of {_name(ents, r['from'])} in {_name(ents, r['to'])} restated: "
                             + " → ".join(f"{p}% ({d})" for p, d in seq),
                    "rule": "The same shareholding was stated with different percentages over time across sources. Verify whether a "
                            "disclosed acquisition or disposal explains the change; an unexplained change is a disclosure inconsistency.",
                    "entities": [r["from"], r["to"]], "relations": [r["id"]],
                    "detail": {"sequence": seq, "sources": sources}})
    return out


async def run_all(graph: SelfGraph) -> dict:
    cur = await snapshot(graph)
    hist = await snapshot(graph, include_history=True)
    ents, rels, history = cur["entities"], cur["relations"], hist["relations"]
    indicators = (shared_directors(ents, rels) + ownership_concentration(ents, rels) + related_parties(ents, rels, history)
                  + circular_transactions(ents, rels) + shared_addresses(ents, rels) + await stake_conflicts(graph, ents, history)
                  + historical_changes(ents, history))
    for i, ind in enumerate(indicators):
        ind["id"] = f"ri-{i + 1}"
        ind["entity_names"] = [_name(ents, e) for e in ind["entities"]]
    sev = {"high": 0, "medium": 1, "low": 2}
    indicators.sort(key=lambda x: (sev[x["severity"]], x["category"]))
    counts = defaultdict(int)
    for ind in indicators:
        counts[ind["category"]] += 1
    return {"disclaimer": DISCLAIMER, "indicators": indicators, "counts": dict(counts),
            "by_severity": {s: sum(1 for i in indicators if i["severity"] == s) for s in sev}}


async def subsidiaries(graph: SelfGraph, company_id: str) -> dict:
    cur = await snapshot(graph)
    ents, rels = cur["entities"], cur["relations"]
    children = defaultdict(list)
    for r in rels:
        if r["type"] == "OWNS" and is_active(r) and ents.get(r["to"], {}).get("type") == "Company":
            children[r["from"]].append((r["to"], _pct(r), r["id"]))

    def tree(node, seen):
        return {"id": node, "name": _name(ents, node),
                "children": [{**tree(c, seen | {c}), "percentage": p, "relation": rid} for c, p, rid in children.get(node, []) if c not in seen]}

    parents = [{"id": r["from"], "name": _name(ents, r["from"]), "percentage": _pct(r), "type": r["type"], "relation": r["id"]}
               for r in rels if r["to"] == company_id and r["type"] in ("OWNS", "BENEFICIAL_OWNER_OF") and is_active(r)]
    return {"company": company_id, "name": _name(ents, company_id), "owners": parents, "tree": tree(company_id, {company_id})}
