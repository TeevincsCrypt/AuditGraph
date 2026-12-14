"""AuditGraph API (FastAPI). The knowledge graph is HydraDB, written and read through SelfGraph."""

from __future__ import annotations

import asyncio
import json
import re
import time
from collections import OrderedDict, defaultdict, deque
from contextlib import asynccontextmanager
from dataclasses import dataclass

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

DEMO_DIR = ROOT / "datasets" / "demo"
BENCH_RESULTS = ROOT / "benchmarks" / "results"

# One open SelfGraph handle per HydraDB namespace. The demo namespace stays open; private workspaces are kept in a
# small LRU and closed (after in-flight requests have had time to finish) when they fall out of it.
GRAPHS: OrderedDict[str, object] = OrderedDict()
_GRAPH_LOCK = asyncio.Lock()
_MAX_OPEN_GRAPHS = 16


async def _close_later(g, delay: float = 120) -> None:
    await asyncio.sleep(delay)
    try:
        await g.close()
    except Exception:  # noqa: BLE001
        pass


async def graph_for(namespace: str):
    g = GRAPHS.get(namespace)
    if g is not None:
        GRAPHS.move_to_end(namespace)
        return g
    async with _GRAPH_LOCK:
        g = GRAPHS.get(namespace)
        if g is None:
            g = make_graph(namespace)
            await g.initialize()
            GRAPHS[namespace] = g
            while len(GRAPHS) > _MAX_OPEN_GRAPHS:
                old_ns = next(k for k in GRAPHS if k != settings.namespace)
                asyncio.create_task(_close_later(GRAPHS.pop(old_ns)))
    return g


async def _evict(namespace: str) -> None:
    g = GRAPHS.pop(namespace, None)
    if g is not None:
        asyncio.create_task(_close_later(g, 5))


async def graph():
    """The demo graph (health checks and admin paths)."""
    return await graph_for(settings.namespace)


@asynccontextmanager
async def lifespan(app: FastAPI):
    yield
    for g in GRAPHS.values():
        await g.close()


app = FastAPI(title="AuditGraph API", version="1.0.0", lifespan=lifespan)
app.add_middleware(CORSMiddleware, allow_origins=list(settings.cors_origins) + ["https://*.vercel.app"],
                   allow_origin_regex=r"https://.*\.vercel\.app", allow_methods=["*"], allow_headers=["*"])

_hits: dict[str, deque] = defaultdict(deque)


def client_ip(request: Request) -> str:
    return request.headers.get("x-forwarded-for", request.client.host if request.client else "?").split(",")[0].strip()


def rate_limit(request: Request, per_minute: int = 20, *, bucket: str = "", window: float = 60,
               message: str = "Too many requests — please wait a minute.") -> None:
    q, now = _hits[bucket + client_ip(request)], time.time()
    while q and now - q[0] > window:
        q.popleft()
    if len(q) >= per_minute:
        raise HTTPException(429, message)
    q.append(now)


def is_admin(x_api_key: str | None) -> bool:
    return bool(settings.api_key) and x_api_key == settings.api_key


def require_key(x_api_key: str | None = Header(default=None)) -> None:
    if settings.api_key and not is_admin(x_api_key):
        raise HTTPException(401, "A valid X-API-Key header is required for this action.")


# Workspaces ------------------------------------------------------------------------------------------------------
# Without workspace headers a request reads the shared demo workspace (fictional data, read-only for visitors).
# X-Workspace + X-Workspace-Token select a private workspace: its own HydraDB namespace and its own records.
@dataclass(frozen=True)
class Workspace:
    id: str
    name: str
    namespace: str
    demo: bool


DEMO_WS = Workspace(state.DEMO, "Demo workspace", settings.namespace, True)
DEMO_READ_ONLY = ("The demo workspace is read-only: it holds the shared fictional dataset. Create your own private "
                  "workspace (sidebar → My workspace) to upload documents and open investigations.")
_WS_ID = re.compile(r"^ws_[0-9a-f]{16}$")


def user_namespace(wid: str) -> str:
    return f"auditgraph-user-{wid}"


