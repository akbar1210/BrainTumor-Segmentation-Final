from __future__ import annotations

from typing import Any
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.audit_log import AuditLog


def record_activity(
    db: Session,
    *,
    actor_id: UUID | None,
    action: str,
    entity_type: str,
    entity_id: UUID | str | None,
    description: str,
    details: dict[str, Any] | None = None,
) -> AuditLog:
    """
    Add a real user activity to the current database transaction.

    This helper intentionally does not commit. The activity is persisted
    atomically with the business operation that produced it.
    """
    activity = AuditLog(
        actor_id=actor_id,
        action=action,
        entity_type=entity_type,
        entity_id=str(entity_id) if entity_id is not None else None,
        description=description,
        details=details,
    )
    db.add(activity)
    return activity


def list_audit_logs(
    db: Session,
    *,
    page: int = 1,
    page_size: int = 20,
    action: str | None = None,
    entity_type: str | None = None,
    actor_id: UUID | None = None,
) -> dict[str, Any]:
    """Return a filtered, newest-first audit log page."""
    filters = []

    if action:
        filters.append(AuditLog.action == action)

    if entity_type:
        filters.append(AuditLog.entity_type == entity_type)

    if actor_id is not None:
        filters.append(AuditLog.actor_id == actor_id)

    count_statement = select(func.count()).select_from(AuditLog)
    statement = select(AuditLog)

    if filters:
        count_statement = count_statement.where(*filters)
        statement = statement.where(*filters)

    total = int(db.scalar(count_statement) or 0)
    total_pages = (total + page_size - 1) // page_size

    items = db.scalars(
        statement
        .order_by(AuditLog.created_at.desc(), AuditLog.id.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).all()

    return {
        "items": list(items),
        "total": total,
        "page": page,
        "page_size": page_size,
        "total_pages": total_pages,
    }
