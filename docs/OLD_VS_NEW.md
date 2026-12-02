# Old backend vs current backend

This document compares the earlier backend in `docs/reference/old_backend_reference/` (FastAPI + SQLAlchemy + Alembic) with the current `backend/` (FastAPI + raw SQL + `migrations/*.sql`). For each feature it records what exists, what is missing, and whether to port it for the Sales & Order PRD. It also lists old behaviour that the PRD, `docs/DESIGN_DECISIONS.md` or our fixes have since replaced.

The old backend's Alembic migrations created the real PostgreSQL database, so several old tables are still there even though the current code never uses them.

**Conventions**

- **OLD** = `docs/reference/old_backend_reference/app/`. Old routes were mounted under `/api`.
- **CUR** = `backend/app/`. Routes are mounted under `/api/v1`.
- **MIG** = `backend/migrations/`.
- Status values: **Has** (equivalent or better), **Partly** (exists, with gaps), **Lacks** (absent).
- PRD references are sections of `docs/PRD_Sales_Order_Management.md`.

> **Fixed in Batch 1 (2026-12-01): users created by the old backend can log in again.**
>
> The old backend writes hashes as `pbkdf2_sha256$<iter>$<salt>$<digest>`. The salt and digest are URL-safe base64, and the salt is decoded to bytes before hashing (OLD `core/security.py:40-110`). The verifier in CUR `modules/auth/security.py` used to hash the salt *text* and compare with standard base64, so every old hash failed. It now follows the old algorithm, and `tests/test_password_compat.py` checks it with hashes produced by the old `hash_password`.

---

## 1. Summary

| Feature | Old | Current | Status | Recommendation | PRD |
|---|---|---|---|---|---|
| Quotations (lifecycle, revisions) | Postgres, owner-scoped mutations | Postgres, approval enforced | **Partly** | Port compare and required cancel/revision reasons | §10 |
| Quotation PDF | Jinja2 + Playwright, generated on demand | Same renderer via adapter, generated on demand | **Partly** | Pass terms through. Store PDFs per revision (new work) | §10.6, §25.3 |
| Master quotation terms | Table + Admin CRUD | none | **Lacks** | Port after a DESIGN_DECISIONS entry | §10.1, §20 |
| Quotation term options (Payment/Billing) | Table + Admin CRUD | none | **Lacks** | Port together with the templates | §10.1, §20 |
| Terms templates + snapshot | Table, lifecycle, snapshot on quotation | none (014 columns unused) | **Lacks** | Port after a DESIGN_DECISIONS entry | §10.1, §20 |
| Customers | CRUD, duplicate-name 409, delete guard | Create/read/update only | **Partly** | Port the duplicate check | §6.1, §21 |
| Customer contacts | Table, one-active-primary rule, soft deactivate | none | **Lacks** | **Port** (high) | §3.1, §6.1 |
| Customer sites | Model and table only, no API | none | **Lacks** | Port later (medium) | §3.1, §6.1 |
| Clients | Model and table only, no API | none | **Lacks** | Do not port | — |
| Customer PO/WO document upload | Upload with signature check, SHA-256, PO validations | PO/WO records with amendments + generic attachments | **Partly** | Port the validations and checksum. Add versioning | §12, §22 |
| Sales order requests | `sales_order_requests` + review | Replaced by SOR (`sales_order_records`) | **Has** (replaced) | Do not port | §13 |
| User management | List, create, edit role/status, last-Admin guard | Register (Admin), list active users | **Partly** | **Port** edit/deactivate and the guard | §4, §21 |
| First-admin setup | Unauthenticated `POST /users/setup-admin` | CLI `scripts/create_admin.py` | **Has** (different) | Keep the CLI | — |
| Password reset / change | Admin reset + self change | none | **Lacks** | **Port** | §23 |
| Activity log | `activity_logs` (login, logout, user changes) | Per-domain audit tables only | **Partly** | Port login and user-admin audit | §4.1, §23 |
| Outlook draft | `POST /outlook/draft` (Windows PowerShell) | none | **Lacks** | Do not port (email out of scope) | §3.2, §6.3 |
| Inventory / stock movements | Excel-backed | none | **Lacks** | Do not port | §3.1, §16 |
| Serial numbers | Excel-backed | none | **Lacks** | Do not port | — |
| Suppliers | Excel-backed | none | **Lacks** | Do not port | §3.2 |
| Purchase orders (supplier) | Excel-backed | none | **Lacks** | Do not port | §3.2 |
| Goods receiving | Excel-backed | none | **Lacks** | Do not port | §3.2 |
| Products / product master | Excel `Products`; Postgres `products` read-only | none (free-text item codes) | **Lacks** | Optional lookup only, pending a design decision | §3.3 |

