"""AuditGraph API (FastAPI). The knowledge graph is HydraDB, written and read through SelfGraph."""

from __future__ import annotations

import asyncio
import json
import time
from collections import defaultdict, deque
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import BackgroundTasks, Depends, FastAPI, File, Form, Header, HTTPException, Query, Request, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, Response
from pydantic import BaseModel, Field

from app.analytics import risk
from app.core import state
from app.core.config import ROOT, settings
from app.graph import service
from app.graph.store import make_graph
from app.ingestion import parsers
from app.ingestion.pipeline import latest_date, run_ingestion
from app.investigation.investigator import investigate
from app.services.groq_client import LLMUnavailable
from app.reports.pdf import build_report

GRAPHS: dict[str, object] = {}
DEMO_DIR = ROOT / "datasets" / "demo"
BENCH_RESULTS = ROOT / "benchmarks" / "results"


async def graph():
    g = GRAPHS.get("read")
    if g is None:
        g = make_graph(settings.namespace)
        await g.initialize()
        GRAPHS["read"] = g
    return g


@asynccontextmanager
async def lifespan(app: FastAPI):
    yield
    for g in GRAPHS.values():
        await g.close()


app = FastAPI(title="AuditGraph API", version="1.0.0", lifespan=lifespan)
app.add_middleware(CORSMiddleware, allow_origins=list(settings.cors_origins) + ["https://*.vercel.app"],
                   allow_origin_regex=r"https://.*\.vercel\.app", allow_methods=["*"], allow_headers=["*"])

_hits: dict[str, deque] = defaultdict(deque)


def rate_limit(request: Request, per_minute: int = 20) -> None:
    ip = request.headers.get("x-forwarded-for", request.client.host if request.client else "?").split(",")[0].strip()
    q, now = _hits[ip], time.time()
    while q and now - q[0] > 60:
        q.popleft()
    if len(q) >= per_minute:
        raise HTTPException(429, "Too many requests — please wait a minute.")
    q.append(now)


def require_key(x_api_key: str | None = Header(default=None)) -> None:
    if settings.api_key and x_api_key != settings.api_key:
        raise HTTPException(401, "A valid X-API-Key header is required for this action.")


@app.exception_handler(LLMUnavailable)
async def llm_unavailable(request: Request, exc: LLMUnavailable):
    return JSONResponse(status_code=503, content={"error": "LLMUnavailable", "detail": str(exc)})


@app.exception_handler(Exception)
async def unhandled(request: Request, exc: Exception):  # never leak internals or secrets
    name = type(exc).__name__
    return JSONResponse(status_code=500, content={"error": name, "detail": str(exc)[:300] if name in ("NotFoundError", "ValidationError", "StoreError") else "Internal error"})


# Health / status -------------------------------------------------------------------------------------------------
@app.get("/api/health")
async def health():
    out = {"store": settings.graph_store, "namespace": settings.namespace, "llm_provider": settings.llm_provider,
           "llm_model": settings.llm_model, "extraction_model": settings.extraction_model}
    try:
        g = await graph()
        res = await g.run_cypher("MATCH (n:Entity) WHERE n.ns = $ns RETURN count(*) AS n", {"ns": settings.namespace})
        out["hydradb"] = {"connected": True, "uri_scheme": settings.hydradb_uri.split(":")[0], "entities_in_namespace": res.rows[0]["n"]}
    except Exception as exc:  # noqa: BLE001
        out["hydradb"] = {"connected": False, "error": type(exc).__name__}
    import selfgraph

    out["selfgraph_version"] = selfgraph.__version__
    out["groq_configured"] = bool(settings.groq_api_key)
    out["demo_data"] = settings.namespace.startswith("auditgraph-demo")
    return out


