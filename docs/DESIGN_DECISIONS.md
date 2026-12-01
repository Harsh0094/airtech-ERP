# Airtech ERP: Design Decisions

This file resolves items the PRD marks **PENDING DESIGN** (`docs/PRD_Sales_Order_Management.md`, §26). Code must follow it; anything not recorded here is still undecided and must not be guessed.

**Status key**
- **Decided:** approved by the product owner. Implement as written.
- **Proposed:** drafted for review (BUILD_PLAN Phase 0). Not yet binding.

Only DD-001 is recorded so far. The remaining §26 items (status codes and enumerations, numbering, tax policy, delivery status model, and others) are still open.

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

**Not covered by this decision.**
- Moving the enquiry to Quotation in Progress (still manual).
- Moving it to Order Rejected – Sales Follow-up on SOR rejection.
- What a re-submitted SOR after a rejection does to the enquiry status.
- Recording a Won date (§11).
- Enquiry status history (previous/new status, actor, time, reason, §6.4). There is no enquiry status-history table yet, so these automatic changes, like manual ones, are not recorded beyond `updated_at`. The triggering order action is audited in `sales_order_audit`.
