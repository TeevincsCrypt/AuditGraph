"""Open a SelfGraph graph backed by HydraDB.

HydraDB is the only production store. ``AUDITGRAPH_STORE=sqlite`` exists solely so
isolated unit tests can run without a node; it is never used by the API, the
benchmark, or the deployed application (``/api/health`` reports the store in use).
"""

from __future__ import annotations

import contextlib
from collections.abc import AsyncIterator

from selfgraph import HydraDBStore, LLMConfig, SelfGraph

from app.core.config import settings
from app.graph.ontology import EXTRACTION_INSTRUCTIONS, SCHEMA


def llm_config(model: str | None = None) -> LLMConfig:
    return LLMConfig(
        provider=settings.llm_provider,
        model=model or settings.extraction_model,
        api_key=settings.groq_api_key,
        temperature=0,
        timeout=120,
        concurrency=2,
        max_retries=4,
    )


def make_store():
    if settings.graph_store == "sqlite":  # unit tests only
        from selfgraph import SQLiteStore

        return SQLiteStore(":memory:")
    if not settings.hydradb_token:
        raise RuntimeError("HydraDB token missing: set HYDRADB_TOKEN or HYDRADB_TOKEN_FILE")
    return HydraDBStore(settings.hydradb_uri, auth=("neo4j", settings.hydradb_token))


def make_graph(namespace: str | None = None, *, use_llm: bool = False, schema: dict | None = SCHEMA) -> SelfGraph:
    kwargs: dict = {
        "store": make_store(),
        "namespace": namespace or settings.namespace,
        "schema": schema,
        "schema_mode": "warn",
        "contradiction": "supersede",
        "instructions": EXTRACTION_INSTRUCTIONS,
    }
    if use_llm:
        from app.services.selfgraph_llm import GroqJSONLLM

        kwargs["llm"] = GroqJSONLLM(settings.extraction_model)
        # Preferences and decision traces are agent-memory features; financial documents don't need them.
        kwargs["llm_tasks"] = {"preferences": {"enabled": False}, "decisions": {"enabled": False}}
    return SelfGraph(**kwargs)


@contextlib.asynccontextmanager
async def open_graph(namespace: str | None = None, *, use_llm: bool = False, schema: dict | None = SCHEMA) -> AsyncIterator[SelfGraph]:
    graph = make_graph(namespace, use_llm=use_llm, schema=schema)
    async with graph:
        yield graph
