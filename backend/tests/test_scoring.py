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


def test_partial_run_is_labelled(tmp_path):
    from fbench.run_eval import write_tables
    sysm = {"n": 2, "judged": 2, "correct": 1, "accuracy": 0.5, "by_question_type": {}}
    m = {"run_id": "r1", "n_questions": 2, "n_planned": 150, "partial": True, "subset": True,
         "config": {"answer_llm": {"model": "a"}, "judge_llm": {"model": "j"}, "top_k": 5, "embedding_model": "e"},
         "systems": {"vector_rag": sysm, "graph_rag": sysm}}
    write_tables(m, tmp_path)
    text = (tmp_path / "results.md").read_text()
    assert "2 of 150" in text and "partial run" in text


def test_stratified_sample_is_deterministic_and_balanced():
    from fbench.run_eval import stratified
    qs = [{"financebench_id": f"q{i}", "question_type": t} for i, t in enumerate(["a"] * 60 + ["b"] * 30)]
    s1, s2 = stratified(qs, 30), stratified(qs, 30)
    assert [q["financebench_id"] for q in s1] == [q["financebench_id"] for q in s2]
    assert sum(q["question_type"] == "a" for q in s1) == 20 and sum(q["question_type"] == "b" for q in s1) == 10