---

## 2. Quotations

### Old

**Endpoints.** OLD `api/v1/endpoints/quotations.py`, prefix `/quotations`:

- `POST /`
- `GET /`
- `GET /{id}`, `GET /{id}/pdf`, `GET /{id}/history`, `GET /{id}/compare`
- `POST /{id}/revisions`
- `PATCH /{id}`, `PATCH /{id}/status`
- `POST /{id}/send-confirmation`
- `POST /{id}/cancel`
- `DELETE /{id}` (soft cancel)

**Access.**

- Every endpoint requires only a logged-in user.
- Mutations go through `get_accessible_quotation` (OLD `services/quotation_service.py:1304-1356`). It allows a role in `{"admin","accounts/manager"}`, or the enquiry's owner.

**Statuses.** Draft, Pending Approval, Sent, Under Negotiation, Won, Lost, Expired, Superseded, Cancelled.

**Revisions.** Append-only:

- A revision creates a new row with `revision_number + 1`, links to the root through `parent_quotation_id`, and requires a reason.
- The previous row is set to `Superseded`.
- The terms snapshots are copied to the new row (`quotation_service.py:1689-1821`).

**Other features.**

- `/compare` diffs two revisions.
- Cancelling requires a reason and records the cancel fields.
- Expiry is applied when a quotation is read (`:1123-1170`).

### Current

**Endpoints.** CUR `api/v1/endpoints/quotations.py`:

- `POST /`
- `GET /`, `GET /{id}`, `GET /{id}/history`, `GET /{id}/pdf`
- `PATCH /{id}`
- `POST /{id}/sent`, `POST /{id}/status`, `POST /{id}/approval`, `POST /{id}/revision`
- `/approval-rules` CRUD (Admin)

**Roles.** CUR `quotations.py:21-23`:

| Group | Roles |
|---|---|
| READ | Admin, Sales, Sales Manager, Order / Store, Accounts, SDE |
| WRITE | Admin, Sales, Sales Manager, SDE |
| APPROVER | Admin, Sales Manager |

**Approval is enforced.**

- Draft can only move to Pending Approval or Cancelled.
- `confirm_sent` accepts only Pending Approval (when approved or not required) or Under Negotiation (CUR `modules/quotations/service.py:638-656`).
- Rejecting the approval returns the quotation to Draft.
- Approval rules come from MIG `008`.

**Revisions** are append-only (`service.py:839-1047`).

### Gaps

1. No revision compare endpoint. PRD §10.6 requires comparing items, quantities, rates, taxes, terms and totals.
2. No dedicated cancel endpoint with a required reason. Cancelling goes through `/status`.
3. The revision reason is optional.
4. Terms snapshots are not copied to the new revision.
5. Under Negotiation → Sent does not require approval again (`service.py:643-646`, `731-732`). Resolved by DD-004: allowed only because non-Draft quotations cannot be edited.
6. ~~`POST /{id}/approval` does not call `_assert_quote_access`.~~ Fixed in Batch 1.

### Recommendation

- Port the compare endpoint.
- Require reasons for revision and cancellation.
- ~~Decide in DESIGN_DECISIONS whether re-sending from Under Negotiation needs approval again.~~ Done: DD-004.

---

## 3. Quotation PDF

### Old

- `services/pdf_service.py:230 generate_quotation_pdf` renders Jinja2 through Playwright/Chromium and streams the result.
- It renders the quotation's saved terms snapshot.
- It never stores the PDF. The only files written are temporary copies for Outlook.

### Current

- CUR `modules/quotations/pdf_service.py` runs `pdf_service_original.py` (the old renderer) through an adapter.
- The PDF is still generated on demand and is never stored.
- The adapter (`pdf_service.py:13-28`) sets `payment_terms`, `billing_terms` and `delivery_terms` to `''`. It never passes `master_terms_snapshot` or a terms template. As a result, only the free-text `terms_json` lines appear in the PDF.

### Gaps

PRD §10.6 says: "Retain PDFs linked to quotation, revision/version, generated date, and issued/sent history. Previous PDFs must not be silently overwritten." §25.3 and §25.5 say the same. Neither backend does this.

### Recommendation

