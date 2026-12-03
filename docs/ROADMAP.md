# Airtech ERP – Status & Roadmap

_Last updated: 01 Dec 2026, after the first full click-through test of the frontend._

Source of truth for requirements: `docs/PRD_Sales_Order_Management.md`, `docs/BRD_Sales_Order_Management.md`.
Related: `docs/GAP_ANALYSIS.md`, `docs/DESIGN_DECISIONS.md`, `docs/OLD_VS_NEW.md`.

---

## 1. What is already done

### Backend (FastAPI + PostgreSQL, `backend/`)
- Full core flow works end to end against the **real database**:
  Enquiry → Assign → Follow-up → Quotation → Approval → Sent → Customer Won → PO/WO → SOR → Store review → Partial/Final delivery.
- Role-based access: Sales, Sales Manager, Admin, SDE, Store Team (Sales sees only own/assigned enquiries).
- Quotation approval enforced (cannot send before approval). Partial SOR approval blocked. Over-delivery blocked.
- Automatic enquiry status changes (DD-001, DD-002), incl. re-SOR after rejection.
- Enquiry status history table (who, when, why, source) + Won date.
- Audit trail for SOR, deliveries, PO amendments, activities.
- Real DB aligned with code (migrations 013, 014). Enquiry type/category validated against real business values.
- Tests: unit tests + one end-to-end test on a temporary PostgreSQL. Postman "Demo: Enquiry to Delivery" (55 checks, all green).
- Quotation PDF with Airtech letterhead, CGST/SGST split, scope-of-work page, signatures.

### Frontend (React + Vite + TypeScript, `frontend/`)
- Login, role-based sidebar, enquiries list/detail, assign, follow-ups, quotation create/approve/send/won,
  PO/WO registration, SOR creation, Store SOR review queue, deliveries.

### Documents
- PRD/BRD (Markdown), BUILD_PLAN, GAP_ANALYSIS, DESIGN_DECISIONS (DD-001, DD-002), OLD_VS_NEW.
- Clean product catalogue Excel (60 models, 718 products, compatibility table) – not yet imported.

---

## 2. Findings from the click-through test (01 Dec 2026)

Test scenario: Sunrise Logistics, 20 × Kenwood TK-3501 E, quotation QT-202612-C56063 (₹1,72,280), PO SLPL/PO/2026/0417, SOR-2026-000002.

### What worked well
- Sales sees only their own enquiries. Manager/Admin see all. Sidebar changes per role.
- Quotation totals exactly right (subtotal, freight, taxable, GST 18%, total).
- Approval gate works ("cannot be sent until approved"); Mark sent disabled until approved.
- Status history shows the whole story automatically: New → Quotation in Progress → Quotation Sent → Customer Confirmed → PO Sent → Order Requested.
- Helpful next-step messages ("Register the PO/WO from the enquiry page").
- Items copied from quotation into SOR automatically.

### Bugs / gaps found (to fix)
| # | Area | Problem | Fix |
|---|---|---|---|
| F1 | Enquiry form | No customer (billing) address field, only site address | Add address field **Fixed in Batch 2.** |
| F2 | History (Sales & Store logins) | Shows "User 4df964b1" instead of person's name | Backend returns actor **name** in all history/audit responses **Fixed in Batch 2.** |
| F3 | Error messages | Technical text e.g. `422 ends_at must be later than starts_at`; no form-side validation | Friendly messages + validate in the form before submit **Fixed in Batch 2.** |
| F4 | Follow-up outcome | Free text | Admin-configurable outcome list with suggested next-date rule (PRD §7) **Fixed in Batch 2.** |
| F5 | Next follow-up | Never set: not after completing a follow-up, not after sending a quotation. "Next follow-up" always "—" | Completing a follow-up must create the next follow-up and update the enquiry; sending a quotation must schedule a follow-up (PRD §7, §10.5) **Fixed in Batch 2.** |
| F6 | Quotation approval | Same user can submit and approve their own quotation | Approver must differ from submitter **Fixed in Batch 2.** |
| F7 | Quotation status badge | Still "Pending Approval" after approval | Show "Approved – ready to send" **Fixed in Batch 2.** |
| F8 | Customer response | Only "Customer won" | Add Negotiation, Revision requested, Lost (PRD §10.5) **Fixed in Batch 2.** |
| F9 | Mark sent | Notes typed in the send dialog are not shown anywhere | Show in history **Fixed in Batch 2.** |
| F10 | PO/WO | Cannot attach the PO file | File upload with type check + SHA-256 (port from old backend) |
| F11 | SOR form | No delivery date, delivery address, payment terms | Add fields (old `sales_order_requests` had them) **Fixed in Batch 2.** |
| F12 | SOR value | SOR shows ₹1,45,000 (items only) while PO is ₹1,72,280 (incl. freight + GST) | Show both basic and total, or label clearly; warn if PO amount ≠ quotation total **Fixed in Batch 2.** |
| F13 | Notes | Line breaks lost (SOR notes shown as one line) | Preserve line breaks **Fixed in Batch 2.** |
| F14 | Date/time pickers | Default to "now"; easy to save the wrong date | Better default (e.g. next working day 11:00) and clear picker **Fixed in Batch 2.** |
| F15 | Quotation PDF | Terms run together in one paragraph; 1,30,000 shown as 130,000; no DRAFT watermark | Numbered terms, Indian format, watermark until approved |
| F16 | Layout | Text appears small at 100% zoom | Increase base font size **Fixed in Batch 2.** |
| F17 | Customer response (Greenfield Hospital test) | The dialog opens with "Won" pre-selected, so a hasty click records the wrong outcome | No outcome pre-selected; choosing one is required **Fixed in Batch 2b.** |
| F18 | Quotation summary | "Follow-up on" keeps the date set when the quotation was first sent, even after negotiation replaced that follow-up | Show the next scheduled follow-up for this quotation; hide the row when none **Fixed in Batch 2b.** |
| F19 | Quotation edit | No way to edit a Draft quotation, including the revision created by "Revision requested" | Edit page (same form as create, pre-filled) for Draft + latest revision, using PATCH /quotations/{id}; Edit button on Draft quotations **Fixed in Batch 2b.** |
| F20 | SOR rejection | Rejection category is free text (hint "e.g. Pricing, Stock, Specification"), so reports cannot count rejections by reason | Admin-configurable list of rejection categories **Deferred to configuration batch.** |
| F21 | SOR header | "Submitted by" shows "Unknown user" after Store review or a delivery | Action responses carry the backend names (created_by_name, actor_name) **Fixed in Batch 2b.** |
| F22 | Record delivery | Quantities and remarks stay in the form after a successful save | Clear the form after each save **Fixed in Batch 2b.** |

