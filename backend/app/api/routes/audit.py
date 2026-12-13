
from uuid import UUID

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.api.dependencies import require_admin
from app.db.session import get_db
from app.models.user import User
from app.schemas.audit_log import AuditLogPage
from app.services.audit_log_service import list_audit_logs


router = APIRouter(
    prefix="/admin/audit-logs",
    tags=["Administration Audit"],
)


@router.get(
    "",
    response_model=AuditLogPage,
)
def get_audit_logs(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    action: str | None = Query(default=None, max_length=80),
    entity_type: str | None = Query(default=None, max_length=80),
    actor_id: UUID | None = Query(default=None),
    db: Session = Depends(get_db),
    admin: User = Depends(require_admin),
):
    return list_audit_logs(
        db,
        page=page,
        page_size=page_size,
        action=action,
        entity_type=entity_type,
        actor_id=actor_id,
    )