- Store a PDF per revision when the quotation is sent, as an append-only record with a checksum. This is new work; there is nothing to port.
- Pass item-level payment and billing terms through the adapter.
- When the terms masters (section 4) exist, pass them through as well.
- Keep the adapter's patch lines byte-identical (see CLAUDE.md).

---

## 4. Terms: master terms, term options, terms templates

### Old (all three tables are still in the real database)

**`master_quotation_terms`** (alembic `b29d5f6cbcbd`)

- Columns: `term_name`, `term_text`, `applicable_{outright_sale, airtime_frequency, rental, camc, namc}`, `is_active`, `display_order`.
- API: `/master-quotation-terms`, with list, get, create, update, activate and delete. Every write uses `require_admin`.

**`quotation_term_options`** (`c679c721b1a6`)

- Columns: `term_type IN ('Payment','Billing')`, `term_value`, `is_active`, `sort_order`.
- API: `/quotation-term-options`, with `GET /` for any user. `sync-defaults`, create, update and activate are Admin only.

**`terms_templates`** (`e90c1ea16eef`, `4c086d934a64`, `edb4727e8802`)

- Columns: name, company, category, description, `terms_content`, `clauses`, `include_in_pdf`.
- Status is Draft, Active, Archived or Inactive. Only Active templates can be selected.
- `DELETE` is a **hard delete**.

**Snapshots**

- `quotations.terms_template_snapshot` and `master_terms_snapshot` (`0edcb1d33cda`) are built by `services/engines/quotation_terms_engine.py`.
- The engine picks active clauses by enquiry category and appends the chosen payment and billing options.

### Current

- None of the above exists.
- Terms are a free-text `terms: list[str]` stored in `terms_json`.
- MIG `014` re-added the old snapshot and template columns as nullable, but no code writes them.
- Items have `payment_terms` and `billing_terms` columns (MIG `000`), but there is no list of allowed values.

### Recommendation

Port the terms templates, the payment/billing options and the snapshot-on-quotation behaviour. Three conditions apply:

1. Add a DESIGN_DECISIONS entry first. The PRD only names "terms" as a quotation field (§10.1), and §20 lists no terms configuration.
2. Replace the hard delete with archive or deactivate (append-only rule).
3. Restrict edits to Admin. In the old code `require_admin` also admitted SDE; see section 10.

Reuse the existing tables with `CREATE TABLE IF NOT EXISTS` and `ALTER ... ADD COLUMN IF NOT EXISTS` migrations so the real database and fresh databases end up the same.

---

## 5. Customers, contacts, sites

### Old

**Customers.** OLD `api/v1/endpoints/customers.py`. Any logged-in user can list, create, update and delete.

- Duplicate company names are rejected with 409 (case-insensitive, trimmed).
- Delete returns 409 while other records still reference the customer.
- Create and update also create or update the primary contact in the same transaction.

**Customer contacts.** `customer_contacts`, `/customer-contacts`:

- Endpoints: list per customer, create, update, set primary, deactivate.
- The first active contact becomes primary automatically.
- Deactivation is a soft delete and promotes the oldest active contact.
- Alembic `161f6340c814` enforces the rules in the database:
  - A partial unique index `uq_customer_contacts_one_active_primary_per_customer`.
  - A CHECK that an Inactive contact cannot be primary.

**Enquiry contact.** `sales_enquiries.contact_id` has a foreign key to `customer_contacts`.

- Enquiry creation requires the contact to be Active and to belong to the customer (OLD `sales_enquiries.py:274-303`).
- The contact's details are copied onto the enquiry.

**Sites and clients.** `customer_sites` (nested Site/Building/Wing) and `clients` have models and tables but no endpoints.

### Current

- Customers: `POST`, `GET`, `GET /{id}` and `PUT` in CUR `api/v1/endpoints/customers.py`, backed by plain insert and update queries.
- There is no duplicate check and no delete.
- `customers` (MIG `000`) is the only table.
- `sales_enquiries.contact_id` exists without a foreign key and is stored without validation.

### Recommendation

1. **Port contacts (high priority).** Include the one-active-primary index, soft deactivation and the `contact_id` validation on enquiries. PRD §3.1 and §6.1 put customer, contact and site in scope.
2. **Port the duplicate check.** PRD §21 asks for warnings and review rather than a hard block, so return a warning plus an override.
3. **Sites: medium priority.** Port them when enquiry or delivery work needs a structured site. Today `site_name` and `site_address` are free text.
4. **Clients: do not port.** The PRD has no matching concept.
5. **Customer delete: do not port as a hard delete.** Use deactivation if anything.