---

## 3. What to do next (in order)

Each batch = **new Claude chat, Plan mode**. Commit + push after each batch.

### Batch 1 – Security & correctness (from OLD_VS_NEW)
```
Batch 1 from docs/OLD_VS_NEW.md, fixes only, no new features:
1. Fix PBKDF2 verification so users created by the old backend can log in. Add a test with a hash produced by the old hash_password from docs/reference/old_backend_reference.
2. POST /quotations/{id}/approval must call _assert_quote_access.
3. Under Negotiation -> Sent is allowed only if nothing commercial changed; any change must go through a revision that needs approval. Record as DD-003.
4. SOR creation must use the quotation linked to the PO/WO.
5. Restrict "Order / Store" and "Store Team" to SORs, orders, deliveries and the enquiry/quotation linked to those SORs; Accounts read-only. Record as DD-004.
6. New migration adding a CHECK on enquiry status (NOT VALID, idempotent, no semicolons in comments).
Run all tests and update the e2e test where needed.
```

### Batch 2 – Click-test fixes (F1–F16 except F10, F15) – done 2026-12-01 (DD-006 to DD-009)
```
Fix findings F1-F9, F11-F14 and F16 from docs/ROADMAP.md section 2. Backend and frontend. Record any new rule in DESIGN_DECISIONS.md (F5 follow-up scheduling, F6 approver must differ from submitter, F8 customer outcomes). Add tests for each backend change and update the e2e test and Postman demo. Show me the plan first.
```

### Batch 3 – Quotation terms & PDF (port from old backend) – includes F15
```
Batch 3 from docs/OLD_VS_NEW.md sections 3 and 4 (quotation PDF + terms):
1. Port master_quotation_terms, quotation_term_options (Payment/Billing) and terms_templates from docs/reference/old_backend_reference, reusing the existing tables with idempotent migrations. Admin-only edits (not SDE), archive/deactivate instead of hard delete. Record as DD-005.
2. Snapshot the terms on each quotation (as the old quotation_terms_engine did) and copy snapshots to revisions.
3. Pass payment/billing/delivery terms and the snapshots through the PDF adapter so the PDF shows a numbered Terms & Conditions list.
4. Rental quotations: standard scope of work + damage-charges table filtered by equipment, as in the old _default_rental_scope.
5. "DRAFT - NOT APPROVED" watermark until approved; Indian number format (1,30,000.00).
6. Store the generated PDF per revision when the quotation is sent (append-only, with checksum), per PRD §10.6.
7. Frontend: Payment/Billing dropdowns and terms template picker on the quotation form; Admin screens to manage terms and options.
Keep the current approval rules. Add migrations and tests, and show me the plan first.
```

### Batch 4 – Users, contacts, PO upload (port from old backend) – includes F10
```
Batch 4 from docs/OLD_VS_NEW.md sections 5, 6 and 7:
1. User management: edit role/status with self-protection and last-Admin guard; on deactivation list open work and require reassignment (PRD §21); Admin password reset; self password change (min 12 chars); write last_login_at; case-insensitive email; audit login/logout/user changes. Admin only (not SDE). Frontend Users admin screen + Change password.
2. Customer contacts with one-active-primary rule, soft deactivate, contact_id validation on enquiries; duplicate customer warning with override. Frontend customer + contacts screens; pick contact on enquiry form.
3. PO/WO file upload (PDF/JPG/PNG, signature check, SHA-256, 15 MB, version history); PO validations (latest Sent/Under Negotiation quotation, duplicate number per customer+type, amount mismatch warning). Do NOT set Won on PO (DD-001).
Reuse existing old tables with idempotent migrations. Tests + Postman. Plan first.
```

