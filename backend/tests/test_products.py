"""Product master (FAST_QUOTATION_BUILDER Phase 1, DD-010)."""
import io
import json
from datetime import datetime, timezone

import pytest
from openpyxl import Workbook, load_workbook

from app.db.session import get_db
from app.main import app
from app.modules.products import service
from tests.conftest import FakeDB, FakeResult

HANDSET = "a1000000-0000-4000-8000-000000000001"
PRODUCT = "b2000000-0000-4000-8000-000000000001"
CATEGORIES = [{"category_id": HANDSET, "name": "Handset", "status": "Active"}]
EXISTING = {
    "product_id": PRODUCT, "category_id": HANDSET, "category": "Handset", "product_code": "KENWOOD-NX-420K",
    "brand": "Kenwood", "model_number": "NX-420K", "name": "Kenwood NX-420K", "description": None,
    "unit": "Nos", "sale_price": None, "rental_price": None, "rental_period_unit": "month",
    "gst_rate": 18, "status": "Active", "created_at": datetime.now(timezone.utc),
    "updated_at": datetime.now(timezone.utc),
}

BASE = "/api/v1/products"
VALID = {"category_id": HANDSET, "brand": "Kenwood", "model_number": "K90T", "name": "Kenwood K90T",
         "sale_price": 12500}


class CatalogDB(FakeDB):
    """FakeDB that answers the product queries from an in-memory catalogue."""

    def __init__(self, products=None):
        super().__init__()
        self.products = products if products is not None else [dict(EXISTING)]

    def execute(self, statement, params=None):
        sql, params = str(statement), params or {}
        self.statements.append((sql, params))
        if "FROM product_categories" in sql:
            return FakeResult([c for c in CATEGORIES
                               if "category_id = :id" not in sql or c["category_id"] == params["id"]])
        if "lower(brand) = lower(:brand)" in sql:
            return FakeResult([{"product_id": p["product_id"]} for p in self.products
                               if p["brand"].lower() == params["brand"].lower()
                               and p["model_number"].lower() == params["model"].lower()
                               and p["product_id"] != params.get("exclude")])
        if "p.status = 'Active'" in sql and "ORDER BY" in sql:
            return FakeResult([p for p in self.products if p["status"] == "Active"])
        if "WHERE p.product_id = :id" in sql:
            return FakeResult([p for p in self.products if p["product_id"] == params["id"]])
        if "COUNT(*)" in sql:
            return FakeResult([{"n": len(self.products)}])
        if sql.lstrip().startswith("SELECT p.product_id"):
            return FakeResult(self.products)
        return FakeResult()

    def sql(self, fragment):
        return [(s, p) for s, p in self.statements if fragment in s]


@pytest.fixture
def catalog(client_as):
    db = CatalogDB()

    def make(role):
        client = client_as(role)
        app.dependency_overrides[get_db] = lambda: db
        return client

    make.db = db
    return make


def xlsx(rows, header=service.COLUMNS):
    workbook = Workbook()
    sheet = workbook.active
    sheet.append(header)
    for row in rows:
        sheet.append(row)
    out = io.BytesIO()
    workbook.save(out)
    return out.getvalue()


def upload(client, data, dry_run=True):
    return client.post(f"{BASE}/import?dry_run={str(dry_run).lower()}",
                       files={"file": ("p.xlsx", data, "application/octet-stream")})


# --- Permissions ------------------------------------------------------------------

DENIED = ["Sales", "Sales Manager", "SDE", "Order / Store", "Store Team", "Accounts"]
# /categories and /search are open to the quotation roles (Phase 2), tested below.
ROUTES = [("get", BASE), ("get", f"{BASE}/export"),
          ("get", f"{BASE}/{PRODUCT}"), ("post", BASE), ("patch", f"{BASE}/{PRODUCT}"),
          ("post", f"{BASE}/{PRODUCT}/deactivate"), ("post", f"{BASE}/{PRODUCT}/activate"),
          ("post", f"{BASE}/import")]


@pytest.mark.parametrize("role", DENIED)
@pytest.mark.parametrize("method,url", ROUTES)
def test_other_roles_get_403(catalog, role, method, url):
    client = catalog(role)
    response = getattr(client, method)(url, **({"json": VALID} if method != "get" else {}))
    assert response.status_code == 403
    assert not catalog.db.sql("INSERT INTO products") and catalog.db.commits == 0


def test_unauthenticated_gets_401_or_403(client_as):
    assert client_as(None).post(BASE, json=VALID).status_code in (401, 403)