---

## 6. Customer PO/WO document upload

### Old

**Table.** `customer_order_documents` (`08c41ae98844`) stores:

- the type (PO/WO), number, date and amount;
- the file name, `storage_key`, MIME type, size and SHA-256 checksum;
- the uploading user.

**Upload.** `POST /sales-enquiries/{id}/customer-order-documents/upload` (OLD `sales_enquiries.py:642`):

- streams the file;
- accepts only PDF, JPG and PNG, up to 10 MB;
- checks the file signature;
- computes a SHA-256 checksum.

**Recording the PO/WO.** `POST .../customer-order-documents` (`:743`) enforces:

- The enquiry is not Won, Order Requested, Lost or Expired.
- The PO/WO number is unique per customer and type (case-insensitive).
- The quotation is the latest revision and is Sent or Under Negotiation.
- The amount is compared with the quotation total.

It then sets the quotation and enquiry to **Won**.

### Current

**PO/WO records.** `POST /orders/purchase-documents` (CUR `api/v1/endpoints/sales_orders.py:19`) stores a JSONB record in `sales_order_records` (MIG `001`).

- Amendments are append-only, which the old backend did not support.
- It does **not** check the quotation's status or whether it is the latest revision.
- It does not reject a duplicate PO number.
- It does not compare the amount (CUR `modules/sales_orders/service.py:94-101`).

**Files.** Generic `POST /attachments/{entity_type}/{entity_id}` (MIG `010`, 15 MB):

- Allows a wider list of extensions.
- Has no file-signature check, no checksum and no versioning.

### Recommendation

- Port the PO/WO validations: latest Sent or Under Negotiation quotation, duplicate number per customer and type, and an amount mismatch warning.
- Add file-signature sniffing and a SHA-256 checksum to attachments.
- Add version history. PRD §22 requires "validation, version/history".
- **Do not port the status side effect.** DD-001 says registering a PO/WO moves the enquiry to *PO Sent*, and *Won* comes when the SOR is approved.
- Keep the 15 MB limit from CLAUDE.md instead of the old 10 MB.

`sales_order_requests` and `/order-management` were replaced by the SOR module (`/orders/sor`, `sales_order_records`). Do not port them. One old rule is worth carrying over: SOR creation should require the quotation that the PO/WO was registered against. Current SOR creation does not check this (`sales_orders/service.py:143-170`).

---

## 7. User management, setup, password reset, activity log

### Old

OLD `api/v1/endpoints/users.py`, prefix `/users`.

**Setup** (no login required)

- `GET /setup-status`.
- `POST /setup-admin` creates the first Admin. It works only while the users table is empty.

**Session**

- `POST /login` checks that the account is Active, writes `last_login_at` and logs `LOGIN`.
- `GET /me`.
- `POST /logout` logs `LOGOUT`.

**User administration** (`require_admin`, which admits Admin **or SDE**)

- List all users, including inactive ones.
- Create a user. The password must be at least 12 characters.
- `PATCH /{id}` changes name, role or status. It blocks deactivating yourself, removing your own Admin role, and removing the last active Admin.
- `POST /{id}/reset-password` logs `ADMIN_PASSWORD_RESET`.

**Any user**

- `POST /change-password` requires the current password, and the new one must differ.

**Activity log**

- Table `activity_logs`: user, action, resource, details, IP, time.
- `POST /activity` for client events.
- `GET /activity` (Admin).

**Accounts**

- `users` has a case-insensitive unique index on email (`uq_users_email_lower`).

### Current

**Endpoints.** CUR `api/v1/endpoints/auth.py`:

- `POST /auth/register` (Admin only, no minimum password length).
- `POST /auth/login`.
- `GET /auth/me`.
- `GET /auth/users` (Admin, Sales Manager and SDE; active users only).

**Setup.** The first Admin is created with `scripts/create_admin.py`.

**Audit.** Each domain has its own table:

- `sales_order_audit`
- `sales_activity_history`
- `sales_configuration_audit`
- `sales_enquiry_assignment_history`
- `sales_report_exports`
- `sales_enquiry_status_history`

There is no general log, and nothing records logins or user changes.

**Other details**

- `last_login_at` (MIG `014`) is never written.
- Email lookup is case-sensitive (CUR `modules/auth/service.py:263`).

### Recommendation

**Port (high priority):**

