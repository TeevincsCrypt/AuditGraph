"""Shared paths, config and small helpers for the FinanceBench evaluation."""

from __future__ import annotations

import hashlib
import json
import os
import sys
from pathlib import Path

BENCH = Path(__file__).resolve().parents[1]
ROOT = BENCH.parent
DATA = BENCH / "data"
RAW = DATA / "raw"
REPO = DATA / "fb_repo"
CACHE = DATA / "cache"
OUTPUTS = BENCH / "outputs"
RESULTS = BENCH / "results"
CONFIG_PATH = BENCH / "configurations" / "financebench.json"

sys.path.insert(0, str(ROOT / "backend"))  # reuse AuditGraph's HydraDB/SelfGraph wiring
os.environ.setdefault("HF_HUB_DISABLE_XET", "1")
import app.core.config  # noqa: E402,F401  (points tiktoken at litellm's bundled cl100k_base so chunking is token-exact)


def load_config() -> dict:
    cfg = json.loads(CONFIG_PATH.read_text())
    # Environment overrides (documented in BENCHMARK_METHODOLOGY.md)
    if os.getenv("EVAL_TOP_K"):
        cfg["top_k"] = int(os.environ["EVAL_TOP_K"])
    if os.getenv("EVAL_ANSWER_MODEL"):
        cfg["answer_llm"]["model"] = os.environ["EVAL_ANSWER_MODEL"]
    if os.getenv("EVAL_JUDGE_MODEL"):
        cfg["judge_llm"]["model"] = os.environ["EVAL_JUDGE_MODEL"]
    return cfg


def sha(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()[:16]


def read_jsonl(path: Path) -> list[dict]:
    with open(path) as fh:
        return [json.loads(line) for line in fh if line.strip()]


def write_jsonl(path: Path, rows: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w") as fh:
        for row in rows:
            fh.write(json.dumps(row, ensure_ascii=False) + "\n")


def load_questions() -> list[dict]:
    """The 150 FinanceBench open-source evaluation cases, in dataset order."""
    path = REPO / "data" / "financebench_open_source.jsonl"
    if not path.exists():
        path = RAW / "financebench_merged.jsonl"
    rows = read_jsonl(path)
    for r in rows:
        if isinstance(r.get("evidence"), str):  # the HF export stores evidence as a Python repr
            import ast

            r["evidence"] = ast.literal_eval(r["evidence"])
    return rows


def load_doc_info() -> dict[str, dict]:
    return {r["doc_name"]: r for r in read_jsonl(REPO / "data" / "financebench_document_information.jsonl")}