@pytest.mark.parametrize("role", ["Store Manager", "Admin"])
def test_store_manager_and_admin_can_create(catalog, role):
    response = catalog(role).post(BASE, json=VALID)
    assert response.status_code == 201, response.text
    body = response.json()
    assert body["product_code"] == "KENWOOD-K90T" and body["category"] == "Handset"
    assert body["gst_rate"] == 18 and body["rental_period_unit"] == "month" and body["active"]
    assert body["sale_price_missing"] is False and body["rental_price_missing"] is True
    assert catalog.db.sql("INSERT INTO products") and catalog.db.commits == 1


def test_store_manager_can_list_and_get(catalog):
    client = catalog("Store Manager")
    page = client.get(BASE, params={"q": "nx", "category_id": HANDSET, "active": True}).json()
    assert page["total"] == 1 and page["items"][0]["model_number"] == "NX-420K"
    sql, params = catalog.db.sql("ILIKE")[0]
    assert params["q"] == "%nx%" and params["status"] == "Active"
    assert client.get(f"{BASE}/{PRODUCT}").json()["sale_price_missing"] is True
    assert client.get(f"{BASE}/not-a-uuid").status_code == 404


def test_product_list_can_hide_or_show_only_accessories(catalog):
    """DD-015: the Products screen hides accessories, which have their own screen."""
    client = catalog("Store Manager")
    client.get(BASE, params={"accessories": False})
    client.get(BASE, params={"accessories": True})
    client.get(BASE)
    counts = [s for s, _ in catalog.db.statements if "COUNT(*)" in s]
    assert "p.accessory_type IS NULL" in counts[0] and "p.accessory_type IS NOT NULL" in counts[1]
    assert "accessory_type" not in counts[2]


def test_store_manager_role_is_a_valid_user_role():
    from typing import get_args
    from app.modules.auth.schemas import UserRole
    assert "Store Manager" in get_args(UserRole)


# --- Validation -------------------------------------------------------------------

@pytest.mark.parametrize("change", [{"brand": ""}, {"brand": None}, {"sale_price": -1},
                                    {"gst_rate": 40}, {"rental_period_unit": "fortnight"}])
def test_create_validation_422(catalog, change):
    assert catalog("Store Manager").post(BASE, json={**VALID, **change}).status_code == 422


def test_unknown_category_400(catalog):
    response = catalog("Store Manager").post(BASE, json={**VALID, "category_id": "c0000000-0000-4000-8000-000000000009"})
    assert response.status_code == 400


def test_duplicate_brand_model_409(catalog):
    response = catalog("Store Manager").post(BASE, json={**VALID, "brand": "KENWOOD", "model_number": "nx-420k"})
    assert response.status_code == 409


def test_blank_prices_allowed(catalog):
    body = catalog("Store Manager").post(BASE, json={**VALID, "sale_price": None}).json()
    assert body["sale_price"] is None and body["sale_price_missing"] and body["rental_price_missing"]


# --- Update / activate with audit -------------------------------------------------

def _audits(db):
    return [(p["action"], json.loads(p["before"]) if p["before"] else None, json.loads(p["after"]))
            for _, p in db.sql("INSERT INTO product_audit")]


def test_update_audits_old_and_new_values(catalog):
    response = catalog("Store Manager").patch(f"{BASE}/{PRODUCT}", json={"sale_price": 9999.5, "name": "Kenwood NX-420K"})
    assert response.status_code == 200, response.text
    assert response.json()["sale_price"] == 9999.5
    # Only the changed field is written and audited.
    [(action, before, after)] = _audits(catalog.db)
    assert action == "updated" and before == {"sale_price": None} and after == {"sale_price": 9999.5}
    sql, params = catalog.db.sql("UPDATE products")[0]
    assert "sale_price = :sale_price" in sql and "name =" not in sql
    assert params["actor"] == "00000000-0000-0000-0000-000000000001"


def test_update_without_changes_writes_nothing(catalog):
    catalog("Admin").patch(f"{BASE}/{PRODUCT}", json={"brand": "Kenwood"})
    assert not catalog.db.sql("UPDATE products") and not _audits(catalog.db)


def test_update_cannot_blank_required_fields(catalog):
    assert catalog("Admin").patch(f"{BASE}/{PRODUCT}", json={"name": None}).status_code == 422


def test_update_missing_product_404(catalog):
    assert catalog("Admin").patch(f"{BASE}/b2000000-0000-4000-8000-000000000099", json={"name": "x"}).status_code == 404


