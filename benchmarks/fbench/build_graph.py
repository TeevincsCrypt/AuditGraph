"""Build the FinanceBench knowledge graph in HydraDB through SelfGraph (deterministic, no LLM).

For every source document:
  insert.text(full_text, source_id=doc_name, facts=...)   -> SelfGraph chunks the text (the SAME chunks the vector
                                                            baseline indexes) and stores Source/SourceVersion/Chunk
                                                            nodes plus the Company, Filing and FiscalPeriod entities
                                                            and FILED / COVERS_PERIOD relations, with evidence.
  insert.facts(statements)                               -> FinancialStatement entities linked by HAS_SECTION, whose
                                                            evidence records cite the exact chunk ids that print the
                                                            statement (cash-flow statement, balance sheet, ...).

The graph is persisted in HydraDB (namespace from the config). This is cached preprocessing: rebuilding is only
needed when the corpus, chunking or this script changes (`make eval-graph FORCE=1`).
"""

from __future__ import annotations

import asyncio
import json
import os
import re
import time

from fbench.common import CACHE, load_config, load_doc_info, load_questions, read_jsonl, sha

SECTION_TITLES = {
    "cash_flow_statement": "Cash Flow Statement",
    "balance_sheet": "Balance Sheet",
    "income_statement": "Income Statement",
    "equity_statement": "Statement of Shareholders' Equity",
    "segment_note": "Segment Information",
    "risk_factors": "Risk Factors",
    "mdna": "MD&A",
}

DOC_TYPE_NAMES = {"10k": "10-K annual report", "10q": "10-Q quarterly report", "8k": "8-K current report",
                  "earnings": "earnings release"}

# Primary statement pages: the statement title sits in the page heading and the page is a dense numeric table.
# Table-of-contents pages (which name several statements at once) are excluded. Question-independent.
_C = r"(?:condensed\s+)?(?:consolidated\s+)?"
STATEMENT_HEADINGS = {
    "income_statement": re.compile(rf"{_C}statements?\s+of\s+{_C}(?:income|operations|earnings)(?!\s+and\s+comprehensive)|{_C}income\s+statements?", re.I),
    "balance_sheet": re.compile(rf"{_C}balance\s+sheets?|{_C}statements?\s+of\s+{_C}financial\s+(?:position|condition)", re.I),
    "cash_flow_statement": re.compile(rf"{_C}statements?\s+of\s+{_C}cash\s+flows?", re.I),
    "equity_statement": re.compile(rf"{_C}statements?\s+of\s+{_C}(?:changes\s+in\s+)?(?:share|stock)holders['’]?\s+equity", re.I),
}
SEGMENT = re.compile(r"\bsegments?\b", re.I)
NOTE_PAGE = re.compile(r"\bnote\s+\d+\s*[.:\-\u2013\u2014]|supplemental", re.I)
# A statement title is followed shortly by its unit / period line ("(in millions)", "Year ended ...", "(unaudited)").
TITLE_TAIL = re.compile(r"^.{0,90}?(?:\(\s*(?:in|dollars|amounts|millions|thousands|unaudited)|in\s+millions|year[s]?\s+ended|"
                        r"fiscal\s+year|months\s+ended|quarter\s+ended|as\s+of|at\s+(?:december|january|june|september|march)|"
                        r"december|january|february|march|april|may|june|july|august|september|october|november)", re.I)

# A small, general financial-metric ontology stored in HydraDB: which statement reports which metric.
METRICS: dict[str, tuple[list[str], list[str]]] = {
    "Revenue": (["revenue", "revenues", "net sales", "net revenue", "total sales", "top line", "sales growth"], ["income_statement"]),
    "Gross profit": (["gross profit", "gross margin", "cost of goods sold", "cogs", "cost of sales", "cost of revenue"], ["income_statement"]),
    "Operating income": (["operating income", "operating margin", "operating profit", "income from operations", "ebit", "operating expenses", "sg&a", "selling, general"], ["income_statement"]),
    "Net income": (["net income", "net earnings", "net profit", "profit margin", "net margin", "earnings per share", "eps", "diluted"], ["income_statement"]),
    "EBITDA": (["ebitda", "depreciation and amortization", "d&a"], ["income_statement", "cash_flow_statement"]),
    "Interest and tax": (["interest expense", "effective tax rate", "income tax", "interest coverage"], ["income_statement"]),
    "Capital expenditure": (["capital expenditure", "capital expenditures", "capex", "purchases of property", "payments for property"], ["cash_flow_statement"]),
    "Operating cash flow": (["cash from operations", "cash flow from operations", "operating cash flow", "cash provided by operating", "free cash flow", "cash conversion"], ["cash_flow_statement"]),
    "Shareholder returns": (["dividends paid", "dividend payout", "share repurchase", "repurchases of common stock", "buyback"], ["cash_flow_statement"]),
    "Assets": (["total assets", "current assets", "return on assets", "roa", "asset turnover", "fixed asset", "pp&e", "property, plant", "goodwill"], ["balance_sheet"]),
    "Liquidity": (["current ratio", "quick ratio", "working capital", "cash and cash equivalents", "accounts receivable", "accounts payable", "days payable", "dpo", "days sales"], ["balance_sheet"]),
    "Inventory": (["inventory", "inventories", "inventory turnover"], ["balance_sheet", "income_statement"]),
    "Debt and equity": (["total debt", "long-term debt", "debt to equity", "leverage", "total liabilities", "shareholders' equity", "shareholders equity", "stockholders' equity", "return on equity", "roe"], ["balance_sheet"]),
    "Segments": (["segment", "segments", "business unit", "geographic"], ["segment_note"]),
}


