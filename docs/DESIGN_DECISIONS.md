# Airtech ERP: Design Decisions

This file resolves items the PRD marks **PENDING DESIGN** (`docs/PRD_Sales_Order_Management.md`, §26). Code must follow it; anything not recorded here is still undecided and must not be guessed.

**Status key**
- **Decided:** approved by the product owner. Implement as written.
- **Proposed:** drafted for review (BUILD_PLAN Phase 0). Not yet binding.

DD-001 to DD-021 are recorded so far. The remaining §26 items (status codes and enumerations, numbering, tax policy, delivery status model, and others) are still open.

---

## DD-001: Automatic enquiry status changes on order events

- **Status:** Decided, 2026-12-01
- **PRD:** §6.4 (status transitions; exact codes and transitions are pending design), §11 (Won), §12 (PO/WO), §13 (SOR), §24 Workflow D
- **Implemented in:** `ORDER_EVENT_STATUS_SYNC` and `sync_enquiry_status_for_order_event` in `backend/app/modules/enquiries/service.py`, called from `backend/app/modules/sales_orders/service.py`

**Decision.** Three order events move the enquiry's status automatically:

| Event | Enquiry status before | Enquiry status after |
|---|---|---|
| PO/WO registered (`POST /orders/purchase-documents`) | Customer Confirmed | PO Sent |
| SOR created (`POST /orders/sor`) | PO Sent | Order Requested |
| SOR approved by Store (`POST /orders/sor/{id}/review`, decision `Approved`) | Order Requested | Won |

**Rules.**
1. Each change fires only when the enquiry is in that row's "before" status. Otherwise the enquiry is left alone. This covers an enquiry that is On Hold, already further along (for example a second PO/WO after the SOR was created), closed, or anywhere else.
2. Each change is one of the transitions already allowed by `ALLOWED_STATUS_TRANSITIONS`. A unit test enforces this.
3. The status change happens in the same transaction as the order action. If the action fails, the status does not change.
4. A rejected SOR does not change the enquiry's status.
5. Manual changes through `PATCH /enquiries/{id}/status` still work as before.

**Existing automatic changes (unchanged).** Quotation marked sent moves the enquiry from Quotation in Progress or Follow-up to Quotation Sent. Quotation Won moves it from Quotation Sent or Follow-up to Customer Confirmed.

**Follow-ups.** Quotation creation, SOR rejection and SOR re-submission are decided in DD-002. Re-submission extends this decision's "SOR created" row so it also fires from Order Rejected – Sales Follow-up. The Won date and status history are decided in DD-003.

---

## DD-002: Automatic enquiry status changes on quotation creation and SOR rejection

- **Status:** Decided, 2026-12-01
- **PRD:** §6.4, §10.1, §13, §14 (SOR rejection and Sales follow-up), §24 Workflows C, D and E
- **Implemented in:** `AUTO_STATUS_RULES` and `sync_enquiry_status` in `backend/app/modules/enquiries/service.py`. All automatic changes, including DD-001's and the two existing quotation ones, now go through this single rule table.

**Decision.**

| Event | Enquiry status before | Enquiry status after |
|---|---|---|
| Quotation created (`POST /quotations/`) | any open status from which `ALLOWED_STATUS_TRANSITIONS` allows Quotation in Progress: today New, On Hold, Order Rejected – Sales Follow-up | Quotation in Progress |
| SOR rejected by Store (`POST /orders/sor/{id}/review`, decision `Rejected`) | Order Requested | Order Rejected – Sales Follow-up |
| New SOR created after a rejection (`POST /orders/sor`), added 2026-12-01 | Order Rejected – Sales Follow-up | Order Requested |

**Rules.**
1. DD-001's rules 2, 3 and 5 apply: each change is an allowed transition, it happens in the action's transaction, and manual changes still work.
2. The quotation-created sources are computed from the transition table, so they follow any future change to it. Unlike DD-001, On Hold is included here, because the decision is "from any open status the table allows".
3. Creating a quotation in any other status (for example Quotation Sent, Follow-up or Customer Confirmed) leaves the enquiry status unchanged.
4. Only `POST /quotations/` counts as creating a quotation. A revision (`POST /quotations/{id}/revision`, or the draft revision created when a commercial Change Request is approved) does not change the enquiry status.

### SOR re-submission after a rejection (Decided, 2026-12-01)

**Decision.** `ALLOWED_STATUS_TRANSITIONS` gains **Order Rejected – Sales Follow-up → Order Requested**. Creating a new SOR while the enquiry is in Order Rejected – Sales Follow-up moves it there automatically. The path then continues as in DD-001: Store approval of the new SOR moves the enquiry to Won, and another rejection moves it back to Order Rejected – Sales Follow-up.

**Rules.**
1. This is implemented as a second source status on the existing `sor_created` rule (`("PO Sent", "Order Rejected – Sales Follow-up") → "Order Requested"`), so the history `source` is `sor_created` for both the first SOR and a replacement.
2. The trigger is the enquiry's status, not the SOR's link. Any new SOR created while the enquiry is in Order Rejected – Sales Follow-up counts as "after a rejection", whether or not it sets `previous_sor_id`. When it does link to the rejected SOR, the history reason names it ("SOR SOR-2026-000002 created, replacing rejected SOR SOR-2026-000001"). The rejected SOR is kept unchanged.
3. Because the transition is in the table, a user can also make this change manually with `PATCH /enquiries/{id}/status`.

**Revisions after a Change Request.** There is no separate rule. A quotation revision, including the draft revision created when a commercial Change Request is approved, does not change the enquiry status (rule 4 above). The revision is followed by a new SOR, which uses the rule above. Sending that revision leaves the enquiry in Order Rejected – Sales Follow-up, because the quotation-sent rule fires only from Quotation in Progress or Follow-up. The new SOR may reference that revision even though the PO/WO links the original quotation: an SOR must use the PO/WO's quotation or the latest revision of it (added 2026-12-01, see `_assert_sor_quotation` in `backend/app/modules/sales_orders/service.py`).

---

## DD-003: Enquiry Won date and status history

- **Status:** Decided, 2026-12-01
- **PRD:** §6.4 (status changes preserve previous/new status, actor, timestamp and reason), §11 (Won Date), §23 (audit)
- **Implemented in:** migration `012_enquiry_status_history.sql`, and `_apply_status` and `_record_status_change` in `backend/app/modules/enquiries/service.py`. History is read with `GET /enquiries/{id}/status-history`.

**Won date.** `sales_enquiries.won_at` (`TIMESTAMPTZ`, UTC) is set when the enquiry becomes Won, by either the automatic SOR-approved rule or a manual status change. Won is a closed status, so `won_at` is set once. It is returned on the enquiry as `won_at`.

**Status history.** Every status change appends one row to `sales_enquiry_status_history`. Rows are never updated or deleted.

| Column | Meaning |
|---|---|
| `previous_status` | Status before the change. NULL for the creation row. |
| `new_status` | Status after the change |
| `changed_by_user_id` | The user whose action caused the change. For automatic changes this is the user who performed the triggering action, for example the Store user who approved the SOR. |
| `changed_at` | Time of the change (`clock_timestamp()`, UTC), so several changes in one transaction keep their order |
| `reason` | Manual change: the optional `reason` field on `PATCH /enquiries/{id}/status`. Lost: Lost reason and details. Reopen: the reopening note. Automatic: generated text naming the record, for example "SOR SOR-2026-000001 approved". Creation: NULL. |
| `source` | What caused the change: `enquiry_created`, `manual`, `marked_lost`, `reopened`, or the automatic event name (`quotation_created`, `quotation_sent`, `quotation_won`, `purchase_document_registered`, `sor_created`, `sor_approved`, `sor_rejected`) |

`source` goes beyond the requested fields. It distinguishes manual from automatic changes without parsing `reason`.

**Covered changes:** enquiry creation (New), manual `PATCH /enquiries/{id}/status`, mark Lost, reopen, and every automatic rule.

**Existing data.** History starts when migration 012 is applied. Earlier changes are not reconstructed, and `won_at` stays NULL for enquiries that were already Won.

---

## DD-004: Re-sending a quotation from Under Negotiation

- **Status:** Decided, 2026-12-01
- **PRD:** §10 (quotation lifecycle, revisions, approval), §23 (audit)
- **Implemented in:** `confirm_sent`, `change_status`, `update_draft` and `create_revision` in `backend/app/modules/quotations/service.py`. Tests: `backend/tests/test_batch1_fixes.py`.

**Decision.** A quotation in Under Negotiation may move back to Sent (`POST /quotations/{id}/sent` or `POST /quotations/{id}/status`) without a new approval, **only because nothing commercial can have changed**. Any commercial change must go through a revision, and the revision goes through approval.

**Rules.**
1. Only Draft quotations can be edited (`PATCH /quotations/{id}` returns 409 otherwise), and only the latest revision of them (added 2026-12-01, F19: a superseded quotation returns 409 "Only the latest revision can be edited"). The UI edits a Draft on `/quotations/{id}/edit`. Sent, Under Negotiation, Pending Approval and every closed status are read-only, so Under Negotiation → Sent re-sends exactly the content that was approved.
2. A commercial change means any change to items (description, quantity, rate), tax percent or type, freight, security deposit, discount, validity, terms or scope. It is made with `POST /quotations/{id}/revision`, which supersedes the current quotation (kept unchanged, append-only) and creates a new **Draft** revision.
3. The new revision must be submitted (Draft → Pending Approval). The approval rules (`/quotations/approval-rules`) are evaluated as for any quotation: approval is required unless a matching rule says it is not. It can be sent only when its approval status is Approved or Not Required. Draft → Sent is refused.
4. Any future way of editing a non-Draft quotation must create a revision rather than change it in place. Otherwise this decision no longer holds and Under Negotiation → Sent must require approval again.

No schema change was needed.

---

## DD-005: Store and Accounts access scope

- **Status:** Decided, 2026-12-01
- **PRD:** §4 (roles and visibility), §13 (SOR and Store review), §15 (delivery). The PRD has no visibility rule for these roles, so this entry sets it.
- **Implemented in:** `backend/app/modules/auth/scoping.py` (`STORE_ROLES`, `store_enquiry_clause`, `store_quotation_clause`), used by `get_enquiries` and `get_enquiry_by_id` (`backend/app/modules/enquiries/service.py`), `list_quotations` (`backend/app/modules/quotations/service.py`) and `_assert_quote_access` (`backend/app/api/v1/endpoints/quotations.py`). Role tuples in `backend/app/api/v1/endpoints/*.py`, mirrored in `frontend/src/lib/role.ts`. Tests: `backend/tests/test_batch1_fixes.py` and the e2e test.

**Roles.** `Order / Store` and `Store Team` both map to the PRD's Store role and get the same scope. `Accounts` is not a PRD §4 role. It is kept for existing users, with read-only access.

**Store scope (`Order / Store`, `Store Team`).**

| Resource | Access |
|---|---|
| SORs, deliveries, order progress (`/orders/sor…`) | Read all, review SORs, record deliveries and progress (unchanged) |
| PO/WO documents and Change Requests (`/orders/purchase-documents`, `/orders/change-requests`, `/orders/{id}/history`) | Read (unchanged): they are order records |
| Enquiries (`GET /enquiries/`, `GET /enquiries/{id}`) | Read only enquiries that at least one SOR refers to (`payload.enquiry_id`). Sub-resources (status history, assignment history, Lost cycles, Lost list) and all writes stay closed |
| Quotations (`GET /quotations/`, `/{id}`, `/{id}/history`, `/{id}/pdf`) | Read only quotations that at least one SOR refers to (`payload.quotation_id`). No writes |
| Customers, activities | No access (403) |
| Attachments | Order workflow entities only (unchanged) |
| Dashboard, notifications | SOR review queue and own notifications (unchanged) |

An enquiry or quotation outside the scope returns **404**, not 403, so its existence is not revealed. A rejected SOR still counts as a link: Store reviewed it and may need its context.

**Accounts.** Read access is unchanged (enquiries, quotations, customers, activities, orders, attachments of order entities). Accounts has no write route except its own notification read-marks and preferences. Attachment uploads are refused with 403 "Accounts access is read-only". A unit test fails if any write route's role tuple includes Accounts.

