"""Document ingestion: validate -> extract -> SelfGraph (LLM extraction or structured facts) -> HydraDB.

* Narrative documents (PDF / TXT / free-form JSON or CSV): SelfGraph `insert.text` with the financial ontology and a
  Groq LLM extracting entities and relations; every relation keeps evidence that points at the chunk it came from.
* Recognised structured records (company registry, officers, ownership, transactions): mapped deterministically to
  SelfGraph `insert.facts`, with the CSV/JSON text stored as the source so each fact cites its row.

Time: narrative facts take the document date as `event_time`; structured facts use their own dates. Ended
relationships are recorded as a new revision with status=ended at the end date (history is kept; `as_of` earlier
reads still see the active version). Single-holder roles (CFO_OF, CHAIR_OF, SUBSIDIARY_OF, AUDITED_BY...) are
superseded by SelfGraph when a new holder appears.
"""

from __future__ import annotations

import asyncio
import re
import traceback
from typing import Any

from selfgraph import entity_id

from app.core import state
from app.graph.store import open_graph
from app.ingestion.parsers import Parsed, parse

ROLE_MAP = [
    (re.compile(r"\bchair", re.I), ["CHAIR_OF", "DIRECTOR_OF"]),
    (re.compile(r"chief financial|\bcfo\b", re.I), ["CFO_OF"]),
    (re.compile(r"chief executive|\bceo\b", re.I), ["CEO_OF"]),
    (re.compile(r"director", re.I), ["DIRECTOR_OF"]),
]


def _date(value: Any) -> str | None:
    v = str(value or "").strip()
    return v if re.match(r"^\d{4}(-\d{2}(-\d{2})?)?$", v) else None


def _num(value: Any) -> float | None:
    try:
        return float(str(value).replace(",", "").replace("%", "").strip())
    except (TypeError, ValueError):
        return None


def detect_structured(p: Parsed) -> str | None:
    cols = set(p.meta.get("columns") or [])
    if {"person", "company", "role"} <= cols:
        return "officers"
    if {"from_account", "to_account", "amount"} <= cols:
        return "transactions"
    if {"owner", "company", "percentage"} <= cols:
        return "ownership"
    if {"company", "jurisdiction"} <= cols:
        return "registry"
    return None


def _ent(type_: str, name: str, **props: Any) -> dict:
    e = {"id": entity_id(type_, name), "type": type_, "name": name}
    props = {k: v for k, v in props.items() if v not in (None, "")}
    if props:
        e["properties"] = props
    return e


def _rel(src: dict, type_: str, dst: dict, row_text: str, event_time: str | None = None, rel_id: str | None = None, **props: Any) -> dict:
    r: dict = {"from_entity": src["id"], "type": type_, "to_entity": dst["id"], "evidence": [{"quote": row_text[:500]}]}
    props = {k: v for k, v in props.items() if v not in (None, "")}
    if props:
        r["properties"] = props
    if event_time:
        r["event_time"] = event_time
    if rel_id:
        r["id"] = rel_id
    return r