@app.get("/api/stats")
async def stats():
    g = await graph()
    s = await service.stats(g)
    jobs = state.list_jobs()
    risks = await risk.run_all(g)
    s.update({"documents_processed": sum(1 for j in jobs if j["status"] == "completed"),
              "documents_failed": sum(1 for j in jobs if j["status"] == "failed"),
              "active_investigations": sum(1 for i in state.list_investigations() if i["status"] != "closed"),
              "risk_indicators": len(risks["indicators"]), "risk_by_severity": risks["by_severity"],
              "risk_by_category": risks["counts"],
              "discovered_connections": risks["counts"].get("shared_director", 0) + risks["counts"].get("related_party", 0),
              "recent_jobs": jobs[:8], "recent_questions": [{"id": q["id"], "question": q["question"], "created_at": q["created_at"],
                                                             "confidence": q["response"].get("confidence")} for q in state.list_questions(limit=6)],
              "demo_data": settings.namespace.startswith("auditgraph-demo")})
    return s


# Graph -----------------------------------------------------------------------------------------------------------
@app.get("/api/graph")
async def full_graph(as_of: str | None = None, limit: int = Query(400, le=1000)):
    return await service.full_graph(await graph(), as_of=as_of, limit=limit)


@app.get("/api/entities")
async def list_entities(type: str | None = None, q: str | None = None, limit: int = Query(200, le=1000)):
    g = await graph()
    ents = await service.all_entities(g)
    out = [e for e in ents.values() if (not type or e["type"] == type) and (not q or q.lower() in (e["name"] + " " + " ".join(e["aliases"])).lower())]
    return sorted(out, key=lambda e: (e["type"], e["name"]))[:limit]


@app.get("/api/entities/{entity_id:path}/subgraph")
async def entity_subgraph(entity_id: str, depth: int = Query(2, ge=1, le=4), types: str | None = None, as_of: str | None = None):
    return await service.subgraph(await graph(), entity_id, depth=depth, types=types.split(",") if types else None, as_of=as_of)


@app.get("/api/entities/{entity_id:path}")
async def entity(entity_id: str):
    d = await service.entity_detail(await graph(), entity_id)
    if not d:
        raise HTTPException(404, "Entity not found")
    return d


@app.get("/api/relations/{relation_id:path}/evidence")
async def relation_evidence(relation_id: str):
    g = await graph()
    versions = await g.relations.versions(relation_id)
    return {"evidence": await service.relation_evidence(g, relation_id, limit=20),
            "versions": [service.rel_dict(v) for v in versions]}


@app.get("/api/path")
async def path(a: str, b: str, max_depth: int = Query(4, ge=1, le=4), types: str | None = None, as_of: str | None = None):
    return await service.find_path(await graph(), a, b, max_depth=max_depth, types=types.split(",") if types else None, as_of=as_of)


@app.get("/api/timeline")
async def timeline(entity_id: str | None = None):
    return {"events": await service.timeline(await graph(), entity_id)}


@app.get("/api/compare")
async def compare(date_a: str, date_b: str, entity_id: str | None = None):
    return await service.compare_dates(await graph(), date_a, date_b, entity_id)


@app.get("/api/risk")
async def risks():
    return await risk.run_all(await graph())


@app.get("/api/corporate/{company_id:path}")
async def corporate(company_id: str):
    g = await graph()
    detail = await service.entity_detail(g, company_id)
    if not detail:
        raise HTTPException(404, "Company not found")
    structure = await risk.subsidiaries(g, company_id)
    people = [r for r in detail["relations"] if r["to"] == company_id and r["type"] in ("DIRECTOR_OF", "OFFICER_OF", "CHAIR_OF", "CEO_OF", "CFO_OF", "BENEFICIAL_OWNER_OF")]
    allr = await risk.run_all(g)
    related = [i for i in allr["indicators"] if company_id in i["entities"]]
    return {**detail, "structure": structure, "people": people, "risk_indicators": related, "disclaimer": allr["disclaimer"]}


# Ingestion -------------------------------------------------------------------------------------------------------
@app.post("/api/ingest", dependencies=[Depends(require_key)])
async def ingest(request: Request, background: BackgroundTasks, file: UploadFile = File(...),
                 investigation_id: str | None = Form(None), event_time: str | None = Form(None)):
    rate_limit(request, 10)
    data = await file.read(settings.max_upload_mb * 1024 * 1024 + 1)
    name = parsers.safe_filename(file.filename or "upload")
    try:
        kind = parsers.validate(name, data)
    except parsers.ValidationFailed as exc:
        job = state.create_job(name, "unknown", len(data), investigation_id)
        state.finish_job(job["id"], error=str(exc))
        raise HTTPException(400, str(exc)) from exc
    job = state.create_job(name, kind, len(data), investigation_id)
    background.add_task(run_ingestion, job["id"], kind, data, name, settings.namespace, event_time)
    return job