---

## DD-006: Follow-up outcomes and the suggested next date

- **Status:** Decided, 2026-12-01
- **PRD:** §7 (manual completion requires an outcome, the system suggests the next date from the outcome, Admin-configurable outcome-to-action mapping, default working days Monday to Saturday), §20 (follow-up configuration), §24 Workflow B
- **Implemented in:** `backend/app/modules/activities/outcomes.py`, `_check_outcome` and `complete_activity` in `backend/app/modules/activities/service.py`, `GET /activities/follow-up-outcomes`, and the shape check in `PUT /admin/configuration/{key}` (`backend/app/api/v1/endpoints/configuration.py`). Frontend: `CompleteModal` in `frontend/src/pages/enquiries/FollowUpsCard.tsx`. Tests: `backend/tests/test_batch2_fixes.py` (F4) and the e2e test.

**Decision.** A Follow-up's outcome is chosen from a list that Admin configures under the key `follow_up_outcomes`. Each outcome carries the number of working days to the suggested next follow-up. An outcome without a number closes the follow-up chain.

**Default list** (used while the key is not set, is not yet effective, or is invalid):

| Outcome | Next follow-up |
|---|---|
| Interested – quotation requested | 1 working day |
| Discussed, call back | 2 working days |
| Not reachable | 1 working day |
| Quotation under review | 3 working days |
| Negotiation in progress | 2 working days |
| Not interested | none |
| Other | 2 working days |

**Configuration shape.**
```json
{"outcomes": [{"label": "Discussed, call back", "next_in_working_days": 2}],
 "time_of_day": "11:00", "timezone": "Asia/Kolkata", "allow_custom": false}
```

**Rules.**
1. The suggested time is `next_in_working_days` working days after now, at `time_of_day` in `timezone`. It is stored in UTC. Working days come from `follow_up_reminders.working_days` (Monday = 0 … Sunday = 6), with a default of Monday to Saturday. Zero days means later today if that time is still ahead and today is a working day, and otherwise the next working day.
2. `GET /activities/follow-up-outcomes` returns each outcome with `requires_next_follow_up` and a computed `suggested_next_at`. The user accepts or changes it.
3. Completing a **Follow-up** checks the outcome against the list, ignoring case, and stores the configured label. An outcome not on the list gets 422 "Choose an outcome from the list", unless `allow_custom` is true.
4. When the outcome has a next-date rule, `next_follow_up_at` is required (422 otherwise). The next date may not be in the past (a 5-minute grace allows for clock skew).
5. Meetings and Site Visits keep a free-text outcome, and their next follow-up is optional.
6. `PUT /admin/configuration/follow_up_outcomes` refuses an invalid shape with 422, so a bad value is never stored. The checks are:
   - a non-empty list;
   - labels of 1 to 160 characters, with no duplicates;
   - days empty or a whole number from 0 to 60;
   - `time_of_day` in HH:MM;
   - an IANA timezone.
7. `effective_at` is honoured by the new `get_config_value` helper (`backend/app/modules/configuration/service.py`). A value whose `effective_at` is in the future is ignored until then. The reminder job uses the same helper.

The list is edited through the API (Swagger or Postman) only. An Admin settings page is left for a later batch.

---

## DD-007: Follow-up scheduling

- **Status:** Decided, 2026-12-01
- **PRD:** §7 (next date required where follow-up applies, follow-up history preserved, reminders), §10.5 (sent quotations are followed up)
- **Implemented in:** `schedule_follow_up`, `refresh_enquiry_next_follow_up`, `cancel_scheduled_follow_ups` and `complete_activity` in `backend/app/modules/activities/service.py`. Also `confirm_sent`, `change_status` and `customer_response` in `backend/app/modules/quotations/service.py`, and `run_due_reminders` in `backend/app/modules/reminders/service.py`. Tests: `backend/tests/test_batch2_fixes.py` (F5) and the e2e test.

**Decision.** Follow-ups are always real, scheduled Follow-up activities. The enquiry's "Next follow-up" is derived from them.

**Rules.**
1. **Completing with a next date.** When any activity is completed with `next_follow_up_at`, a new Scheduled Follow-up is created in the same transaction. It has the same owner and is titled "Follow-up: <outcome>". It carries `details.previous_activity_id` (and the quotation id, if the completed one had one). The completion entry stores `next_activity_id`. The completed activity is not changed beyond its normal completion entry.
2. **Sending a quotation** (`POST /quotations/{id}/sent`) creates a Follow-up titled "Quotation <number> follow-up" with `details.quotation_id`. It is set at `follow_up_at` if given. Otherwise it is set `quotation_follow_up_days` working days later (config key, default 3, which was the old fixed value) at the configured time of day. It is owned by the enquiry's assignee, or by the sender when unassigned. `quotations.follow_up_at` keeps the same time.
3. **Re-sending** (Under Negotiation → Sent) first cancels any still-scheduled follow-up for that quotation, then creates the new one. Cancellation appends to the activity's `cancellation_history` and writes an audit row. Nothing is deleted.
4. **Closing a quotation** (Won, Lost, Expired, Cancelled, or Revision Requested) cancels its still-scheduled follow-ups the same way.
5. **Enquiry `next_follow_up_at`** is recalculated after every Follow-up activity is created, completed, rescheduled or cancelled. It becomes the earliest Scheduled Follow-up of that enquiry, or NULL when there is none. `PATCH /enquiries/{id}/follow-up` still sets it by hand, and the next Follow-up change recalculates it.
6. **Reminders.** The daily job no longer sends the enquiry-level "follow-up overdue" reminder for an enquiry that has a Scheduled Follow-up activity. That activity's own reminder covers it, so the user is not reminded twice.

---

## DD-008: Approver must differ from submitter

- **Status:** Decided, 2026-12-01
- **PRD:** §10 (quotation approval), §23 (audit)
- **Implemented in:** `_last_submission` and `decide_approval` in `backend/app/modules/quotations/service.py`, the submit branch of `change_status`, and `present_quotation` (adds `submitted_by_user_id` and `submitted_by_name` to every quotation response). Frontend: `isOwnSubmission` in `frontend/src/lib/quotation.ts`, used by `QuotationDetailPage` and `ApprovalsPage`. Tests: `backend/tests/test_batch2_fixes.py` (F6) and the e2e test.

**Decision.** The user who submitted a quotation for approval cannot approve or reject it.

**Rules.**
1. The submitter is the `actor_id` of the latest `Submitted` entry in `approval_history`. After a rejection and re-submission, the latest submitter counts. No schema change is needed.
2. If that user calls `POST /quotations/{id}/approval`, the response is **403** "You submitted this quotation, so another Sales Manager or Admin must approve it". Nothing is written.
3. The creator of a quotation may approve it if someone else submitted it. The rule is about the submitter only.
4. The approval-request notification goes to every active Sales Manager **and Admin** except the submitter, so another approver is always told. Before this change only Sales Managers were notified.
5. The UI hides Approve and Reject from the submitter and explains why. The Approvals page marks the user's own submissions.

---

## DD-009: Customer outcomes for a sent quotation

- **Status:** Decided, 2026-12-01
- **PRD:** §10.5 (customer outcomes Won, Lost, Negotiation, Revision Requested, with details, date, actor and history, and a revision request that creates a structured request, a task and a linked revision), §6 (Lost enquiries and Lost cycles)
- **Implemented in:** `POST /quotations/{id}/customer-response` (`backend/app/api/v1/endpoints/quotations.py`), `customer_response` and `_other_open_quotations` in `backend/app/modules/quotations/service.py`, the `CustomerResponse` schema, and `mark_enquiry_lost(..., commit=False)` in `backend/app/modules/enquiries/service.py`. Frontend: `CustomerResponseDialog` in `frontend/src/pages/quotations/QuotationDetailPage.tsx`. Tests: `backend/tests/test_batch2_fixes.py` (F8) and both e2e scenarios.

**Decision.** Sales records the customer's response with one endpoint. Each outcome is one transaction and writes a quotation history row whose note carries the details.

| Outcome | Allowed from | Effect |
|---|---|---|
| Won | Sent, Under Negotiation | Quotation → Won. Enquiry Quotation Sent/Follow-up → Customer Confirmed (existing `quotation_won` rule). Its follow-ups are cancelled. |
| Negotiation | Sent | Quotation → Under Negotiation. Its follow-up is replaced by "Negotiation follow-up: <number>", by default 2 working days later. The enquiry status is unchanged. The quotation is re-sent later with "Mark sent" (DD-004). |
| Revision Requested | Sent, Under Negotiation | `revision_details` is required. The quotation is superseded and a new **Draft** revision `-R{n}` is created with `revision_reason` "Customer requested: …". The superseded history note records the request. The revision needs approval again (DD-004). A task "Prepare revision <number>" is scheduled, by default the next working day. No new quotation status is added. The response includes the new revision. |
| Lost | Sent, Under Negotiation | `lost_reason` (the existing Lost reason list) and `lost_reason_details` are required. Quotation → Lost and its follow-ups are cancelled. See the rule below for the enquiry. |

**Lost and the enquiry.**
1. If the enquiry has **no other open quotation**, the enquiry is marked Lost in the same transaction. It uses the same reason and details, through the existing Lost path: Lost cycle row, status history with source `marked_lost`, and `lost_at`/`lost_by_user_id`. It can be reopened as before.
2. An open quotation means another quotation on the same enquiry whose status is Draft, Pending Approval, Sent or Under Negotiation. Superseded, Won, Lost, Expired and Cancelled ones do not count.
3. If another quotation is still open, only this quotation becomes Lost. Its history note ends with "Enquiry kept open: <numbers> still open".
4. If the enquiry is already closed, the quotation still becomes Lost and the enquiry is left alone.

**Other rules.**
- Any other source status gets 409. A Lost or Revision Requested response without its required details gets 422.
- `POST /quotations/{id}/status` still accepts Won and Lost for compatibility. Lost through that route changes only the quotation. The UI uses `/customer-response`.

---

## DD-010: Product master and the Store Manager role

- **Status:** Decided, 2026-12-02 (owner decision, `docs/FAST_QUOTATION_BUILDER.md` Phase 1)
- **PRD:** §4 (roles), §23 (audit). Extends OLD_VS_NEW §9/§11 ("read-only product master needs a DD first").
- **Implemented in:** `backend/migrations/016_product_master.sql`, `backend/app/modules/products/`, `backend/app/api/v1/endpoints/products.py`, `backend/scripts/seed_products.py`. Frontend: `frontend/src/pages/products/`, `canManageProducts` in `frontend/src/lib/role.ts`. Tests: `backend/tests/test_products.py` and `test_store_manager_manages_products` in the e2e test.

**Decision.** A new role **Store Manager** manages the product master together with Admin. No other role may read or change products through `/products`. Phase 2 adds a separate search endpoint for the quotation roles.

**Rules.**
1. **Role.** `Store Manager` is added to `UserRole` and to `ck_users_role` (migration 016, NOT VALID). It is separate from `Order / Store` and `Store Team`. In this phase it gets only the Products area, with no SOR, enquiry or quotation access. Its home page is `/products`.
2. **Tables.** The legacy `products` and `product_categories` tables are reused. Migration 016 creates them only when missing and only adds columns: `sale_price`, `rental_price`, `rental_period_unit` (default `month`), `gst_rate` (default 18), `created_by`, `updated_by`. Nothing is dropped or renamed.
3. **Active state** uses the legacy `status` column (`Active`/`Inactive`). The API exposes it as `active`. Products are never hard-deleted. `POST /products/{id}/deactivate` and `/activate` are used instead.
4. **Identity.** `brand + model_number` (case-insensitive) is the business key and must be unique among products. The legacy `product_code` (NOT NULL UNIQUE) is generated as `UPPER(brand-model)` with non-alphanumerics replaced by `-`. The key is enforced in code with a plain index, because legacy rows may already repeat it.
5. **Category** must be an existing active `product_categories` row. Migration 016 seeds Handset, Base Station, Amplifier, Repeater, Accessory and Other.
6. **Prices may be blank.** The product is stored with a null price, and the API returns `sale_price_missing` / `rental_price_missing`. The UI shows "Price missing". **A quotation must never auto-fill a missing price**: the user types it (applies from Phase 2).
7. **Audit.** Every create, update, activate, deactivate and import change appends a `product_audit` row with the actor and the old and new values of the changed fields only. `GET /products/{id}/history` lists them.
8. **Excel import** (`POST /products/import?dry_run=true|false`, .xlsx, max 15 MB). Columns: category, brand, model_number, name, description, unit, sale_price, rental_price, rental_period_unit, gst_rate, active.
   - Each row is validated: required fields, numeric non-negative prices, GST 0–28, known category, known period unit, Yes/No for active, and no duplicate key within the file.
   - **All-or-nothing:** if any row has an error, nothing is saved. A dry run returns the same per-row result without saving.
   - Rows are upserted by brand + model_number. On update, a blank cell keeps the stored value, and brand/model casing is kept.
   - `GET /products/export` writes the same columns, so an export can be re-imported.
