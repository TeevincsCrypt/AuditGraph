"""File validation and text / record extraction for PDF, TXT, CSV and JSON uploads."""

from __future__ import annotations

import csv
import io
import json
import re
from dataclasses import dataclass, field

from app.core.config import settings

ALLOWED = {".pdf": "pdf", ".txt": "txt", ".csv": "csv", ".json": "json", ".md": "txt"}
_BAD = re.compile(r"[\x00\ud800-\udfff]")


class ValidationFailed(ValueError):
    pass


@dataclass
class Parsed:
    kind: str
    text: str
    records: list[dict] = field(default_factory=list)
    pages: int = 0
    meta: dict = field(default_factory=dict)


def safe_filename(name: str) -> str:
    base = re.sub(r"[^A-Za-z0-9._ -]+", "_", (name or "upload").split("/")[-1].split("\\")[-1]).strip()
    return base[:120] or "upload"


def validate(filename: str, data: bytes) -> str:
    ext = "." + filename.rsplit(".", 1)[-1].lower() if "." in filename else ""
    if ext not in ALLOWED:
        raise ValidationFailed(f"Unsupported file type '{ext or 'none'}'. Upload PDF, TXT, CSV or JSON.")
    if not data:
        raise ValidationFailed("The file is empty.")
    if len(data) > settings.max_upload_mb * 1024 * 1024:
        raise ValidationFailed(f"File exceeds the {settings.max_upload_mb} MB limit.")
    kind = ALLOWED[ext]
    if kind == "pdf" and not data.startswith(b"%PDF"):
        raise ValidationFailed("File has a .pdf extension but is not a PDF.")
    return kind


def clean(text: str) -> str:
    return _BAD.sub(" ", text).replace("\r\n", "\n").replace("\r", "\n").lstrip("﻿")


def parse(kind: str, data: bytes) -> Parsed:
    if kind == "pdf":
        import fitz  # PyMuPDF

        with fitz.open(stream=data, filetype="pdf") as doc:
            pages = [clean(p.get_text("text")) for p in doc]
        text = "\n\n".join(pages).strip()
        if not text:
            raise ValidationFailed("No extractable text in this PDF (scanned PDFs need OCR, which is not enabled).")
        return Parsed("pdf", text, pages=len(pages))
    try:
        raw = data.decode("utf-8-sig")
    except UnicodeDecodeError:
        raw = data.decode("latin-1")
    raw = clean(raw)
    if kind == "txt":
        if not raw.strip():
            raise ValidationFailed("The text file is empty.")
        return Parsed("txt", raw)
    if kind == "csv":
        rows = list(csv.DictReader(io.StringIO(raw)))
        if not rows:
            raise ValidationFailed("The CSV has no data rows.")
        rows = [{(k or "").strip().lower(): (v or "").strip() for k, v in r.items()} for r in rows]
        return Parsed("csv", raw, records=rows, meta={"columns": list(rows[0].keys())})
    if kind == "json":
        try:
            obj = json.loads(raw)
        except json.JSONDecodeError as exc:
            raise ValidationFailed(f"Invalid JSON: {exc.msg} (line {exc.lineno})") from exc
        records = obj.get("records") if isinstance(obj, dict) else obj
        if isinstance(records, list) and all(isinstance(r, dict) for r in records):
            recs = [{str(k).lower(): v for k, v in r.items()} for r in records]
            return Parsed("json", raw, records=recs, meta={"columns": sorted({k for r in recs for k in r})})
        return Parsed("json", json.dumps(obj, indent=1)[:200000])
    raise ValidationFailed(f"Unsupported kind {kind}")
