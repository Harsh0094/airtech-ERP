"""Pure helpers of DD-015: kit expansion and the "along with ..." inclusions text.

No database access here, so the quotation module, the API and the tests share them.
"""
from decimal import Decimal


def _qty(value) -> Decimal:
    return Decimal(str(value if value is not None else 0))


def _number(value):
    if value is None:
        return None
    number = Decimal(str(value))
    return int(number) if number == number.to_integral_value() else float(number)


def kit_rate(product: dict, sale_type: str):
    """The master rate for the kit's target sale type. A missing price stays blank (DD-010)."""
    key = "rental_price" if sale_type == "Rental" else "sale_price"
    value = product.get(key)
    return float(value) if value is not None else None


def expand_kit(kit: dict, items: list[dict], units, link_key: str | None = None):
    """Quotation lines of `kit` for `units` main units.

    `items` are kit_items joined with their product: product_id, product_code, name, unit,
    qty_per_unit, sale_price, rental_price, hsn_code, sac_code, active, kit_item_id.
    qty = qty_per_unit x units. Inactive products are skipped and named in `skipped`.
    Each line keeps an `origin` snapshot of its default values for the "changed" tag (6c).
    """
    units = _qty(units)
    lines, skipped = [], []
    for item in sorted(items, key=lambda i: i.get("position") or 0):
        if not item.get("active", True):
            skipped.append(item.get("name") or item.get("product_code") or str(item.get("product_id")))
            continue
        quantity = _qty(item["qty_per_unit"]) * units
        line = {
            "description": item.get("name") or "",
            "product_id": str(item["product_id"]),
            "product_code": item.get("product_code"),
            "quantity": _number(quantity),
            "unit": item.get("unit") or "Nos",
            "rate": kit_rate(item, kit.get("target_sale_type") or "Outright Sale"),
            "hsn_code": item.get("hsn_code") or None,
            "sac_code": item.get("sac_code") or None,
            "remark": kit.get("default_remark") or None,
        }
        line["origin"] = {
            "source": "kit", "kit_id": str(kit["kit_id"]), "kit_item_id": str(item.get("kit_item_id")),
            "link_key": link_key, "default": {k: line[k] for k in (
                "description", "quantity", "unit", "rate", "hsn_code", "sac_code", "remark")},
        }
        lines.append(line)
    return lines, skipped


def inclusion_label(entry: dict) -> str:
    """Printed name of one included accessory: its own short label, the slot label, its name."""
    return (entry.get("inclusion_label") or entry.get("label") or entry.get("name") or "").strip()


def inclusions_text(entries) -> str:
    """'along with Li-on Battery, Belt Clip, Antenna, ...' for a list of included accessories."""
    labels = [inclusion_label(e) for e in entries or []]
    labels = [label for label in labels if label]
    return ("along with " + ", ".join(labels)) if labels else ""


def slot_default_entries(slots: list[dict]) -> list[dict]:
    """Inclusion entries of a standard set: one per slot that has a default accessory."""
    entries = []
    for slot in sorted(slots, key=lambda s: s.get("position") or 0):
        default = slot.get("default_accessory")
        if not default:
            continue
        entries.append({"slot_type": slot["slot_type"], "label": slot["label"],
                        "inclusion_label": default.get("inclusion_label") or slot["label"],
                        "product_id": default["product_id"], "product_code": default.get("product_code"),
                        "name": default.get("name"), "qty": slot.get("qty") or 1, "source": "default"})
    return entries