9. **Seed.** `scripts/seed_products.py` loads the 60 radio models from the `Models` sheet of `docs/Airtech_Product_Catalogue_Clean.xlsx`, without prices, through the import service. If the same brand + model appears in several bands, the band is appended to model_number (e.g. `XIR P8600i UHF`). Models without a brand are saved as `Unbranded` and listed for the Store Manager to fix. The `Products` sheet (spares, accessories) belongs to the later accessory work.

---

## DD-011: Quotation terms engine, snapshot and draft edit history

- **Status:** Decided, 2026-12-02 (owner decision, `docs/FAST_QUOTATION_BUILDER.md` Phase 3)
- **PRD:** §10.1 (quotation terms), §23 (audit), §4 (roles). Resolves OLD_VS_NEW §4 ("Add a DESIGN_DECISIONS entry first") and finding F23.
- **Implemented in:**
  - Backend: `backend/migrations/017_quotation_terms.sql`, `backend/app/modules/quotation_terms/` (`engine.py`, `service.py`), `backend/app/api/v1/endpoints/quotation_terms.py`, and `create_quotation` / `update_draft` / `create_revision` in `backend/app/modules/quotations/service.py`.
  - PDF: the adapter in `backend/app/modules/quotations/pdf_service.py`.
  - Frontend: `frontend/src/pages/quotations/QuotationForm.tsx`, `frontend/src/pages/admin/`, `canManageTerms` in `frontend/src/lib/role.ts`.
  - Tests: `backend/tests/test_quotation_terms.py` and `test_terms_engine_snapshot` in the e2e test.

**Decision.** Quotation Terms & Conditions are generated from an Admin-managed master of clauses plus the chosen Payment and Billing presets. Users can edit them per quotation before saving. The saved list is a snapshot that later master changes never alter.

**Rules.**
1. **Tables reused.** The legacy `master_quotation_terms` and `quotation_term_options` tables and their data are kept. Migration 017 creates them only when missing and only adds columns:
   - `created_by` and `updated_by` on both tables;
   - `quotations.billing_terms`, next to the existing `payment_terms` and `master_terms_snapshot` from 014;
   - `quotation_status_history.changes`.

   It also seeds the old `DEFAULT_TERM_OPTIONS` (6 Payment and 8 Billing values) only where the same type and value are missing. No master clauses are seeded: their wording is the owner's.
2. **Matching.**
   - Active clauses are matched to the quotation's sale type (`category`) through the legacy flags: `applicable_outright_sale`, `applicable_airtime_frequency`, `applicable_rental`, `applicable_camc` and `applicable_namc`.
   - They are ordered by `display_order`, then by name.
   - The chosen Payment term is appended as "Payment: X.", followed by the Billing term as "Billing: X.".
   - Duplicates are removed by normalized text (case, spaces and line breaks ignored).
   - Matching by product brand or category is **deferred**, because the legacy table has no such columns.
3. **Header level.** Payment and Billing are stored on the quotation (`quotations.payment_terms`, `billing_terms`), not per item. The legacy item-level columns are left unused.
4. **Form behaviour.**
   - The form fills the terms from `POST /quotation-terms/preview` when a quotation is opened, and again when the sale type, Payment or Billing changes.
   - Once the user edits the text, a Payment or Billing change only swaps the "Payment:" or "Billing:" line, and "Refill from master" asks for confirmation before replacing the text.
   - If `POST /quotations` is sent without `terms`, the server fills them from the engine. A `terms` list is stored as sent.
5. **Snapshot.** On create and on every draft save that changes terms, Payment or Billing, `master_terms_snapshot` is written as `{category, payment_terms, billing_terms, terms: [{sequence, text, source}]}`. `source` is `master`, `payment`, `billing` or `custom` (an edited line). `terms_json` holds the same lines.
6. **Immutability.**
   - Reading a quotation, generating its PDF, sending it and creating a revision never read the master.
   - A revision copies `terms_json`, `payment_terms`, `billing_terms` and `master_terms_snapshot` as stored.
   - A Draft can still be edited by the user (PATCH), and the edit is recorded (rule 9).
7. **Permissions.**
   - Master clauses (list, create, edit, activate/deactivate, history) and option writes are **Admin only**. SDE is excluded (no configuration authority, OLD_VS_NEW §10).
   - `GET /quotation-terms/options` (active options only, except for Admin) and `POST /quotation-terms/preview` are open to the quotation roles: Admin, Sales, Sales Manager and SDE.
8. **No hard delete.**
   - Clauses and options are deactivated or activated, and the legacy DELETE route is not ported.
   - Every create, update, activate and deactivate appends a `quotation_terms_audit` row with the actor and the old and new values of the changed fields.
   - `GET /quotation-terms/master/{id}/history` lists these rows.
9. **F23: draft edit history.** A draft save that changes anything writes a `quotation_status_history` row:
   - `Draft → Draft`, with the actor and time;
   - a note "Draft edited: <fields>";
   - `changes = [{field, old, new}]`, covering items (description, product, quantity, unit, rate, rate unit, duration), totals (subtotal, taxable, tax, total), validity and the other header fields, terms, Payment and Billing.

   Numbers are compared by value, so 10 and 10.00 count as no change. A save with no change writes no row.
10. **PDF.** The PDF prints the saved terms as a numbered Terms & Conditions list (`<ol>`) from the quotation's own `terms`. `pdf_service_original.py` is unchanged.

---

## DD-012: Quotation letter body and Outlook .eml draft

- **Status:** Decided, 2026-12-02 (owner decision, `docs/FAST_QUOTATION_BUILDER.md` Phase 4)
- **PRD:** §3.2 and §6.3 (email out of scope), overridden **for Outlook drafts only**; §10 (quotations), §23 (audit). Resolves OLD_VS_NEW §8.
- **Implemented in:**
  - Backend: `backend/migrations/018_quotation_body.sql`, `backend/app/modules/quotations/letter.py`, and `create_quotation` / `update_draft` / `create_revision` / `assert_sendable` / `email_draft_defaults` in `backend/app/modules/quotations/service.py`. The endpoints are in `backend/app/api/v1/endpoints/quotations.py`.
  - PDF: `templates/quotation.html` and the adapter in `pdf_service.py`. `pdf_service_original.py` is unchanged.
  - Frontend: the Letter card in `frontend/src/pages/quotations/QuotationForm.tsx`, and `SendQuotationDialog` in `QuotationDetailPage.tsx`.
  - Tests: `backend/tests/test_quotation_send.py`.

**Decision.** Each quotation has a letter body printed above the items. It is generated from the people who met the customer and is editable per quotation. Users email a quotation by downloading an **unsent Outlook draft (.eml)** that has the PDF attached and sending it from their own Outlook. The ERP never sends email itself and has no mail server settings. The old server-side PowerShell Outlook script (`POST /outlook/draft`) is **not** ported.

**Rules.**
1. **Attendees.** `quotations.attendees` is a JSONB list of user ids: the Airtech people who attended the meeting or site visit. It is optional and every id must be an existing user (422 otherwise). `GET /quotations/attendee-options` lists active users (id and name only) for the quotation roles. It exists because Sales cannot call `GET /auth/users`.
2. **Body wording** (`letter.build_body_text`, from the old backend `quotation.html`):
   `Dear {contact person or "Sir / Madam"},` / `Greetings from Airtech Solutions.` / `This is with reference to {your discussion with A, B and C | our verbal discussion}, regarding your requirement of {requirement, or the subject when empty}. We have pleasure in quoting for the same as under:`
3. **Snapshot.**
   - `quotations.body_text` is generated on create when none is sent, and stored as sent otherwise.
   - It is never regenerated on read, PDF or send.
   - A Draft edit of `attendees` or `body_text` is recorded in the F23 history (DD-011 rule 9).
   - A revision copies both as stored.
   - The form fills the body from `POST /quotations/body-preview` until the user edits it. After that, "Regenerate" asks for confirmation.
4. **PDF.** When `body_text` is set, its paragraphs replace the fixed introduction. Quotations created before migration 018 (`body_text` NULL) keep the old wording.
5. **Send quotation.**
   - `GET /quotations/{id}/email-draft` pre-fills the form:
     - To = the enquiry's email;
     - CC = empty;
     - Subject = the quotation subject;
     - Body = the old `quotation_email_body.html` wording, as editable plain text;
     - the attachment name.
   - `POST /quotations/{id}/outlook-draft` with `{to[], cc[], subject, body, follow_up_at?}` runs these steps in order:
     1. it applies the existing send rules (`assert_sendable`: Pending Approval with approval Approved/Not Required, or Under Negotiation, as in DD-004 and DD-008), returning 409 otherwise;
     2. it renders the PDF;
     3. only then does it record the send through the normal `confirm_sent` logic: channel `Email`, recipient = the To addresses, notes "Outlook draft generated", plus the history, the enquiry status sync and the DD-007 follow-up;
     4. it returns the `.eml` (`message/rfc822`).

     A PDF failure therefore never leaves a quotation marked Sent.

     **Superseded by DD-017 rule 1 (04 Dec 2026):** step 3 no longer records a send. The draft writes a history row only, and "Mark as sent" records the send.
6. **The .eml.**
   - Headers: To, Cc (when given), Subject and `X-Unsent: 1`. There is no From, so Outlook uses the user's default account and opens the file as an editable draft.
   - Body: an HTML body built from the escaped text.
   - Attachment: the PDF as `Quotation_<number>.pdf`.
   - The download is named `Quotation_<number>.eml`.
   - Addresses are validated as emails (422).
7. **Other channels.** "Mark sent" (`POST /quotations/{id}/sent`) is unchanged and is used for WhatsApp, Hand Delivery and Other (phone is recorded as Other). The UI offers Email only through "Send quotation".
8. **Permissions.** Admin, Sales, Sales Manager and SDE, with the same row scoping as the other quotation endpoints. Sales see only their own enquiries' quotations, and a hidden quotation returns 404.

## DD-013: Rental Scope of Work and damage-charge table

