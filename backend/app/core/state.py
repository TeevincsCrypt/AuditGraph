"""Application state (investigations, ingestion jobs, notes, Q&A history) in a small SQLite file.

The knowledge graph itself lives in HydraDB; this file only holds workflow metadata.
"""

from __future__ import annotations

import hashlib
import hmac
import json
import secrets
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
CREATE TABLE IF NOT EXISTS workspaces (id TEXT PRIMARY KEY, name TEXT, token_hash TEXT, created_at REAL, last_seen REAL);
"""

DEMO = "demo"  # the shared, read-only workspace that holds the fictional demo dataset
_SCOPED = ("investigations", "jobs", "questions")


def _migrate(conn: sqlite3.Connection) -> None:
    """Add the workspace column to tables created before workspaces existed. Old rows belong to the demo."""
    for table in _SCOPED:
        cols = {r[1] for r in conn.execute(f"PRAGMA table_info({table})")}
        if "workspace" not in cols:
            conn.execute(f"ALTER TABLE {table} ADD COLUMN workspace TEXT NOT NULL DEFAULT '{DEMO}'")
        conn.execute(f"CREATE INDEX IF NOT EXISTS idx_{table}_ws ON {table}(workspace)")
    conn.commit()


def db() -> sqlite3.Connection:
    global _conn
    if _conn is None:
        settings.data_dir.mkdir(parents=True, exist_ok=True)
        _conn = sqlite3.connect(settings.data_dir / "auditgraph.sqlite", check_same_thread=False)
        _conn.row_factory = sqlite3.Row
        _conn.executescript(SCHEMA)
        _migrate(_conn)
    return _conn


def _exec(sql: str, args: tuple = ()) -> list[dict[str, Any]]:
    with _lock:
        cur = db().execute(sql, args)
        db().commit()
        return [dict(r) for r in cur.fetchall()]


def new_id(prefix: str) -> str:
    return f"{prefix}_{uuid.uuid4().hex[:12]}"


# Investigations ------------------------------------------------------------------------------------------------
def create_investigation(name: str, description: str = "", ws: str = DEMO) -> dict:
    iid, now = new_id("inv"), time.time()
    _exec("INSERT INTO investigations (id,name,description,status,created_at,updated_at,workspace) VALUES (?,?,?,?,?,?,?)",
          (iid, name, description, "open", now, now, ws))
    return get_investigation(iid, ws)  # type: ignore[return-value]


def _inv(row: dict) -> dict:
    row["entities"] = json.loads(row.get("entities") or "[]")
    row["findings"] = json.loads(row.get("findings") or "[]")
    return row


def get_investigation(iid: str, ws: str = DEMO) -> dict | None:
    rows = _exec("SELECT * FROM investigations WHERE id=? AND workspace=?", (iid, ws))
    return _inv(rows[0]) if rows else None


def list_investigations(ws: str = DEMO) -> list[dict]:
    return [_inv(r) for r in _exec("SELECT * FROM investigations WHERE workspace=? ORDER BY updated_at DESC", (ws,))]


def count_investigations(ws: str) -> int:
    return _exec("SELECT count(*) AS n FROM investigations WHERE workspace=?", (ws,))[0]["n"]


def update_investigation(iid: str, ws: str = DEMO, **fields: Any) -> dict | None:
    if not get_investigation(iid, ws):
        return None
    allowed = {"name", "description", "status", "entities", "findings"}
    sets = {k: (json.dumps(v) if k in ("entities", "findings") else v) for k, v in fields.items() if k in allowed and v is not None}
    if sets:
        cols = ", ".join(f"{k}=?" for k in sets)
        _exec(f"UPDATE investigations SET {cols}, updated_at=? WHERE id=? AND workspace=?", (*sets.values(), time.time(), iid, ws))
    return get_investigation(iid, ws)


def delete_investigation(iid: str, ws: str = DEMO) -> bool:
    if not get_investigation(iid, ws):
        return False
    _exec("DELETE FROM investigations WHERE id=? AND workspace=?", (iid, ws))
    _exec("DELETE FROM notes WHERE investigation_id=?", (iid,))
    return True


def add_note(iid: str, body: str) -> dict:
    nid = new_id("note")
    _exec("INSERT INTO notes (id,investigation_id,body,created_at) VALUES (?,?,?,?)", (nid, iid, body, time.time()))
    _exec("UPDATE investigations SET updated_at=? WHERE id=?", (time.time(), iid))
    return {"id": nid, "investigation_id": iid, "body": body, "created_at": time.time()}


def list_notes(iid: str) -> list[dict]:
    return _exec("SELECT * FROM notes WHERE investigation_id=? ORDER BY created_at", (iid,))


# Jobs ------------------------------------------------------------------------------------------------------------
def create_job(filename: str, kind: str, size: int, investigation_id: str | None, ws: str = DEMO) -> dict:
    jid, now = new_id("job"), time.time()
    _exec("INSERT INTO jobs (id,investigation_id,filename,kind,size,status,stage_log,result,error,created_at,updated_at,workspace) "
          "VALUES (?,?,?,?,?,?,?,?,?,?,?,?)", (jid, investigation_id, filename, kind, size, "uploaded",
                                                json.dumps([{"stage": "uploaded", "at": now}]), "{}", None, now, now, ws))
    return get_job(jid)  # type: ignore[return-value]


def _job(row: dict) -> dict:
    row["stage_log"] = json.loads(row.get("stage_log") or "[]")
    row["result"] = json.loads(row.get("result") or "{}")
    return row


def get_job(jid: str, ws: str | None = None) -> dict | None:
    """ws=None is for internal pipeline use only; API handlers always pass the caller's workspace."""
    rows = _exec("SELECT * FROM jobs WHERE id=?", (jid,)) if ws is None else _exec("SELECT * FROM jobs WHERE id=? AND workspace=?", (jid, ws))
    return _job(rows[0]) if rows else None


