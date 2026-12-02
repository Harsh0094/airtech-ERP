# Feature: Fast Quotation Builder (Product-driven quotations)

_Owner decisions updated 02 Dec 2026. Today's scope = Phases 1–4 below. Accessories are NOT in today's scope._

## Context
Existing Sales & Order module (FastAPI + PostgreSQL, React + TypeScript, PDF via Playwright).
Enquiry → quotation → approval → send → PO → SOR → delivery already works with 222 tests.
Do NOT break existing flows or tests. Extend the quotation module only.

## Goal
Cut quotation creation from 15–30 minutes to 3–5 minutes. The salesperson types 1–2 characters,
picks from a list with the keyboard, and model, description, price, terms and body fill in
automatically. Typing is needed only for quantity, remarks and small edits.

## Permissions (owner decision)
- **Products (and later accessories) are managed ONLY by Store Manager and Admin.**
  Sales can never add, edit or import products.
- Sales (and everyone who creates quotations) can only **search and pick** products in a quotation.
- **Terms master and payment/billing options: Admin only.**
- Existing approval, revision, send and status logic stays the same.

---

## Phase 1 — Product section
- Product master: category (Handset, Base Station, Amplifier, …), brand, model number, name,
  description, sale_price, rental_price, rental_period_unit (month), gst_rate, active.
  Reuse the existing `products` / `product_categories` tables from the real DB where they fit
  (idempotent migrations, add columns only, never drop data).
- Screens: list, search, add, edit, deactivate (no hard delete). Store Manager + Admin only.
- Excel import (validate, show errors per row, upsert by brand + model number) and export.
  Seed from `docs/Airtech_Product_Catalogue_Clean.xlsx` + a price sheet.
- Sales role: no Products menu; product write endpoints return 403.

## Phase 2 — Smart quotation entry
1. **Sale type** at the top: Outright Sale / Rental.
2. **Category** box (keyboard combobox): type "H" → Handset, "B" → Base Station,
   "A" → Amplifier → Enter.
3. **Product** box (keyboard combobox, filtered by category): type "K9" → all K9… models →
   arrow keys → Enter on "K90T".
4. On select the line fills automatically: brand, model number, description,
   unit price (sale_price for Outright Sale, rental_price for Rental), GST rate.
5. **Quantity is typed manually.** Price can be overridden on the quotation; the master price
   stays visible to managers.
6. Totals calculate automatically: subtotal, freight (sale), security deposit (rental),
   GST (CGST/SGST), grand total; rental = rate × quantity × months.
7. Free-text lines still allowed (for items not in the master).
- Search endpoint: case-insensitive search on brand / model / name, top 10, fast
  (simple ILIKE + index is enough for a few hundred products; pg_trgm optional later).

## Phase 3 — Terms engine
- Port from the old backend (`docs/reference/old_backend_reference`):
  `master_quotation_terms`, `quotation_term_options` (Payment / Billing) and
  `services/engines/quotation_terms_engine.py`. Reuse the existing tables and data.
- Clauses match by sale type (outright / rental / airtime / CAMC / NAMC) and optionally
  category/brand; no duplicates; ordered by section and sort order.
- Payment / Billing terms: dropdowns of presets, changeable per quotation.
- Terms fill automatically when the quotation is created / items change; editable per quotation.
- **Snapshot on save**: later changes to the master NEVER change an existing quotation.
- Admin-only master screens (add / edit / deactivate clauses and options).
- PDF shows a numbered Terms & Conditions list.
- Record quotation draft edits in the quotation history (finding F23).

## Phase 4 — Quotation body + Send via Outlook
- **Quotation body (letter text)** from a template provided by the owner, e.g.
  "Dear {contact}, Greetings from Airtech Solutions. This is with reference to
  {your discussion with <attendee> | our verbal discussion}, regarding your requirement
  for {requirement}…".
- New field **"Our attendee(s) / met with"** (users who attended the meeting/site visit).
  If filled, the body uses the "discussion with …" wording; if empty, the standard wording.
- **Send quotation** button opens a form pre-filled with:
  - To = enquiry client email (editable), CC (optional)
  - Subject = quotation subject
  - Body = email template (old `quotation_email_body.html` as base), editable
  - Attachment = quotation PDF
- On Send: the ERP generates an **.eml draft** (X-Unsent: 1) with the PDF attached, which
  opens in **Outlook as a draft** on the user's own PC; the user clicks Send in Outlook.
  The ERP records the quotation as Sent (existing send logic, channel = Email).
- Do NOT use the old server-side PowerShell Outlook script (only works when server = user PC).
- Owner decision: overrides PRD §3.2 "email out of scope" for drafts only — record as a DD.

---

## Later (not today)
- Accessory groups and options per product (Battery / Charger / Antenna…, default option,
  switchable), auto-added with the product.
- Header extras: customer contact reference, CC list on the quotation.
- Scope-of-work template per sale type ({{company_name}}, {{product_table}}), snapshot.
- New block-based PDF matching the company sample quotations; DRAFT watermark;
  PDF stored per revision; Indian number format.
- ~~Multi-part quotations (Part A / Part B) if needed.~~ Done in Phase 5 (DESIGN_DECISIONS.md DD-014).

## Tests (each phase)
Product permissions (Sales 403), Excel import validation, product search, auto-fill of sale vs
rental price, totals/GST for sale and rental, terms engine matching, snapshot immutability,
body wording with/without attendee, .eml contents (To, Subject, Body, PDF attachment).

## Done when (today)
A salesperson creates a complete quotation for 3 products using mostly the keyboard in under
5 minutes: category → product → quantity, prices and terms filled automatically, body
generated, and "Send" opens Outlook with the PDF attached.