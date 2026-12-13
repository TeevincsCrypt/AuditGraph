"""Unit tests: rule-based risk indicators on hand-built graph snapshots (pure functions)."""
from app.analytics import risk


def E(i, t, n):
    return {"id": i, "type": t, "name": n}


def R(i, t, a, b, **props):
    return {"id": i, "type": t, "from": a, "to": b, "properties": props, "event_time": props.get("date"), "invalidated_at": None}


ENTS = {e["id"]: e for e in [E("p1", "Person", "Ada"), E("c1", "Company", "Acme"), E("c2", "Company", "Beta"),
                              E("a1", "BankAccount", "A1"), E("a2", "BankAccount", "A2"), E("a3", "BankAccount", "A3")]}


def test_shared_director():
    rels = [R("r1", "DIRECTOR_OF", "p1", "c1"), R("r2", "CHAIR_OF", "p1", "c2")]
    out = risk.shared_directors(ENTS, rels)
    assert len(out) == 1 and set(out[0]["entities"]) == {"p1", "c1", "c2"}


def test_ended_role_is_not_shared():
    rels = [R("r1", "DIRECTOR_OF", "p1", "c1"), R("r2", "DIRECTOR_OF", "p1", "c2", status="ended")]
    assert risk.shared_directors(ENTS, rels) == []


def test_circular_transactions_high_when_chronological_and_retained():
    rels = [R("t1", "TRANSFERRED_TO", "a1", "a2", amount=100, date="2025-01-01"),
            R("t2", "TRANSFERRED_TO", "a2", "a3", amount=95, date="2025-01-02"),
            R("t3", "TRANSFERRED_TO", "a3", "a1", amount=90, date="2025-01-03")]
    out = risk.circular_transactions(ENTS, rels)
    assert len(out) == 1 and out[0]["severity"] == "high" and out[0]["detail"]["retained_ratio"] == 0.9


def test_no_cycle_no_indicator():
    rels = [R("t1", "TRANSFERRED_TO", "a1", "a2", amount=100), R("t2", "TRANSFERRED_TO", "a2", "a3", amount=100)]
    assert risk.circular_transactions(ENTS, rels) == []


def test_ownership_concentration_flags_person_over_25pct():
    rels = [R("o1", "OWNS", "p1", "c1", percentage=40)]
    out = risk.ownership_concentration(ENTS, rels)
    assert out and out[0]["category"] == "ownership_concentration"


def test_shared_address():
    ents = {**ENTS, "ad": E("ad", "Address", "1 Main St")}
    rels = [R("x1", "REGISTERED_AT", "c1", "ad"), R("x2", "REGISTERED_AT", "c2", "ad")]
    assert len(risk.shared_addresses(ents, rels)) == 1