def structured_batches(kind: str, records: list[dict], lines: list[str]) -> list[tuple[dict, list[tuple[str, dict, str]]]]:
    """Return ordered fact batches; each batch is (facts, [(relation_key, end_props, end_date)]) for ended rows."""
    batches: list[tuple[dict, list]] = []

    def row_text(i: int) -> str:
        return lines[i + 1] if i + 1 < len(lines) else str(records[i])

    if kind == "registry":
        ents, rels = {}, []
        for i, r in enumerate(records):
            c = _ent("Company", r["company"], registration_number=r.get("registration_number"), status=r.get("status"),
                     incorporated=r.get("incorporated"))
            ents[c["id"]] = c
            if r.get("jurisdiction"):
                j = _ent("Jurisdiction", r["jurisdiction"])
                ents[j["id"]] = j
                rels.append(_rel(c, "REGISTERED_IN", j, row_text(i), _date(r.get("incorporated"))))
            if r.get("registered_address"):
                a = _ent("Address", r["registered_address"])
                ents[a["id"]] = a
                rels.append(_rel(c, "REGISTERED_AT", a, row_text(i), _date(r.get("incorporated"))))
        batches.append(({"entities": list(ents.values()), "relations": rels}, []))
    elif kind == "officers":
        order = sorted(range(len(records)), key=lambda i: records[i].get("appointed") or "")
        for i in order:
            r = records[i]
            p, c = _ent("Person", r["person"]), _ent("Company", r["company"])
            types = next((t for pat, t in ROLE_MAP if pat.search(r.get("role", ""))), ["OFFICER_OF"])
            rels = [_rel(p, t, c, row_text(i), _date(r.get("appointed")), title=r.get("role"), appointed=r.get("appointed")) for t in types]
            ended = [((p["id"], t, c["id"]), {"status": "ended", "resigned": r["resigned"], "title": r.get("role")}, r["resigned"])
                     for t in types if _date(r.get("resigned"))]
            batches.append(({"entities": [p, c], "relations": rels}, ended))
    elif kind == "ownership":
        order = sorted(range(len(records)), key=lambda i: str(records[i].get("effective_from") or ""))
        for i in order:
            r = records[i]
            otype = "Person" if str(r.get("owner_type", "")).lower() == "person" else "Company"
            o, c = _ent(otype, r["owner"]), _ent("Company", r["company"])
            pct = _num(r.get("percentage"))
            beneficial = bool(r.get("beneficial")) and otype == "Person"
            rtype = "BENEFICIAL_OWNER_OF" if beneficial else "OWNS"
            text = str({k: v for k, v in r.items()})
            rels = [_rel(o, rtype, c, text, _date(r.get("effective_from")), percentage=pct, source_record=r.get("source"),
                         status="active")]
            if otype == "Company" and pct is not None and pct > 50:
                rels.append(_rel(c, "SUBSIDIARY_OF", o, text, _date(r.get("effective_from")), percentage=pct))
            ended = [((o["id"], rtype, c["id"]), {"status": "ended", "effective_to": r["effective_to"], "percentage": pct},
                      r["effective_to"])] if _date(r.get("effective_to")) else []
            batches.append(({"entities": [o, c], "relations": rels}, ended))
    elif kind == "transactions":
        ents, rels = {}, []
        for i, r in enumerate(records):
            fa, ta = _ent("BankAccount", r["from_account"], holder=r.get("from_holder")), _ent("BankAccount", r["to_account"], holder=r.get("to_holder"))
            ents[fa["id"]], ents[ta["id"]] = fa, ta
            for acct, holder in ((fa, r.get("from_holder")), (ta, r.get("to_holder"))):
                if holder:
                    h = _ent("Person" if r.get("holder_type") == "person" else "Company", holder)
                    ents[h["id"]] = h
                    rels.append(_rel(h, "HOLDS_ACCOUNT", acct, row_text(i)))
            tid = re.sub(r"[^a-z0-9-]+", "-", str(r.get("txn_id") or f"row-{i}").lower())
            rels.append(_rel(fa, "TRANSFERRED_TO", ta, row_text(i), _date(r.get("date")), rel_id=f"relation:txn-{tid}",
                             amount=_num(r.get("amount")), currency=r.get("currency"), reference=r.get("reference"),
                             txn_id=r.get("txn_id"), date=r.get("date")))
        batches.append(({"entities": list(ents.values()), "relations": rels}, []))
    return batches


async def _ingest_structured(graph, kind: str, p: Parsed, source_id: str, job_id: str) -> dict:
    lines = p.text.splitlines()
    batches = structured_batches(kind, p.records, lines)
    ents, rels, warnings = set(), set(), []
    state.set_job_stage(job_id, "building_graph", f"{kind} records: {len(p.records)} rows -> {len(batches)} fact batches")
    first = True
    for facts, ended in batches:
        for r in facts["relations"]:
            for ev in r.get("evidence", []):
                ev["source_id"] = source_id
        if first:  # store the file itself as the source so passages and evidence resolve
            res = await graph.insert.text(p.text, source_id=source_id, facts=facts, redact=False)
            first = False
        else:
            res = await graph.insert.facts(facts)
        ents |= {e.id for e in res.entities}
        rels |= {r.id for r in res.relations}
        warnings += [f"{w.code}: {w.message}" for w in res.warnings]
        for (src, rtype, dst), props, end in ended:
            found = await graph.relations.list(from_entity=src, type=rtype, to_entity=dst, limit=5)
            for rel in found.items:
                await graph.relations.update(rel.id, set_properties=props, event_time=end,
                                             evidence=[{"source_id": source_id, "quote": f"ended {end}"}])
    state.set_job_stage(job_id, "persisting", "facts written to HydraDB")
    return {"mode": f"structured:{kind}", "rows": len(p.records), "entities": len(ents), "relations": len(rels), "warnings": warnings[:20]}