def list_jobs(investigation_id: str | None = None, ws: str = DEMO) -> list[dict]:
    if investigation_id:
        return [_job(r) for r in _exec("SELECT * FROM jobs WHERE investigation_id=? AND workspace=? ORDER BY created_at DESC",
                                       (investigation_id, ws))]
    return [_job(r) for r in _exec("SELECT * FROM jobs WHERE workspace=? ORDER BY created_at DESC", (ws,))]


def count_documents(ws: str) -> int:
    """Uploads that count toward a workspace's document allowance (failed validation does not)."""
    return _exec("SELECT count(*) AS n FROM jobs WHERE workspace=? AND status != 'failed'", (ws,))[0]["n"]


def clear_jobs(ws: str = DEMO) -> None:
    """Forget ingestion history (used when a namespace is dropped, so old jobs no longer describe the graph)."""
    _exec("DELETE FROM jobs WHERE workspace=?", (ws,))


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
def save_question(iid: str | None, question: str, response: dict, ws: str = DEMO) -> dict:
    qid = new_id("q")
    _exec("INSERT INTO questions (id,investigation_id,question,response,created_at,workspace) VALUES (?,?,?,?,?,?)",
          (qid, iid, question, json.dumps(response), time.time(), ws))
    return {"id": qid}


def list_questions(iid: str | None = None, limit: int = 50, ws: str = DEMO) -> list[dict]:
    q = "SELECT * FROM questions WHERE workspace=?" + (" AND investigation_id=?" if iid else "") + " ORDER BY created_at DESC LIMIT ?"
    rows = _exec(q, (ws, iid, limit) if iid else (ws, limit))
    for r in rows:
        r["response"] = json.loads(r["response"])
    return rows


# Workspaces ------------------------------------------------------------------------------------------------------
# A private workspace is identified by an id and proven by a random secret token. Only a SHA-256 hash of the token is
# stored, so a copy of this database cannot be used to open anyone's workspace.
def _hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def create_workspace(name: str) -> dict:
    wid, token, now = "ws_" + secrets.token_hex(8), secrets.token_urlsafe(32), time.time()
    _exec("INSERT INTO workspaces (id,name,token_hash,created_at,last_seen) VALUES (?,?,?,?,?)", (wid, name, _hash(token), now, now))
    return {"id": wid, "name": name, "token": token, "created_at": now}


def verify_workspace(wid: str, token: str) -> dict | None:
    rows = _exec("SELECT id,name,token_hash,created_at,last_seen FROM workspaces WHERE id=?", (wid,))
    if not rows or not hmac.compare_digest(rows[0]["token_hash"], _hash(token)):
        return None
    row = rows[0]
    if time.time() - (row["last_seen"] or 0) > 300:
        _exec("UPDATE workspaces SET last_seen=? WHERE id=?", (time.time(), wid))
    return {"id": row["id"], "name": row["name"], "created_at": row["created_at"]}


def rename_workspace(wid: str, name: str) -> None:
    _exec("UPDATE workspaces SET name=? WHERE id=?", (name, wid))


def delete_workspace(wid: str) -> None:
    inv_ids = [r["id"] for r in _exec("SELECT id FROM investigations WHERE workspace=?", (wid,))]
    for iid in inv_ids:
        _exec("DELETE FROM notes WHERE investigation_id=?", (iid,))
    for table in _SCOPED:
        _exec(f"DELETE FROM {table} WHERE workspace=?", (wid,))
    _exec("DELETE FROM workspaces WHERE id=?", (wid,))