- **Status:** Decided, 2026-12-02 (owner decision, Phase 4c: port the old backend's Scope of Work)
- **PRD:** §10 (quotations), §23 (audit). Source: the old backend `app/services/quotation_service.py` (`_default_rental_scope`, `DAMAGE_TABLE_ROWS`, `_scope_equipment_from_items`, `_without_unused_deposit_clause`, `_prepare_scope`) and the `damage_table` macro and scope section of `templates/quotation.html`.
- **Implemented in:**
  - Backend: `backend/app/modules/quotations/scope.py`, `create_quotation` / `update_draft` / `create_revision` / `scope_preview` in `backend/app/modules/quotations/service.py`, and `POST /quotations/scope-preview` in `backend/app/api/v1/endpoints/quotations.py`. No migration: the existing `quotations.scope_json` and `quotations.scope_subtitle` columns are used.
  - PDF: the `_prepare_scope` adapter in `pdf_service.py`. The template and CSS already match the old ones; `pdf_service_original.py` is unchanged.
  - Frontend: the Scope of Work card in `frontend/src/pages/quotations/QuotationForm.tsx` and the scope helpers in `frontend/src/lib/quotationForm.ts`.
  - Tests: `backend/tests/test_quotation_scope.py`, `frontend/tests/scopeAndKeys.test.ts`.

**Decision.** A Rental quotation gets the old backend's 25 standard rental clauses as its Scope of Work, with the damage-charge table under the damage clause. Other sale types have no default scope. The scope is editable per quotation and stored as a snapshot.

**Rules.**
1. **Wording.** *(Superseded by DD-014 rules 1–2: the 24 clauses and the damage table of the 10-10-2026 formats.)* The clauses, the 26 damage rows and the table note are copied exactly from the old backend (`scope.RENTAL_SCOPE_TEXT`, `DAMAGE_TABLE_ROWS`, `TABLE_NOTE`). `{customer}` becomes the enquiry's company name, else the customer name, else "The User".
2. **Damage table.** It is attached to clause 13 ("… the charges mentioned below table …"). Rows are kept by equipment found in the items:
   - walkie-talkie rows (Sr. 1–15) when any handset is quoted;
   - the Base Station row (25) when a base station is quoted, the Amplifier row (26) when an amplifier is quoted;
   - the shared Base Station/Amplifier rows (16–24) when either is quoted.

   A line linked to the product master uses its category (Handset, Base Station, Amplifier; any other category adds nothing). A free-text line, or an unknown product, uses the old keyword matching on description and product code. Rows keep their original Sr. No.
3. **Security deposit.** On Rental, the clause "The Owner shall refund the Security Deposit …" is removed whenever the security deposit is 0: on create, on a Draft scope edit, and when a Draft's deposit is set to 0.
4. **Subtitle.** `scope_subtitle` is "RENTAL EQUIPMENT" for Rental and the category name otherwise. The PDF prints it in brackets under "Scope of work".
5. **Snapshot.**
   - `scope_json` stores `[{text, damage_table?, table_note?}]`. Older plain-string clauses are read as `{text}`.
   - On create, an omitted `scope_clauses` generates the default; a list (even empty) is stored as sent.
   - It is never regenerated on read, PDF, send or revision. A Draft edit of `scope_clauses` is recorded in the F23 history (DD-011 rule 9). A revision copies `scope_json` and `scope_subtitle` as stored.
6. **Form.** The Scope of Work card fills from `POST /quotations/scope-preview` (same roles and enquiry scoping as create) when the sale type, the equipment or "has a deposit" changes, until the user edits the clauses. After an edit only the damage-table rows follow the items. "Refill" asks for confirmation before replacing edited clauses. The damage table is read-only in the form.
7. **PDF.** The scope prints on its own page (`.scope-section`) as numbered clauses, with the two-column damage table and its note. Clause text is HTML-escaped; in clause 1 the customer name and "The User" are bold, as in the old renderer.

## DD-014: Multi-part quotations matching the 10-10-2026 formats

- **Status:** Decided, 2026-12-02 (owner decision, Phase 5)
- **PRD:** §10 (quotations), §23 (audit). Source: the three formats in `docs/reference/formate/` dated 10-10-2026 (Rental Walkie+Amp / Outright Amp, Rental Walkie+Base / Outright Base, Rental Walkie+Base+Amp / Outright Base+Amp). Where the formats and the old code differ, the formats win. The old template `docs/reference/old_backend_reference/app/templates/quotation.html` provides the parts structure.
- **Delivered in sub-phases:**
  - **5a:** Scope of Work aligned with the formats, HSN/SAC on products, user mobile/tel, closing block and email signature.
  - **5b:** parts data model and API.
  - **5c:** PDF matching the formats.
  - **5d:** frontend.
- **Implemented in (5a):**
  - Migration: `backend/migrations/019_hsn_sac_user_phones.sql`.
  - Backend:
    - `backend/app/modules/quotations/scope.py`;
    - `backend/app/modules/products/{schemas,service}.py`;
    - `PATCH /auth/me` and `PATCH /auth/users/{id}` in `backend/app/api/v1/endpoints/auth.py` (with `update_user_contact` in `backend/app/modules/auth/service.py`);
    - `_sender` / `_REFRESH_SENDER` in `backend/app/modules/quotations/service.py`;
    - `backend/app/modules/quotations/letter.py`;
    - the `pdf_service.py` adapter.
  - Frontend: the HSN/SAC fields on the product form, `frontend/src/pages/ProfilePage.tsx` and `frontend/src/pages/admin/UsersPage.tsx`.
  - Tests: `backend/tests/test_phase5a.py`, `backend/tests/test_quotation_scope.py` and the e2e test `test_contact_numbers_hsn_sac_and_quotation_signature`.
- **Implemented in (5b):**
  - Migration: `backend/migrations/020_quotation_parts.sql`. It adds the `quotation_parts` table and the item columns `part_id`, `group_no`, `hsn_code`, `sac_code`, `remark`, `locations_title` and `locations`. It backfills one part per existing quotation, using `part_id = quotation_id`.
  - Backend:
    - `backend/app/modules/quotations/parts.py` (totals, numbering, groups);
    - `_build_part`, `_insert_parts`, `_update_draft_parts`, `_parts_changes` and `_copy_parts` in `backend/app/modules/quotations/service.py`;
    - `QuotationPartIn` in `schemas.py`;
    - `GET /quotations/part-note-presets`;
    - `SorItem.part`.
  - Tests: `backend/tests/test_quotation_parts.py` and the e2e test `test_two_part_quotation`.
  - Postman demo: steps 22–25.
- **Implemented in (5c):**
  - `prepare_parts` in `backend/app/modules/quotations/pdf_service.py`. It builds the context for each part: numbering, quantity text, HSN/SAC lines, locations, remark rowspans, GST rows, terms and scope.
  - The parts loop and Scope of Work section in `templates/quotation.html`, and the styles at the end of `quotation.css`.
  - `pdf_service_original.py` is unchanged.
  - Tests: `backend/tests/test_quotation_pdf_parts.py`.
- **Implemented in (5d):**
  - The quotation form in `frontend/src/pages/quotations/QuotationForm.tsx`: the header, the letter, one `QuotationPartCard.tsx` per part, "+ Add part" and the summary. Each card has a sale type and title, groups ("+ Add group"), keyboard item entry with HSN/SAC/code, remark and locations, freight/deposit, the "Print GST" switch, a note with presets, terms (Payment/Billing per part) and the Rental scope. Parts can be moved up or down and removed.
  - Form logic: `frontend/src/lib/quotationForm.ts` (`PartValues`, `partsPayload`, `itemNumbers`, `valuesFromQuotation`) and `frontend/src/lib/totals.ts` (`computePartTotals`, `computeOverall`).
  - The detail page shows each part and the summary. The history labels read `part_B.note` as "Part B note".
  - The SOR form pre-fills items from every part, labelled "Part A" / "Part B" (`sorItemsFromQuotation` in `frontend/src/lib/quotation.ts`). The SOR detail page shows the label.
  - Tests: `frontend/tests/quotationParts.test.ts`.
- **PDF layout (5c).**
  - Columns:
    - Outright and other non-rental parts: Sr. No. | Description | Unit / Rate | Qty | Basic Amount | [Remark].
    - Rental parts: Sr. No. | Product Description | Basic Rate Per month / Per Unit | Quantity | No. of Months | Amount | [Remark].
  - Rental durations print as "12 Months" ("1 Month").
  - Total labels say "of part X" only when there are several parts.
  - With CGST/SGST, each part's GST is split into CGST and SGST rows; IGST prints one row.
  - Each part with a scope gets its own Scope of Work page, headed "(Part X)" when more than one part has a scope. The closing block comes before the first scope page, and the signatures follow the last one.

**Decision.** A quotation has one or more parts (Part A, Part B, …). Each part has its own sale type, title, items, terms snapshot, totals, optional note and, for Rental, its own Scope of Work. A quotation saved before Phase 5 is one part and keeps working unchanged.

**Rules.**
1. **Rental Scope of Work wording (supersedes DD-013 rule 1).**
   - New Rental scopes use the 24 clauses of the formats verbatim, with `{customer}` standing for "Client Company Name". Only whitespace and apostrophes are normalised ("2working" becomes "2 working", "it`s" becomes "it’s").
   - The old Security Deposit refund clause is not in the formats. It is appended as the last clause only when the part's security deposit is above 0. It is dropped again when the deposit becomes 0, as in DD-013 rule 3.
   - Saved quotations keep their `scope_json` snapshot.
2. **Damage table.**
   - Rates come from the formats. Row 22 (N-male / T connector) is 425.
   - Rows 16–24 read "Base Station" when the items include a base station and no amplifier (the Walkie+Base format). Otherwise they read "Base Station/Amplifier".
   - Row filtering is unchanged (DD-013 rule 2).
3. **HSN / SAC.**
   - Products have optional `hsn_code` (goods) and `sac_code` (services), up to 20 characters each. They are edited by Store Manager and Admin and are in the Excel import and export, as the last two columns (`hsn_code`, `sac_code`; headers `HSN` and `SAC` are accepted).
   - A quotation line copies them when a product is picked, and they stay editable on the line.
   - The PDF prints them in bold after the description, as "HSN Code: …" and/or "SAC Code: …".
4. **User contact numbers.**
   - Users have optional `mobile` and `tel`.
   - Any active user may change their own numbers with `PATCH /auth/me`. Admin may change anyone's with `PATCH /auth/users/{id}`. Name, email and role cannot be changed there.
   - Each change writes old and new values to `user_profile_audit`.
5. **Sender snapshot and closing block.**
   - `quotations.sender_name`, `sender_mobile` and `sender_tel` are copied from the creating user when the quotation is created. For a revision, they are copied from the user who creates the revision.
   - Every Draft save refreshes them from the creator's current profile. Outside Draft they never change. *(Amended by Phase 6a: the sender is the **creator of the quotation, or of the revision**. A Draft save refreshes name, mobile and tel from the saver's current profile **only when the saver is that creator**. Saves by a Sales Manager, Admin or approver never change the sender.)*
   - The PDF prints the formats' closing block after the last part:
     > Thanking & assuring you of our best attention and services at all time, we remain.
     >
     > With Regards,
     > **Airtech Solutions India Private Limited.**
     > **<sender>**
     > Mob. No: <mobile>
     > Tel No. <tel>
   - Phase 6a: the Mob./Tel. lines print only when present. Amounts print in the Indian format (`1,87,200.00`).
   - The default email body ends with the same signature, taken from the snapshot. A quotation saved before the snapshot existed falls back to its creator's name (PDF) or to the sending user (email). *(Amended by Phase 6a: both first fall back to the enquiry owner (`assigned_to_user_id`) with their mobile and tel.)*
6. **Letter body.**
   - For new quotations, the generated body adds the formats' line "We take this opportunity to thank you very much for keeping trust and confidence in our products and service and giving us an opportunity to participate in your enquiry." after the reference line.
   - Saved `body_text` snapshots are not changed.
   - With two or more parts, the PDF lists them after the body ("Part A: <title>", "Part B: <title>"). Phase 6a adds the formats' line "Further in continuation to your requirement, we are pleased to quote for:" before the list.
7. **Parts (5b).**
   - Each part stores its own values:
     - sale type (`category`) and `title`;
     - `show_tax` and an optional `note`;
     - `groups`;
     - `tax_percent`, `freight` (Outright) and `security_deposit` (Rental);
     - totals;
     - terms snapshot (`terms_json`, `payment_terms`, `billing_terms`, `master_terms_snapshot`; DD-011 per part);
     - scope (`scope_json`, `scope_subtitle`; DD-013 per Rental part).
   - The tax type (GST, meaning CGST + SGST, or IGST) stays on the quotation, because it depends on the customer.
   - A request without `parts` is read as one part built from the flat fields, so existing clients keep working. Sending `parts` together with a flat part field (`category`, `items`, `terms`, `freight`, …) returns 422.
   - The header keeps Part A's sale type, tax rate, terms and scope (for older readers). Its freight, deposit and totals are the sums over all parts.
   - **Draft edit.** `parts` replaces every part and its items. A part sent with its stored `part_id` keeps its terms and scope snapshot when `terms` / `scope_clauses` are omitted and its sale type is unchanged. A new part, or one whose sale type changed, gets the master terms and default scope, as on create. An unknown `part_id` counts as a new part.
   - On a multi-part draft, flat part fields return 422. Header fields (subject, validity, letter body, …) stay editable without `parts`.