- Editing a user's role or status, with the old self-protection and last-Admin guards.
- On deactivation, list the user's open enquiries, quotations and follow-ups and require them to be reassigned (PRD §21).
- Admin password reset and self-service password change.
- Audit of login, logout and user administration (PRD §23; §4.1 "SDE access is audited").
- Writing `last_login_at`.
- Case-insensitive email lookup and uniqueness.

**Do not port:**

- The unauthenticated setup endpoint. The CLI avoids exposing an unauthenticated route.
- A client-writable `POST /activity`. Audit should be written on the server.

---

## 8. Outlook draft

**Old.** `POST /outlook/draft` (OLD `api/v1/endpoints/outlook.py:90`):

- Renders the PDFs for up to 10 quotations into a temporary folder.
- Renders `quotation_email_body`.
- Runs `scripts/windows/send-quotation.ps1` to open an Outlook draft.
- Returns 501 on any platform other than Windows.
- Requires only a logged-in user, with **no ownership check**.
- Does not change the quotation's status.

**Current.** Nothing. `modules/quotations/templates/quotation_email_body.html` is left over and unused. Sending is recorded by hand with `POST /quotations/{id}/sent` and a channel.

**Recommendation: do not port.**

- PRD §3.2 puts email integration out of scope, and §6.3 says email notifications are excluded.
- CLAUDE.md lists email as out of scope.
- The feature depends on the server running Windows with Outlook.

If it is ever wanted, the safer route is a client-side `mailto:` link or a PDF download. It needs a separate approval first.

**Update (2026-12-02): superseded by DD-012.** The owner approved Outlook drafts only. The ERP now returns an `.eml` draft (`X-Unsent: 1`, PDF attached) that opens in the user's own Outlook, and records the send through the normal send logic. The PowerShell script is still not ported.

---

## 9. Inventory, serials, suppliers, purchase orders, goods receiving, products

### Old

Six routers read and write an Excel workbook (`db/excel_storage.py`, `data/airtech.xlsx`) rather than PostgreSQL:

| Router | What it does |
|---|---|
| `/inventory` | Opening stock, minimum and target levels, stock in/out, movement log |
| `/serial-numbers` | Statuses Available, Sold, Rented, Under Repair, Damaged, with history |
| `/suppliers` | GSTIN and PAN validation, `SUP-` codes |
| `/purchase-orders` | Draft → Approved → Partially Received/Received, `PO-YYYYMMDD-XXXXXX` |
| `/goods-receiving` | Receipt against a PO, over-receipt blocked, serials per unit |
| `/products` | Product list |

Further facts:

- Every one of these routers checks only that a user is logged in. None checks roles.
- `GET /inventory/` always returns null because the function has no `return` (OLD `inventory.py:143`).
- `/product-master` reads Postgres `products` and `product_categories`, read-only.
- The real database has no inventory, supplier, PO or GRN tables.

### Current

None of this exists.

- SOR items carry a free-text `product_code`.
- Deliveries track delivered and remaining quantities per item. They do not change stock or record serial numbers.

### Recommendation: do not port

- PRD §3.1 covers order and inventory *progress* and delivery milestones only.
- §3.2 puts automated procurement out of scope.
- §16 leaves the delivery and inventory status model pending.

The Excel-based code would need a full rewrite anyway. If item lookup is wanted on quotations and SORs, a read-only product master over the existing `products` and `product_categories` tables is a small, separate step, but it needs a DESIGN_DECISIONS entry first.

---

## 10. Old behaviour that contradicts the PRD or our fixes

These must not come back when porting.

**Quotations**

- **Sending without approval.** `confirm_quotation_sent` accepted **Draft** → Sent (OLD `quotation_service.py:2038-2051`). The owner could also move Pending Approval back to Draft through `PATCH /status` and then send. There was no approve endpoint and no approver role. Current: Draft → Pending Approval → approved → Sent, with rules and a Sales Manager or Admin approver (PRD §10.3).

**Roles and access**

- **SDE as a full Admin.** `require_admin` admitted `{"Admin","SDE"}` (OLD `core/security.py:320-328`). That covered user management, terms masters and password resets. PRD §4 gives SDE "Admin-like Sales access" that is audited and has **no business approval authority**.
- **Old role names.**
  - The CHECK allowed `Sales`, `Order / Store`, `Accounts`, `Admin`, `SDE`.
  - The code also tested `accounts/manager`, which the CHECK never allowed, so those branches were dead code.
  - There was no Sales Manager and no Store Team.
  - Accounts is not a PRD §4 role. Map roles to PRD §4 instead of reviving old names.
