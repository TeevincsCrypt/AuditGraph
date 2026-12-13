"""Answer scoring.

Primary metric (FinanceBench's own criterion is answer correctness judged against the gold answer, originally by
human reviewers): an LLM judge (a *different* model from the answer model) labels each answer CORRECT or
INCORRECT given the question, gold answer and gold justification. The same judge, prompt and settings score both
systems.

Deterministic cross-check: for questions whose gold answer is a single number, we also check whether the model
answer contains a number within 1% relative (or the gold's rounding precision) of the gold value. This is reported
separately so the judge can be audited.
"""

from __future__ import annotations

import re

NUM = re.compile(r"\(?-?\$?\s?\d[\d,]*\.?\d*\)?\s?%?")


def parse_numbers(text: str) -> list[tuple[float, int, bool]]:
    """(value, decimals, is_percent) for every number in text; (1,234) is negative."""
    out = []
    for m in NUM.finditer(text or ""):
        raw = m.group(0)
        neg = raw.strip().startswith("(") and raw.strip().endswith(")") or "-" in raw
        pct = raw.strip().endswith("%")
        digits = re.sub(r"[^\d.]", "", raw)
        if not digits or digits == ".":
            continue
        try:
            val = float(digits.rstrip("."))
        except ValueError:
            continue
        dec = len(digits.split(".")[1]) if "." in digits.rstrip(".") else 0
        out.append((-val if neg else val, dec, pct))
    return out


def gold_number(answer: str) -> tuple[float, int, bool] | None:
    """A gold answer counts as numeric when it is essentially one number (e.g. '$1577.00', '24.26', '65.4%')."""
    stripped = re.sub(r"[\s$%,()\-.0-9]|usd|million|billion|thousand|percent|x", "", answer.lower())
    nums = parse_numbers(answer)
    if len(nums) == 1 and len(stripped) <= 3:
        return nums[0]
    return None


def numeric_match(gold: str, answer: str) -> bool | None:
    g = gold_number(gold)
    if g is None:
        return None
    gval, gdec, _ = g
    tol = max(abs(gval) * 0.01, 0.5 * 10 ** (-gdec) if gdec else 0.5)
    for val, _, _ in parse_numbers(answer):
        if abs(abs(val) - abs(gval)) <= tol:
            return True
    return False


JUDGE_SYSTEM = (
    "You grade answers to financial-analysis questions against a gold answer. Reply with exactly one word: "
    "CORRECT or INCORRECT. An answer is CORRECT if its final conclusion and any key figures match the gold answer "
    "(allow small rounding differences, equivalent units such as $1.5 billion vs $1,500 million, and extra "
    "supporting detail). It is INCORRECT if a key figure or the conclusion differs, if it refuses or says the "
    "information is unavailable, or if it hedges between conflicting answers."
)


def judge_prompt(question: str, gold: str, justification: str, answer: str) -> str:
    return (
        f"QUESTION:\n{question}\n\nGOLD ANSWER:\n{gold}\n\nGOLD JUSTIFICATION:\n{justification or '(none)'}\n\n"
        f"MODEL ANSWER:\n{answer[:3000]}\n\nGrade (CORRECT or INCORRECT):"
    )


def parse_verdict(text: str) -> bool | None:
    t = re.sub(r"<think>.*?</think>", "", text or "", flags=re.S).strip().upper()
    if "INCORRECT" in t:
        return False
    if "CORRECT" in t:
        return True
    return None