8. **Totals and approval.**
   - Per part:
     - Total Basic Amount = items + freight + deposit, as before;
     - GST is the part's `tax_percent` on (items + freight);
     - Grand Total = Total Basic Amount + GST.
   - The quotation's `total_amount` is the sum of the parts' Grand Totals. Approval rules, the PO amount check and reports use this overall total.
   - A rule's category filter matches when any part has one of its sale types.
9. **GST rows on a part.**
   - `show_tax` decides whether the part prints its GST rows and Grand Total. When it is not sent, an Outright Sale part of a multi-part quotation defaults to off: it prints only "Total Basic Amount of part A", with GST stated in its terms as in the formats. Every other part, and every single-part quotation, defaults to on.
   - GST is always calculated, and the quotation summary always shows it.
10. **Groups and numbering.**
    - Items belong to numbered groups within their part.
    - A part with one group numbers its lines 01., 02., ….
    - A part with several groups numbers them 1a., 1b., … 2a., 2b., ….
    - Group titles (for example "Base Station items") appear only in the form and on the detail page. The formats print no group headings.
11. **Remark, locations, units.**
    - Each line may carry a `remark`. In the PDF, consecutive lines of a part with the same remark share one merged cell. The Remark column appears only when some line in that part has a remark.
    - A line may carry `locations` (a list) under a `locations_title` (default "Locations:"). They print highlighted under the description.
    - Quantities print zero-padded with the unit, singular for 1 ("01 No.", "02 Nos.", "300 Mtrs.").
12. **Part note.**
    - The note is optional free text printed under the part's totals.
    - Presets come from `GET /quotations/part-note-presets`. It returns the Admin configuration key `quotation.part_note_presets` (`{sale type: [note, …]}`). When that key is not set, it returns the built-in Airtalk airtime note for Rental. `{equipment}` in a preset is filled in by the form.
    - The saved text is a snapshot.
13. **Unchanged behaviour.**
    - Revisions copy every part with its snapshots.
    - Approval, send (Outlook .eml) and PO behave as before.
    - The SOR form pre-fills items from all parts, each with an optional `part` label.
    - The F23 draft history records part changes:
      - A quotation that has one part before and after the edit keeps the pre-Phase-5 field names (`terms`, `items`, `note`, …).
      - Otherwise the fields are named `part_B.terms`, `part_B.items` and so on.
      - An added or removed part is recorded as `part_C`, with its sale type and title.

---

## DD-015: Accessories, compatibility, standard sets and kits

- **Status:** Decided, 2026-12-03 (owner decision, Phase 6). 6b-1 delivered (data, migration, seed, master API). 6b-2 delivered (master screens). 6c delivered (quotation form automation, rules 13 to 18).
- **PRD:** §10 (quotations), §23 (audit). Source: the three 10-10-2026 formats in `docs/reference/formate/` and `docs/Airtech_Product_Catalogue_Clean.xlsx` (sheets Models, Products, Compatibility). Test quotation QT-202612-969650 (Format C) needed 9 hand-typed accessory lines. This removes that work.
- **Implemented in:** `backend/migrations/021_accessories_kits.sql`, `backend/app/modules/accessories/` (`service.py`, `schemas.py`, `expand.py`), `backend/app/api/v1/endpoints/accessories.py` and `kits.py`, `backend/scripts/seed_accessories.py`.
- **Implemented in (6c):**
  - Migration: `backend/migrations/022_quotation_item_blank_rate.sql` (drops NOT NULL on `quotation_items.rate`).
  - Backend: `InclusionIn` / `LineOrigin` and the nullable `rate` in `backend/app/modules/quotations/schemas.py`; `_insert_items`, `_fetch`, `_kept_products`, `_check_accessories` and the Submit check in `change_status` (`backend/app/modules/quotations/service.py`); `rate_or_zero`, `described`, `line_changes` and `blank_rate_lines` in `backend/app/modules/quotations/parts.py`; `validate_quote_lines` in `backend/app/modules/accessories/service.py`; the "along with" description and blank rate cells in `pdf_service.prepare_parts`.
  - Frontend: `frontend/src/lib/accessoryForm.ts`, `frontend/src/pages/quotations/LineAccessories.tsx`, the item editor in `QuotationPartCard.tsx`, kit handling and the blank-rate notice in `QuotationForm.tsx`, the detail page tags, and `formatStandardSetChange` in `frontend/src/lib/accessoryMaster.ts`.
  - Tests: `backend/tests/test_quotation_accessories.py`, the e2e test `test_quotation_with_standard_set_kit_and_blank_rate`, `frontend/tests/accessoryForm.test.ts` and `frontend/tests/accessoryMaster.test.ts`.

**Decision.** An accessory is a product with an accessory type. Three master tables link accessories to models: compatibility, a standard set per model, and kits (a bill of materials). The Store Manager and Admin manage them. Sales only reads them, to fill quotations. A quotation keeps its own snapshot and never changes the master.

**Rules.**
1. **Accessory types.** Battery, Charger, Antenna, Belt Clip, Carrying Case, Earpiece/Headset, Cable, Connector, Power Supply, Installation (a service), Other. The backend Literal `AccessoryType` is mirrored in `frontend/src/api/constants.ts`.
2. **Accessories are products.** They are rows of `products` with:
   - `accessory_type`;
   - `inclusion_label`, the short name printed in "along with …", for example "Li-on Battery";
   - `catalogue_ref`, the Excel Product ID, used for re-seeding.

   Category is Accessory, or Installation for the Installation type. The code is `product_code` and never changes once created. Unit is Nos or Mtrs. HSN or SAC is optional. Prices may be blank, and a blank price is never auto-filled (DD-010). Field changes use the product master code and are logged in `product_audit`.
3. **Compatibility.** `product_compatibility` holds (model, accessory) pairs.
   - `PUT /products/{id}/compatibility` replaces the set.
   - An accessory that is a slot default cannot be removed until the slot changes (409).
   - Import (`model_code, accessory_code`) only adds links. Export returns every link.
   - A model with no links is *unverified*. It is not blocked: every active accessory of the slot's type is offered with a "not verified" warning, and the 6c compatibility check is skipped for it. Inactive accessories are still refused.
4. **Standard set.** `product_standard_slots` holds, per model, ordered slots: slot type, label, an optional default accessory and a qty.
   - A default must be an active accessory of the slot's type. When the model is verified, it must also be compatible.
   - The "along with …" text of a radio line is built from the slots in order, using each accessory's `inclusion_label`, then the slot label, then its name. Empty slots are not printed. Example: "along with Li-on Battery, Belt Clip, Antenna, Charger Adaptor, Charger Tray, Leather Carrying Case".
5. **Kits.** `kits` plus `kit_items`.
   - A kit applies to exactly one product **or** one category.
   - It has a target part sale type (default Outright Sale), the part title used when that part has to be created, a default remark, and items (product, qty per unit, unit).
   - **Expansion** (`POST /kits/{id}/expand {units}`):
     - qty = qty per unit × units;
     - rate is the master sale price, or the rental price for a Rental kit, and stays blank when missing;
     - HSN/SAC and the default remark are copied;
     - inactive items are skipped and listed;
     - an inactive kit returns 409.
   - Each line carries `origin = {source: kit, kit_id, kit_item_id, link_key, default: {…}}`, the snapshot behind the 6c "changed" tag.
6. **Seeded kits (Format C prices).** The 11 format accessories are seeded with brand Generic and codes `GENERIC-…`:

   | Accessory | Code | Price |
   |---|---|---|
   | Antenna | HSN 852560111 | 4,200 |
   | RF Cable (per metre) | HSN 85442010 | 395 |
   | N-male Connector | HSN 85369090 | 425 |
   | T-Connector | HSN 85369090 | 425 |
   | Power Supply | HSN 85044090 | 3,500 |
   | Installation, Base Station | SAC 998716 | 5,000 |
   | Installation, Amplifier | SAC 998716 | 10,000 |

   Antenna, RF Cable, N-male Connector and Power Supply each exist for both Base Station and Amplifier. T-Connector exists for Amplifier only.

   The per-unit quantities reproduce the formats. The remark is "You need to buy these items because these items can't be reused."

   | Kit | Category | Antenna | RF Cable | N-male | T-Connector | Power Supply | Installation |
   |---|---|---|---|---|---|---|---|
   | *Base Station installation kit* | Base Station | 1 | 50 m | 2 | none | 1 | 1 |
   | *Amplifier installation kit* | Amplifier | 5 | 150 m | 10 | 4 | 1 | 1 |

   Two amplifiers give 10 / 300 / 20 / 8 / 2 / 2.

   The formats disagree on some prices: F1 has 450 for connectors, F2 has 2,000 and 350 for the base antenna and cable. Format C is the source.
7. **Catalogue seed** (`scripts/seed_accessories.py`, after `seed_products.py`, with `--dry-run`):
   - **Accessories:** every Accessory row, plus the handset antennas, which the Excel lists as Spare Part with Part Type Antenna and which the Antenna slot needs.
     - Part Type maps to type and label: Battery → "Li-on Battery", Charger Adaptor / Charger Tray, Leather Case → "Leather Carrying Case", Fist Mic → Earpiece/Headset, and so on.
     - Anything unmapped becomes Other (the mounting brackets).
     - Brand is the single brand of the compatible models, otherwise Generic. Code is `BRAND-PNNNN`. No prices.
   - **Compatibility:** links come from the Compatibility sheet. Models are matched with the same brand/model mapping as `seed_products.py`, and their `catalogue_ref` is stamped.
   - **Standard sets:** each Handset with no standard set gets the six slots Li-on Battery, Belt Clip, Antenna, Charger Adaptor, Charger Tray and Leather Carrying Case.
     - A slot has a default only when exactly one compatible accessory fits. The battery slot also accepts an Intrinsically Safe Battery, and the case slot also accepts a Waterproof Carrying Case.
     - Other slots stay empty. Existing sets are never changed.
   - Re-running is safe. Upserts use `catalogue_ref`, and links are only added.
8. **Change log.** Accessory fields go to `product_audit`. Compatibility, standard-set and kit changes go to `accessory_master_audit` (entity, entity id, action, actor, time, old → new). They are readable at `GET /accessories/{id}/history`, `GET /products/{id}/accessory-history` and `GET /kits/{id}/history`. Nothing is hard-deleted: accessories and kits are deactivated. Links, slots and kit items are replaced as a set, and the old set stays in the log.
9. **Deactivation.** A deactivated accessory or kit is not offered by `quote-options`, cannot be a slot default or kit item, and cannot be picked in a new quotation (6c). Saved quotations keep it in their snapshot.
10. **Roles.**
    - Every master write, every list, export, import and history: Admin and Store Manager.
    - `GET /products/{id}/compatibility`, `GET /products/{id}/standard-set`, `GET /products/{id}/quote-options` and `POST /kits/{id}/expand`: also Sales, Sales Manager and SDE (read-only).
11. **Quotation snapshot columns.** Added now, used in 6c: `quotation_items.inclusions` (JSONB list of included accessories), `origin` (JSONB, source and default values) and `link_key`, which ties kit and extra lines to their main line across replace-all saves.
12. **Master screens (6b-2).** These screens are open to Store Manager and Admin and sit under Master data:
    - **Accessories:** list, add/edit and deactivate. One Excel import page handles both accessories and compatibility, each dry run first. There are exports for both.
    - **Kits:** list, add/edit with items, and deactivate.
    - **Products → Accessories** (`/products/{id}/accessories`), per model:
      - the compatibility checklist, with a warning when the model is unverified;
      - the standard-set editor: slots in order, with defaults limited to compatible active accessories of the slot's type, and a live "along with …" preview;
      - the change log.
    - The Products list hides accessories (`GET /products?accessories=false`).
    - Every screen shows its change log as who, when and old → new. Kit items are logged by product code.
    - Phase 6c: the standard-set log reads one line per change ("Added slot Battery: KENWOOD-P0401 (qty 1)", "Changed default Charger Tray: X → Y", "Removed slot Belt Clip", plus qty, rename and order lines). It is formatted from the stored before / after slots; the audit rows are unchanged.