### Batch 5 – Product catalogue
```
Import docs/Airtech_Product_Catalogue_Clean.xlsx (Models, Products, Compatibility sheets; Model ID / Product ID are keys) into the database, reusing the existing products/product_categories tables where they fit. Re-runnable import script (upsert by ID). GET /products?model_id= for compatible products. Frontend: product picker on quotation and SOR item rows (still allow free text). Record as DD-015 (DD-006 is taken). Plan first; don't import into the real DB until I approve.
```

### Batch 6 onward – remaining PRD features
Do one per chat, in this order:
1. **Change Requests** (PRD §15) – missing entirely; needed after SOR rejection.
2. **SOR rejection path in UI** – reject with category/remarks/affected items, Sales follow-up, proceed / change / cancel.
3. **Lost & Won tabs** (§8, §11) – columns, filters, reopen with assignment choice.
4. **Meetings & Site Visits** (§9) – reschedule/cancel with reason, conflict warning, calendar.
5. **Notifications inbox** (§17) – unread badge, filters, links.
6. **Dashboards** (§18) – Sales, Manager My Work / Team / Assignments, Admin.
7. **Reports & exports** (§19) – Excel/PDF, permission-aware, audited.
8. **Admin configuration** (§20) – Lost reasons, categories, follow-up rules, SOR numbering, milestone labels read from config (today hard-coded).
9. **Quotation extras** – revision compare screen, expiry reminders, required cancel/revision reasons.
10. **Deactivation / duplicates / corrections** (§21).

Prompt template for each:
```
Implement <feature> per docs/PRD_Sales_Order_Management.md §<n>, following docs/DESIGN_DECISIONS.md and CLAUDE.md. Check docs/GAP_ANALYSIS.md and docs/OLD_VS_NEW.md for what exists. Backend + frontend + migrations + tests + Postman. Record new decisions as DD-xxx. Plan first.
```

---

## 4. From "Sales & Order system" to a complete ERP

The PRD covers **Sales & Order Management** only. A complete ERP for Airtech needs more modules.
Each needs its own BRD/PRD before building. Rough size: S = days, M = 1–2 weeks, L = several weeks (part-time with Claude).

| Module | What it covers | Status | Size | Notes |
|---|---|---|---|---|
| Sales & Order (this PRD) | Enquiry → Quote → PO → SOR → Delivery | ~60–65% | M–L remaining | Batches 1–6 above |
| Product catalogue | Models, spares, compatibility, part nos. | Excel ready | S | Batch 5 |
| Inventory / Stock | Stock in/out, min levels, locations | Old Excel-based code only | L | Rewrite on PostgreSQL; links to SOR + delivery |
| Serial numbers & assets | Each radio's serial, status (Available, Sold, Rented, Under Repair, Damaged), history | Old Excel code only | M | **Important for rentals** |
| Rental management | Rental contracts, monthly billing, security deposits, returns, damage charges | Quotation side only | L | Big part of Airtech's business |
| Procurement | Suppliers, purchase orders, goods receiving | Old Excel code only | L | PRD says out of scope for now |
| Service / AMC | CAMC/NAMC contracts, service tickets, repairs, warranty | Not started | L | |
| Airtime / Frequency (licensing) | Licence tracking, renewals | Not started | M | |
| Billing & GST invoicing | Tax invoices, credit notes, e-invoice/e-way bill | Not started | L | Needs accountant input |
| Payments & receivables | Advances, outstanding, ageing, reminders | Not started | M | |
| Accounting integration | Export to Tally or similar | Not started | M | |
| Email & documents | Send quotation/invoice email, document store | Out of scope today | M | Needs approval (PRD §3.2) |
| Production readiness | Server hosting, HTTPS, backups, monitoring, user training | Not started | M | Needed before real use |

**Suggested order after Sales & Order:** Product catalogue → Inventory + Serial numbers → Rental management → Billing & GST → Payments → Service/AMC → Procurement → Accounting integration.

Before each new module: write a short BRD (what the business needs), turn it into a PRD, then build in batches as above.

---

## 5. How to work (rules that worked today)
- One feature per Claude chat. Plan mode first. Commit + push after each batch.
- Real DB is older than the code: every migration must be idempotent (`IF NOT EXISTS`, `NOT VALID` constraints, no semicolons in comments). Check `information_schema` before risky changes.
- Never give Claude the real DB password; never let it read `.env`.
- Test every batch by clicking through the flow (role play) and add findings to section 2.
- Old backend (`docs/reference/old_backend_reference/`) is reference only – never copy old rules that contradict the PRD (see OLD_VS_NEW §10).