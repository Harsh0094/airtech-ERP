# Owner feedback B1–B8 before 7g (DD-016)

The owner asked for these changes before 7g, which builds on the new fields. Rules: `docs/DESIGN_DECISIONS.md` DD-016.

## Status (2026-12-03)

| Step | Scope | State |
|---|---|---|
| 0 | LAN access (Vite proxy, CORS regex) | **Done** `5252df9` |
| 1 | DD-016 and this plan | **Done** `460b4b3` |
| 2 | Migration `024_boss_feedback.sql` (add-only) | **Done**, applied by the owner on 2026-12-03 |
| 3 | B1 customer block, B2 phones and email, B3 enquiry number | **Done** `6f27217`, waiting for the owner's check |
| 4 | B4 subject templates, B5 validity 1–120 | **Done** `e4dc297`, waiting for the owner's check |
| 5 | B7 part types and Accessories terms flag, 26 parts | **Done** `51aba6e`, waiting for the owner's check |
| 6 | B6 accessory checkboxes | **Done** `3f56254`, waiting for the owner's check |
| 7 | B8 separate PDF per part on send | **Done**, waiting for the owner's check |
| 8 | Postman regenerated, status updated | **Done**. Stopped here, 7g not started |

## Decisions taken with the owner (2026-12-03)
- **B1:** the old "Company name" merges into the existing Site name field. Legacy rows keep printing `company_name` after "M/s.".
- **B7:** Accessories (Outright) has its own T&C flag. The part limit is 26 (A–Z).
- **B3:** quotation numbers are not changed now.
- **B6:** a ticked extra defaults to *Charged separately* (DD-015).
- **B4:** the seeds are complete subjects, with no "…".

## Delivery
- Commit per step on `sales-order-module`.
- Migration 024 is the only schema change. The owner backs up and runs `python scripts/migrate.py`.
- Never read `.env`.
- Each step passes `pytest -m "not e2e"`, `npm run build`, `npm test` and `npm run lint`.
- Stop after step 8. 7g starts only on the owner's go.
