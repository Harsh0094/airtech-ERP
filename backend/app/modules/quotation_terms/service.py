"""Admin management of master T&C clauses, Payment/Billing options (DD-011) and
quotation subject templates (DD-016 rule 4).

Rows are never deleted: they are activated or deactivated. Every write appends a
quotation_terms_audit row with the old and new values of the changed fields.
"""
import json
from datetime import datetime, timezone
from uuid import UUID, uuid4

from fastapi import HTTPException
from sqlalchemy import text

from app.modules.quotation_terms.engine import APPLICABILITY_COLUMNS

MASTER_FIELDS = ("term_name", "term_text", *APPLICABILITY_COLUMNS, "display_order", "is_active")
OPTION_FIELDS = ("term_type", "term_value", "sort_order", "is_active")
SUBJECT_FIELDS = ("subject_text", "sale_type", "display_order", "is_active")

ENTITIES = {
    "master": {"table": "master_quotation_terms", "key": "term_id", "fields": MASTER_FIELDS,
               "label": "Term", "order": "display_order, term_name"},
    "option": {"table": "quotation_term_options", "key": "option_id", "fields": OPTION_FIELDS,
               "label": "Term option", "order": "term_type, sort_order, term_value"},
    "subject_template": {"table": "quotation_subject_templates", "key": "template_id", "fields": SUBJECT_FIELDS,
                         "label": "Subject template", "order": "display_order, subject_text"},
}


def _now():
    return datetime.now(timezone.utc)


def _plain(row):
    if row is None:
        return None
    out = {}
    for key, value in dict(row).items():
        if isinstance(value, UUID):
            value = str(value)
        elif isinstance(value, datetime):
            value = value.isoformat()
        out[key] = value
    return out


def _valid_uuid(value):
    try:
        UUID(str(value))
        return True
    except ValueError:
        return False


def _fetch(db, entity, row_id):
    spec = ENTITIES[entity]
    if not _valid_uuid(row_id):
        return None
    row = db.execute(text(f"SELECT * FROM {spec['table']} WHERE {spec['key']}=:id"),
                     {"id": str(row_id)}).mappings().first()
    return _plain(row)


def _audit(db, entity, entity_id, action, actor, before, after):
    db.execute(text("""INSERT INTO quotation_terms_audit
        (event_id, entity, entity_id, action, actor_id, occurred_at, before_data, after_data)
        VALUES (:event, :entity, :entity_id, :action, :actor, :at, CAST(:before AS JSONB), CAST(:after AS JSONB))"""),
        {"event": str(uuid4()), "entity": entity, "entity_id": str(entity_id), "action": action,
         "actor": str(actor["user_id"]), "at": _now(),
         "before": json.dumps(before, default=str) if before is not None else None,
         "after": json.dumps(after, default=str)})


def _list(db, entity, where="", params=None):
    spec = ENTITIES[entity]
    rows = db.execute(text(f"SELECT * FROM {spec['table']}{where} ORDER BY {spec['order']}"),
                      params or {}).mappings().all()
    return [_plain(r) for r in rows]


def _check_duplicate(db, entity, values, exclude_id=None):
    spec = ENTITIES[entity]
    if entity == "master":
        sql = "SELECT 1 FROM master_quotation_terms WHERE LOWER(TRIM(term_name))=LOWER(:v)"
        params = {"v": values["term_name"].strip()}
        message = "A master term with this name already exists"
    elif entity == "subject_template":
        sql = "SELECT 1 FROM quotation_subject_templates WHERE LOWER(TRIM(subject_text))=LOWER(:v)"
        params = {"v": values["subject_text"].strip()}
        message = "A subject template with this text already exists"
    else:
        sql = ("SELECT 1 FROM quotation_term_options "
               "WHERE term_type=:t AND LOWER(TRIM(term_value))=LOWER(:v)")
        params = {"t": values["term_type"], "v": values["term_value"].strip()}
        message = f"This {values['term_type']} option already exists"
    if exclude_id:
        sql += f" AND {spec['key']}<>:exclude"
        params["exclude"] = str(exclude_id)
    if db.execute(text(sql), params).first():
        raise HTTPException(409, message)