def test_deactivate_and_activate_are_audited_no_delete(catalog):
    client = catalog("Store Manager")
    body = client.post(f"{BASE}/{PRODUCT}/deactivate").json()
    assert body["active"] is False
    assert _audits(catalog.db) == [("deactivated", {"status": "Active"}, {"status": "Inactive"})]
    assert not catalog.db.sql("DELETE")
    catalog.db.products[0]["status"] = "Inactive"
    assert client.post(f"{BASE}/{PRODUCT}/activate").json()["active"] is True
    assert _audits(catalog.db)[-1][0] == "activated"
    assert client.delete(f"{BASE}/{PRODUCT}").status_code == 405


# --- Excel import -----------------------------------------------------------------

GOOD = ["Handset", "Kenwood", "K90T", "Kenwood K90T", "UHF", "Nos", 12500, 800, "month", 18, "Yes"]
EXISTING_ROW = ["handset", "kenwood", "nx-420k", "Kenwood NX-420K", None, None, None, None, None, None, None]


def test_import_dry_run_reports_per_row_errors_and_saves_nothing(catalog):
    bad = [
        ["Walkie", "Kenwood", "X1", "X1", None, None, None, None, None, None, None],      # unknown category
        ["Handset", None, "X2", "X2", None, None, "abc", None, None, None, None],         # brand, price
        ["Handset", "Kenwood", "X3", "X3", None, None, -5, None, "decade", 50, "maybe"],  # many
        ["Handset", "Kenwood", "K90T", "dup", None, None, None, None, None, None, None],  # duplicate row
    ]
    result = upload(catalog("Store Manager"), xlsx([GOOD, EXISTING_ROW] + bad)).json()
    assert result["dry_run"] and not result["saved"]
    assert result["summary"] == {"create": 1, "update": 1, "error": 4}
    rows = {r["row"]: r for r in result["rows"]}
    assert rows[2]["status"] == "create" and rows[3]["status"] == "update"
    assert rows[4]["errors"] == ["Unknown category 'Walkie'"]
    assert "brand is required" in rows[5]["errors"] and "sale_price must be a number" in rows[5]["errors"]
    assert len(rows[6]["errors"]) == 4
    assert rows[7]["errors"] == ["Duplicate of row 2 (same brand and model_number)"]
    assert not catalog.db.sql("INSERT INTO products") and catalog.db.commits == 0


def test_import_with_errors_is_all_or_nothing(catalog):
    bad = ["Handset", "Kenwood", "X9", "X9", None, None, "abc", None, None, None, None]
    result = upload(catalog("Store Manager"), xlsx([GOOD, bad]), dry_run=False).json()
    assert result["saved"] is False and result["summary"]["error"] == 1
    assert not catalog.db.sql("INSERT INTO products") and catalog.db.commits == 0


def test_import_upserts_by_brand_and_model(catalog):
    priced_existing = ["Handset", "KENWOOD", "NX-420K", "Kenwood NX-420K", None, None, 7000, None, None, None, None]
    result = upload(catalog("Store Manager"), xlsx([GOOD, priced_existing]), dry_run=False).json()
    assert result["saved"] and result["summary"] == {"create": 1, "update": 1, "error": 0}
    [(_, insert)] = catalog.db.sql("INSERT INTO products")
    assert insert["model_number"] == "K90T" and float(insert["sale_price"]) == 12500
    [(update_sql, update)] = catalog.db.sql("UPDATE products")
    assert float(update["sale_price"]) == 7000 and "brand =" not in update_sql
    assert [a[0] for a in _audits(catalog.db)] == ["imported_create", "imported_update"]
    assert catalog.db.commits == 1


def test_import_blank_cells_keep_stored_values(catalog):
    catalog.db.products[0]["sale_price"] = 5000
    upload(catalog("Admin"), xlsx([EXISTING_ROW]), dry_run=False)
    assert not catalog.db.sql("UPDATE products")  # nothing changed, nothing cleared


def test_import_accepts_blank_prices(catalog):
    row = ["Handset", "Motorola", "R7", "Motorola R7", None, None, None, None, None, None, None]
    result = upload(catalog("Admin"), xlsx([row]), dry_run=False).json()
    assert result["saved"] and result["rows"][0]["errors"] == []
    [(_, insert)] = catalog.db.sql("INSERT INTO products")
    assert insert["sale_price"] is None and insert["rental_price"] is None and insert["gst_rate"] == 18


