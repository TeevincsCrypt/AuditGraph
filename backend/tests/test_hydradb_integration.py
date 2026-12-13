"""Integration tests against a LIVE HydraDB node through SelfGraph (no mocks).

Skipped automatically when no HydraDB node is reachable (start one with `make hydradb`). Each test run uses a fresh,
throwaway namespace and drops it afterwards, so the demo and benchmark namespaces are never touched.
"""
import asyncio
import socket
import uuid

import pytest

from app.analytics import risk
from app.core.config import settings
from app.graph import service
from app.graph.store import make_graph
from app.ingestion.pipeline import structured_batches


def _hydradb_up() -> bool:
    if settings.graph_store != "hydradb" or not settings.hydradb_token:
        return False
    host, port = settings.hydradb_uri.split("://")[-1].split(":")
    try:
        socket.create_connection((host, int(port)), timeout=1).close()
        return True
    except OSError:
        return False


pytestmark = pytest.mark.skipif(not _hydradb_up(), reason="HydraDB node not reachable")


@pytest.fixture
def graph():
    ns = f"auditgraph-test-{uuid.uuid4().hex[:8]}"
    g = make_graph(ns)
    loop = asyncio.new_event_loop()
    loop.run_until_complete(g.initialize())
    yield g, loop
    loop.run_until_complete(g.drop_namespace())
    loop.run_until_complete(g.close())
    loop.close()


OFFICERS = [{"person": "Test Person", "company": "Alpha Test Ltd", "role": "Director", "appointed": "2020-01-01"},
            {"person": "Test Person", "company": "Beta Test Ltd", "role": "Chair", "appointed": "2021-01-01"}]
TXNS = [{"txn_id": f"T{i}", "from_account": a, "to_account": b, "amount": amt, "currency": "USD", "date": d}
        for i, (a, b, amt, d) in enumerate([("ACC-1", "ACC-2", 100, "2025-01-01"), ("ACC-2", "ACC-3", 95, "2025-01-02"),
                                            ("ACC-3", "ACC-1", 92, "2025-01-03")])]


async def _write(g, kind, records):
    for facts, _ in structured_batches(kind, records, []):
        await g.insert.facts(facts, source_id=f"test-{kind}")


def test_facts_persist_in_hydradb_and_are_queryable_with_cypher(graph):
    g, loop = graph

    async def run():
        await _write(g, "officers", OFFICERS)
        res = await g.run_cypher("MATCH (n:Entity) WHERE n.ns = $ns RETURN count(*) AS n", {"ns": g.namespace})
        assert res.rows[0]["n"] == 3  # 1 person + 2 companies, stored as HydraDB nodes
        stats = await service.stats(g)
        assert stats["relations"] == 3 and stats["relation_types"]["DIRECTOR_OF"] == 2

    loop.run_until_complete(run())


def test_multi_hop_path_is_a_real_graph_traversal(graph):
    g, loop = graph

    async def run():
        await _write(g, "officers", OFFICERS)
        ents = {e["name"]: e["id"] for e in (await service.all_entities(g)).values()}
        p = await service.find_path(g, ents["Alpha Test Ltd"], ents["Beta Test Ltd"])
        assert p["found"] and len(p["steps"]) == 2
        assert p["steps"][0]["entity"]["name"] == "Test Person"
        assert p["steps"][0]["evidence"][0]["source_id"] == "test-officers"

    loop.run_until_complete(run())


def test_risk_rules_run_on_hydradb_data(graph):
    g, loop = graph

    async def run():
        await _write(g, "officers", OFFICERS)
        await _write(g, "transactions", TXNS)
        out = await risk.run_all(g)
        cats = out["counts"]
        assert cats.get("shared_director") == 1
        assert cats.get("circular_transactions") == 1

    loop.run_until_complete(run())


def test_supersession_and_time_travel(graph):
    g, loop = graph

    async def run():
        recs = [{"owner": "Holder Co", "owner_type": "Company", "company": "Target SA", "percentage": 51, "effective_from": "2024-12-31"},
                {"owner": "Holder Co", "owner_type": "Company", "company": "Target SA", "percentage": 75, "effective_from": "2025-05-01"}]
        await _write(g, "ownership", recs)
        now = [r for r in await service.all_relations(g) if r["type"] == "OWNS"]
        assert now and now[0]["properties"]["percentage"] == 75.0
        then = [r for r in await service.all_relations(g, as_of="2025-01-15") if r["type"] == "OWNS"]
        assert then and then[0]["properties"]["percentage"] == 51.0
        cmp = await service.compare_dates(g, "2025-01-15", "2025-06-01")
        assert any("percentage" in c["changes"] for c in cmp["changed"])

    loop.run_until_complete(run())
