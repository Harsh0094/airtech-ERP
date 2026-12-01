# Airtech ERP: Design Decisions

This file resolves items the PRD marks **PENDING DESIGN** (`docs/PRD_Sales_Order_Management.md`, §26). Code must follow it; anything not recorded here is still undecided and must not be guessed.

**Status key**
- **Decided:** approved by the product owner. Implement as written.
- **Proposed:** drafted for review (BUILD_PLAN Phase 0). Not yet binding.

DD-001 to DD-005 are recorded so far. The remaining §26 items (status codes and enumerations, numbering, tax policy, delivery status model, and others) are still open.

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
1. Only Draft quotations can be edited (`PATCH /quotations/{id}` returns 409 otherwise). Sent, Under Negotiation, Pending Approval and every closed status are read-only, so Under Negotiation → Sent re-sends exactly the content that was approved.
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