def primary_statement_pages(doc: dict) -> dict[str, list[int]]:
    """0-based page numbers holding each primary statement (and segment-note pages) in one document."""
    out: dict[str, list[int]] = {k: [] for k in [*STATEMENT_HEADINGS, "segment_note"]}
    text = doc["text"]
    for p, (a, b) in enumerate(doc["page_offsets"]):
        page = text[a:b]
        head = re.sub(r"\s+", " ", page[:450])
        digits = sum(ch.isdigit() for ch in page) / max(1, len(page))
        if NOTE_PAGE.search(head):
            continue
        kinds = [k for k, pat in STATEMENT_HEADINGS.items()
                 if (m := pat.search(head)) and TITLE_TAIL.search(head[m.end():m.end() + 140])]
        if 1 <= len(kinds) <= 2 and digits >= 0.07:  # 3+ statement titles on one page = an index page
            for k in kinds:
                out[k].append(p)
        if len(SEGMENT.findall(page)) >= 4 and digits >= 0.08:
            out["segment_note"].append(p)
    out["segment_note"] = out["segment_note"][:6]
    return {k: v for k, v in out.items() if v}


SCHEMA = {
    "entities": [
        {"name": "Company", "synonyms": ["company", "issuer", "firm", "registrant"]},
        {"name": "Filing", "synonyms": ["filing", "10-k", "10-q", "8-k", "annual report", "quarterly report", "earnings"]},
        {"name": "FiscalPeriod", "synonyms": ["fiscal year", "fy", "quarter", "period"]},
        {"name": "FinancialStatement", "synonyms": ["statement", "balance sheet", "cash flow", "income statement", "p&l"]},
        {"name": "FinancialMetric", "synonyms": ["metric", "ratio", "line item"]},
        {"name": "StatementType", "synonyms": ["statement type"]},
    ],
    "relations": [
        {"type": "FILED", "from": {"types": ["Company"]}, "to": {"types": ["Filing"]}},
        {"type": "COVERS_PERIOD", "from": {"types": ["Filing"]}, "to": {"types": ["FiscalPeriod"]}},
        {"type": "HAS_SECTION", "from": {"types": ["Filing"]}, "to": {"types": ["FinancialStatement"]}},
        {"type": "INSTANCE_OF", "from": {"types": ["FinancialStatement"]}, "to": {"types": ["StatementType"]}},
        {"type": "REPORTED_IN", "from": {"types": ["FinancialMetric"]}, "to": {"types": ["StatementType"]}},
    ],
}


def slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")


# Public reference data a corporate registry carries: exchange tickers (matched case-sensitively, as written in
# uppercase) and widely used short names. Not derived from the benchmark questions' answers.
TICKERS = {"3M": "MMM", "Activision Blizzard": "ATVI", "Adobe": "ADBE", "AES Corporation": "AES", "Amazon": "AMZN",
           "Amcor": "AMCR", "AMD": "AMD", "American Express": "AXP", "American Water Works": "AWK", "Apple": "AAPL",
           "Best Buy": "BBY", "Block": "SQ", "Boeing": "BA", "Coca-Cola": "KO", "Corning": "GLW", "Costco": "COST",
           "CVS Health": "CVS", "eBay": "EBAY", "FedEx": "FDX", "Foot Locker": "FL", "General Mills": "GIS",
           "Intel": "INTC", "Johnson & Johnson": "JNJ", "JPMorgan": "JPM", "Kraft Heinz": "KHC", "Lockheed Martin": "LMT",
           "McDonalds": "MCD", "MGM Resorts": "MGM", "Microsoft": "MSFT", "Netflix": "NFLX", "Nike": "NKE",
           "Oracle": "ORCL", "Paypal": "PYPL", "PepsiCo": "PEP", "Pfizer": "PFE", "PG&E Corporation": "PCG",
           "Salesforce": "CRM", "Ulta Beauty": "ULTA", "Verizon": "VZ", "Walmart": "WMT"}
