# AuditGraph demo dataset — FICTIONAL

**Every company, person, account, address and transaction in this folder is invented for demonstration.**
Any resemblance to real entities is coincidental. Nothing here describes real misconduct. Risk indicators
produced from this data illustrate the product's analytics; they are not findings about anyone.

The public benchmark (FinanceBench) lives in `benchmarks/` and is completely separate from this data.

## Scenario (what an investigator should be able to uncover)

| # | Hidden pattern | Where the evidence sits |
|---|---|---|
| 1 | **Shared director** — Elena Marsh sits on the boards of Meridian Holdings PLC and Northstar Ventures LLC | Meridian AR 2024, Northstar filing 2025, officers_registry.csv |
| 2 | **Ownership change** — Corvane Logistics Ltd moved from Meridian Holdings PLC (2024) to Bastion Capital Partners (2025) | Meridian AR 2024 vs AR 2025, ownership_records.json |
| 3 | **Undisclosed related party** — Viktor Hale holds 22% of Meridian (via Greyline Nominees Ltd) *and* is the beneficial owner of Bastion Capital Partners, the buyer of Corvane | Meridian AR 2024, Bastion disclosure, ownership_records.json |
| 4 | **Conflicting disclosures** — Meridian's 2024 report states Greyline holds 22%; the 2025 report states 9% with no disposal disclosed | Meridian AR 2024 vs 2025 |
| 5 | **Auditor change** — Whitlock & Partners LLP replaced by Fenwick Audit LLP | Meridian AR 2024 vs 2025 |
| 6 | **Circular transactions** — funds leave Meridian Treasury Services and return through Ostrava Trading FZE, Halcyon Trade Finance and Greyline Nominees | transactions.csv |
| 7 | **Shared registered address** — Ostrava Trading FZE and Greyline Nominees Ltd share one address | company_registry.csv |
| 8 | **Multi-hop path** — Meridian → Elena Marsh → Northstar Ventures → Halcyon Trade Finance | several documents |

Files: four narrative filings (`.txt`), a registry and officers CSV, a transactions CSV, and an ownership JSON.