- **Visibility.**
  - Every user saw every customer and the full quotation list, while quotation detail pages were owner-scoped (inconsistent).
  - The old `Sales` role saw **no** enquiries.
  - SDE was scoped to its own enquiries, and Accounts saw only Lost ones.
  - Current follows PRD §4.1: Sales is scoped, and Admin, Sales Manager and SDE see everything.

**Enquiry and order flow**

- **When an enquiry becomes Won.** Recording a PO/WO set the quotation and enquiry to Won. DD-001: PO/WO → *PO Sent*, SOR approved → *Won*.

**History and limits**

- **Hard deletes.** `DELETE /terms-templates/{id}` deleted the row. This breaks the append-only rule.
- **Upload limit.** The old limit was 10 MB. The current limit is 15 MB.
- **Lost reasons.** The old list had 8 values and the current one has 10, worded differently. Rows in the real database may hold values outside the current `Literal`, so check them before tightening any constraint.

### Current code still out of line (open items, not caused by the old backend)

All six were fixed in Batch 1 (2026-12-01):

- ~~Order / Store and Accounts can read every enquiry and quotation without scoping.~~ Fixed: Store roles see only SOR-linked enquiries and quotations, and Accounts is read-only (DESIGN_DECISIONS DD-005).
- ~~`POST /quotations/{id}/approval` skips `_assert_quote_access`.~~ Fixed.
- ~~Under Negotiation → Sent does not require approval again.~~ Decided in DD-004: allowed only because non-Draft quotations cannot be edited. Commercial changes need a revision, which goes through approval.
- ~~SOR creation does not require the quotation linked to the PO/WO.~~ Fixed: the SOR must use the PO/WO's quotation or its latest revision.
- ~~MIG `013` recreates the CHECK constraints for role, type and category but not for enquiry status.~~ Fixed by MIG `015_enquiry_status_check.sql` (NOT VALID).
- ~~The PBKDF2 verification mismatch.~~ Fixed, with tests that use hashes from the old `hash_password` (`tests/test_password_compat.py` and the e2e login test).

---

## 11. Notes on the real database

**Tables the current code never uses.** The old Alembic migrations created these and they are still in the database:

- `products`, `product_categories`, `product_attribute_definitions`, `product_attribute_values`
- `customer_contacts`, `customer_sites`, `clients`
- `sales_enquiry_activities` (current code uses `sales_activities`)
- `customer_order_documents`
- `sales_order_requests` (current code uses `sales_order_records`)
- `terms_templates`, `master_quotation_terms`, `quotation_term_options`
- `activity_logs`

**Leftover foreign keys**

- `quotation_items.product_id → products` and `quotations.terms_template_id → terms_templates` still exist.
- Both columns are left null by current code, so they cause no harm. Dropping either parent table would require dropping these foreign keys first.

**Columns added by hand.** Alembic revision `3ef96f7f3afc` drops eight `products` columns that no revision ever created. Someone therefore changed the real database by hand, so it can differ from what the Alembic history suggests.

**Porting rule.** When porting a feature that has an old table, write an idempotent migration (`CREATE TABLE IF NOT EXISTS`, `ADD COLUMN IF NOT EXISTS`, and guarded constraint creation). That way the real database and a fresh database converge, and the old data is kept.

---

## 12. Recommended port order

| # | Item | Why | PRD |
|---|---|---|---|
| 1 | Fix PBKDF2 verification for old users | Old users cannot log in | — |
| 2 | User edit/deactivate, last-Admin guard, reassignment on deactivation, password reset/change, login and user-admin audit, `last_login_at` | Governance and audit | §4.1, §21, §23 |
| 3 | Customer contacts (one-active-primary rule) + `contact_id` validation + duplicate-customer warning | In scope; data integrity | §3.1, §6.1, §21 |
| 4 | PO/WO validations + attachment signature check, checksum and versioning | Integrity; append-only | §12, §22 |
| 5 | Pass terms into the PDF + store PDFs per revision | Required retention | §10.6, §25.3 |
| 6 | Terms templates and payment/billing options + snapshot (DD entry first) | Quotation content | §10.1, §20 |
| 7 | Quotation compare endpoint; required cancel and revision reasons | Comparison is required | §10.6 |
| 8 | Customer sites | Structured site data | §3.1, §6.1 |

**Not porting:**

- Outlook draft
- Inventory, serials, suppliers, purchase orders, goods receiving, Excel storage
- `sales_order_requests` and `/order-management`
- The unauthenticated setup-admin endpoint
- Client-writable activity logging
- `clients`