SHORT_NAMES = {"American Express": ["AmEx"], "Johnson & Johnson": ["J&J", "JnJ"], "Ulta Beauty": ["Ulta"],
               "Lockheed Martin": ["Lockheed"], "Activision Blizzard": ["Activision"], "MGM Resorts": ["MGM"],
               "JPMorgan": ["JP Morgan", "JPMorgan Chase"], "McDonalds": ["McDonald's"], "PG&E Corporation": ["PG&E"]}


def company_aliases(company: str, doc_name: str) -> list[str]:
    aliases = {doc_name.split("_")[0].title(), doc_name.split("_")[0]}
    stripped = re.sub(r"\b(inc|corp|corporation|company|co|plc|ltd|holdings?|group)\b\.?", "", company, flags=re.I).strip(" ,.")
    if stripped and stripped != company:
        aliases.add(stripped)
    aliases.add(re.sub(r"[^A-Za-z0-9 ]+", " ", company).strip())  # "Coca-Cola" -> "Coca Cola"
    aliases.add(company.replace("&", "and"))
    aliases.update(SHORT_NAMES.get(company, []))
    aliases.discard(company)
    return sorted(a for a in aliases if a)


def parse_period(doc_name: str) -> tuple[int, int | None]:
    """Fiscal year and quarter from the document name, e.g. 3M_2023Q2_10Q -> (2023, 2)."""
    m = re.search(r"_(\d{4})(?:Q(\d))?_", doc_name + "_")
    return int(m.group(1)), (int(m.group(2)) if m.group(2) else None)


def facts_for(doc_name: str, info: dict) -> tuple[dict, dict]:
    company = info["company"]
    year, quarter = parse_period(doc_name)
    period_name = f"FY{year}" + (f" Q{quarter}" if quarter else "")
    cid, fid, pid = f"company:{slug(company)}", f"filing:{slug(doc_name)}", f"fiscalperiod:{slug(period_name)}"
    facts = {
        "entities": [
            {"id": cid, "type": "Company", "name": company, "aliases": company_aliases(company, doc_name),
             "properties": {"gics_sector": info.get("gics_sector") or "", "ticker": TICKERS.get(company, "")}},
            {"id": fid, "type": "Filing", "name": doc_name,
             "aliases": [f"{company} {period_name} {DOC_TYPE_NAMES.get(info['doc_type'], info['doc_type'])}"],
             "properties": {"doc_type": info["doc_type"], "period": str(info["doc_period"]), "fiscal_year": year,
                            "quarter": quarter or 0, "company": company, "doc_link": info.get("doc_link") or ""}},
            {"id": pid, "type": "FiscalPeriod", "name": period_name, "properties": {"fiscal_year": year, "quarter": quarter or 0}},
        ],
        "relations": [
            {"from_entity": cid, "type": "FILED", "to_entity": fid},
            {"from_entity": fid, "type": "COVERS_PERIOD", "to_entity": pid},
        ],
    }
    ids = {"company": cid, "filing": fid, "period": pid, "period_name": period_name, "year": year}
    return facts, ids