def workspace(x_workspace: str | None = Header(default=None), x_workspace_token: str | None = Header(default=None)) -> Workspace:
    if not x_workspace or x_workspace == state.DEMO:
        return DEMO_WS
    w = state.verify_workspace(x_workspace, x_workspace_token or "") if _WS_ID.match(x_workspace) and x_workspace_token else None
    if not w:
        raise HTTPException(401, "This workspace no longer exists or its key is wrong. Switch to the demo, or create a new workspace.")
    return Workspace(w["id"], w["name"], user_namespace(w["id"]), False)


def writable(ws: Workspace = Depends(workspace), x_api_key: str | None = Header(default=None)) -> Workspace:
    if ws.demo and settings.api_key and not is_admin(x_api_key):
        raise HTTPException(403, DEMO_READ_ONLY)
    return ws


async def ws_graph(ws: Workspace = Depends(workspace)):
    return await graph_for(ws.namespace)


@app.exception_handler(LLMUnavailable)
async def llm_unavailable(request: Request, exc: LLMUnavailable):
    return JSONResponse(status_code=503, content={"error": "LLMUnavailable", "detail": str(exc)})


@app.exception_handler(Exception)
async def unhandled(request: Request, exc: Exception):  # never leak internals or secrets
    name = type(exc).__name__
    return JSONResponse(status_code=500, content={"error": name, "detail": str(exc)[:300] if name in ("NotFoundError", "ValidationError", "StoreError") else "Internal error"})


# Health / status -------------------------------------------------------------------------------------------------
@app.get("/api/health")
async def health(x_workspace: str | None = Header(default=None), x_workspace_token: str | None = Header(default=None)):
    try:  # report on the caller's workspace when it is valid; health itself never fails on workspace headers
        ws = workspace(x_workspace, x_workspace_token)
    except HTTPException:
        ws = DEMO_WS
    out = {"store": settings.graph_store, "namespace": ws.namespace, "llm_provider": settings.llm_provider,
           "llm_model": settings.llm_model, "extraction_model": settings.extraction_model}
    try:
        g = await graph_for(ws.namespace)
        res = await g.run_cypher("MATCH (n:Entity) WHERE n.ns = $ns RETURN count(*) AS n", {"ns": ws.namespace})
        out["hydradb"] = {"connected": True, "uri_scheme": settings.hydradb_uri.split(":")[0], "entities_in_namespace": res.rows[0]["n"]}
    except Exception as exc:  # noqa: BLE001
        out["hydradb"] = {"connected": False, "error": type(exc).__name__}
    import selfgraph

    out["selfgraph_version"] = selfgraph.__version__
    out["groq_configured"] = bool(settings.groq_api_key)
    out["demo_data"] = ws.demo
    return out


@app.get("/api/stats")
async def stats(ws: Workspace = Depends(workspace), g=Depends(ws_graph)):
    s = await service.stats(g)
    jobs = state.list_jobs(ws=ws.id)
    risks = await risk.run_all(g)
    s.update({"documents_processed": sum(1 for j in jobs if j["status"] == "completed"),
              "documents_failed": sum(1 for j in jobs if j["status"] == "failed"),
              "active_investigations": sum(1 for i in state.list_investigations(ws.id) if i["status"] != "closed"),
              "risk_indicators": len(risks["indicators"]), "risk_by_severity": risks["by_severity"],
              "risk_by_category": risks["counts"],
              "discovered_connections": risks["counts"].get("shared_director", 0) + risks["counts"].get("related_party", 0),
              "recent_jobs": jobs[:8], "recent_questions": [{"id": q["id"], "question": q["question"], "created_at": q["created_at"],
                                                             "confidence": q["response"].get("confidence")} for q in state.list_questions(limit=6, ws=ws.id)],
              "demo_data": ws.demo, "workspace": {"id": ws.id, "name": ws.name, "demo": ws.demo}})
    return s


# Graph -----------------------------------------------------------------------------------------------------------
@app.get("/api/graph")
async def full_graph(as_of: str | None = None, limit: int = Query(400, le=1000), g=Depends(ws_graph)):
    return await service.full_graph(g, as_of=as_of, limit=limit)