def guess_event_time(text: str) -> str | None:
    m = re.search(r"(?:year|period)\s+ended\s+(\d{1,2})\s+(january|february|march|april|may|june|july|august|september|october|november|december)\s+(\d{4})", text, re.I)
    months = ["january", "february", "march", "april", "may", "june", "july", "august", "september", "october", "november", "december"]
    if m:
        return f"{m.group(3)}-{months.index(m.group(2).lower()) + 1:02d}-{int(m.group(1)):02d}"
    m = re.search(r"(?:fiscal year|fy|year)\s*(20\d{2})|(20\d{2})\s*(?:annual|investor|member)", text[:600], re.I)
    if m:
        return f"{m.group(1) or m.group(2)}-12-31"
    m = re.search(r"(?:statement|report|filing|disclosure)\s*[\u2014\u2013-]\s*(20\d{2})\b", text[:600], re.I)
    if m:
        return f"{m.group(1)}-12-31"
    return None


def latest_date(kind: str, data: bytes) -> str:
    """The most recent date a source speaks for: guessed period end for narrative text, max ISO date for registers.

    SelfGraph lets a write override earlier versions from its own effective time onward, so sources are ingested in
    order of this date to keep the latest-dated statement current."""
    text = data.decode("utf-8", "ignore")
    if kind in ("csv", "json"):
        dates = re.findall(r"\b(?:19|20)\d{2}-\d{2}-\d{2}\b", text)
        return max(dates) if dates else "0000"
    return guess_event_time(text) or "0000"


_SCALE = {"thousand": 1e3, "k": 1e3, "million": 1e6, "m": 1e6, "mn": 1e6, "billion": 1e9, "bn": 1e9, "b": 1e9}


def scaled_amount(amount: Any, text: str) -> float | None:
    """If the document writes this amount with a scale word ("GBP 58 million", "$1.2bn"), return the full number.

    Extraction sometimes keeps only the leading figure. Only an unambiguous match (one scale for that figure) counts."""
    try:
        val = float(str(amount).replace(",", ""))
    except ValueError:
        return None
    if val <= 0 or val >= 1e5:
        return None
    figs = {f"{val:g}", f"{val:,.0f}" if val.is_integer() else f"{val:g}", f"{val:.1f}", f"{val:.2f}"}
    pat = "|".join(re.escape(f) for f in sorted(figs, key=len, reverse=True))
    scales = {m.group(1).lower() for m in re.finditer(rf"(?<![\d.,])(?:{pat})\s*(thousand|million|billion|mn|bn|m|k|b)\b", text, re.I)}
    if len(scales) != 1:
        return None
    return val * _SCALE[scales.pop()]


DOC_TYPES = [(r"annual\s+(report|filing)|10-?k\b|accounts\s+for\s+the\s+year", "10k"), (r"10-?q\b|quarterly\s+report", "10q"),
             (r"\b8-?k\b", "8k"), (r"earnings|press\s+release", "earnings")]


def doc_type_of(filename: str, text: str) -> str:
    probe = (filename.replace("_", " ") + " " + text[:600]).lower()
    return next((t for pat, t in DOC_TYPES if re.search(pat, probe)), "other")


def pick_issuer(text: str, companies: list) -> Any:
    """The company a document is from: the one named earliest in its opening lines."""
    from app.engine.filings import norm

    head = norm(text[:600])
    best = None
    for e in companies:
        for name in [e.name, *(getattr(e, "aliases", None) or [])]:
            i = head.find(norm(name)) if len(name) > 2 else -1
            if i >= 0 and (best is None or i < best[0]):
                best = (i, e)
    return best[1] if best else None


async def _normalise_amounts(graph, res, text: str) -> int:
    fixed = 0
    for r in res.relations:
        props = r.properties or {}
        if "amount" not in props:
            continue
        full = scaled_amount(props["amount"], text)
        if full is not None:
            await graph.relations.update(r.id, set_properties={"amount": full, "amount_as_written": str(props["amount"])})
            fixed += 1
    return fixed