@app.get("/api/jobs")
async def jobs(investigation_id: str | None = None):
    return state.list_jobs(investigation_id)


@app.get("/api/jobs/{job_id}")
async def job(job_id: str):
    j = state.get_job(job_id)
    if not j:
        raise HTTPException(404, "Job not found")
    return j


DEMO_LOCK = asyncio.Lock()


async def _run_demo(jobs: list[tuple[str, str, bytes, str]]) -> None:
    async with DEMO_LOCK:
        for jid, kind, data, fname in jobs:
            await run_ingestion(jid, kind, data, fname, settings.namespace)


@app.post("/api/demo/load", dependencies=[Depends(require_key)])
async def load_demo(background: BackgroundTasks, force: bool = False):
    """Ingest the bundled FICTIONAL demo dataset through the normal pipeline (SelfGraph -> HydraDB).

    Runs in the background; poll /api/jobs. Sources are ingested in order of the latest date they speak for (see
    pipeline.latest_date), because SelfGraph lets a later write override earlier versions from its own effective time on."""
    if DEMO_LOCK.locked():
        raise HTTPException(409, "A demo load is already running.")
    g = await graph()
    if not force and (await service.stats(g))["entities"] > 0:
        return {"status": "skipped", "reason": "graph already has data; pass force=true to re-ingest", "jobs": []}
    if force:
        await g.drop_namespace()
        state.clear_jobs()
    files = []
    for path in sorted(DEMO_DIR.iterdir()):
        if path.suffix.lower() in (".txt", ".csv", ".json") and path.name != "README.md":
            data = path.read_bytes()
            kind = parsers.validate(path.name, data)
            files.append((latest_date(kind, data), path.name, kind, data))
    queued = []
    for _, fname, kind, data in sorted(files):  # oldest-dated source first, latest-dated last
        j = state.create_job(fname, kind, len(data), None)
        queued.append((j["id"], kind, data, fname))
    background.add_task(_run_demo, queued)
    return {"status": "queued", "jobs": [state.get_job(j[0]) for j in queued]}


# Investigator ----------------------------------------------------------------------------------------------------
class Question(BaseModel):
    question: str = Field(min_length=3, max_length=1000)
    investigation_id: str | None = None
    as_of: str | None = None


@app.post("/api/investigate")
async def ask(body: Question, request: Request):
    rate_limit(request, 12)
    res = await investigate(await graph(), body.question.strip(), as_of=body.as_of)
    saved = state.save_question(body.investigation_id, body.question, res)
    res["id"] = saved["id"]
    return res


@app.get("/api/questions")
async def questions(investigation_id: str | None = None, limit: int = 30):
    return state.list_questions(investigation_id, limit)