@app.get("/api/entities")
async def list_entities(type: str | None = None, q: str | None = None, limit: int = Query(200, le=1000), g=Depends(ws_graph)):
    ents = await service.all_entities(g)
    out = [e for e in ents.values() if (not type or e["type"] == type) and (not q or q.lower() in (e["name"] + " " + " ".join(e["aliases"])).lower())]
    return sorted(out, key=lambda e: (e["type"], e["name"]))[:limit]


@app.get("/api/entities/{entity_id:path}/subgraph")
async def entity_subgraph(entity_id: str, depth: int = Query(2, ge=1, le=4), types: str | None = None, as_of: str | None = None,
                          g=Depends(ws_graph)):
    return await service.subgraph(g, entity_id, depth=depth, types=types.split(",") if types else None, as_of=as_of)


@app.get("/api/entities/{entity_id:path}")
async def entity(entity_id: str, g=Depends(ws_graph)):
    d = await service.entity_detail(g, entity_id)
    if not d:
        raise HTTPException(404, "Entity not found")
    return d


@app.get("/api/relations/{relation_id:path}/evidence")
async def relation_evidence(relation_id: str, g=Depends(ws_graph)):
    versions = await g.relations.versions(relation_id)
    return {"evidence": await service.relation_evidence(g, relation_id, limit=20),
            "versions": [service.rel_dict(v) for v in versions]}


@app.get("/api/path")
async def path(a: str, b: str, max_depth: int = Query(4, ge=1, le=4), types: str | None = None, as_of: str | None = None,
               g=Depends(ws_graph)):
    return await service.find_path(g, a, b, max_depth=max_depth, types=types.split(",") if types else None, as_of=as_of)


@app.get("/api/timeline")
async def timeline(entity_id: str | None = None, g=Depends(ws_graph)):
    return {"events": await service.timeline(g, entity_id)}


@app.get("/api/compare")
async def compare(date_a: str, date_b: str, entity_id: str | None = None, g=Depends(ws_graph)):
    return await service.compare_dates(g, date_a, date_b, entity_id)


@app.get("/api/risk")
async def risks(g=Depends(ws_graph)):
    return await risk.run_all(g)


@app.get("/api/corporate/{company_id:path}")
async def corporate(company_id: str, g=Depends(ws_graph)):
    detail = await service.entity_detail(g, company_id)
    if not detail:
        raise HTTPException(404, "Company not found")
    structure = await risk.subsidiaries(g, company_id)
    people = [r for r in detail["relations"] if r["to"] == company_id and r["type"] in ("DIRECTOR_OF", "OFFICER_OF", "CHAIR_OF", "CEO_OF", "CFO_OF", "BENEFICIAL_OWNER_OF")]
    allr = await risk.run_all(g)
    related = [i for i in allr["indicators"] if company_id in i["entities"]]
    return {**detail, "structure": structure, "people": people, "risk_indicators": related, "disclaimer": allr["disclaimer"]}


# Ingestion -------------------------------------------------------------------------------------------------------
_INGEST_SEM = asyncio.Semaphore(1)  # one LLM extraction at a time across user workspaces (shared Groq quota)


async def _ingest_user(job_id: str, kind: str, data: bytes, name: str, namespace: str, event_time: str | None) -> None:
    async with _INGEST_SEM:
        await run_ingestion(job_id, kind, data, name, namespace, event_time, max_chars=settings.max_extract_chars)


