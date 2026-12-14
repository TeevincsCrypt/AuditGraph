"""Runtime settings, read from environment variables (never hard-coded secrets)."""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]


def _tiktoken_cache() -> None:
    """litellm ships the cl100k_base encoding; point tiktoken at it so token counts work offline."""
    if os.getenv("TIKTOKEN_CACHE_DIR"):
        return
    try:
        import importlib.util

        spec = importlib.util.find_spec("litellm")
        if spec and spec.origin:
            cache = Path(spec.origin).parent / "litellm_core_utils" / "tokenizers"
            if cache.is_dir():
                os.environ["TIKTOKEN_CACHE_DIR"] = str(cache)
    except Exception:  # noqa: BLE001 - optional optimisation only
        pass


_tiktoken_cache()


def _read_token() -> str | None:
    token = os.getenv("HYDRADB_TOKEN")
    if token:
        return token.strip()
    path = Path(os.getenv("HYDRADB_TOKEN_FILE", ROOT / ".hydradb" / "auth-token"))
    return path.read_text().strip() if path.exists() else None


@dataclass(frozen=True)
class Settings:
    graph_store: str = os.getenv("AUDITGRAPH_STORE", "hydradb")  # hydradb (default) | sqlite (unit tests only)
    hydradb_uri: str = os.getenv("HYDRADB_URI", "bolt://127.0.0.1:7687")
    hydradb_token: str | None = field(default_factory=_read_token, repr=False)
    namespace: str = os.getenv("AUDITGRAPH_NAMESPACE", "auditgraph-demo")
    llm_provider: str = os.getenv("LLM_PROVIDER", "groq")
    # Answer / investigator model and extraction model (Groq-hosted).
    llm_model: str = os.getenv("LLM_MODEL", "openai/gpt-oss-120b")
    extraction_model: str = os.getenv("EXTRACTION_MODEL", "openai/gpt-oss-120b")
    groq_api_key: str = field(default=os.getenv("GROQ_API_KEY", ""), repr=False)
    groq_base_url: str = os.getenv("GROQ_BASE_URL", "https://api.groq.com/openai/v1")
    max_upload_mb: int = int(os.getenv("MAX_UPLOAD_MB", "15"))
    api_key: str | None = field(default=os.getenv("AUDITGRAPH_API_KEY") or None, repr=False)  # optional key for write endpoints
    cors_origins: tuple[str, ...] = tuple(
        o.strip() for o in os.getenv("CORS_ORIGINS", "http://localhost:3000").split(",") if o.strip()
    )
    # Hosted-beta limits for private user workspaces (they share one LLM quota). The demo workspace is read-only.
    max_workspace_docs: int = int(os.getenv("MAX_WORKSPACE_DOCS", "20"))
    max_workspace_investigations: int = int(os.getenv("MAX_WORKSPACE_INVESTIGATIONS", "50"))
    max_extract_chars: int = int(os.getenv("MAX_EXTRACT_CHARS", "80000"))  # per narrative document sent to LLM extraction
    workspaces_per_ip_per_day: int = int(os.getenv("WORKSPACES_PER_IP_PER_DAY", "5"))
    data_dir: Path = Path(os.getenv("AUDITGRAPH_DATA_DIR", ROOT / "backend" / "data"))


settings = Settings()
