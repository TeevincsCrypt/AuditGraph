"""The benchmark runs the product's own retrieval engine: see backend/app/engine/retrievers.py.

Kept as a module so existing imports (fbench.retrievers) keep working.
"""
from fbench import common  # noqa: F401  (puts backend/ on sys.path)
from app.engine.filings import question_periods  # noqa: F401
from app.engine.retrievers import STATEMENT_SLOTS, Embedder, GraphRAG, Retrieval, VectorRAG  # noqa: F401
