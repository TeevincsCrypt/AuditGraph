"""Unit tests for the shared retrieval engine (app.engine.filings) and the ingestion helpers that feed it."""
from types import SimpleNamespace

from app.engine.filings import best_window, question_periods, rank_passages, select_filings
from app.ingestion.pipeline import doc_type_of, pick_issuer, scaled_amount

FILINGS = [
    {"id": "f24", "name": "acme_2024.txt", "doc_type": "10k", "fiscal_year": 2024},
    {"id": "f25", "name": "acme_2025.txt", "doc_type": "10k", "fiscal_year": 2025},
    {"id": "f25q", "name": "acme_q2_2025.txt", "doc_type": "10q", "fiscal_year": 2025, "quarter": 2},
]


def test_question_periods():
    years, quarter = question_periods("What was revenue in FY2024 versus 2023?")
    assert set(years) == {2023, 2024} and quarter is None


def test_select_filings_by_year_and_type():
    assert [f["id"] for f in select_filings(FILINGS, [2024], None, "revenue in 2024")] == ["f24"]
    # no type named -> prefer the annual report for that year
    assert [f["id"] for f in select_filings(FILINGS, [2025], None, "revenue in 2025")] == ["f25"]
    # an earlier year with no own filing falls through to the next later filing (which reports comparatives)
    assert [f["id"] for f in select_filings(FILINGS, [2023], None, "revenue in 2023")] == ["f24"]
    assert select_filings([], [2025], None, "x") == []


def test_rank_passages_prefers_matching_text():
    passages = [{"chunk_id": "a", "text": "The board met four times."},
                {"chunk_id": "b", "text": "The group sold Corvane Logistics for GBP 58 million."}]
    assert rank_passages("sale of Corvane Logistics", passages, 1)[0]["chunk_id"] == "b"


def test_best_window_finds_the_answering_lines():
    text = "\n".join(["Unrelated line about governance."] * 60 + ["Meridian sold Corvane Logistics to Bastion."])
    win = best_window("Who bought Corvane Logistics?", text, width=300)
    assert "Corvane" in win and len(win) <= 300
    assert best_window("x", "short", width=300) == "short"


def test_scaled_amount():
    assert scaled_amount(58, "sold for GBP 58 million in cash") == 58_000_000
    assert scaled_amount(2.4, "a loan of $2.4bn") == 2_400_000_000
    assert scaled_amount(58_000_000, "GBP 58 million") is None  # already full
    assert scaled_amount(7, "7 directors attended") is None  # no scale word


def test_doc_type_and_issuer():
    assert doc_type_of("meridian_annual_report_2025.txt", "") == "10k"
    assert doc_type_of("bastion_disclosure.txt", "") == "other"
    a, b = SimpleNamespace(name="Bastion Capital Partners", aliases=[]), SimpleNamespace(name="Meridian Holdings PLC", aliases=[])
    assert pick_issuer("MERIDIAN HOLDINGS PLC annual report. Bastion Capital Partners is a shareholder.", [a, b]) is b
    assert pick_issuer("nothing relevant", [a, b]) is None
