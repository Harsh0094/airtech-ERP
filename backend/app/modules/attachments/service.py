from pathlib import Path
from uuid import uuid4

from fastapi import HTTPException
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.core.config import settings

ALLOWED_EXTENSIONS = {".pdf", ".png", ".jpg", ".jpeg", ".webp", ".doc", ".docx", ".xls", ".xlsx", ".csv", ".txt"}
MAX_BYTES = 15 * 1024 * 1024


def _root():
    configured = Path(settings.ATTACHMENT_STORAGE_PATH)
    backend = Path(__file__).resolve().parents[3]
    return (configured if configured.is_absolute() else backend / configured).resolve()


def _enquiry_id(db: Session, entity_type, entity_id):
    if entity_type == "enquiry":
        return db.execute(text("SELECT enquiry_id FROM sales_enquiries WHERE enquiry_id=:id"),
                          {"id": str(entity_id)}).scalar_one_or_none()
    if entity_type == "quotation":
        return db.execute(text("SELECT enquiry_id FROM quotations WHERE quotation_id=:id"), {"id": str(entity_id)}).scalar_one_or_none()
    kind = {"sor": "sor", "change_request": "change_request", "purchase_document": "purchase_document", "order": "sor"}.get(entity_type)
    if kind:
        row = db.execute(text("SELECT payload FROM sales_order_records WHERE record_id=:id AND record_type=:kind"),
                         {"id": str(entity_id), "kind": kind}).mappings().first()
        if row:
            payload = row["payload"]
            return payload.get("enquiry_id") if isinstance(payload, dict) else None
    return None


def _authorize(db, entity_type, entity_id, actor, write=False):
    role = actor.get("role")
    enquiry_id = _enquiry_id(db, entity_type, entity_id)
    if not enquiry_id:
        raise HTTPException(404, "Attachment entity not found")
    if role in ("Admin", "Sales Manager", "SDE"):
        return
    if write and role == "Accounts":
        raise HTTPException(403, "Accounts access is read-only")
    if role in ("Order / Store", "Store Team") and entity_type not in ("sor", "order", "purchase_document", "change_request"):
        raise HTTPException(403, "Store access is limited to order workflow attachments")
    if role not in ("Sales", "Order / Store", "Store Team", "Accounts"):
        raise HTTPException(403, "Attachment access is not allowed for this role")
    if role == "Sales":
        visible = db.execute(text("""SELECT 1 FROM sales_enquiries WHERE enquiry_id=:id
            AND (created_by_user_id=:uid OR assigned_to_user_id=:uid)"""),
            {"id": str(enquiry_id), "uid": str(actor["user_id"])}).scalar_one_or_none()
        if not visible:
            raise HTTPException(403, "Enquiry is not accessible to this sales employee")
    elif entity_type not in ("sor", "order", "purchase_document", "change_request"):
        raise HTTPException(403, "Attachment access is not allowed for this entity")


def save_upload(db: Session, entity_type, entity_id, filename, content_type, data, actor):
    if entity_type not in ("enquiry", "quotation", "sor", "change_request", "purchase_document", "order"):
        raise HTTPException(422, "Unsupported attachment entity type")
    _authorize(db, entity_type, entity_id, actor, write=True)
    safe_name = Path(filename or "attachment").name
    ext = Path(safe_name).suffix.lower()
    if ext not in ALLOWED_EXTENSIONS:
        raise HTTPException(415, "This attachment file type is not allowed")
    if not data or len(data) > MAX_BYTES:
        raise HTTPException(413, "Attachment must be between 1 byte and 15 MB")
    attachment_id = str(uuid4())
    relative = Path(datetime_path()) / f"{attachment_id}{ext}"
    destination = _root() / relative
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_bytes(data)
    try:
        row = db.execute(text("""INSERT INTO sales_attachments
            (attachment_id,entity_type,entity_id,original_filename,storage_key,content_type,file_size,uploaded_by,uploaded_at)
            VALUES (:id,:type,:entity,:name,:key,:content_type,:size,:user,CURRENT_TIMESTAMP) RETURNING *"""), {
            "id": attachment_id, "type": entity_type, "entity": str(entity_id), "name": safe_name,
            "key": relative.as_posix(), "content_type": content_type or "application/octet-stream",
            "size": len(data), "user": str(actor["user_id"]),
        }).mappings().first()
        db.commit()
        return dict(row)
    except Exception:
        db.rollback()
        destination.unlink(missing_ok=True)
        raise


def datetime_path():
    from datetime import datetime, timezone
    return datetime.now(timezone.utc).strftime("%Y/%m")


def list_attachments(db: Session, entity_type, entity_id, actor):
    _authorize(db, entity_type, entity_id, actor)
    return [dict(row) for row in db.execute(text("""SELECT attachment_id,entity_type,entity_id,original_filename,
        content_type,file_size,uploaded_by,uploaded_at FROM sales_attachments
        WHERE entity_type=:type AND entity_id=:entity ORDER BY uploaded_at"""),
        {"type": entity_type, "entity": str(entity_id)}).mappings()]


def get_attachment(db: Session, attachment_id, actor):
    row = db.execute(text("SELECT * FROM sales_attachments WHERE attachment_id=:id"), {"id": str(attachment_id)}).mappings().first()
    if not row:
        raise HTTPException(404, "Attachment not found")
    item = dict(row)
    _authorize(db, item["entity_type"], item["entity_id"], actor)
    path = (_root() / item["storage_key"]).resolve()
    try:
        path.relative_to(_root())
    except ValueError:
        raise HTTPException(500, "Attachment storage path is invalid")
    if not path.is_file():
        raise HTTPException(404, "Attachment file is missing")
    return item, path