async def _register_filing(graph, res, p: Parsed, source_id: str, et: str | None) -> dict | None:
    """Record the upload as a Filing of its issuer (Company -FILED-> Filing, with the document as evidence), so the
    retrieval engine can route questions about that company and period to this document (app.engine.filings)."""
    issuer = pick_issuer(p.text, [e for e in res.entities if e.type == "Company"])
    if not issuer:
        return None
    year = int(et[:4]) if et and et[:4].isdigit() else None
    fid = "filing:" + re.sub(r"[^a-z0-9]+", "-", source_id.lower()).strip("-")
    first_line = next((ln.strip() for ln in p.text.splitlines() if ln.strip()), source_id)[:300]
    props = {k: v for k, v in {"doc_type": doc_type_of(source_id, p.text), "fiscal_year": year, "period_end": et,
                                    "source_version": res.source_version}.items() if v}
    await graph.insert.facts({
        "entities": [{"id": issuer.id, "type": "Company", "name": issuer.name},
                     {"id": fid, "type": "Filing", "name": source_id, "properties": props}],
        "relations": [{"from_entity": issuer.id, "type": "FILED", "to_entity": fid, "event_time": et,
                       "evidence": [{"source_id": source_id, "quote": first_line}]}]})
    return {"filing": fid, "issuer": issuer.name, **props}


async def _ingest_text(graph, p: Parsed, source_id: str, job_id: str, event_time: str | None) -> dict:
    state.set_job_stage(job_id, "processing", "SelfGraph LLM extraction (Groq) with the AuditGraph financial ontology")
    et = event_time or guess_event_time(p.text)
    res = await graph.insert.text(p.text, source_id=source_id, event_time=et, metadata={"kind": p.kind, "pages": p.pages},
                                  contradiction="llm")
    state.set_job_stage(job_id, "resolving_entities", f"{len(res.merges)} entity merges")
    amounts = await _normalise_amounts(graph, res, p.text)
    filing = await _register_filing(graph, res, p, source_id, et)
    state.set_job_stage(job_id, "persisting", "facts and source chunks written to HydraDB"
                        + (f"; registered as a {filing['doc_type']} filing of {filing['issuer']}" if filing else ""))
    return {"mode": "llm_extraction", "event_time": et, "entities": len(res.entities), "relations": len(res.relations),
            "filing": filing, "amounts_normalised": amounts,
            "entity_ids": [e.id for e in res.entities][:200],
            "relation_summaries": [f"{r.from_entity} -{r.type}-> {r.to_entity}" for r in res.relations][:200],
            "merges": len(res.merges), "tiers": res.tiers, "warnings": [f"{w.code}: {w.message}" for w in res.warnings][:30]}


class TooLarge(Exception):
    pass


async def run_ingestion(job_id: str, kind: str, data: bytes, filename: str, namespace: str | None = None,
                        event_time: str | None = None, max_chars: int | None = None) -> None:
    source_id = re.sub(r"[^A-Za-z0-9._-]+", "_", filename)
    try:
        state.set_job_stage(job_id, "validating")
        state.set_job_stage(job_id, "extracting")
        p = await asyncio.to_thread(parse, kind, data)
        state.set_job_stage(job_id, "extracting", f"{len(p.text):,} characters" + (f", {p.pages} pages" if p.pages else ""))
        structured = detect_structured(p) if p.records else None
        if not structured and max_chars and len(p.text) > max_chars:
            raise TooLarge(f"This document has {len(p.text):,} characters of text; the hosted beta sends at most "
                           f"{max_chars:,} per document to LLM extraction (one shared free quota). Split it into smaller "
                           "files, or self-host AuditGraph to remove the limit.")
        async with open_graph(namespace, use_llm=not structured) as graph:
            if structured:
                result = await _ingest_structured(graph, structured, p, source_id, job_id)
            else:
                result = await _ingest_text(graph, p, source_id, job_id, event_time)
        state.finish_job(job_id, result=result, source_id=source_id)
    except Exception as exc:  # noqa: BLE001 - report every failure on the job
        state.finish_job(job_id, error=f"{type(exc).__name__}: {str(exc)[:500]}")
        traceback.print_exc()