# Investigations --------------------------------------------------------------------------------------------------
class InvestigationIn(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    description: str = Field("", max_length=4000)


class InvestigationPatch(BaseModel):
    name: str | None = Field(None, max_length=120)
    description: str | None = Field(None, max_length=4000)
    status: str | None = Field(None, pattern="^(open|in_review|escalated|closed)$")
    entities: list[str] | None = None
    findings: list[dict] | None = None


@app.get("/api/investigations")
async def investigations():
    return state.list_investigations()


@app.post("/api/investigations", dependencies=[Depends(require_key)])
async def create_investigation(body: InvestigationIn):
    return state.create_investigation(body.name, body.description)


@app.get("/api/investigations/{iid}")
async def get_investigation(iid: str):
    inv = state.get_investigation(iid)
    if not inv:
        raise HTTPException(404, "Investigation not found")
    return {**inv, "notes": state.list_notes(iid), "jobs": state.list_jobs(iid), "questions": state.list_questions(iid)}


@app.patch("/api/investigations/{iid}", dependencies=[Depends(require_key)])
async def patch_investigation(iid: str, body: InvestigationPatch):
    inv = state.update_investigation(iid, **body.model_dump())
    if not inv:
        raise HTTPException(404, "Investigation not found")
    return inv


@app.delete("/api/investigations/{iid}", dependencies=[Depends(require_key)])
async def delete_investigation(iid: str):
    state.delete_investigation(iid)
    return {"deleted": iid}


class NoteIn(BaseModel):
    body: str = Field(min_length=1, max_length=4000)


@app.post("/api/investigations/{iid}/notes", dependencies=[Depends(require_key)])
async def add_note(iid: str, body: NoteIn):
    if not state.get_investigation(iid):
        raise HTTPException(404, "Investigation not found")
    return state.add_note(iid, body.body)


async def _report(iid: str | None) -> bytes:
    g = await graph()
    inv = state.get_investigation(iid) if iid else None
    if iid and not inv:
        raise HTTPException(404, "Investigation not found")
    ents = []
    for eid in (inv or {}).get("entities", []):
        e = await g.entities.get(eid)
        if e:
            ents.append(service.ent_dict(e))
    risks = await risk.run_all(g)
    if inv and inv.get("entities"):
        scope = set(inv["entities"])
        risks = {**risks, "indicators": [i for i in risks["indicators"] if scope & set(i["entities"])]}
    return build_report(title=(inv or {}).get("name") or "Network risk overview", investigation=inv, stats=await service.stats(g),
                        risks=risks, answers=state.list_questions(iid, 12) if iid else state.list_questions(None, 6),
                        entities=ents, notes=state.list_notes(iid) if iid else [], synthetic=settings.namespace.startswith("auditgraph-demo"))


@app.get("/api/investigations/{iid}/report.pdf")
async def investigation_report(iid: str):
    return Response(await _report(iid), media_type="application/pdf",
                    headers={"Content-Disposition": f'attachment; filename="auditgraph-{iid}.pdf"'})


@app.get("/api/report.pdf")
async def overview_report():
    return Response(await _report(None), media_type="application/pdf",
                    headers={"Content-Disposition": 'attachment; filename="auditgraph-overview.pdf"'})


# Benchmark -------------------------------------------------------------------------------------------------------
@app.get("/api/benchmark")
async def benchmark():
    latest = BENCH_RESULTS / "latest.json"
    retr = BENCH_RESULTS / "retrieval_latest.json"
    retrieval = json.loads(retr.read_text()) if retr.exists() else None
    if not latest.exists():
        if retrieval:
            return {"available": True, "metrics": None, "retrieval": retrieval, "examples": [], "results_md": ""}
        return {"available": False, "message": "No benchmark run yet. Run `make eval`."}
    m = json.loads(latest.read_text())
    raw = ROOT / "benchmarks" / "outputs" / m["run_id"] / "raw_outputs.jsonl"
    examples = []
    if raw.exists():
        rows = [json.loads(line) for line in raw.read_text().splitlines() if line.strip()]
        by_q: dict[str, dict] = defaultdict(dict)
        for r in rows:
            by_q[r["financebench_id"]][r["system"]] = r
        for qid, d in list(by_q.items()):
            if "graph_rag" in d and "vector_rag" in d:
                v, g = d["vector_rag"], d["graph_rag"]
                examples.append({"id": qid, "question": v["question"], "gold": v["gold_answer"], "gold_doc": v["gold_doc"],
                                 "vector": {"answer": v["answer"][-600:], "correct": v["correct"], "docs": sorted({x["doc"] for x in v["retrieved"]})},
                                 "graph": {"answer": g["answer"][-600:], "correct": g["correct"], "docs": sorted({x["doc"] for x in g["retrieved"]}),
                                           "trace": g.get("retrieval_trace")}})
    return {"available": True, "metrics": m, "retrieval": retrieval, "results_md": (BENCH_RESULTS / "results.md").read_text() if (BENCH_RESULTS / "results.md").exists() else "",
            "examples": examples}
