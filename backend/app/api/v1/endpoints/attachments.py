from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.modules.auth.dependencies import require_roles
from app.modules.attachments import service

router = APIRouter(prefix="/attachments", tags=["Attachments"])
ROLES = ("Admin", "Sales", "Sales Manager", "Order / Store", "Store Team", "Accounts", "SDE")


@router.post("/{entity_type}/{entity_id}", status_code=201)
async def upload(entity_type: str, entity_id: str, file: UploadFile = File(...),
                 db: Session = Depends(get_db), user: dict = Depends(require_roles(*ROLES))):
    data = await file.read(service.MAX_BYTES + 1)
    if len(data) > service.MAX_BYTES:
        raise HTTPException(413, "Attachment must not exceed 15 MB")
    return service.save_upload(db, entity_type, entity_id, file.filename, file.content_type, data, user)


@router.get("/{entity_type}/{entity_id}")
def list_files(entity_type: str, entity_id: str, db: Session = Depends(get_db),
               user: dict = Depends(require_roles(*ROLES))):
    return service.list_attachments(db, entity_type, entity_id, user)


@router.get("/file/{attachment_id}/download")
def download(attachment_id: str, db: Session = Depends(get_db), user: dict = Depends(require_roles(*ROLES))):
    item, path = service.get_attachment(db, attachment_id, user)
    return FileResponse(path, media_type=item["content_type"], filename=item["original_filename"])
