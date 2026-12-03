# Airtech ERP – Build Plan for Claude Code

Source of truth: `docs/BRD_Sales_Order_Management.md` and `docs/PRD_Sales_Order_Management.md`.
Work one phase at a time. For each phase: Plan mode → review plan → let Claude build → run tests → commit.

---

## Phase 0 – Gap analysis (do this first, no code changes)

Prompt (Plan mode):
> Read @docs/PRD_Sales_Order_Management.md and @docs/BRD_Sales_Order_Management.md.
> Then inspect the backend under backend/app (modules, models, migrations, routes).
> Produce docs/GAP_ANALYSIS.md: a table with one row per PRD section (§4–§23),
> columns: PRD section | existing module/files | status (Done / Partial / Missing) | what is missing.
> Do not change any code.

Then:
> For every item the PRD marks PENDING DESIGN (§26), propose a concrete decision that fits
> the existing code and write them in docs/DESIGN_DECISIONS.md. Mark each as "PROPOSED".

Review and edit DESIGN_DECISIONS.md yourself before moving on — this is where status codes,
numbering formats, tax calculation etc. get decided. Claude must not guess these silently.

---

## Phase 1 – Foundations (everything else depends on these)

1. **Roles & permissions** (PRD §4): Sales Employee, Sales Manager, Admin, SDE, Store Team.
   Central permission helper; Sales Employee sees only created-by + assigned enquiries;
   SDE access is audited and never counts as business approval.
2. **Audit log** (PRD §23): entity, id, action, actor, timestamp, old/new values, reason, context.
3. **UTC storage + timezone display** (PRD §23).
4. **Idempotency / double-submit protection** (PRD §22).

> Implement Phase 1 from @docs/BUILD_PLAN.md following @docs/DESIGN_DECISIONS.md.
> Add migrations and pytest tests for every acceptance check in PRD §25 that touches access or audit.

---

## Phase 2 – Enquiries, assignment, Lost/Won (PRD §6, §8, §11)

Module: `modules/enquiries`, `modules/customers`
- Unassigned queue, no auto-assign; only Admin/Manager assign/reassign; creator keeps view access.
- Status history (prev/new, actor, time, reason); priority with override reason.
- Lost: reason + remarks required; Lost cycles preserved read-only; reopen only by Admin/Manager
  with reason; reopen options: previous owner / new owner / unassigned; reopening starts a new follow-up.
- Won tab with timeline.

## Phase 3 – Follow-ups, Meetings, Site Visits (PRD §7, §9)

Modules: `modules/activities`, `modules/reminders`
- Completion requires outcome; next date suggested from outcome (configurable mapping).
- Overdue highlighting + reminders (default every working day, Mon–Sat, configurable; stop on completion).
- Meetings/Site Visits: Scheduled/Completed/Cancelled/Rescheduled, reschedule/cancel reason,
  conflict warning with audited override, permission-based calendar.

## Phase 4 – Quotations (PRD §10)

Module: `modules/quotations`
- Items, qty, rate, duration, tax, freight, security deposit, totals (auditable calc).
- Configurable approval rules + delegation; rejection reason; resubmission; revisions.
- Issue, PDF per revision (never overwrite), expiry + pre-expiry reminders,
  customer response (Won / Lost / Negotiation / Revision Requested), revision comparison.

## Phase 5 – PO/WO and SOR (PRD §12, §13, §14)

Modules: `modules/sales_orders`, `modules/sor`
- Multiple PO/WO per enquiry; amendments keep originals.
- SOR numbering (prefix + year + sequence, configurable); defaults to latest valid quotation revision.
- Store review queue (priority, ageing, customer, owner, rejection history).
- **Full approval only — partial approval must be blocked.**
- Rejection: category + remarks + affected items/fields. Correction = new SOR linked to old one.
- Rejection outcomes: proceed → new SOR; changes → Change Request; cancel → Lost.

## Phase 6 – Change Requests (PRD §15) — likely a NEW module `modules/change_requests`

- Number, enquiry, previous rejected SOR, category, details, attachments, grouped changes.
- Separate approval status and execution status.
- Manager: approve / reject (reason) / request clarification; resubmission keeps versions.
- Commercial CR approved → auto-create draft quotation revision → normal approval → new SOR.
- No automatic CR reminders/escalation (explicitly excluded).

## Phase 7 – Order, Inventory & Delivery (PRD §16)

- Milestones (configurable labels), Store updates visible to Sales.
- Multiple deliveries, partial deliveries, item-level ordered/delivered/remaining.

## Phase 8 – Notifications (PRD §17) — `modules/notifications`

- In-app inbox, read/unread, category filters, link to record; no email.
- Mandatory vs optional categories, quiet hours, retention, retry + logging.

## Phase 9 – Dashboards, Reports, Exports (PRD §18, §19) — `modules/dashboard`, `modules/reports`

- Role workspaces (Sales, Manager My Work / Team Overview / Assignments, Admin).
- Reports + Excel/PDF exports that respect permissions and filters; exports audited.

## Phase 10 – Admin configuration & governance (PRD §20, §21) — `modules/configuration`

- All configurable settings with old/new value, actor, effective date.
- Employee deactivation → reassign work; customer duplicate warning + merge; controlled corrections.

## Phase 11 – Verification

> Go through every acceptance check in PRD §25 and write/confirm a pytest test for each.
> Run the full test suite and update the Postman collection in backend/postman so every
> endpoint is covered. Report anything not yet passing.

---

## Rules for Claude (copy into CLAUDE.md)

- The PRD/BRD in docs/ are the source of truth. Anything marked PENDING DESIGN must come from
  docs/DESIGN_DECISIONS.md — never invent status codes, numbering, tax rules or permissions.
- Never overwrite history: status changes, Lost cycles, quotation revisions, PDFs, PO/WO
  amendments, rejected SORs and CR versions are append-only.
- Every critical action writes an audit record.
- Every new endpoint gets a pytest test and a Postman request.
- Never read or modify `.env`.
- Out of scope: email, customer portal, payments/invoicing, auto-assignment, partial SOR approval.