"""Application state (investigations, ingestion jobs, notes, Q&A history) in a small SQLite file.

The knowledge graph itself lives in HydraDB; this file only holds workflow metadata.
"""

from __future__ import annotations

import json
import sqlite3
import threading
import time
import uuid
from typing import Any

from app.core.config import settings

_lock = threading.Lock()
_conn: sqlite3.Connection | None = None

SCHEMA = """
CREATE TABLE IF NOT EXISTS investigations (id TEXT PRIMARY KEY, name TEXT, description TEXT, status TEXT,
  created_at REAL, updated_at REAL, entities TEXT DEFAULT '[]', findings TEXT DEFAULT '[]');
CREATE TABLE IF NOT EXISTS notes (id TEXT PRIMARY KEY, investigation_id TEXT, body TEXT, created_at REAL);
CREATE TABLE IF NOT EXISTS jobs (id TEXT PRIMARY KEY, investigation_id TEXT, filename TEXT, kind TEXT, size INTEGER,
  status TEXT, stage_log TEXT, result TEXT, error TEXT, created_at REAL, updated_at REAL, source_id TEXT);
CREATE TABLE IF NOT EXISTS questions (id TEXT PRIMARY KEY, investigation_id TEXT, question TEXT, response TEXT, created_at REAL);
"""


def db() -> sqlite3.Connection:
    global _conn
    if _conn is None:
        settings.data_dir.mkdir(parents=True, exist_ok=True)
        _conn = sqlite3.connect(settings.data_dir / "auditgraph.sqlite", check_same_thread=False)
        _conn.row_factory = sqlite3.Row
        _conn.executescript(SCHEMA)
    return _conn


def _exec(sql: str, args: tuple = ()) -> list[dict[str, Any]]:
    with _lock:
        cur = db().execute(sql, args)
        db().commit()
        return [dict(r) for r in cur.fetchall()]


def new_id(prefix: str) -> str:
    return f"{prefix}_{uuid.uuid4().hex[:12]}"


# Investigations ------------------------------------------------------------------------------------------------
def create_investigation(name: str, description: str = "") -> dict:
    iid, now = new_id("inv"), time.time()
    _exec("INSERT INTO investigations (id,name,description,status,created_at,updated_at) VALUES (?,?,?,?,?,?)",
          (iid, name, description, "open", now, now))
    return get_investigation(iid)  # type: ignore[return-value]


def _inv(row: dict) -> dict:
    row["entities"] = json.loads(row.get("entities") or "[]")
    row["findings"] = json.loads(row.get("findings") or "[]")
    return row


def get_investigation(iid: str) -> dict | None:
    rows = _exec("SELECT * FROM investigations WHERE id=?", (iid,))
    return _inv(rows[0]) if rows else None


def list_investigations() -> list[dict]:
    return [_inv(r) for r in _exec("SELECT * FROM investigations ORDER BY updated_at DESC")]


def update_investigation(iid: str, **fields: Any) -> dict | None:
    allowed = {"name", "description", "status", "entities", "findings"}
    sets = {k: (json.dumps(v) if k in ("entities", "findings") else v) for k, v in fields.items() if k in allowed and v is not None}
    if sets:
        cols = ", ".join(f"{k}=?" for k in sets)
        _exec(f"UPDATE investigations SET {cols}, updated_at=? WHERE id=?", (*sets.values(), time.time(), iid))
    return get_investigation(iid)


def delete_investigation(iid: str) -> None:
    _exec("DELETE FROM investigations WHERE id=?", (iid,))
    _exec("DELETE FROM notes WHERE investigation_id=?", (iid,))


def add_note(iid: str, body: str) -> dict:
    nid = new_id("note")
    _exec("INSERT INTO notes (id,investigation_id,body,created_at) VALUES (?,?,?,?)", (nid, iid, body, time.time()))
    _exec("UPDATE investigations SET updated_at=? WHERE id=?", (time.time(), iid))
    return {"id": nid, "investigation_id": iid, "body": body, "created_at": time.time()}


def list_notes(iid: str) -> list[dict]:
    return _exec("SELECT * FROM notes WHERE investigation_id=? ORDER BY created_at", (iid,))


# Jobs ------------------------------------------------------------------------------------------------------------
def create_job(filename: str, kind: str, size: int, investigation_id: str | None) -> dict:
    jid, now = new_id("job"), time.time()
    _exec("INSERT INTO jobs (id,investigation_id,filename,kind,size,status,stage_log,result,error,created_at,updated_at) "
          "VALUES (?,?,?,?,?,?,?,?,?,?,?)", (jid, investigation_id, filename, kind, size, "uploaded",
                                              json.dumps([{"stage": "uploaded", "at": now}]), "{}", None, now, now))
    return get_job(jid)  # type: ignore[return-value]


def _job(row: dict) -> dict:
    row["stage_log"] = json.loads(row.get("stage_log") or "[]")
    row["result"] = json.loads(row.get("result") or "{}")
    return row


def get_job(jid: str) -> dict | None:
    rows = _exec("SELECT * FROM jobs WHERE id=?", (jid,))
    return _job(rows[0]) if rows else None


def list_jobs(investigation_id: str | None = None) -> list[dict]:
    if investigation_id:
        return [_job(r) for r in _exec("SELECT * FROM jobs WHERE investigation_id=? ORDER BY created_at DESC", (investigation_id,))]
    return [_job(r) for r in _exec("SELECT * FROM jobs ORDER BY created_at DESC")]


def clear_jobs() -> None:
    """Forget ingestion history (used when the demo namespace is dropped, so old jobs no longer describe the graph)."""
    _exec("DELETE FROM jobs")


def set_job_stage(jid: str, stage: str, detail: str | None = None) -> None:
    job = get_job(jid)
    if not job:
        return
    log = job["stage_log"] + [{"stage": stage, "at": time.time(), **({"detail": detail} if detail else {})}]
    _exec("UPDATE jobs SET status=?, stage_log=?, updated_at=? WHERE id=?", (stage, json.dumps(log), time.time(), jid))


def finish_job(jid: str, result: dict | None = None, error: str | None = None, source_id: str | None = None) -> None:
    set_job_stage(jid, "failed" if error else "completed", error)
    _exec("UPDATE jobs SET result=?, error=?, source_id=?, updated_at=? WHERE id=?",
          (json.dumps(result or {}), error, source_id, time.time(), jid))


# Q&A history -----------------------------------------------------------------------------------------------------
def save_question(iid: str | None, question: str, response: dict) -> dict:
    qid = new_id("q")
    _exec("INSERT INTO questions (id,investigation_id,question,response,created_at) VALUES (?,?,?,?,?)",
          (qid, iid, question, json.dumps(response), time.time()))
    return {"id": qid}


def list_questions(iid: str | None = None, limit: int = 50) -> list[dict]:
    q = "SELECT * FROM questions" + (" WHERE investigation_id=?" if iid else "") + " ORDER BY created_at DESC LIMIT ?"
    rows = _exec(q, (iid, limit) if iid else (limit,))
    for r in rows:
        r["response"] = json.loads(r["response"])
    return rows
