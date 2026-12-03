from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.modules.auth.dependencies import require_roles
from app.modules.quotation_terms import service
from app.modules.quotation_terms.engine import build_quotation_terms
from app.modules.quotation_terms.schemas import (
    MasterTermIn, SubjectTemplateIn, TermOptionIn, TermsPreviewIn, TermType,
)

router = APIRouter(prefix="/quotation-terms", tags=["Quotation Terms"])

# DD-011: the master clauses and Payment/Billing options are managed by Admin only
# (SDE has no configuration authority, OLD_VS_NEW §10). The quotation roles may read
# the active options and preview the generated terms.
ADMIN = ("Admin",)
QUOTE = ("Admin", "Sales", "Sales Manager", "SDE")


# Master clauses (Admin only) ------------------------------------------------

@router.get("/master")
def list_master_terms(active: bool | None = None, db: Session = Depends(get_db),
                      user: dict = Depends(require_roles(*ADMIN))):
    return service.list_master_terms(db, active)


@router.post("/master", status_code=201)
def create_master_term(payload: MasterTermIn, db: Session = Depends(get_db),
                       user: dict = Depends(require_roles(*ADMIN))):
    return service.create_master_term(db, payload, user)


@router.put("/master/{term_id}")
def update_master_term(term_id: str, payload: MasterTermIn, db: Session = Depends(get_db),
                       user: dict = Depends(require_roles(*ADMIN))):
    return service.update_master_term(db, term_id, payload, user)


@router.post("/master/{term_id}/activate")
def activate_master_term(term_id: str, db: Session = Depends(get_db),
                         user: dict = Depends(require_roles(*ADMIN))):
    return service.set_master_active(db, term_id, True, user)


@router.post("/master/{term_id}/deactivate")
def deactivate_master_term(term_id: str, db: Session = Depends(get_db),
                           user: dict = Depends(require_roles(*ADMIN))):
    return service.set_master_active(db, term_id, False, user)


@router.get("/master/{term_id}/history")
def master_term_history(term_id: str, db: Session = Depends(get_db),
                        user: dict = Depends(require_roles(*ADMIN))):
    return service.history(db, "master", term_id)


# Payment / Billing options --------------------------------------------------

@router.get("/options")
def list_term_options(term_type: TermType | None = None, active_only: bool = Query(default=True),
                      db: Session = Depends(get_db), user: dict = Depends(require_roles(*QUOTE))):
    # Only Admin may see deactivated options.
    return service.list_options(db, term_type, active_only or user.get("role") != "Admin")


@router.post("/options", status_code=201)
def create_term_option(payload: TermOptionIn, db: Session = Depends(get_db),
                       user: dict = Depends(require_roles(*ADMIN))):
    return service.create_option(db, payload, user)


@router.put("/options/{option_id}")
def update_term_option(option_id: str, payload: TermOptionIn, db: Session = Depends(get_db),
                       user: dict = Depends(require_roles(*ADMIN))):
    return service.update_option(db, option_id, payload, user)


@router.post("/options/{option_id}/activate")
def activate_term_option(option_id: str, db: Session = Depends(get_db),
                         user: dict = Depends(require_roles(*ADMIN))):
    return service.set_option_active(db, option_id, True, user)


@router.post("/options/{option_id}/deactivate")
def deactivate_term_option(option_id: str, db: Session = Depends(get_db),
                           user: dict = Depends(require_roles(*ADMIN))):
    return service.set_option_active(db, option_id, False, user)


# Subject templates (DD-016 rule 4) -----------------------------------------
# Admin manages them. The quotation roles read the active ones for the form's dropdown.

@router.get("/subject-templates")
def list_subject_templates(active_only: bool = Query(default=True), db: Session = Depends(get_db),
                           user: dict = Depends(require_roles(*QUOTE))):
    # Only Admin may see deactivated templates.
    return service.list_subject_templates(db, active_only or user.get("role") != "Admin")


@router.post("/subject-templates", status_code=201)
def create_subject_template(payload: SubjectTemplateIn, db: Session = Depends(get_db),
                            user: dict = Depends(require_roles(*ADMIN))):
    return service.create_subject_template(db, payload, user)


@router.put("/subject-templates/{template_id}")
def update_subject_template(template_id: str, payload: SubjectTemplateIn, db: Session = Depends(get_db),
                            user: dict = Depends(require_roles(*ADMIN))):
    return service.update_subject_template(db, template_id, payload, user)


@router.post("/subject-templates/{template_id}/activate")
def activate_subject_template(template_id: str, db: Session = Depends(get_db),
                              user: dict = Depends(require_roles(*ADMIN))):
    return service.set_subject_template_active(db, template_id, True, user)


@router.post("/subject-templates/{template_id}/deactivate")
def deactivate_subject_template(template_id: str, db: Session = Depends(get_db),
                                user: dict = Depends(require_roles(*ADMIN))):
    return service.set_subject_template_active(db, template_id, False, user)


@router.get("/subject-templates/{template_id}/history")
def subject_template_history(template_id: str, db: Session = Depends(get_db),
                             user: dict = Depends(require_roles(*ADMIN))):
    return service.history(db, "subject_template", template_id)


# Engine preview for the quotation form --------------------------------------

@router.post("/preview")
def preview_terms(payload: TermsPreviewIn, db: Session = Depends(get_db),
                  user: dict = Depends(require_roles(*QUOTE))):
    return build_quotation_terms(db, payload.category, payload.payment_terms, payload.billing_terms,
                                 payload.validity_days)