async def build(force: bool = False) -> dict:
    from app.graph.store import open_graph

    cfg = load_config()
    ns = cfg["graph_namespace"]
    chunks = read_jsonl(CACHE / "chunks.jsonl")
    docs = {d["doc_name"]: d for d in read_jsonl(CACHE / "docs.jsonl")}
    info = load_doc_info()
    manifest_path = CACHE / "graph_manifest.json"
    key = sha(json.dumps([len(chunks), chunks[0]["chunk_id"], chunks[-1]["chunk_id"], sha(chunks[-1]["text"]), SCHEMA, METRICS, STATEMENT_HEADINGS["income_statement"].pattern, TICKERS, SHORT_NAMES, ns, "v6"]))
    if not force and manifest_path.exists() and json.loads(manifest_path.read_text()).get("key") == key:
        print(f"[graph] cache hit: HydraDB namespace '{ns}' already built ({manifest_path})")
        return json.loads(manifest_path.read_text())

    by_doc: dict[str, list[dict]] = {}
    for c in chunks:
        by_doc.setdefault(c["doc_name"], []).append(c)

    t0 = time.time()
    out = {"key": key, "namespace": ns, "documents": {}}
    async with open_graph(namespace=ns, schema=SCHEMA) as graph:
        # Any rebuild starts from an empty namespace, so evidence from an older build can never linger.
        await graph.drop_namespace()
        # The metric ontology: FinancialMetric -REPORTED_IN-> StatementType.
        st_ids = {k: f"statementtype:{k.replace('_', '-')}" for k in SECTION_TITLES}
        onto = {"entities": [{"id": v, "type": "StatementType", "name": SECTION_TITLES[k], "properties": {"kind": k}} for k, v in st_ids.items()],
                "relations": []}
        for mname, (aliases, kinds) in METRICS.items():
            mid = f"financialmetric:{slug(mname)}"
            onto["entities"].append({"id": mid, "type": "FinancialMetric", "name": mname, "aliases": aliases})
            for k in kinds:
                onto["relations"].append({"from_entity": mid, "type": "REPORTED_IN", "to_entity": st_ids[k],
                                          "evidence": [{"quote": f"{mname} is reported in the {SECTION_TITLES[k]}"}]})
        await graph.insert.facts(onto, source_id="auditgraph-financial-ontology", contradiction="off")
        for i, (doc_name, doc) in enumerate(sorted(docs.items())):
            facts, ids = facts_for(doc_name, info[doc_name])
            year = ids["year"]
            res = await graph.insert.text(
                doc["text"], source_id=doc_name, facts=facts, event_time=f"{year}-12-31",
                metadata={"doc_type": info[doc_name]["doc_type"], "period": str(info[doc_name]["doc_period"])},
                redact=False, contradiction="off",
            )
            sv = res.source_version
            n_chunks = len(by_doc[doc_name])
            # Financial statements as graph entities whose evidence cites exact chunk ids.
            sec_entities, sec_relations = [], []
            pages = primary_statement_pages(doc)
            for key_name, title in SECTION_TITLES.items():
                pset = set(pages.get(key_name, []))
                idx = [c["index"] for c in by_doc[doc_name] if pset & set(c["pages"])]
                if not idx:
                    continue
                sid = f"financialstatement:{slug(doc_name)}-{key_name.replace('_', '-')}"
                sec_entities.append({"id": sid, "type": "FinancialStatement", "name": f"{doc_name} {title}",
                                     "properties": {"kind": key_name, "doc_name": doc_name}})
                sec_relations.append({
                    "from_entity": ids["filing"], "type": "HAS_SECTION", "to_entity": sid,
                    "properties": {"kind": key_name},
                    "evidence": [{"source_id": doc_name, "chunk_id": f"{sv}:chunk:{j}"} for j in idx],
                })
                sec_relations.append({"from_entity": sid, "type": "INSTANCE_OF", "to_entity": st_ids[key_name],
                                      "evidence": [{"source_id": doc_name, "chunk_id": f"{sv}:chunk:{idx[0]}"}]})
            if sec_entities:
                await graph.insert.facts({"entities": sec_entities, "relations": sec_relations}, contradiction="off")
            out["documents"][doc_name] = {"source_version": sv, "chunks": n_chunks, "sections": len(sec_entities), **ids}
            print(f"[graph] {i+1}/{len(docs)} {doc_name}: {n_chunks} chunks, {len(sec_entities)} statements "
                  f"({time.time()-t0:.0f}s)", flush=True)

        # Verify, directly on HydraDB, that SelfGraph stored exactly the chunks the vector baseline indexes.
        stored = await graph.run_cypher("MATCH (n:Chunk) WHERE n.ns = $ns RETURN count(*) AS n", {"ns": ns})
        out["hydradb_chunk_nodes"] = stored.rows[0]["n"]
        out["expected_chunks"] = len(chunks)
        ents = await graph.run_cypher("MATCH (n:Entity) WHERE n.ns = $ns RETURN count(*) AS n", {"ns": ns})
        out["hydradb_entity_nodes"] = ents.rows[0]["n"]
        # Byte-identity check on a sample of stored chunks (raw Cypher read of HydraDB Chunk nodes).
        sample = await graph.run_cypher("MATCH (n:Chunk) WHERE n.ns = $ns RETURN n.doc AS doc LIMIT 1000", {"ns": ns})
        sv_doc = {v["source_version"]: k for k, v in out["documents"].items()}
        local = {(c["doc_name"], c["index"]): c["text"] for c in chunks}
        same = 0
        for row in sample.rows:
            d = json.loads(row["doc"])
            sv, _, idx = d["id"].rpartition(":chunk:")
            same += local.get((sv_doc.get(sv), int(idx))) == d["text"]
        out["chunk_text_identity_check"] = {"sampled": len(sample.rows), "identical": same}
    out["build_seconds"] = round(time.time() - t0, 1)
    manifest_path.write_text(json.dumps(out, indent=2))
    print(f"[graph] built in {out['build_seconds']}s: {out['hydradb_entity_nodes']} entities, "
          f"{out['hydradb_chunk_nodes']} chunk nodes (expected {len(chunks)})")
    if out["hydradb_chunk_nodes"] != len(chunks):
        print("[graph] WARNING: chunk count mismatch between SelfGraph/HydraDB and the vector index")
    return out


def main() -> None:
    asyncio.run(build(force=os.getenv("FORCE") == "1"))


if __name__ == "__main__":
    main()