@app.post("/api/ingest")
async def ingest(request: Request, background: BackgroundTasks, file: UploadFile = File(...),
                 investigation_id: str | None = Form(None), event_time: str | None = Form(None), ws: Workspace = Depends(writable)):
    rate_limit(request, 10)
    if investigation_id and not state.get_investigation(investigation_id, ws.id):
        raise HTTPException(404, "Investigation not found")
    if not ws.demo and state.count_documents(ws.id) >= settings.max_workspace_docs:
        raise HTTPException(429, f"This workspace has reached the hosted-beta limit of {settings.max_workspace_docs} documents. "
                                 "Delete the workspace in Settings to start over, or self-host AuditGraph for unlimited use.")
    data = await file.read(settings.max_upload_mb * 1024 * 1024 + 1)
    name = parsers.safe_filename(file.filename or "upload")
    try:
        kind = parsers.validate(name, data)
    except parsers.ValidationFailed as exc:
        job = state.create_job(name, "unknown", len(data), investigation_id, ws.id)
        state.finish_job(job["id"], error=str(exc))
        raise HTTPException(400, str(exc)) from exc
    job = state.create_job(name, kind, len(data), investigation_id, ws.id)
    if ws.demo:
        background.add_task(run_ingestion, job["id"], kind, data, name, ws.namespace, event_time)
    else:
        background.add_task(_ingest_user, job["id"], kind, data, name, ws.namespace, event_time)
    return job


@app.get("/api/jobs")
async def jobs(investigation_id: str | None = None, ws: Workspace = Depends(workspace)):
    return state.list_jobs(investigation_id, ws.id)


@app.get("/api/jobs/{job_id}")
async def job(job_id: str, ws: Workspace = Depends(workspace)):
    j = state.get_job(job_id, ws.id)
    if not j:
        raise HTTPException(404, "Job not found")
    return j


DEMO_LOCK = asyncio.Lock()


async def _run_demo(jobs: list[tuple[str, str, bytes, str]]) -> None:
    async with DEMO_LOCK:
        for jid, kind, data, fname in jobs:
            await run_ingestion(jid, kind, data, fname, settings.namespace)


@app.post("/api/demo/load", dependencies=[Depends(require_key)])
async def load_demo(background: BackgroundTasks, force: bool = False, ws: Workspace = Depends(workspace)):
    """Ingest the bundled FICTIONAL demo dataset through the normal pipeline (SelfGraph -> HydraDB).

    Runs in the background; poll /api/jobs. Sources are ingested in order of the latest date they speak for (see
    pipeline.latest_date), because SelfGraph lets a later write override earlier versions from its own effective time on."""
    if not ws.demo:
        raise HTTPException(400, "The fictional demo dataset lives in the Demo workspace; private workspaces hold only your own documents.")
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
async def ask(body: Question, request: Request, ws: Workspace = Depends(workspace)):
    rate_limit(request, 12)
    if body.investigation_id and not state.get_investigation(body.investigation_id, ws.id):
        raise HTTPException(404, "Investigation not found")
    rate_limit(request, 60, bucket="ask-day:", window=86400,
               message="Daily question limit reached for the hosted beta (shared free LLM quota). Try again tomorrow.")
    res = await investigate(await graph_for(ws.namespace), body.question.strip(), as_of=body.as_of)
    saved = state.save_question(body.investigation_id, body.question, res, ws.id)
    res["id"] = saved["id"]
    return res


@app.get("/api/questions")
async def questions(investigation_id: str | None = None, limit: int = Query(30, le=100), ws: Workspace = Depends(workspace)):
    return state.list_questions(investigation_id, limit, ws.id)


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
async def investigations(ws: Workspace = Depends(workspace)):
    return state.list_investigations(ws.id)


@app.post("/api/investigations")
async def create_investigation(body: InvestigationIn, ws: Workspace = Depends(writable)):
    if not ws.demo and state.count_investigations(ws.id) >= settings.max_workspace_investigations:
        raise HTTPException(429, f"This workspace has reached the hosted-beta limit of {settings.max_workspace_investigations} investigations.")
    return state.create_investigation(body.name, body.description, ws.id)


@app.get("/api/investigations/{iid}")
async def get_investigation(iid: str, ws: Workspace = Depends(workspace)):
    inv = state.get_investigation(iid, ws.id)
    if not inv:
        raise HTTPException(404, "Investigation not found")
    return {**inv, "notes": state.list_notes(iid), "jobs": state.list_jobs(iid, ws.id), "questions": state.list_questions(iid, ws=ws.id)}


