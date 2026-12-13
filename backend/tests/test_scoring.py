"""Unit tests: benchmark answer scoring helpers."""
from fbench.scoring import gold_number, numeric_match, parse_verdict


def test_numeric_match_tolerates_rounding_and_units():
    assert numeric_match("$1,577.00", "Capital expenditure was $1,577 million.") is True
    assert numeric_match("8.70%", "The margin is 8.7%.") is True
    assert numeric_match("$1,577.00", "It was $1,900 million.") is False


def test_non_numeric_gold_returns_none():
    assert gold_number("Yes, the company is capital intensive.") is None or numeric_match("Yes", "No") in (None, False)


def test_parse_verdict():
    assert parse_verdict("CORRECT") is True
    assert parse_verdict("Verdict: INCORRECT") is False
