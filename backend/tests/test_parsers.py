"""Unit tests: upload validation and parsing (no network, no database)."""
import json

import pytest

from app.ingestion import parsers


def test_rejects_unsupported_extension():
    with pytest.raises(parsers.ValidationFailed):
        parsers.validate("payload.exe", b"MZ...")


def test_rejects_empty_file():
    with pytest.raises(parsers.ValidationFailed):
        parsers.validate("a.txt", b"")


def test_rejects_fake_pdf():
    with pytest.raises(parsers.ValidationFailed):
        parsers.validate("report.pdf", b"<html>not a pdf</html>")


def test_rejects_oversize(monkeypatch):
    import dataclasses

    monkeypatch.setattr(parsers, "settings", dataclasses.replace(parsers.settings, max_upload_mb=1))
    with pytest.raises(parsers.ValidationFailed):
        parsers.validate("big.txt", b"x" * (1024 * 1024 + 1))


def test_accepts_known_types():
    assert parsers.validate("a.TXT", b"hello") == "txt"
    assert parsers.validate("notes.md", b"# hi") == "txt"
    assert parsers.validate("a.csv", b"a,b\n1,2") == "csv"
    assert parsers.validate("a.pdf", b"%PDF-1.7 ...") == "pdf"


def test_safe_filename_strips_paths_and_specials():
    assert parsers.safe_filename("../../etc/passwd") == "passwd"
    assert parsers.safe_filename("C:\\x\\evil<script>.txt") == "evil_script_.txt"
    assert parsers.safe_filename("") == "upload"


def test_clean_removes_nul_and_surrogates():
    assert "\x00" not in parsers.clean("a\x00b")
    assert parsers.clean("line1\r\nline2") == "line1\nline2"


def test_parse_csv_lowercases_columns():
    p = parsers.parse("csv", b"Person,Company,Role\nAda,Acme,Director\n")
    assert p.records == [{"person": "Ada", "company": "Acme", "role": "Director"}]
    assert set(p.meta["columns"]) == {"person", "company", "role"}


def test_parse_json_records():
    p = parsers.parse("json", json.dumps({"records": [{"owner": "A", "company": "B", "percentage": 10}]}).encode())
    assert p.records[0]["owner"] == "A"


def test_parse_real_pdf():
    import fitz

    doc = fitz.open()
    doc.new_page().insert_text((72, 72), "Meridian Holdings PLC annual report")
    p = parsers.parse("pdf", doc.tobytes())
    assert "Meridian Holdings" in p.text and p.pages == 1
