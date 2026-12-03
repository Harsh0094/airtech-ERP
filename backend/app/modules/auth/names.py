"""Resolve user ids to display names for history and audit responses (F2).

Names are added when reading. Stored history is never rewritten.
"""
from sqlalchemy import text

UNKNOWN_USER = "Unknown user"


def _name_key(field):
    if field.endswith("_user_id"):
        return field[: -len("_user_id")] + "_name"
    if field.endswith("_id"):
        return field[: -len("_id")] + "_name"
    return field + "_name"


def user_names(db, ids):
    wanted = sorted({str(i) for i in ids if i})
    if not wanted:
        return {}
    rows = db.execute(text("SELECT CAST(user_id AS TEXT) AS user_id,name FROM users WHERE CAST(user_id AS TEXT) = ANY(:ids)"),
                      {"ids": wanted}).mappings()
    return {str(row["user_id"]): row["name"] for row in rows}


def _collect(rows, fields, nested):
    ids = []
    for row in rows:
        ids.extend(row.get(f) for f in fields)
        for key, sub_fields in nested.items():
            for entry in row.get(key) or []:
                if isinstance(entry, dict):
                    ids.extend(entry.get(f) for f in sub_fields)
    return ids


def _apply(target, fields, names):
    for field in fields:
        user_id = target.get(field)
        key = _name_key(field)
        if user_id and not target.get(key):
            target[key] = names.get(str(user_id), UNKNOWN_USER)
        elif not user_id:
            target.setdefault(key, None)


def add_names(db, rows, fields=(), nested=None):
    """Add `<field>_name` for each id field on each row, and inside nested lists of dicts.

    `nested` maps a list key (for example "review_history") to the id fields of its entries.
    A name already present (non-empty) is kept. Works on a single dict or a list of dicts.
    """
    nested = nested or {}
    single = isinstance(rows, dict)
    items = [rows] if single else list(rows)
    names = user_names(db, _collect(items, fields, nested))
    for row in items:
        _apply(row, fields, names)
        for key, sub_fields in nested.items():
            for entry in row.get(key) or []:
                if isinstance(entry, dict):
                    _apply(entry, sub_fields, names)
    return items[0] if single else items
