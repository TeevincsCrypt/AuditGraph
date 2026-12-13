"""Unit tests: mapping structured registers to typed graph facts."""
from app.ingestion.parsers import Parsed
from app.ingestion.pipeline import detect_structured, guess_event_time, latest_date, structured_batches


def test_detect_structured_kinds():
    assert detect_structured(Parsed("csv", "", meta={"columns": ["person", "company", "role"]})) == "officers"
    assert detect_structured(Parsed("csv", "", meta={"columns": ["from_account", "to_account", "amount"]})) == "transactions"
    assert detect_structured(Parsed("json", "", meta={"columns": ["owner", "company", "percentage"]})) == "ownership"
    assert detect_structured(Parsed("csv", "", meta={"columns": ["company", "jurisdiction"]})) == "registry"
    assert detect_structured(Parsed("csv", "", meta={"columns": ["foo"]})) is None


def test_officer_roles_map_to_relation_types():
    recs = [{"person": "Ada Lane", "company": "Acme Ltd", "role": "Chair", "appointed": "2020-01-01"},
            {"person": "Bo Chen", "company": "Acme Ltd", "role": "Chief Financial Officer", "appointed": "2021-01-01",
             "resigned": "2023-06-30"}]
    batches = structured_batches("officers", recs, ["header", "row1", "row2"])
    types = [[r["type"] for r in b[0]["relations"]] for b in batches]
    assert types == [["CHAIR_OF", "DIRECTOR_OF"], ["CFO_OF"]]
    ended = batches[1][1]
    assert ended and ended[0][2] == "2023-06-30" and ended[0][1]["status"] == "ended"


def test_majority_ownership_adds_subsidiary_and_beneficial_owner():
    recs = [{"owner": "Parent Co", "owner_type": "Company", "company": "Child SA", "percentage": "75", "effective_from": "2025-05-01"},
            {"owner": "Jane Roe", "owner_type": "Person", "company": "Child SA", "percentage": 20, "beneficial": True,
             "effective_from": "2019-01-01"}]
    batches = structured_batches("ownership", recs, [])
    # ordered by effective date
    assert batches[0][0]["relations"][0]["type"] == "BENEFICIAL_OWNER_OF"
    rels = batches[1][0]["relations"]
    assert [r["type"] for r in rels] == ["OWNS", "SUBSIDIARY_OF"]
    assert rels[0]["properties"]["percentage"] == 75.0 and rels[0]["event_time"] == "2025-05-01"


def test_transactions_get_stable_relation_ids():
    recs = [{"txn_id": "TX-1", "from_account": "A1", "to_account": "B2", "amount": "1,000", "currency": "USD", "date": "2025-01-02",
             "from_holder": "Acme Ltd"}]
    rels = structured_batches("transactions", recs, ["h", "r"])[0][0]["relations"]
    t = [r for r in rels if r["type"] == "TRANSFERRED_TO"][0]
    assert t["id"] == "relation:txn-tx-1" and t["properties"]["amount"] == 1000.0
    assert any(r["type"] == "HOLDS_ACCOUNT" for r in rels)


def test_guess_event_time():
    assert guess_event_time("ANNUAL REPORT FOR THE YEAR ENDED 31 DECEMBER 2024") == "2024-12-31"
    assert guess_event_time("INVESTOR DISCLOSURE STATEMENT — 2025\nbody") == "2025-12-31"
    assert guess_event_time("no dates here") is None


def test_latest_date_orders_sources():
    assert latest_date("csv", b"a,b\n2019-01-01,x\n2025-05-01,y") == "2025-05-01"
    assert latest_date("txt", b"FOR THE YEAR ENDED 30 June 2023") == "2023-06-30"