13. **Quotation line snapshot (6c).** A quotation line may carry:
    - `inclusions`: the accessories printed in "along with …", each with slot type, label, inclusion label, product id and code, name, qty and `source` (`default`, `swapped` or `extra`);
    - `origin`: `{source: standard | kit | extra, kit_id, kit_item_id, link_key, units, kit_name, default}`, where `default` holds the values the form filled in (description, unit, rate, HSN/SAC, remark, inclusions, and quantity for kit lines);
    - `link_key`: ties a main line to its charged extras and kit lines across replace-all saves.

    They are stored as sent, copied by revisions, and recorded by the F23 draft history (`inclusions`). The master is never read again for a saved line, and a quotation never writes the master.
14. **Filling the form.** Picking a model calls `quote-options`:
    - the slots with a default become the line's inclusions, in slot order, and the line gets `origin.source = standard`;
    - a model without slots stays an ordinary line (no origin) but gets a link key for kits;
    - the Accessories panel offers, per slot, only the compatible active options of its type (every active accessory of the type for an unverified model, with a warning) and × to remove it;
    - **+ Add extra** offers the compatible extras not yet on the line. *Charged separately* (the default) inserts a priced line directly under the main line, in the same group, with the master rate (rental price on a Rental part, sale price otherwise, blank when missing) and the same link key. *Included* adds it to the inclusions with `source = extra`.
15. **Kits in the form.** After a product is picked or its quantity changes, each applicable kit is offered as "Add <kit> (x<qty>)?". Yes expands the kit for the main quantity:
    - the lines go into the first part of the kit's sale type; when there is none, that part is created with the kit's part title and placed first, as Part A, and the other parts move down a letter;
    - they go into a new group titled with the kit name, or replace this kit's earlier lines for the same main line;
    - when the main quantity later differs, "Update <kit> quantities to x<n>?" rescales only the kit lines' quantities. Rates, typed or not, are kept.

    Every line stays fully editable.
16. **Save-time check.** On create and on every draft edit:
    - every inclusion and every extra line must be compatible with its main line's model (the main line is the line with the same link key that is not a kit or extra line). The check is skipped for an unverified model;
    - every inclusion, extra line and kit line must be an active product;
    - products already on the stored draft (and so copied from the quotation it was revised from) are exempt, so older quotations keep their accessories;
    - a violation returns 422 with readable text, for example "Rental Charges for Walkie-talkie: Foreign battery is not compatible with Kenwood NX-3220".