def _create(db, entity, values, actor):
    spec = ENTITIES[entity]
    _check_duplicate(db, entity, values)
    row_id = str(uuid4())
    record = {**values, "is_active": True}
    columns = [spec["key"], *record.keys(), "created_by", "updated_by", "created_at", "updated_at"]
    db.execute(
        text(f"INSERT INTO {spec['table']} ({', '.join(columns)}) VALUES "
             f"(:row_id, {', '.join(':' + k for k in record)}, :actor, :actor, :at, :at)"),
        {**record, "row_id": row_id, "actor": str(actor["user_id"]), "at": _now()},
    )
    _audit(db, entity, row_id, "created", actor, None, record)
    db.commit()
    return _fetch(db, entity, row_id) or {spec["key"]: row_id, **record}


def _update(db, entity, row_id, values, actor, action="updated"):
    spec = ENTITIES[entity]
    before = _fetch(db, entity, row_id)
    if not before:
        raise HTTPException(404, f"{spec['label']} not found")
    changed = {k: v for k, v in values.items() if before.get(k) != v}
    if not changed:
        return before
    if entity == "subject_template" and "subject_text" in changed:
        _check_duplicate(db, entity, values, exclude_id=row_id)
    if entity == "master" and "term_name" in changed:
        _check_duplicate(db, entity, values, exclude_id=row_id)
    if entity == "option" and ({"term_type", "term_value"} & changed.keys()):
        _check_duplicate(db, entity, {**before, **values}, exclude_id=row_id)
    sets = ", ".join(f"{k}=:{k}" for k in changed)
    db.execute(
        text(f"UPDATE {spec['table']} SET {sets}, updated_by=:actor, updated_at=:at "
             f"WHERE {spec['key']}=:row_id"),
        {**changed, "row_id": str(row_id), "actor": str(actor["user_id"]), "at": _now()},
    )
    _audit(db, entity, row_id, action, actor, {k: before.get(k) for k in changed}, changed)
    db.commit()
    return _fetch(db, entity, row_id) or {**before, **changed}


# Master clauses -------------------------------------------------------------

def list_master_terms(db, active=None):
    if active is None:
        return _list(db, "master")
    return _list(db, "master", " WHERE is_active=:a", {"a": active})


def create_master_term(db, payload, actor):
    return _create(db, "master", payload.model_dump(), actor)


def update_master_term(db, term_id, payload, actor):
    return _update(db, "master", term_id, payload.model_dump(), actor)


def set_master_active(db, term_id, active, actor):
    return _update(db, "master", term_id, {"is_active": active}, actor,
                   "activated" if active else "deactivated")


# Payment / Billing options --------------------------------------------------

def list_options(db, term_type=None, active_only=True):
    clauses, params = [], {}
    if term_type:
        clauses.append("term_type=:t")
        params["t"] = term_type
    if active_only:
        clauses.append("is_active IS TRUE")
    where = " WHERE " + " AND ".join(clauses) if clauses else ""
    return _list(db, "option", where, params)


def create_option(db, payload, actor):
    return _create(db, "option", payload.model_dump(), actor)


def update_option(db, option_id, payload, actor):
    return _update(db, "option", option_id, payload.model_dump(), actor)


def set_option_active(db, option_id, active, actor):
    return _update(db, "option", option_id, {"is_active": active}, actor,
                   "activated" if active else "deactivated")


# Subject templates (DD-016 rule 4) -----------------------------------------

def list_subject_templates(db, active_only=True):
    if not active_only:
        return _list(db, "subject_template")
    return _list(db, "subject_template", " WHERE is_active IS TRUE")


def create_subject_template(db, payload, actor):
    return _create(db, "subject_template", payload.model_dump(), actor)


def update_subject_template(db, template_id, payload, actor):
    return _update(db, "subject_template", template_id, payload.model_dump(), actor)


def set_subject_template_active(db, template_id, active, actor):
    return _update(db, "subject_template", template_id, {"is_active": active}, actor,
                   "activated" if active else "deactivated")


def history(db, entity, row_id):
    rows = db.execute(text("""SELECT * FROM quotation_terms_audit
        WHERE entity=:entity AND entity_id=:id ORDER BY occurred_at"""),
        {"entity": entity, "id": str(row_id)}).mappings().all()
    return [_plain(r) for r in rows]
