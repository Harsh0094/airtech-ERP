# Airtech ERP backend

FastAPI service for the Airtech sales and order workflow. The first migration creates the core users, customers, enquiries, and quotations tables when they are absent; later migrations add the workflow records and history used by the new endpoints. Existing tables are not rebuilt.

## Configure and run

Set `DATABASE_URL` and `JWT_SECRET_KEY` in `backend/.env`. Install dependencies from `requirements.txt`, then from the `backend` directory apply migrations and start the API:

```powershell
python scripts/migrate.py
uvicorn app.main:app --reload
```

The migration runner applies each `migrations/*.sql` file once, in filename order, and records it in `app_schema_migrations`.

## Added workflow endpoints

All routes are under `/api/v1` and require a bearer token.

- `POST/GET /orders/purchase-documents` registers and lists PO/WO records; `POST /orders/purchase-documents/{id}/amendments` appends amendment history.
- `POST/GET /orders/sor` creates and lists SORs; `POST /orders/sor/{id}/review` records a Store approval or rejection.
- `POST/GET /orders/change-requests` creates and lists Change Requests; `/decision` records Manager decisions; `/response` submits Sales clarification responses.
- `POST /orders/sor/{id}/progress` records Store milestones; `POST /orders/sor/{id}/deliveries` records partial or final item quantities.
- `GET /orders/{id}/history` returns the order audit trail.
- `POST/GET /activities` manages follow-ups, Meetings, and Site Visits; activity routes support completion, rescheduling, cancellation, and history.
- `/notifications` provides an in-app inbox, unread count, read state, and user preferences. Assignment, SOR, Change Request, and delivery categories are mandatory.
- `GET /dashboard/summary` provides role-scoped enquiry, overdue follow-up, quotation, Change Request, and Store queue counts.
- `/reports/pipeline`, `/reports/lost-reasons`, and `/reports/workload` provide filtered sales reports.
- Pipeline and Lost reason reports export to XLSX and PDF. Export filters and actor are audited.
- `/admin/configuration` stores Admin-managed JSON configuration values with effective dates and an audit history.
- `POST /quotations/{id}/approval` records a Manager/Admin decision. A quote submitted for approval cannot be sent until approved. Approving a commercial Change Request creates a draft quotation revision in the same transaction.
- `/quotations/approval-rules` lets Admin define ordered amount, category, and customer rules. If no rule matches, approval is required by default.
- `/attachments/{entity_type}/{entity_id}` lists or uploads permission-scoped attachments; `/attachments/file/{id}/download` downloads a file. Storage defaults to `backend/uploads` and can be changed with `ATTACHMENT_STORAGE_PATH`.
- `python scripts/send_reminders.py` sends due follow-up notifications once per user/entity per working day (Monday–Saturday by default). Schedule this command daily with Windows Task Scheduler or your deployment scheduler.

## Notes

SOR numbering currently uses `SOR-YYYY-######`. The default attachment size limit is 15 MB. Reminder workdays and approval criteria are configurable; exact lifecycle labels and notification timing can be extended through the Admin configuration endpoint. Activity schedules require timezone-aware timestamps and are stored as PostgreSQL `TIMESTAMPTZ` values.
