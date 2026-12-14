"""Private workspaces: isolation, token checks and the read-only demo. Runs against the in-memory test store."""
import dataclasses

import pytest
from fastapi.testclient import TestClient

from app import main
from app.core import config, state
from app.graph import store


@pytest.fixture()
def client(tmp_path, monkeypatch):
    s = dataclasses.replace(config.settings, graph_store="sqlite", data_dir=tmp_path, api_key="admin-secret",
                            workspaces_per_ip_per_day=3, max_workspace_investigations=2)
    for mod in (main, state, store):
        monkeypatch.setattr(mod, "settings", s)
    monkeypatch.setattr(state, "_conn", None)
    main.GRAPHS.clear()
    main._hits.clear()
    with TestClient(main.app) as c:
        yield c
    main.GRAPHS.clear()


def _new(c, name="Case files"):
    r = c.post("/api/workspaces", json={"name": name})
    assert r.status_code == 200, r.text
    w = r.json()
    return {"X-Workspace": w["id"], "X-Workspace-Token": w["token"]}


def test_demo_is_read_only_for_visitors(client):
    r = client.post("/api/investigations", json={"name": "Probe"})
    assert r.status_code == 403 and "read-only" in r.json()["detail"]
    # the maintainer key still works on the demo
    assert client.post("/api/investigations", json={"name": "Probe"}, headers={"X-API-Key": "admin-secret"}).status_code == 200
    assert client.get("/api/workspace").json()["read_only"] is True


def test_workspace_can_write_and_is_isolated(client):
    a, b = _new(client, "A"), _new(client, "B")
    inv = client.post("/api/investigations", json={"name": "Supplier review"}, headers=a).json()
    assert [i["name"] for i in client.get("/api/investigations", headers=a).json()] == ["Supplier review"]
    assert client.get("/api/investigations", headers=b).json() == []
    assert all(i["id"] != inv["id"] for i in client.get("/api/investigations").json())  # not in the demo either
    # another workspace can neither read nor change it
    assert client.get(f"/api/investigations/{inv['id']}", headers=b).status_code == 404
    assert client.patch(f"/api/investigations/{inv['id']}", json={"status": "closed"}, headers=b).status_code == 404
    assert client.delete(f"/api/investigations/{inv['id']}", headers=b).status_code == 404
    assert client.post(f"/api/investigations/{inv['id']}/notes", json={"body": "x"}, headers=b).status_code == 404
    # the owner can
    assert client.post(f"/api/investigations/{inv['id']}/notes", json={"body": "First note"}, headers=a).status_code == 200
    assert client.patch(f"/api/investigations/{inv['id']}", json={"status": "in_review"}, headers=a).json()["status"] == "in_review"
    stats = client.get("/api/stats", headers=a).json()
    assert stats["demo_data"] is False and stats["workspace"]["name"] == "A" and stats["entities"] == 0


def test_wrong_token_is_rejected(client):
    a = _new(client)
    bad = {**a, "X-Workspace-Token": "not-the-token"}
    assert client.get("/api/investigations", headers=bad).status_code == 401
    assert client.get("/api/investigations", headers={"X-Workspace": "ws_0000000000000000", "X-Workspace-Token": "x"}).status_code == 401


def test_limits_and_delete(client):
    a = _new(client)
    for n in range(2):
        assert client.post("/api/investigations", json={"name": f"Case {n}"}, headers=a).status_code == 200
    assert client.post("/api/investigations", json={"name": "One too many"}, headers=a).status_code == 429
    info = client.get("/api/workspace", headers=a).json()
    assert info["limits"]["investigations"] == {"used": 2, "max": 2}
    assert client.delete("/api/workspace", headers=a).json()["deleted"] == a["X-Workspace"]
    assert client.get("/api/investigations", headers=a).status_code == 401
    assert client.delete("/api/workspace").status_code == 403  # the demo cannot be deleted


def test_workspace_creation_is_rate_limited(client):
    for _ in range(3):  # the fixture allows 3 per IP per day
        _new(client)
    assert client.post("/api/workspaces", json={"name": "x"}).status_code == 429


def test_token_is_stored_hashed(client):
    w = client.post("/api/workspaces", json={"name": "Hash check"}).json()
    row = state._exec("SELECT token_hash FROM workspaces WHERE id=?", (w["id"],))[0]
    assert w["token"] not in row["token_hash"] and len(row["token_hash"]) == 64
