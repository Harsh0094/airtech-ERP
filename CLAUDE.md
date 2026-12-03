# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Overview

Airtech ERP is a FastAPI + PostgreSQL backend for the sales and order workflow: customers → enquiries → follow-ups/meetings → quotations → PO/WO → SOR → Change Requests → delivery. It also covers notifications, dashboards, reports, admin configuration and attachments. The API lives in `backend/`. The web UI, in `frontend/` (React + Vite + TypeScript + Tailwind), covers the enquiry-to-delivery flow only.

## Source of truth: docs/

- `docs/PRD_Sales_Order_Management.md` and `docs/BRD_Sales_Order_Management.md` define the required behaviour. Requirements are cited by PRD section, for example §4 roles, §6 enquiries, §23 audit/timezones, §25 acceptance checks and §26 PENDING DESIGN items.
- `docs/BUILD_PLAN.md` sets the phased build order. Work one phase at a time.
- `docs/DESIGN_DECISIONS.md` (created in BUILD_PLAN Phase 0) resolves every PRD item marked PENDING DESIGN. `docs/GAP_ANALYSIS.md` maps each PRD section to the existing code.

## Rules for Claude

- The PRD/BRD in docs/ are the source of truth. Anything marked PENDING DESIGN must come from docs/DESIGN_DECISIONS.md — never invent status codes, numbering, tax rules or permissions.
- Never overwrite history: status changes, Lost cycles, quotation revisions, PDFs, PO/WO amendments, rejected SORs and CR versions are append-only.
- Every critical action writes an audit record.
- Every new endpoint gets a pytest test and a Postman request.
- Never read or modify `.env`.
- Out of scope: email (except the Outlook .eml draft download, DD-012), customer portal, payments/invoicing, auto-assignment, partial SOR approval.

## Commands

Run everything from `backend/`, because settings load `.env` from the current directory. A virtualenv lives at `backend/venv`.

```powershell
pip install -r requirements.txt
python scripts/migrate.py                    # apply pending migrations/*.sql in filename order
python scripts/create_admin.py --name "..." --email ...  # bootstrap the first Admin (/auth/register is Admin-only)
uvicorn app.main:app --reload                # API at http://127.0.0.1:8000, Swagger at /docs
python scripts/send_reminders.py             # daily follow-up reminder job (run by a scheduler)
python scripts/export_postman_collection.py  # regenerate postman/ collection from the running API's /openapi.json
python scripts/export_postman_collection.py --offline  # same, from app.main, with no server or database
```

Tests live in `backend/tests/` and run with `pytest` from `backend/` (`pytest.ini` limits collection to `tests/`). Unit tests need no database: the `client_as` fixture in `tests/conftest.py` replaces the DB session with a recording fake and injects the user's role through dependency overrides. `test_e2e_enquiry_to_delivery.py` (marker `e2e`) needs real PostgreSQL. `tests/pg_server.py` starts a throwaway cluster with `initdb`/`pg_ctl` found via `PG_BIN`, `PATH` or the standard install folders, or it uses `TEST_DATABASE_URL`, which must point at a disposable database. The test is skipped when neither is available. Deselect it with `pytest -m "not e2e"`. Run a single test with `pytest path/to/test_file.py::test_name`. `test_auth_verification.py` is not a test: it is an interactive diagnostic that checks one user's password hash.

Env keys are documented in `.env.example`; do not open `.env`. `DATABASE_URL` (PostgreSQL, psycopg driver) and `JWT_SECRET_KEY` are required. Optional keys are `JWT_ALGORITHM` (default HS256), `ACCESS_TOKEN_EXPIRE_MINUTES`, `ATTACHMENT_STORAGE_PATH` (default `uploads`) and `CORS_ORIGINS` (a JSON list of allowed browser origins; default is the Vite dev server, `http://localhost:5173` and `http://127.0.0.1:5173`).

## Architecture

**Layering.** `app/main.py` mounts `app/api/v1/router.py` under `API_PREFIX` (`/api/v1`). Each feature has a thin router in `app/api/v1/endpoints/<feature>.py` and its logic in `app/modules/<feature>/` (`service.py`, `schemas.py`). A new feature needs both pieces plus registration in `router.py`.

**Raw SQL, not ORM models.** `app/db/base.py` declares a SQLAlchemy `Base`, but no models use it. Alembic is installed but unused. Services run `sqlalchemy.text(...)` queries on the `Session` from `get_db`, return plain dicts and call `db.commit()` themselves. JSONB columns are written with `CAST(:x AS jsonb)`. IDs are `str(uuid4())`.

**Schema changes need a new SQL migration.** Add `backend/migrations/NNN_description.sql` with the next number. `scripts/migrate.py` records applied files in `app_schema_migrations` and never re-runs them, so do not edit an applied migration. The runner splits files naively on `;`, so avoid `;` inside function bodies or string literals. Store timestamps as `TIMESTAMPTZ` in UTC (PRD §23). Activity schedules must be timezone-aware.

