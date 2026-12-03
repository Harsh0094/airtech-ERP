"""Report likely duplicate active products in the Base Station and Amplifier categories (6d).

Read-only: it runs SELECT statements only and never changes the database. Run from backend/:

    python scripts/report_duplicate_products.py
    python scripts/report_duplicate_products.py --categories "Base Station" Amplifier Handset

It prints every active product of those categories (code, brand, model, name, prices and how
many quotation lines use it), then the suspected duplicate groups:
  - the same model token in one category, for example KENWOOD-NX-3720 and "NX-3720 VHF"
    (tokens are letters and digits with a digit in them, brand and band words ignored),
  - the same name once brand words, "unbranded"/"generic" and the band are removed,
    for example AMP-001 "Amplifier BDA" and UNBRANDED-AMPLIFIER-BDA.
Merging or deactivating is left to the Store Manager in the product master.
"""
from collections import defaultdict
from pathlib import Path
import argparse
import re
import sys

backend_root = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(backend_root))

DEFAULT_CATEGORIES = ("Base Station", "Amplifier")
# Words that do not tell two products apart.
NOISE = {"unbranded", "generic", "vhf", "uhf", "the", "and", "with", "for", "radio", "nos", "no"}


def _words(text):
    return [w for w in re.split(r"[^0-9a-z]+", str(text or "").lower()) if w]


def model_tokens(product):
    """Model-like tokens (with a digit) of a product, brand words removed: {'nx3720'}."""
    brand = set(_words(product.get("brand")))
    tokens = set()
    for field in ("model_number", "name", "product_code"):
        words = [w for w in _words(product.get(field)) if w not in brand and w not in NOISE]
        # Neighbouring words are joined too, so "NX-3720" and "NX 3720" both give "nx3720".
        candidates = words + [a + b for a, b in zip(words, words[1:])]
        tokens.update(t for t in candidates if _model_like(t))
    return tokens


def _model_like(token):
    """Letters and digits (nx3720), or a long number (3720). Not '001' or 'bda'."""
    has_digit = any(c.isdigit() for c in token)
    has_letter = any(c.isalpha() for c in token)
    return (has_digit and has_letter and len(token) >= 4) or (token.isdigit() and len(token) >= 4)


def name_key(product):
    """The name without brand, noise and category words: 'amplifier bda' -> 'bda'."""
    skip = set(_words(product.get("brand"))) | NOISE | set(_words(product.get("category")))
    words = [w for w in _words(product.get("name") or product.get("model_number"))
             if w not in skip and not w.isdigit()]
    return " ".join(sorted(set(words)))


def duplicate_groups(products):
    """Groups (lists of products, two or more) that look like the same item, per category."""
    by_category = defaultdict(list)
    for p in products:
        by_category[p.get("category")].append(p)
    groups = []
    for _, items in sorted(by_category.items(), key=lambda kv: str(kv[0])):
        # Union-find over the two matching rules.
        parent = list(range(len(items)))

        def find(i):
            while parent[i] != i:
                parent[i] = parent[parent[i]]
                i = parent[i]
            return i

        def join(i, j):
            parent[find(i)] = find(j)

        seen_token, seen_name = {}, {}
        for i, p in enumerate(items):
            for token in model_tokens(p):
                if token in seen_token:
                    join(i, seen_token[token])
                seen_token[token] = i
            key = name_key(p)
            if key:
                if key in seen_name:
                    join(i, seen_name[key])
                seen_name[key] = i
        clusters = defaultdict(list)
        for i, p in enumerate(items):
            clusters[find(i)].append(p)
        groups.extend(sorted(c, key=lambda p: str(p.get("product_code"))) for c in clusters.values() if len(c) > 1)
    return groups


def _line(p):
    price = lambda v: "-" if v is None else f"{float(v):,.2f}"  # noqa: E731
    return (f"  {p['product_code']:<32} {str(p.get('brand') or ''):<12} {str(p.get('model_number') or ''):<20} "
            f"{str(p.get('name') or '')[:40]:<40} sale {price(p.get('sale_price')):>12}  "
            f"rent {price(p.get('rental_price')):>10}  used on {p.get('used_lines', 0)} line(s)")


def load(db, categories):
    from sqlalchemy import text
    rows = db.execute(text("""
        SELECT CAST(p.product_id AS TEXT) AS product_id, p.product_code, p.brand, p.model_number, p.name,
               p.sale_price, p.rental_price, c.name AS category,
               (SELECT COUNT(*) FROM quotation_items i WHERE i.product_id = p.product_id) AS used_lines
        FROM products p JOIN product_categories c ON c.category_id = p.category_id
        WHERE p.status = 'Active' AND c.name = ANY(:categories)
        ORDER BY c.name, p.product_code"""), {"categories": list(categories)}).mappings().all()
    return [dict(r) for r in rows]


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--categories", nargs="+", default=list(DEFAULT_CATEGORIES))
    args = parser.parse_args(argv)
    from app.db.session import SessionLocal
    db = SessionLocal()
    try:
        products = load(db, args.categories)
        db.rollback()  # read-only: nothing to keep
    finally:
        db.close()
    print(f"Active products in: {', '.join(args.categories)} ({len(products)})")
    current = None
    for p in products:
        if p["category"] != current:
            current = p["category"]
            print(f"\n{current}")
        print(_line(p))
    groups = duplicate_groups(products)
    print(f"\nSuspected duplicates: {len(groups)} group(s)")
    for n, group in enumerate(groups, 1):
        print(f"\n#{n} ({group[0]['category']})")
        for p in group:
            print(_line(p))
    if not groups:
        print("  none found by model token or name. Check the list above by eye.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
