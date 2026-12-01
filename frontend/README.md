# Airtech ERP: frontend

This is the web UI for the sales and order flow, from enquiry to delivery. It uses React 19, Vite, TypeScript, Tailwind CSS v4 and React Router, and talks to the FastAPI backend in `../backend`.

## Run it

You need Node 20 or later, and the backend running at `http://127.0.0.1:8000`. To start the backend, run `uvicorn app.main:app --reload` from `backend/`.

```powershell
cd frontend
npm install
copy .env.example .env      # optional; the default already points at the local API
npm run dev                 # http://localhost:5173
```

| Command | What it does |
|---|---|
| `npm run dev` | Dev server with hot reload on port 5173 |
| `npm run build` | Type-check with `tsc -b`, then build to `dist/` |
| `npm run preview` | Serve the production build locally |
| `npm run lint` | oxlint |

### Configuration

| Variable | Default | Purpose |
|---|---|---|
| `VITE_API_BASE_URL` | `http://127.0.0.1:8000/api/v1` | Backend base URL, including the API prefix |

The backend only accepts browser requests from origins listed in its `CORS_ORIGINS` setting, which defaults to `http://localhost:5173` and `http://127.0.0.1:5173`. If you serve the UI from another origin, add it to `backend/.env` as a JSON list:

```
CORS_ORIGINS=["https://erp.example.com"]
```

### Signing in

Users are created by an Admin through `POST /auth/register`. To create the first Admin, run `python scripts/create_admin.py` from `backend/`. After the Postman folder "Demo: Enquiry to Delivery" has run once, these demo users exist, all with the password `Demo-Pass-123`:

- `demo.manager@example.com`
- `demo.sales@example.com`
- `demo.store@example.com`

## What each role sees

| Menu | Sales | Sales Manager | SDE | Admin | Store Team / Order / Store | Accounts |
|---|---|---|---|---|---|---|
| Enquiries | ✓ (own and assigned) | ✓ | ✓ | ✓ | – | ✓ (read) |
| Unassigned queue | – | ✓ | ✓ | ✓ | – | – |
| Quotation approvals | – | ✓ | – | ✓ | – | – |
| Won & orders | ✓ | ✓ | ✓ | ✓ | – | ✓ (read) |
| SOR review | – | – | – | ✓ | ✓ | – |
| Deliveries | – | – | – | ✓ | ✓ | – |

Action buttons follow the backend's role checks in `backend/app/api/v1/endpoints/*.py`. The backend still enforces every rule; the UI only hides actions a user cannot take. Store users land on the SOR review queue, and everyone else lands on Enquiries.

## The flow, screen by screen

1. **Enquiries → New enquiry.** The enquiry is created unassigned and appears in the manager's Unassigned queue, which also shows a count badge in the sidebar.
2. **Unassigned queue → Assign.** The manager picks a Sales user from `GET /auth/users?role=Sales`. Reassigning is done from the enquiry page.
3. **Enquiry page → Follow-ups.** Schedule a follow-up, meeting or site visit. To complete one you must enter an outcome; the form suggests the next follow-up two days ahead, and you can edit it. Overdue items are shown in red.
4. **Enquiry page → New quotation.** Add items and see a live totals preview, then save the quotation as a draft. On the quotation page:
   - Sales clicks **Submit for approval**.
   - A manager clicks **Approve** or **Reject**. A rejection needs a reason.
   - Sales clicks **Mark sent**, which is only possible after approval, and then **Customer won**.
5. **Enquiry page → PO / WO and SOR.**
   - Register the PO or WO.
   - Create the SOR. Its items are pre-filled from the won quotation.
   - If Store rejects the SOR, the rejection is shown and **Create corrected SOR** links the new SOR to the rejected one.
6. **SOR review (Store).**
   - **Approve** approves the whole SOR. Partial approval is not supported.
   - **Reject** needs a category, remarks and at least one affected item.
7. **Deliveries (Store).** Open a SOR to see ordered, delivered and remaining quantities per item, then record a partial or final delivery.

The enquiry page's status history shows every automatic status change, such as quotation sent, PO registered or SOR approved, along with its source.

## How it is built

```
src/
  api/          client.ts (fetch wrapper), types.ts (backend shapes), constants.ts (allowed values),
                one module per feature: auth, enquiries, activities, quotations, orders
  auth/         session.ts (token storage), AuthContext.tsx, guards.tsx (RequireAuth, RequireRole)
  components/   ui.tsx (buttons, fields, cards, tables, modal, badges), Layout, Timeline, AssignModal
  lib/          format, role (permission helpers), totals (quotation preview), quantities (delivery
                maths), useAsync/useAction hooks, enquiry helpers, events
  pages/        enquiries/, quotations/, orders/, store/, LoginPage
```

- **API client.** `apiFetch` in `src/api/client.ts` adds the bearer token and parses FastAPI errors into an `ApiError`. A string `detail` becomes the message. A 422 array becomes one line per field, with the "Value error," prefix removed. An object `detail` (the schedule conflict) becomes its message. Pages show the result with `<ErrorBanner>`.
- **Session.** The JWT is kept in `sessionStorage`, so it is scoped to the tab and cleared when the tab closes. The user profile is loaded from `/auth/me` and kept only in memory. The app logs out automatically when the token's `exp` time passes, or on any 401, and redirects to `/login?expired=1`.
- **Allowed values.** The backend has no endpoint for option lists, so `src/api/constants.ts` copies the backend `Literal`s: enquiry types and categories, statuses and so on. If you change a `Literal` in a backend schema, update this file too. Enquiry statuses contain an en dash ("Order Rejected – Sales Follow-up").
- **Values the frontend works out.**
  - The unassigned queue is the enquiry list filtered to open enquiries with no owner, because the backend has no queue endpoint.
  - Ordered, delivered and remaining quantities are summed from the SOR's `payload.items` and `payload.deliveries`.
  - Quotation totals in the builder are a preview that copies the server's `_totals`. Once the quotation is saved, the server's figures are used.
- **Lists are not paginated**, because the backend returns full lists.

## Known gaps

These are backend limits that the UI works around:

- **Store users cannot read enquiries or quotations**, so the SOR queue shows SOR number, items, value, submitter and age, but not the customer name.
- **There is no single-SOR endpoint**, so the SOR page loads `/orders/sor` and picks the record it needs.
- **The SOR rejection category is free text**, because no list of categories has been agreed yet.
