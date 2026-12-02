"""Seed the product master from the clean product catalogue (DD-010).

Run from backend/ after migrating:

    python scripts/seed_products.py                  # import
    python scripts/seed_products.py --dry-run        # validate only, save nothing

Reads only the "Models" sheet (one row per radio model: Handset, Base Station,
Amplifier). The "Products" sheet (spare parts, accessories, installation items) is
for the later accessory phase. Prices are left blank ("price missing") and are filled
in later from the Products screen or an Excel import.

Re-running is safe: rows are upserted by brand + model_number, and blank cells never
overwrite a stored value.
"""
from collections import Counter
from pathlib import Path
import argparse
import sys

backend_root = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(backend_root))

DEFAULT_FILE = backend_root.parent / "docs" / "Airtech_Product_Catalogue_Clean.xlsx"
UNBRANDED = "Unbranded"


def map_models(rows):
    """Map Models-sheet rows (dicts keyed by the sheet's headers) to import rows.

    A brand + model that appears in more than one band gets the band appended to
    model_number, so the upsert key stays unique. Returns (import_rows, notes)."""
    rows = [r for r in rows if r.get("Model")]
    keys = Counter(((r.get("Brand") or UNBRANDED).strip().lower(), str(r["Model"]).strip().lower())
                   for r in rows)
    mapped, notes = [], []
    for number, r in enumerate(rows, start=2):
        brand = (r.get("Brand") or "").strip() or UNBRANDED
        model = str(r["Model"]).strip()
        band = (r.get("Band / Frequency") or "").strip()
        if keys[(brand.lower(), model.lower())] > 1 and band:
            model = f"{model} {band}"
        if brand == UNBRANDED:
            notes.append(f"{r.get('Model ID')}: {model} has no brand, saved as '{UNBRANDED}'")
        details = [band, (r.get("Technology") or "").strip()]
        if str(r.get("Intrinsically Safe") or "").strip().lower() == "yes":
            details.append("Intrinsically Safe")
        mapped.append({
            "row": number,
            "category": (r.get("Device Type") or "").strip(),
            "brand": brand,
            "model_number": model,
            "name": (r.get("Display Name") or f"{brand} {model}").strip(),
            "description": ", ".join(d for d in details if d) or None,
            "unit": "Nos",
        })
    return mapped, notes


def read_models(path):
    from openpyxl import load_workbook

    workbook = load_workbook(path, read_only=True, data_only=True)
    sheet = workbook["Models"]
    values = sheet.iter_rows(values_only=True)
    header = [str(h).strip() if h else "" for h in next(values)]
    rows = [dict(zip(header, row)) for row in values]
    workbook.close()
    return rows


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--file", default=str(DEFAULT_FILE))
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()

    from sqlalchemy import text
    from app.db.session import SessionLocal
    from app.modules.products.service import import_rows

    if SessionLocal is None:
        sys.exit("DATABASE_URL is not configured")
    rows, notes = map_models(read_models(args.file))
    db = SessionLocal()
    try:
        actor = db.execute(text("""SELECT user_id FROM users WHERE role = 'Admin'
            AND lower(status) = 'active' ORDER BY created_at LIMIT 1""")).mappings().first()
        if not actor:
            sys.exit("No active Admin user. Run scripts/create_admin.py first.")
        result = import_rows(db, rows, args.dry_run, {"user_id": str(actor["user_id"])})
    finally:
        db.close()
    for row in result["rows"]:
        if row["errors"]:
            print(f"row {row['row']}: {'; '.join(row['errors'])}")
    for note in notes:
        print("note:", note)
    print(f"{'Dry run' if args.dry_run else 'Saved' if result['saved'] else 'NOT saved'}: {result['summary']}")
    if result["summary"]["error"]:
        sys.exit(1)


if __name__ == "__main__":
    main()