@app.patch("/api/investigations/{iid}")
async def patch_investigation(iid: str, body: InvestigationPatch, ws: Workspace = Depends(writable)):
    if body.entities is not None and len(body.entities) > 200:
        raise HTTPException(400, "Too many entities on one investigation (max 200).")
    inv = state.update_investigation(iid, ws.id, **body.model_dump())
    if not inv:
        raise HTTPException(404, "Investigation not found")
    return inv


@app.delete("/api/investigations/{iid}")
async def delete_investigation(iid: str, ws: Workspace = Depends(writable)):
    if not state.delete_investigation(iid, ws.id):
        raise HTTPException(404, "Investigation not found")
    return {"deleted": iid}


class NoteIn(BaseModel):
    body: str = Field(min_length=1, max_length=4000)


@app.post("/api/investigations/{iid}/notes")
async def add_note(iid: str, body: NoteIn, ws: Workspace = Depends(writable)):
    if not state.get_investigation(iid, ws.id):
        raise HTTPException(404, "Investigation not found")
    return state.add_note(iid, body.body)


async def _report(iid: str | None, ws: Workspace) -> bytes:
    g = await graph_for(ws.namespace)
    inv = state.get_investigation(iid, ws.id) if iid else None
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
                        risks=risks, answers=state.list_questions(iid, 12, ws.id) if iid else state.list_questions(None, 6, ws.id),
                        entities=ents, notes=state.list_notes(iid) if iid else [], synthetic=ws.demo)


@app.get("/api/investigations/{iid}/report.pdf")
async def investigation_report(iid: str, ws: Workspace = Depends(workspace)):
    return Response(await _report(iid, ws), media_type="application/pdf",
                    headers={"Content-Disposition": f'attachment; filename="auditgraph-{iid}.pdf"'})


@app.get("/api/report.pdf")
async def overview_report(ws: Workspace = Depends(workspace)):
    return Response(await _report(None, ws), media_type="application/pdf",
                    headers={"Content-Disposition": 'attachment; filename="auditgraph-overview.pdf"'})


# Workspace management --------------------------------------------------------------------------------------------
class WorkspaceIn(BaseModel):
    name: str = Field("My workspace", min_length=1, max_length=60)


def _ws_info(ws: Workspace) -> dict:
    return {"id": ws.id, "name": ws.name, "demo": ws.demo, "read_only": ws.demo and bool(settings.api_key),
            "limits": None if ws.demo else {
                "documents": {"used": state.count_documents(ws.id), "max": settings.max_workspace_docs},
                "investigations": {"used": state.count_investigations(ws.id), "max": settings.max_workspace_investigations},
                "max_upload_mb": settings.max_upload_mb, "max_extract_chars": settings.max_extract_chars}}


@app.post("/api/workspaces")
async def create_workspace(body: WorkspaceIn, request: Request):
    """Create a private workspace. The token is returned once; only its hash is stored."""
    rate_limit(request, settings.workspaces_per_ip_per_day, bucket="ws-create:", window=86400,
               message="Too many workspaces created from this network today. Try again tomorrow.")
    name = re.sub(r"\s+", " ", body.name).strip() or "My workspace"
    return state.create_workspace(name)


@app.get("/api/workspace")
async def current_workspace(ws: Workspace = Depends(workspace)):
    return _ws_info(ws)


@app.patch("/api/workspace")
async def rename_workspace(body: WorkspaceIn, ws: Workspace = Depends(workspace)):
    if ws.demo:
        raise HTTPException(403, "The demo workspace cannot be renamed.")
    state.rename_workspace(ws.id, re.sub(r"\s+", " ", body.name).strip())
    return _ws_info(Workspace(ws.id, body.name.strip(), ws.namespace, False))


@app.delete("/api/workspace")
async def delete_workspace(ws: Workspace = Depends(workspace)):
    """Permanently delete a private workspace: its HydraDB namespace (entities, facts, sources) and its records."""
    if ws.demo:
        raise HTTPException(403, "The demo workspace cannot be deleted.")
    g = await graph_for(ws.namespace)
    await g.drop_namespace()
    await _evict(ws.namespace)
    state.delete_workspace(ws.id)
    return {"deleted": ws.id}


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