17. **"changed" tag.** On read, each line with an origin gets `changed` and `changed_fields`: the fields in `origin.default` that now differ, plus `inclusions` when a slot was swapped, removed or added, or when the line carries an Included extra. A line typed by hand, or saved before 6c, is never "changed". The form shows the tag live; the detail page shows it with the fields as a tooltip, the inclusions with "(swapped)" and "(included extra)" markers, and kit / extra labels, so approvers see them in Pending Approval.
18. **Blank rate.** A missing master price is never auto-filled (DD-010), so a Draft line may keep a blank rate (migration 022):
    - it counts as 0 in totals, the SOR prefill and the PO check, and the PDF prints its rate and amount cells empty;
    - the form shows it in red and lists the lines above Save; the draft can still be saved;
    - Submit for approval is refused while any rate is blank: the detail page disables the button with the line numbers, and `POST /quotations/{id}/status` (Draft → Pending Approval) returns 422 "Rate is blank on Part A 06, …".

    The PDF prints a radio line as "<description>, along with <labels joined with commas>." (`parts.described`, shared with the API's `inclusions_text`).


### DD-015 addendum: Phase 6d fixes (decided by the owner, 2026-12-03)

19. **Line identity in the form.** Each form row has a client-only row id (never sent). Edits, focus, extras and kit prompts address a row by that id or by its `link_key`, never by its position, because kits and extras insert rows, drop blank rows and can add Part A. Which kit prompts a line shows (offered, dismissed) is form state keyed by `link_key`.
20. **Letter attendees.** An Admin is never an attendee: not offered (`GET /quotations/attendee-options`), dropped on save, and left out of the printed "your discussion with …" names, also for attendee lists saved earlier. The default attendee is the quotation sender: the user writing it, or the enquiry owner when that user is an Admin. A new quotation pre-selects that user, and a body generated with no attendee names them.
21. **Multi-part intro.** With several parts the letter body ends at the thank-you line. Only "Further in continuation to your requirement, we are pleased to quote for:" and the part list follow. A single-part letter keeps "We have pleasure in quoting for the same as under:". A body saved earlier with that line prints without it on a multi-part quotation; the saved text itself is not changed.
22. **Validity days.** Every term containing "valid"/"validity" with a number of days ("This offer is valid for 60days …") takes the quotation's `validity_days`, on every part (Outright Sale and Rental). It is applied when terms are generated and on every draft save, so a change of validity days updates the clause and is recorded in the F23 history. Printing reads only the snapshot.
23. **Outright Sale Payment.** An Outright Sale part without a Payment choice gets "Advance" (the existing Payment option). Its "Payment: …" line is always its last term (after Billing), when generated, when saved and when printed. Rental and other sale types keep master, then Payment, then Billing.
24. **Security deposit (Rental parts, migration 023).**
    - `product_categories.deposit_per_unit` (Handset 5,000, Base Station 8,000, Amplifier 10,000, others 0) with an optional `products.deposit_per_unit` override. Store Manager and Admin edit them (`PATCH /products/categories/{id}`, the product form). Category changes are audited in `product_category_audit`, product changes in `product_audit`.
    - Each product line of a Rental part snapshots its deposit per unit (`quotation_items.deposit_per_unit`): kept from the stored part for the same product, else read from the master on save.
    - Part deposit = Σ quantity × deposit per unit (duration does not count), recalculated on every save and live in the form. No GST is charged on it: CGST/SGST are on the Rental Charges only, also when the deposit is overridden.
    - Sales may override it (`deposit_overridden`). The part then shows a "changed" tag with the computed value in its tooltip, in the form and on the detail page. "Use computed" returns to the automatic value.
    - Outright Sale parts carry no deposit. Other sale types keep the typed value as before.
25. **Duplicate products.** `scripts/report_duplicate_products.py` (read-only) lists active Base Station and Amplifier products and the suspected duplicate groups (same model token or same name). The Store Manager decides what to deactivate.

---

## DD-016: Owner feedback before 7g: customer block, phones, enquiry numbers, subject templates, validity, part types, accessory checkboxes, per-part PDFs

- **Status:** Decided, 2026-12-03 (owner feedback B1–B8). Plan and progress: `docs/PHASE7_PREP_PLAN.md`.
- **PRD:** §6 (enquiries), §10 (quotations), §23 (audit). Builds on DD-011 (terms), DD-012 (letter and .eml), DD-014 (parts) and DD-015 (accessories).
- **Migration:** `backend/migrations/024_boss_feedback.sql` (add-only, run by the owner after a backup).
- **Implemented in (B1–B3):**
  - Backend: `backend/app/modules/enquiries/contact.py` (phone rules and `check_contact_update` for edits), `schemas.py`, `utils.py` (counter), `service.py`, the PUT check in `backend/app/api/v1/endpoints/enquiries.py`, and the "Kind Attn. / Ref.:" line in `quotations/templates/quotation.html` (fed by `pdf_service.get_quotation`).
  - Frontend: `frontend/src/lib/contact.ts`, `EnquiryCreatePage.tsx`, `EnquiryDetailPage.tsx`.
  - Tests: `backend/tests/test_dd016_enquiry_contact.py`, `backend/tests/test_e2e_dd016.py` (monthly sequence and 24 concurrent creators on PostgreSQL), `frontend/tests/contact.test.ts`.
- **Implemented in (B4–B5):**
  - Backend: `subject_template` entity and `/quotation-terms/subject-templates` routes in `backend/app/modules/quotation_terms/service.py`, `schemas.py` and `backend/app/api/v1/endpoints/quotation_terms.py`, and the `le=120` limits in `quotations/schemas.py` and `TermsPreviewIn`.
  - Frontend: `frontend/src/pages/admin/SubjectTemplatesPage.tsx` (menu "Quotation subjects"), the template dropdown and validity check in `QuotationForm.tsx`, and `orderedSubjects` / `validityError` in `lib/quotationForm.ts`.
  - Tests: `backend/tests/test_dd016_subjects_validity.py`, `frontend/tests/dd016Quotation.test.ts`.
- **Implemented in (B7):**
  - Backend: `QuotationCategory` in `quotations/schemas.py` (parts limit 26), `is_outright`, `OUTRIGHT_SALE_TYPES` and `LETTERS` A–Z in `quotations/parts.py`, `CATEGORY_FIELDS` and `payment_last` in `quotation_terms/engine.py`, `MasterTermIn.applicable_accessories`, `_part_deposit` in `quotations/service.py`, and the freight row and part letters in `quotation.html`.
  - Frontend: `QUOTATION_CATEGORIES` and `TERM_APPLICABILITY` in `api/constants.ts`, and `isOutright`, `SALE_TYPES`, `SALE_TYPE_OPTIONS`, `saleTypeLabel`, `partLetter` and `MAX_PARTS` in `lib/quotationForm.ts`. Used by `QuotationForm.tsx`, `QuotationPartCard.tsx`, `ItemPickers.tsx` and `MasterTermsPage.tsx` (new "Accessories (Outright)" column).
  - Tests: `backend/tests/test_dd016_part_types.py`, the e2e test `test_accessories_part_terms_and_subject_templates`, and `frontend/tests/dd016Quotation.test.ts`.
- **Implemented in (B6):** frontend only. `frontend/src/pages/quotations/LineAccessories.tsx` (checkboxes), `extraChoices` and `removeExtra` in `frontend/src/lib/accessoryForm.ts`, wired in `QuotationPartCard.tsx`. Tests are in `frontend/tests/accessoryForm.test.ts`. The backend save-time check (DD-015 rule 16) and the "changed" rule (rule 17) are unchanged.
- **Implemented in (B8):**
  - Backend: `OutlookDraftIn.pdf_mode`; `only_part`, the `_ONLY_PART` marker and `generate_part_pdfs` in `quotations/pdf_service.py` (adapter only, `pdf_service_original.py` untouched); `part_attachment_name` and multi-attachment `build_eml` in `quotations/letter.py`; `confirm_sent(..., pdf_mode, attachments)` and `email_draft_defaults` (`part_count`, `attachment_names`) in `quotations/service.py`; and the `/outlook-draft` endpoint.
  - Frontend: the PDF attachments option and attachment list in `SendQuotationForm`, and the "Sent as …" history line on `QuotationDetailPage.tsx`.
  - Tests: `backend/tests/test_dd016_send_per_part.py`.
  - Also raised: `BodyPreviewIn.part_count` limit to 26 (missed in B7).

**Rules.**
1. **Customer block (B1).** Column names stay. Only labels and print change.
   - "Company name" (required) is `sales_enquiries.customer_name`. It prints after "M/s.".
   - "Site name" is the existing `site_name`. The enquiry form no longer has a separate company input.
   - The contact person (`contact_person`) prints on a new line "Kind Attn. / Ref.: <name>, <designation>". "Designation" is the new `contact_designation`.
   - **Legacy precedence.** An enquiry saved before DD-016 may still have `company_name`. When it is set, it keeps printing after "M/s." exactly as before, so issued quotations reprint unchanged. New enquiries never set it. This is the template's existing `customer_company or customer_name` precedence, kept as is.
   - The API still accepts `company_name` for older clients.
2. **Phones and email (B2).**
   - Mobile (`phone`) has a country code (`phone_country_code`, default +91). The mobile is stored as digits only. With +91 it must be exactly 10 digits. Other codes need 4–14 digits.
   - Landline (`landline_number`) allows digits, spaces, `-`, `(`, `)` and `+`, with 6–15 digits in total.
   - At least one of mobile or landline is required, on create and after any edit, otherwise 422.
   - An edit checks a new mobile against the merged country code. A stored free-text mobile (older row) is left alone, but changing only its country code asks for the mobile to be re-entered.
   - Email is required and must be a valid address.
   - Older rows are read as stored: free-text phones and no code.
3. **Enquiry number (B3).**
   - Format `ENQ-MMYYYY-NN`, for example `ENQ-122026-01`. The month is taken in Asia/Kolkata. The sequence restarts each month and uses at least 2 digits (`-100` after `-99`).
   - The next value comes from `enquiry_number_counters` (one row per month), incremented by an upsert inside the create transaction. The row lock serializes concurrent creators, and a rolled-back create leaves no gap.
   - Existing numbers never change.
   - **Quotation numbers** (`QT-MMYYYY-NN`) are **deferred** until the owner confirms. Today's `QT-YYYYMM-XXXXXX` and `-Rn` stay.
4. **Subject templates (B4, covers 7h).**
   - Admin manages `quotation_subject_templates`: text, optional sale-type hint, order and active flag. They are deactivated, never deleted. Duplicate text returns 409. Each write logs a `quotation_terms_audit` row (entity `subject_template`).
   - Sales, Sales Manager and SDE read the active ones (`GET /quotation-terms/subject-templates`; only Admin may pass `active_only=false`). The quotation form offers them in a dropdown, listing templates for the first part's sale type first. Picking one copies the text into the subject, which stays editable.
   - The quotation stores only its own subject text.
   - Seeded with: "Quotation for Rental of Walkie-talkies", "Quotation for Rental of Walkie-talkies, Base Station & Amplifiers", "Quotation for Outright Sale of Walkie-talkies", "Quotation for AMC of Walkie-talkies".
5. **Validity (B5).** `validity_days` must be 1–120, enforced in the form and by the API (422). This replaces the old upper limit of 365. Older quotations above 120 still read.
6. **Accessory checkboxes (B6).** In the quotation line's Accessories panel:
   - Each standard slot is a checkbox, ticked meaning included. Unticking removes the slot from the inclusions. A slot with alternatives shows its swap list while ticked.
   - Compatible extras are listed as unticked checkboxes, except accessories already filling a standard slot. Ticking one adds it as *Charged separately* (the DD-015 default) or *Included*, chosen beside it. Switching the choice on a ticked extra moves it. Unticking removes the inclusion or the charged line. An extra already on the line stays listed after it is deactivated, so it can still be unticked.
   - The DD-015 rule 17 "changed" tag is unchanged. A removed standard accessory still marks the line changed.
7. **Part types (B7).**
   - A part's sale type is one of: Rental, Outright Sale, Airtime/Frequency, AMC – CAMC (`CAMC`), AMC – NAMC (`NAMC`) and **Accessories (Outright)**. The stored values for AMC stay `CAMC` and `NAMC`. Enquiry categories are unchanged.
   - *Accessories (Outright)* behaves as an outright sale: sale price, Payment defaults to Advance and prints last, and GST is hidden by default in multi-part quotations. It takes its own T&C from the new master flag `applicable_accessories`, seeded from `applicable_outright_sale`, which Admin then tunes.
   - A quotation may have up to **26 parts (A–Z)**. The previous limit was 8.
8. **Separate PDF per part (B8).**
   - "Send quotation" offers *Combine all parts in one PDF* (as before) or *Separate PDF per part, same email*.
   - With separate PDFs, each part is rendered as its own quotation PDF: letter, "M/s." block, subject, the single-part intro, only that part's items and totals, its own terms and scope, and the closing and signature. All of them are attached to the one Outlook .eml draft as `Quotation_<number>_Part-<L>_<sale type>.pdf`.
   - The choice is stored on `quotations.send_pdf_mode` (`combined` or `per_part`). It is also written into the Sent row of `quotation_status_history.changes` as `{pdf_mode, attachments}`, together with the attachment names. That row is the audit record, and the history shows it as "Sent as separate PDFs (one per part): …". A send through "Mark sent" (another channel) stores no mode.
   - Each per-part PDF keeps the quotation's subject, number and letter. Its body uses the single-part intro, and it shows only that part's items, totals, terms and Scope of Work, with no part index and no "Part A:" heading.
   - A single-part quotation always gets one PDF.
   - Sending parts as *separate quotations* stays a later item.

---

## DD-017: QA round 1 step 1: Outlook draft is not a send, mobile input, line category

- **Status:** Decided, 2026-12-04 (owner QA report `Airtech_ERP_Testing_Issue_Report_04_Dec_2026`, BUG-01 to BUG-04; audit H4 and M6 in `docs/AUDIT_2026-12-04.md`)
- **PRD:** §10 (quotations), §23 (audit). Amends DD-012 rule 5 and DD-016 rules 2 and 8.
- **Implemented in:**
  - Backend: `record_outlook_draft`, `pending_outlook_draft`, `confirm_email_sent`, `present_quotation` and `_fetch` in `backend/app/modules/quotations/service.py`; `EmailSentConfirmation` in `schemas.py`; `outlook-draft` and the new `POST /quotations/{id}/mark-email-sent` in `backend/app/api/v1/endpoints/quotations.py`; `clean_mobile` in `backend/app/modules/enquiries/contact.py`.
  - Frontend: `quotationStatusLabel` (`src/lib/quotation.ts`), the Outlook draft notice and `EmailSentDialog` in `QuotationDetailPage.tsx`, the Mobile fields in `EnquiryCreatePage.tsx`, `mobileError` in `src/lib/contact.ts`, and `itemRowFromSaved` in `src/lib/quotationForm.ts`.
  - Tests: `backend/tests/test_qa_step1.py`, updated `test_quotation_send.py` and `test_dd016_send_per_part.py`; `frontend/tests/qaStep1.test.ts` and `contact.test.ts`.

**Rules.**
1. **Outlook draft and Mark as sent (BUG-01).**
   - No new status is added. A quotation in `Pending Approval` with approval `Approved` or `Not Required` is shown as **"Ready to send"** (display label only).
   - `POST /quotations/{id}/outlook-draft` keeps the send rules (`assert_sendable`, 409) and renders the PDFs first. It then writes **one history row only**: status unchanged (previous = new), note "Outlook draft generated for …", and `changes = {kind: "outlook_draft", to, cc, follow_up_at, pdf_mode, attachments}`. That row is the audit record. Status, `sent_at`, the enquiry status and follow-ups are not touched.
   - `Quotation.outlook_draft` is the latest such row written since the quotation's last status change, or null. The UI then shows "Outlook draft created … for …" with a **Mark as sent** button.
   - **Mark as sent** asks "Did you send the email to the customer?". Yes calls `POST /quotations/{id}/mark-email-sent` with `{sent_at?, follow_up_at?, notes?}`. It applies the send rules, and returns 409 when no draft is pending. It then records the send through `confirm_sent`: status Sent, `sent_at` (now by default), channel Email, recipient = the draft's To addresses, follow-up = the time sent, else the draft's. The Sent history row keeps `{pdf_mode, attachments}` from the draft, so DD-016 rule 8 still shows "Sent as …".
   - The enquiry status sync (`quotation_sent`) and the DD-007 follow-up happen **only** on this real send.
   - Generating a new draft before marking it sent replaces the pending one. "Mark sent (other channel)" (`POST /sent`) is unchanged.
   - Roles: Admin, Sales, Sales Manager and SDE, with the usual row scoping (a hidden quotation returns 404).
2. **Mobile input (BUG-02).** On the new-enquiry form, "Country code" and "Mobile number" are two labelled inputs on their own row, each with its own error. They sit side by side from the `sm` breakpoint and stack on a phone. The number input always fits 10 digits.
3. **"Digits only" message (BUG-03).** The mobile is checked after removing the separators (space, `-`, `(`, `)`). Input made only of separators counts as blank, so the mobile-or-landline rule applies. "Mobile number may contain digits only" appears only when other characters are present. The backend (`clean_mobile`) and the form (`mobileError`) follow the same rule.
4. **Line category (BUG-04).** `quotation_items` has no category column, and none is added. When a quotation is read, each line's `category_id` and `category_name` come from its linked product (`LEFT JOIN products`, `product_categories`). The edit form restores the category picker from it after save, reopen and revision. These values are read-only and never written to the line. A free-text line (no product) has no category, so its picker opens empty.

---

## DD-018: Quotation PDF in the reference Rental format

- **Status:** Decided, 2026-12-04 (owner QA round 1, step 2). The reference is the owner's latest Trunking Rental quotation in `docs/reference/formate/` (git-ignored, customer document), called **the reference Rental format** here.
- **PRD:** §10 (quotation PDF). Amends DD-013 (damage table, scope title), DD-014 (columns, tax rows) and DD-016 (signatures).
- **Implemented in:**
  - `backend/app/modules/quotations/templates/quotation.html` and `quotation.css` (DD-018 block at the end).
  - `pdf_service.py`: `print_fields`, `joined_lines`, `location_lines`, `line_note`, `part_tax_rows`, `styled_terms`, `_prepare_scope`, and the `format_date` / `format_duration` overrides defined after the preserved renderer is exec'd. `pdf_service_original.py` is unchanged.
  - `scope.build_scope`. `tax_type` in `quotations/schemas.py`, `frontend/src/api/constants.ts` (`TAX_TYPES`, `TAX_TYPE_LABELS`) and the form's select.
  - Tests: `backend/tests/test_dd018_pdf_format.py`, which uses `tests/reference_rental.py` (the reference content with a placeholder customer).
- **Target:** the reference content prints in **≤ 5 pages**. A test renders it through Chromium and counts the pages; it is skipped when Chromium is not installed.

**Rules (print only: no stored text is rewritten, and saved quotations re-print in the new look).**
1. **Line notes.** A line's note prints under its description as a yellow-highlighted, bold "**Note:**" followed by the text. A "Note:" the user typed is not printed twice. The note field itself arrives with the STEP 3 migration. The Remark column prints only when a line of the part has a non-blank remark.
2. **Fit and columns.**
   - The body, items table and clauses are 10.5 pt, with tighter cell padding, top-aligned cells and unshaded totals.
   - Rental headers are "Sr. No. / Product Description / Basic Rate / Per month / Per Unit / Qty. / No. of Months / Amount". Other sale types use "Qty." as well.
   - Headers wrap at spaces only, never mid-word.
3. **Text clean-up.**
   - A leading "•", "-", "–", "*" (and similar) is removed from location lines, because the list prints its own bullet. Empty lines are dropped.
   - In the letter body, a blank line separates paragraphs and a single line break prints as a space.
4. **Numbers and header.**
   - Whole quantities and months are zero-padded ("10 Nos.", "03 Months", "01 Month").
   - The date prints dd-mm-yyyy, taken in Asia/Kolkata.
   - "(Public Mobile Radio Trunking Services)" prints under the CIN in the letterhead on every page.
5. **Tax display [DEFAULT].**
   - `tax_type` is one of **`GST`** (default: one "GST@18%" row), **`CGST/SGST`** (two rows of half the rate, rounding paise on SGST) or **`IGST`** (one row).
   - The tax amount is the same for all three.
   - Saved quotations with `GST` now print the single row. Choose CGST + SGST to get the split.
   - The column is VARCHAR(20), so no migration is needed.
6. **Terms styling.**
   - "Payment:" and "Billing:" labels are bold.
   - The company name is bold in term 1.
   - The preventive-maintenance term is in italics.
   - The "Note: Kindly read the scope of work…" term is highlighted in yellow.
   - The wording and order of the saved terms are not changed. Reordering the terms is a later item.
7. **Scope page.**
   - The title is "General Guidelines / Scope of Work" (underlined). The stored default subtitle "RENTAL EQUIPMENT" prints as "(For Rental equipment)".
   - New Rental quotations, and the form's scope preview, get **all 26 damage rows** (DD-013's equipment filter is kept only as a helper).
   - Saved quotations print the rows of their stored snapshot.
   - The table note prints as "**Note:** Above quoted rates…".
