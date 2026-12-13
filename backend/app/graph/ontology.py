"""AuditGraph financial ontology, expressed as a SelfGraph schema.

The schema guides SelfGraph's LLM extraction (types, aliases, synonyms) and lets
SelfGraph enforce cardinality: SUBSIDIARY_OF and REGISTERED_IN allow one current
parent / jurisdiction per company, so a later filing that names a new parent
*supersedes* the older fact (kept in history, readable with ``as_of``) instead of
silently overwriting it.
"""

from __future__ import annotations

ENTITY_TYPES: list[dict] = [
    {
        "name": "Company",
        "aliases": ["Organization", "Organisation", "Subsidiary", "Corporation", "Firm", "Entity"],
        "synonyms": ["company", "firm", "corporation", "subsidiary", "parent", "issuer", "group", "holding"],
        "properties": [
            {"name": "registration_number", "type": "string"},
            {"name": "status", "type": "string"},
        ],
    },
    {
        "name": "Person",
        "aliases": ["Individual", "Director", "Executive", "Officer", "BeneficialOwner", "Shareholder"],
        "synonyms": ["person", "individual", "director", "executive", "officer", "owner", "shareholder"],
    },
    {"name": "FinancialInstitution", "aliases": ["Bank"], "synonyms": ["bank", "lender", "institution"]},
    {"name": "BankAccount", "aliases": ["Account"], "synonyms": ["account", "bank account", "iban"]},
    {"name": "Filing", "aliases": ["FinancialFiling", "Report", "AnnualReport", "Document"], "synonyms": ["filing", "report", "10-k", "annual report"]},
    {"name": "RiskDisclosure", "aliases": ["Risk", "RiskFactor"], "synonyms": ["risk", "risk factor", "exposure"]},
    {"name": "Jurisdiction", "aliases": ["Country", "Location"], "synonyms": ["jurisdiction", "country", "domicile"]},
    {"name": "Address", "synonyms": ["address", "registered office"]},
    {"name": "CorporateEvent", "aliases": ["Event", "Transaction"], "synonyms": ["event", "acquisition", "disposal", "merger"]},
]

RELATION_TYPES: list[dict] = [
    {"type": "OWNS", "aliases": ["HOLDS_STAKE_IN", "SHAREHOLDER_OF", "ACQUIRED"],
     "from": {"types": ["Company", "Person"]}, "to": {"types": ["Company"]},
     "properties": [{"name": "percentage", "type": "float"}]},
    {"type": "SUBSIDIARY_OF", "aliases": ["CONTROLLED_BY", "PART_OF"],
     "from": {"types": ["Company"], "max_count": 1}, "to": {"types": ["Company"]}},
    {"type": "DIRECTOR_OF", "aliases": ["DIRECTS", "BOARD_MEMBER_OF", "SITS_ON_BOARD_OF"],
     "from": {"types": ["Person"]}, "to": {"types": ["Company"]}},
    {"type": "OFFICER_OF", "aliases": ["EXECUTIVE_OF", "CEO_OF", "CFO_OF", "WORKS_AT", "EMPLOYED_BY"],
     "from": {"types": ["Person"]}, "to": {"types": ["Company"]},
     "properties": [{"name": "title", "type": "string"}]},
    {"type": "BENEFICIAL_OWNER_OF", "aliases": ["ULTIMATELY_OWNS", "CONTROLS"],
     "from": {"types": ["Person"]}, "to": {"types": ["Company"]}},
    {"type": "REGISTERED_IN", "aliases": ["INCORPORATED_IN", "DOMICILED_IN"],
     "from": {"types": ["Company"], "max_count": 1}, "to": {"types": ["Jurisdiction"]}},
    {"type": "REGISTERED_AT", "aliases": ["LOCATED_AT", "HAS_ADDRESS"],
     "from": {"types": ["Company", "Person"]}, "to": {"types": ["Address"]}},
    {"type": "HOLDS_ACCOUNT", "aliases": ["HAS_ACCOUNT"], "from": {"types": ["Company", "Person"]}, "to": {"types": ["BankAccount"]}},
    {"type": "ACCOUNT_AT", "aliases": ["BANKS_WITH"], "from": {"types": ["BankAccount", "Company"]}, "to": {"types": ["FinancialInstitution"]}},
    {"type": "TRANSFERRED_TO", "aliases": ["PAID", "SENT_FUNDS_TO", "TRANSFERS_TO"],
     "from": {"types": ["BankAccount", "Company", "Person"]}, "to": {"types": ["BankAccount", "Company", "Person"]},
     "properties": [{"name": "amount", "type": "float"}, {"name": "currency", "type": "string"}, {"name": "reference", "type": "string"}]},
    {"type": "RELATED_PARTY_OF", "aliases": ["RELATED_PARTY", "ASSOCIATED_WITH", "CONNECTED_TO"],
     "from": {"types": ["Company", "Person"]}, "to": {"types": ["Company", "Person"]}},
    {"type": "AUDITED_BY", "from": {"types": ["Company"], "max_count": 1}, "to": {"types": ["Company"]}},
    {"type": "LENDS_TO", "aliases": ["PROVIDES_LOAN_TO", "GUARANTEES"],
     "from": {"types": ["Company", "FinancialInstitution", "Person"]}, "to": {"types": ["Company", "Person"]},
     "properties": [{"name": "amount", "type": "float"}]},
    {"type": "FILED", "aliases": ["PUBLISHED", "SUBMITTED"], "from": {"types": ["Company"]}, "to": {"types": ["Filing"]}},
    {"type": "DISCLOSES", "aliases": ["REPORTS_RISK", "DISCLOSED_RISK"],
     "from": {"types": ["Company", "Filing"]}, "to": {"types": ["RiskDisclosure"]}},
    {"type": "PARTY_TO", "aliases": ["INVOLVED_IN"], "from": {"types": ["Company", "Person"]}, "to": {"types": ["CorporateEvent"]}},
]

SCHEMA: dict = {"entities": ENTITY_TYPES, "relations": RELATION_TYPES}

EXTRACTION_INSTRUCTIONS: dict = {
    "entities": (
        "This is a corporate / financial document. Extract companies (use their full legal name, e.g. 'Meridian "
        "Holdings PLC'), people (directors, officers, shareholders, beneficial owners), banks, bank accounts "
        "(use the account identifier as the name), jurisdictions, filings, risk disclosures and corporate events. "
        "Do not invent entities that the text does not name."
    ),
    "relations": (
        "Extract only relationships the text states. Use OWNS for shareholdings (put the stake in the percentage "
        "property), SUBSIDIARY_OF from a subsidiary to its parent, DIRECTOR_OF for board seats, OFFICER_OF for "
        "executive roles (title property), BENEFICIAL_OWNER_OF for ultimate/beneficial ownership, REGISTERED_IN for "
        "the jurisdiction of incorporation, TRANSFERRED_TO for payments between accounts or parties (amount and "
        "currency properties), RELATED_PARTY_OF for disclosed related-party relationships, AUDITED_BY for auditors, "
        "LENDS_TO for loans or guarantees. When a filing says a relationship ended or changed, extract the new "
        "relationship only. Never infer relationships that are not written."
    ),
}

# Relation types an investigator can treat as "corporate control / connection" edges.
CONTROL_TYPES = ["OWNS", "SUBSIDIARY_OF", "BENEFICIAL_OWNER_OF", "DIRECTOR_OF", "OFFICER_OF", "RELATED_PARTY_OF"]