**Auth and RBAC.** Authentication uses JWT bearer tokens (`app/modules/auth/security.py`). Endpoints guard access with `Depends(require_roles(...))` from `app/modules/auth/dependencies.py`. `require_roles` loads the user, rejects inactive accounts and returns the user dict (`current_user`), which services use for row-level scoping. Each endpoint module defines its own role tuples (`READ`, `WRITE`, `SALES`, `STORE`, `MANAGERS`, …) at the top. The role strings currently in code are `Admin`, `Sales`, `Sales Manager`, `SDE`, `Order / Store`, `Store Team`, `Accounts` and `Store Manager` (product master only, DD-010). Map them to the PRD §4 roles instead of adding new ones.

**Cross-module side effects.** Workflow actions call `notify(db, user_id, category, ...)` from `app/modules/notifications/service.py` inside the same transaction. Categories in `MANDATORY_CATEGORIES` ignore user preferences. Approving a commercial Change Request creates a draft quotation revision in the same transaction. A quotation submitted for approval cannot be sent until it is approved. Approval rules (`/quotations/approval-rules`) are evaluated in order, and approval is required when no rule matches.

**Quotation PDFs.** `app/modules/quotations/pdf_service.py` reads `pdf_service_original.py`, applies exact-string `replace()` patches to its import and template-path lines, and then `exec`s it into its own namespace. The renderer uses the HTML/CSS in `templates/`. If you edit the original file, keep the patched lines byte-identical; otherwise the replacements silently stop applying.

**Other conventions.**
- Enquiry numbers come from `app/modules/enquiries/utils.py`.
- Never write `sales_enquiries.status` directly. For automatic changes, call `sync_enquiry_status(db, enquiry_id, event, actor, reason)` with an event from `AUTO_STATUS_RULES` (`app/modules/enquiries/service.py`). Manual paths use `_apply_status`/`_record_status_change`. Both append to `sales_enquiry_status_history` and stamp `won_at` on Won (`docs/DESIGN_DECISIONS.md` DD-001 to DD-003).
- SOR numbers use the format `SOR-YYYY-######`.
- Quotation terms (DD-011) come from `app/modules/quotation_terms/engine.py` (Admin-managed master clauses by sale type, then Payment, then Billing). The saved list is a snapshot (`terms_json`, `master_terms_snapshot`). Never read the master when reading, sending, printing or revising a quotation. Draft edits write field-level `changes` to `quotation_status_history` (F23).
- Admin-managed settings live in `/admin/configuration` as JSON values with effective dates and audit history. Read lifecycle labels and timings from there instead of hard-coding them.
- Report exports (XLSX via openpyxl, PDF via reportlab) are audited.
- The attachment size limit is 15 MB.
- Accessories (DD-015) are `products` rows with an `accessory_type`. Compatibility, standard sets and kits live in `app/modules/accessories/`, and their changes go to `accessory_master_audit`. Seed them with `python scripts/seed_accessories.py --dry-run`, then without the flag, after `seed_products.py`.

## Frontend

Run these from `frontend/` (Node 20+). Details are in `frontend/README.md`.

```powershell
npm install
npm run dev      # http://localhost:5173, calls the API at VITE_API_BASE_URL (default http://127.0.0.1:8000/api/v1)
npm run build    # tsc -b type-check + production build; run it after every frontend change
npm run lint     # oxlint
npm test         # node --test tests/*.test.ts (Node strips the TS types; tests import src/lib directly)
```

- **API calls.** All calls go through `apiFetch` in `src/api/client.ts`, with one typed module per feature in `src/api/`. Response and request shapes live in `src/api/types.ts`. When a backend schema or response changes, update the matching type.
- **Allowed values.** `src/api/constants.ts` copies the backend `Literal`s: roles, enquiry types, categories and statuses, quotation statuses, channels and so on. The backend has no options endpoint, so when you change a `Literal` in a backend schema, change this file in the same commit. Keep the en dash in "Order Rejected – Sales Follow-up".
- **Permissions.** The UI hides actions with the helpers in `src/lib/role.ts`, which mirror the role tuples in `app/api/v1/endpoints/*.py`. Keep the two in step; the backend remains the authority.
- **Errors.** Show backend errors with `<ErrorBanner>`. `ApiError` already turns a string `detail`, a 422 array or an object `detail` into readable text.
- **Session.** The token is kept in `sessionStorage`. A 401 or an expired JWT logs the user out.
- **Derived values.** The unassigned queue, the SOR delivered and remaining quantities, and the quotation total preview are computed on the client (`src/lib/`). The backend does not return them.
- **Assignee picker.** It uses `GET /auth/users`, which is restricted to Admin, Sales Manager and SDE.

## After changing endpoints

Regenerate the Postman collection (with the API running, or with `--offline`) so `postman/Airtech_ERP_API.postman_collection.json` stays in sync. If you add a new router tag, also add it to the `ORDER` list in `scripts/export_postman_collection.py`. The first folder, "Demo: Enquiry to Delivery", is defined in `scripts/postman_demo.py` and mirrors the e2e test. The exporter fails if a demo route no longer exists, so keep the two in step.
If the change affects a request or response the UI uses, update `frontend/src/api/` as well.