8. **Signatures [DEFAULT].** "Seal & Signature" (regular weight) is printed over each party's bold name: Airtech Solutions India Private Limited, and the customer.
9. **Layout safety.**
   - Rows of the items table and the damage table never split across pages, and both table headers repeat on a new page.
   - The totals and the signature block never split.
   - The signature block is always the last thing in the document.

---

## DD-019: Rental by days or months, deposit from 30 days, Rental totals order, line notes

- **Status:** Decided, 2026-12-04 (owner QA round 1 step 3: REQ-01, REQ-02, BUG-06, and the line note from DD-018).
- **PRD:** §10 (quotations), §9 (product master). Amends DD-010 (product prices), DD-014 (totals rows) and 6d (security deposit).
- **Migration:** `backend/migrations/025_rental_days_and_line_notes.sql`. It only adds columns:
  - `products.rental_price_daily NUMERIC(12,2)`
  - `quotation_parts.duration_unit VARCHAR(10)`
  - `quotation_items.note TEXT`

  `quotation_items.duration_unit` and `rate_unit` already existed (migration 014) and are reused. Existing rows stay NULL, and NULL means **month**, so saved quotations total and print exactly as before.
- **Implemented in:**
  - Backend:
    - `quotations/parts.py`: `line_days`, `deposit_total`, `rate_unit_for`.
    - `quotations/service.py`: `_build_part`, `_insert_items`, `_insert_parts`, `_assemble_parts`, and the F23 keys.
    - `quotations/schemas.py`: `DurationUnit`, `duration_unit` and `note`.
    - `quotations/pdf_service.py` (`duration_label`, `rental_headers`, `rental_with_tax`) and `templates/quotation.html`.
    - `products/schemas.py` and `products/service.py`.
  - Frontend:
    - `src/lib/quotationForm.ts`: `productRate`, `priceMissing`, `setRowUnit`, `lineDays`, `computedDeposit` and the payloads.
    - `src/lib/totals.ts`: `totalsRows`.
    - `QuotationPartCard.tsx`, `QuotationDetailPage.tsx`, `QuotationForm.tsx`, `ProductFormPage.tsx` and `ProductListPage.tsx`.
  - Tests: `backend/tests/test_dd019_rental_days.py` and `frontend/tests/qaStep3.test.ts`.

**Rules.**
1. **Days or Months (REQ-01).**
   - Each Rental line has a unit, `day` or `month`, set with a Days/Months switch next to its duration. The part stores a default unit (`quotation_parts.duration_unit`) that new lines take, and "Apply to all lines" sets it on every line.
   - The server gives a Rental line without a unit the part's default, and fills a blank `rate_unit` with "per day" or "per month".
   - Other sale types store no unit. Rental lines are always per day or per month, whatever the product's `rental_period_unit`.
2. **Daily price [DEFAULT].**
   - `products.rental_price_daily` is a separate, optional price per day. It is on the product form, the list ("₹ /day"), and the Excel import/export (column `rental_price_daily`, also read from "Rental price per day"), and it is audited like the other prices.
   - It is **never calculated** from the monthly price. When it is blank, a Days line shows "Daily price missing" in red and its rate stays blank (DD-015 6c: Submit for approval is refused until the rate is entered).
   - Switching a line's unit re-prices it from the master, unless the user typed the rate.
   - The daily price is not part of the product list's "price missing" filter. The API returns `rental_price_daily_missing` instead.
3. **Deposit from 30 days (REQ-02).**
   - A line's period is duration × 1 for days, or × 30 for months (NULL counts as month).
   - The computed deposit is Σ quantity × deposit per unit over lines of **30 days or more** (rule applied per line [DEFAULT]). A short rental therefore computes ₹0, and with no deposit the refund clause is left out of the scope.
   - Sales may still override the deposit. The override is kept and tagged "changed", as in 6d.
   - No GST is charged on the deposit.
4. **Rental totals order (BUG-06) [DEFAULT].**
   - A Rental part with a deposit prints, in this order:
     1. Rental Charges
     2. GST@18% on Rental Charges
     3. **Total Rental Charges (incl. GST)** (= taxable + GST)
     4. **Refundable Security Deposit (no GST)**
     5. **Total Amount Payable (incl. refundable deposit)**
   - With no deposit, the rows stay as in the reference Rental format: Total Basic Amount, GST, Grand Total.
   - The deposit is never inside a "Basic Amount" on screen or in print.
   - The form, the detail page (from the shared `totalsRows`), the combined PDF and the per-part PDFs all use this order.
   - Display only: the stored part and header totals keep their meaning and values. The amount payable is the stored `total_amount`.
5. **PDF labels.**
   - The duration prints as "03 Days", "01 Day" or "12 Months".
   - A part whose lines are all in days titles its columns "Basic Rate / Per day / Per Unit" and "No. of Days". All months keep "Per month" and "No. of Months".
   - A mix uses "Basic Rate / Per Unit" and "Duration", with "per day" or "per month" printed under each rate [DEFAULT].
6. **Line note.**
   - `quotation_items.note` (max 1,000 characters) is typed per line ("Note, remark and locations") and prints under the description as a bold, yellow "Note:" (DD-018 rule 1).
   - It is shown on the detail page, copied into revisions and recorded in the draft-edit history, as are the line and part units.

---

## DD-020: Never lose a dirty quotation form on 401 (sliding session and local draft)

- **Status:** Decided, 2026-12-04 (owner QA round 1 step 4; audit H3 in `docs/AUDIT_2026-12-04.md`, partly). No migration.
- **PRD:** §23 (security), §10 (quotations).
- **Implemented in:**
  - Backend: `POST /auth/refresh` in `backend/app/api/v1/endpoints/auth.py`.
  - Frontend:
    - `src/auth/session.ts`: `shouldRefresh`, `returnPath` and the timing constants.
    - `src/auth/AuthContext.tsx`: activity-based refresh, the expiry warning, and the return path on expiry.
    - `src/api/client.ts`: `setActivityHandler`.
    - `src/lib/formDraft.ts` (new).
    - `src/lib/quotationForm.ts`: `reviveFormValues`, `comparableValues`.
    - `QuotationForm.tsx`, `QuotationCreatePage.tsx`, `QuotationEditPage.tsx` and `LoginPage.tsx`.
  - Tests: `backend/tests/test_dd020_session_refresh.py` and `frontend/tests/qaStep4.test.ts`.

**Rules.**
1. **Sliding session.**
   - `POST /auth/refresh` takes a valid, unexpired bearer token and returns a new one with the full `ACCESS_TOKEN_EXPIRE_MINUTES`.
   - An expired or missing token gets 401, an unknown user 401, an inactive user 403.
   - It is not audited [DEFAULT]: there is no business action.
   - The UI renews the token when the user is active (key press, click or a successful API call), less than 15 minutes are left, and the last attempt was at least a minute ago.
   - An idle session still ends when its token expires. 2 minutes before that, a banner offers "Stay signed in".
2. **Local draft [owner choice: localStorage].**
   - The quotation create and edit forms keep a copy in `localStorage` under `airtech.draft.<user id>.quotation:new:<enquiry id>` or `…quotation:edit:<quotation id>`, with the time saved and, on edit, the quotation's `updated_at`.
   - The copy is written about 1 second after a change the user made, immediately on Save (so a 401 on Save never loses the form), and when the tab is closed.
   - Values filled in automatically when the form opens (letter body, scope) do not count as changes.
   - The copy is removed after a successful save, on Discard, on a confirmed Cancel, and after 7 days.
   - Other users never see it in the app, but it stays in that browser until then.
3. **Restore.**
   - Opening the same form with a draft that differs from the opened values shows "Unsaved changes from … were found on this device. [Discard] [Restore]". The form is disabled until the user chooses, so a waiting draft is never overwritten.
   - Restoring gives rows and parts fresh client ids (link keys are kept).
   - On edit, if the quotation was saved after the draft was made, the banner warns that restoring and saving will replace those changes.
4. **Leaving.**
   - Closing or reloading a dirty form shows the browser's leave-page prompt.
   - Cancel on a dirty form asks "Discard unsaved changes?".
   - In-app navigation is not blocked, because `BrowserRouter` has no blocker. The draft covers it.
5. **Return after sign-in.** An expired session goes to `/login?expired=1` with the current path and query as `from`, so signing in returns to the same form and its Restore banner. When drafts exist, the expiry notice says the unsaved quotation changes are kept on this device.
6. **Later.** The audit's 15-minute inactivity logout and user management (H5) are not part of this decision.

---

## DD-021: Format fixes from the reference Rental comparison, and the Rental deposit switch

- **Status:** Decided, 2026-12-04 (owner format review #16–#18; owner decision: the deposit defaults to **Auto**).
- **PRD:** §10 (quotation PDF), §9 (product master). Amends DD-018 rule 3 (letter line breaks), DD-014 (Product Code line) and DD-019 rule 3 (deposit).
- **Migration:** `backend/migrations/026_along_with_and_deposit_mode.sql`. It adds three columns and fills only empty category texts:
  - `product_categories.along_with_text`
  - `products.along_with_text`
  - `quotation_parts.deposit_mode`

  It seeds the Amplifier and Base Station "along with" text where it is still empty.
- **Implemented in:**
  - Backend:
    - `pdf_service.py`: `printed_blocks`, `print_product_code_rules`, `shows_product_code`.
    - `templates/quotation.html`.
    - `products/service.py` (`_out`, `update_category`) and `products/schemas.py`.
    - `quotations/service.py`: `_deposit_mode`, `_part_deposit`, `form_defaults`.
    - `GET /quotations/form-defaults`.
  - Frontend:
    - `src/lib/quotationForm.ts`: `withAlongWith`, `depositModeOf`, `effectiveDeposit`, the payloads.
    - `QuotationPartCard.tsx` and `QuotationForm.tsx`.
    - `ProductFormPage.tsx`, and `CategoryAlongWith` in `CategoryDeposits.tsx`.
  - Tests: `backend/tests/test_dd021_format_fixes.py` and `frontend/tests/qaFormatFixes.test.ts`.

**Rules.**
1. **Letter paragraphs (#16).**
   - Within a blank-line block of the saved body, a single line break prints as a space only when the sentence continues.
   - A line ending in `,` `.` `:` `;` `!` or `?` ends a printed paragraph.
   - A line opening a letter paragraph also starts one: "Dear …", "Greetings…", "This is with reference…", "With reference…", "We take this opportunity…", "We have pleasure…", "We are pleased…", "Thanking…", "Thank you…", "With Regards…", "Yours…".
   - Caveat: a sentence wrapped right after a comma also breaks there. Type such text on one line.
   - The saved text and the email body are not changed.
2. **Product Code line (#17).**
   - "Product Code:" prints per sale type, read from the Admin configuration key `quotation.print_product_code`, for example `{"Rental": false}`. That is also the code default.
   - Sale types not listed print it. Rental, which follows the reference Rental format, does not.
   - It moves to the quotation style in G5.
3. **"along with" text (#18).**
   - Product categories, and optionally products, carry an "along with" text. The product's own text wins over the category's.
   - The seeds are:
     - Amplifier: "N-male Connectors, T-Connectors, Low Loss RF Cable, 7.5 DB Antennas & power Supply etc."
     - Base Station: "Microphone, DC Cable, Bracket, Connectors, RF Cables, Antennas & Power Supply etc."
   - Picking a product in a quotation fills the line description as "<description> along with <text>". It is an editable snapshot: saved quotations never change.
   - Leave the text empty where a DD-015 standard accessory set already prints the "along with" list (handsets), otherwise it prints twice.
   - Store Manager and Admin edit the category text on the products page. Changes are audited in `product_category_audit`: `category_updated`, while a change to the deposit alone stays `deposit_updated`.
4. **Rental deposit switch [owner decision: Auto].**
   - Each Rental part has "Deposit: Auto / None".
     - **Auto** is the DD-019 computation (≥ 30 days).
     - **None** charges ₹0 with no "changed" tag and no refund clause, for "Including Damages" quotes that carry a damage component in the rate.
   - A new part takes the Admin default `quotation.rental_deposit_default` (`auto` in code). The form reads it from `GET /quotations/form-defaults` (quotation writers only).
   - A saved part keeps its choice. Parts saved before DD-021 (NULL) count as Auto.