def test_import_rejects_missing_columns_and_non_xlsx(catalog):
    client = catalog("Admin")
    assert upload(client, xlsx([["Kenwood"]], header=["brand"])).status_code == 400
    assert upload(client, b"not a workbook").status_code == 400


def test_export_round_trips_through_import(catalog):
    client = catalog("Store Manager")
    response = client.get(f"{BASE}/export")
    assert response.status_code == 200
    sheet = load_workbook(io.BytesIO(response.content)).active
    rows = list(sheet.iter_rows(values_only=True))
    assert list(rows[0]) == service.COLUMNS and rows[1][1:3] == ("Kenwood", "NX-420K")
    result = upload(client, response.content).json()
    assert result["summary"] == {"create": 0, "update": 1, "error": 0}


# --- Seed mapping -----------------------------------------------------------------

def test_seed_mapping_suffixes_band_on_duplicates_and_flags_unbranded():
    from scripts.seed_products import map_models

    rows = [
        {"Model ID": "M1", "Device Type": "Handset", "Brand": "Motorola", "Model": "XIR P8600i",
         "Band / Frequency": "VHF", "Technology": "Digital", "Intrinsically Safe": "No", "Display Name": "A"},
        {"Model ID": "M2", "Device Type": "Handset", "Brand": "Motorola", "Model": "XIR P8600i",
         "Band / Frequency": "UHF", "Technology": "Digital", "Intrinsically Safe": "Yes", "Display Name": "B"},
        {"Model ID": "M3", "Device Type": "Amplifier", "Brand": None, "Model": "BDA",
         "Band / Frequency": "", "Display Name": None},
    ]
    mapped, notes = map_models(rows)
    assert [m["model_number"] for m in mapped] == ["XIR P8600i VHF", "XIR P8600i UHF", "BDA"]
    assert mapped[1]["description"] == "UHF, Digital, Intrinsically Safe"
    assert mapped[2]["brand"] == "Unbranded" and mapped[2]["name"] == "Unbranded BDA"
    assert len(notes) == 1 and "M3" in notes[0]


# --- Phase 2: picker endpoints for the quotation roles --------------------------------

PICKERS = ["Admin", "Sales", "Sales Manager", "SDE", "Store Manager"]
NOT_PICKERS = ["Order / Store", "Store Team", "Accounts"]


@pytest.mark.parametrize("role", PICKERS)
def test_quotation_roles_can_search_and_list_categories(catalog, role):
    client = catalog(role)
    assert client.get(f"{BASE}/categories").status_code == 200
    response = client.get(f"{BASE}/search", params={"q": "nx"})
    assert response.status_code == 200, response.text
    assert [p["model_number"] for p in response.json()] == ["NX-420K"]


@pytest.mark.parametrize("role", NOT_PICKERS)
def test_other_roles_cannot_search_or_list_categories(catalog, role):
    client = catalog(role)
    assert client.get(f"{BASE}/categories").status_code == 403
    assert client.get(f"{BASE}/search", params={"q": "nx"}).status_code == 403


@pytest.mark.parametrize("role", ["Sales", "Sales Manager", "SDE"])
def test_quotation_roles_still_cannot_manage_products(catalog, role):
    client = catalog(role)
    assert client.get(BASE).status_code == 403
    assert client.post(BASE, json=VALID).status_code == 403


def test_search_sql_active_only_prefix_first(catalog):
    catalog("Sales").get(f"{BASE}/search", params={"q": " K9 ", "category_id": HANDSET})
    sql, params = catalog.db.sql("ORDER BY CASE")[0]
    assert "p.status = 'Active'" in sql and "c.status = 'Active'" in sql
    assert sql.index("p.model_number ILIKE :prefix THEN 0") < sql.index("ELSE 2")
    assert params == {"q": "%K9%", "prefix": "K9%", "limit": 10, "category_id": HANDSET}


def test_search_excludes_inactive(catalog):
    catalog.db.products[0]["status"] = "Inactive"
    assert catalog("Sales").get(f"{BASE}/search", params={"q": "nx"}).json() == []


def test_search_without_query_lists_category(catalog):
    catalog("Sales").get(f"{BASE}/search", params={"category_id": HANDSET})
    sql, params = [(s, p) for s, p in catalog.db.statements if "LIMIT :limit" in s][0]
    assert "ILIKE" not in sql and "q" not in params


@pytest.mark.parametrize("query", [{"limit": 26}, {"limit": 0}, {"category_id": "nope"}])
def test_search_rejects_bad_parameters(catalog, query):
    assert catalog("Sales").get(f"{BASE}/search", params=query).status_code == 422
