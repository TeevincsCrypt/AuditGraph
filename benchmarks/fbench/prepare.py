"""Deterministic, cached preprocessing shared by BOTH systems.

1. Load the 150 FinanceBench open-source questions (the test set).
2. Extract text from exactly the 84 source PDFs those questions reference (PyMuPDF, page by page).
3. Chunk each document with SelfGraph's own chunker (512 tokens, 64 overlap) -> the identical chunks are
   indexed by the vector baseline AND stored in HydraDB by SelfGraph for the graph system.
4. Tag each chunk with its page range and the financial statement(s) printed on those pages.
5. Embed every chunk with BAAI/bge-small-en-v1.5 (both systems use these vectors).

Outputs (cache, safe to delete; rebuilt by `make eval-prepare`):
  data/cache/docs.jsonl, data/cache/chunks.jsonl, data/cache/embeddings.npy, data/cache/manifest.json
"""

from __future__ import annotations

import json
import re
import time

import numpy as np

from fbench.common import CACHE, REPO, load_config, load_questions, read_jsonl, sha, write_jsonl

# Financial-statement page detectors (deterministic). Matched against the first ~600 chars of a page,
# where statement titles are printed.
SECTION_PATTERNS: dict[str, re.Pattern] = {
    "cash_flow_statement": re.compile(r"statements?\s+of\s+(consolidated\s+)?cash\s+flows?", re.I),
    "balance_sheet": re.compile(r"balance\s+sheets?|statements?\s+of\s+(consolidated\s+)?financial\s+(position|condition)", re.I),
    "income_statement": re.compile(
        r"statements?\s+of\s+(consolidated\s+)?(income|operations|earnings)|income\s+statements?|statements?\s+of\s+comprehensive\s+income",
        re.I,
    ),
    "equity_statement": re.compile(r"statements?\s+of\s+(changes\s+in\s+)?(share|stock)holders['’]?\s+equity", re.I),
    "segment_note": re.compile(r"segment\s+information|business\s+segments?|segment\s+results", re.I),
    "risk_factors": re.compile(r"item\s+1a\.?\s+risk\s+factors", re.I),
    "mdna": re.compile(r"management['’]s\s+discussion\s+and\s+analysis", re.I),
}


def page_sections(text: str) -> list[str]:
    head = re.sub(r"\s+", " ", text[:700])
    return [name for name, pat in SECTION_PATTERNS.items() if pat.search(head)]


_BAD = re.compile(r"[\x00\ud800-\udfff]")


def clean(text: str) -> str:
    """Drop NUL / unpaired surrogates (rejected by SelfGraph) and normalise line endings, identically for both systems."""
    return _BAD.sub(" ", text).replace("\r\n", "\n").replace("\r", "\n").lstrip("\ufeff")


def extract_pdf(path) -> list[str]:
    import fitz  # PyMuPDF

    with fitz.open(path) as doc:
        return [clean(page.get_text("text")) for page in doc]


def build_docs(questions: list[dict]) -> list[dict]:
    names = sorted({q["doc_name"] for q in questions})
    docs = []
    for name in names:
        pages = extract_pdf(REPO / "pdfs" / f"{name}.pdf")
        # Document text = pages joined by a blank line; remember each page's offsets.
        offsets, parts, pos = [], [], 0
        for p in pages:
            parts.append(p)
            offsets.append([pos, pos + len(p)])
            pos += len(p) + 2
        docs.append({"doc_name": name, "text": "\n\n".join(parts), "page_offsets": offsets,
                     "page_sections": [page_sections(p) for p in pages]})
    return docs


def chunk_docs(docs: list[dict], cfg: dict) -> list[dict]:
    from selfgraph.extraction.chunking import chunk_text

    c = cfg["chunking"]
    chunks = []
    for d in docs:
        text = d["text"].replace("\r\n", "\n").replace("\r", "\n")  # SelfGraph normalises line endings the same way
        for ch in chunk_text(text, max_tokens=c["max_tokens"], overlap_tokens=c["overlap_tokens"]):
            pages = [i for i, (s, e) in enumerate(d["page_offsets"]) if s < ch.end_offset and e > ch.start_offset]
            sections = sorted({s for p in pages for s in d["page_sections"][p]})
            chunks.append({
                "chunk_id": f"{d['doc_name']}#{ch.index}",
                "doc_name": d["doc_name"],
                "index": ch.index,
                "pages": pages,
                "sections": sections,
                "text": ch.text,
            })
    return chunks


def embed(texts: list[str], model_name: str) -> np.ndarray:
    from fastembed import TextEmbedding

    model = TextEmbedding(model_name, cache_dir=str(CACHE / "models"))
    vecs = np.array(list(model.embed(texts, batch_size=32)), dtype=np.float32)
    vecs /= np.linalg.norm(vecs, axis=1, keepdims=True) + 1e-12
    return vecs


def main() -> dict:
    cfg = load_config()
    CACHE.mkdir(parents=True, exist_ok=True)
    questions = load_questions()
    t0 = time.time()
    manifest_path = CACHE / "manifest.json"
    docs_path, chunks_path, emb_path = CACHE / "docs.jsonl", CACHE / "chunks.jsonl", CACHE / "embeddings.npy"
    key = sha(json.dumps([cfg["chunking"], cfg["embedding_model"], sorted({q["doc_name"] for q in questions})]))
    if manifest_path.exists() and json.loads(manifest_path.read_text()).get("key") == key and emb_path.exists():
        print(f"[prepare] cache hit ({manifest_path}) — reusing extracted text, chunks and embeddings")
        return json.loads(manifest_path.read_text())

    docs = build_docs(questions)
    write_jsonl(docs_path, docs)
    print(f"[prepare] extracted {len(docs)} PDFs, {sum(len(d['page_offsets']) for d in docs)} pages in {time.time()-t0:.0f}s")
    chunks = chunk_docs(docs, cfg)
    write_jsonl(chunks_path, chunks)
    print(f"[prepare] {len(chunks)} chunks; embedding with {cfg['embedding_model']} ...")
    t1 = time.time()
    vecs = embed([c["text"] for c in chunks], cfg["embedding_model"])
    np.save(emb_path, vecs)
    manifest = {"key": key, "docs": len(docs), "chunks": len(chunks), "dim": int(vecs.shape[1]),
                "embedding_seconds": round(time.time() - t1, 1), "prepared_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}
    manifest_path.write_text(json.dumps(manifest, indent=2))
    print(f"[prepare] done: {manifest}")
    return manifest


def load_prepared() -> tuple[list[dict], np.ndarray, dict[str, dict]]:
    chunks = read_jsonl(CACHE / "chunks.jsonl")
    vecs = np.load(CACHE / "embeddings.npy")
    docs = {d["doc_name"]: d for d in read_jsonl(CACHE / "docs.jsonl")}
    return chunks, vecs, docs


if __name__ == "__main__":
    main()
