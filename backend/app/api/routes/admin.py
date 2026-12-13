
from datetime import datetime
from typing import Any, Literal
from uuid import UUID

from fastapi import (
    APIRouter,
    Depends,
    HTTPException,
    Query,
    status,
)
from pydantic import (
    BaseModel,
    ConfigDict,
    EmailStr,
    Field,
    field_validator,
)
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.api.dependencies import require_admin
from app.core.auth_security import hash_password
from app.db.session import get_db
from app.models.audit_log import AuditLog
from app.models.patient import Patient
from app.models.patient_assignment import PatientAssignment
from app.models.user import User
from app.schemas.user import UserResponse


router = APIRouter(
    tags=["Administration"],
)


AdminRole = Literal[
    "admin",
    "researcher",
    "examiner",
    "annotator",
    "viewer",
]

AssignmentRole = Literal[
    "annotator",
    "viewer",
]


# ============================================================
# REQUEST SCHEMAS
# ============================================================

class AdminUserCreate(BaseModel):
    email: EmailStr
    full_name: str = Field(
        min_length=2,
        max_length=120,
    )
    password: str = Field(
        min_length=8,
        max_length=128,
    )
    role: AdminRole

    @field_validator("full_name")
    @classmethod
    def validate_full_name(
        cls,
        value: str,
    ) -> str:
        value = value.strip()

        if len(value) < 2:
            raise ValueError(
                "Nama lengkap minimal 2 karakter."
            )

        return value


class AdminUserUpdate(BaseModel):
    full_name: str | None = Field(
        default=None,
        min_length=2,
        max_length=120,
    )
    role: AdminRole | None = None
    is_active: bool | None = None

    @field_validator("full_name")
    @classmethod
    def validate_full_name(
        cls,
        value: str | None,
    ) -> str | None:
        if value is None:
            return None

        value = value.strip()

        if len(value) < 2:
            raise ValueError(
                "Nama lengkap minimal 2 karakter."
            )

        return value


class AssignmentCreate(BaseModel):
    patient_id: UUID
    user_id: UUID
    access_role: AssignmentRole


# ============================================================
# RESPONSE SCHEMAS
# ============================================================

class AssignmentResponse(BaseModel):
    model_config = ConfigDict(
        from_attributes=True,
    )

    id: UUID
    patient_id: UUID
    user_id: UUID
    assigned_by_id: UUID | None
    access_role: str
    created_at: datetime


class AuditLogResponse(BaseModel):
    model_config = ConfigDict(
        from_attributes=True,
    )

    id: UUID
    actor_id: UUID | None
    action: str
    entity_type: str
    entity_id: str | None
    description: str
    details: dict[str, Any] | None
    created_at: datetime


class AuditLogPageResponse(BaseModel):
    items: list[AuditLogResponse]
    total: int
    page: int
    page_size: int
    total_pages: int


# ============================================================
# HELPER FUNCTIONS
# ============================================================

def lock_active_admins(
    db: Session,
) -> list[UUID]:
    """
    Lock active administrator rows during a transaction.

    Rows are locked in a deterministic order to reduce
    deadlock risks during concurrent administrator updates.
    """

    return list(
        db.scalars(
            select(User.id)
            .where(
                User.role == "admin",
                User.is_active.is_(True),
            )
            .order_by(User.id)
            .with_for_update()
        ).all()
    )


def record_audit_log(
    db: Session,
    *,
    actor_id: UUID,
    action: str,
    entity_type: str,
    entity_id: UUID | str,
    description: str,
    details: dict[str, Any] | None = None,
) -> None:
    """
    Add an audit event to the current transaction.

    This function intentionally does not commit.
    The audit event is committed together with the
    business operation.
    """

    db.add(
        AuditLog(
            actor_id=actor_id,
            action=action,
            entity_type=entity_type,
            entity_id=str(entity_id),
            description=description,
            details=details,
        )
    )


def raise_conflict(
    detail: str,
) -> None:
    raise HTTPException(
        status_code=status.HTTP_409_CONFLICT,
        detail=detail,
    )


# ============================================================
# USER MANAGEMENT
# ============================================================

@router.get(
    "/admin/users",
    response_model=list[UserResponse],
)
def list_users(
    db: Session = Depends(get_db),
    admin: User = Depends(require_admin),
):
    return list(
        db.scalars(
            select(User).order_by(
                User.created_at.desc()
            )
        ).all()
    )


@router.post(
    "/admin/users",
    response_model=UserResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_user(
    payload: AdminUserCreate,
    db: Session = Depends(get_db),
    admin: User = Depends(require_admin),
):
    email = str(payload.email).strip().lower()

    existing_user = db.scalar(
        select(User).where(
            User.email == email
        )
    )

    if existing_user is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Email sudah terdaftar.",
        )

    user = User(
        email=email,
        full_name=payload.full_name,
        password_hash=hash_password(
            payload.password
        ),
        role=payload.role,
        is_active=True,
    )

    try:
        db.add(user)
        db.flush()

        record_audit_log(
            db,
            actor_id=admin.id,
            action="user.created",
            entity_type="user",
            entity_id=user.id,
            description=(
                f"Admin membuat akun pengguna "
                f"{user.full_name}."
            ),
            details={
                "email": user.email,
                "full_name": user.full_name,
                "role": user.role,
                "is_active": user.is_active,
            },
        )

        db.commit()
        db.refresh(user)

    except IntegrityError:
        db.rollback()

        raise_conflict(
            "Email sudah terdaftar atau "
            "data pengguna mengalami konflik."
        )

    return user


@router.patch(
    "/admin/users/{user_id}",
    response_model=UserResponse,
)
def update_user(
    user_id: UUID,
    payload: AdminUserUpdate,
    db: Session = Depends(get_db),
    admin: User = Depends(require_admin),
):
    # --------------------------------------------------------
    # CONSISTENT LOCK ORDER
    # --------------------------------------------------------
    # Lock active administrators first, before locking the
    # target user row. This avoids different lock orders
    # between concurrent administrator update requests.
    #
    # The IDs are also used to protect the last active admin.
    # --------------------------------------------------------

    active_admin_ids = lock_active_admins(db)

    # --------------------------------------------------------
    # Lock target user
    # --------------------------------------------------------

    user = db.scalar(
        select(User)
        .where(User.id == user_id)
        .with_for_update()
    )

    if user is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Pengguna tidak ditemukan.",
        )

    changes = payload.model_dump(
        exclude_unset=True,
        exclude_none=True,
    )

    if not changes:
        return user

    new_role = changes.get(
        "role",
        user.role,
    )

    new_is_active = changes.get(
        "is_active",
        user.is_active,
    )

    # --------------------------------------------------------
    # Prevent self-deactivation and self-demotion
    # --------------------------------------------------------

    if user.id == admin.id:
        if new_is_active is False:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=(
                    "Admin tidak dapat menonaktifkan "
                    "akunnya sendiri."
                ),
            )

        if new_role != "admin":
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=(
                    "Admin tidak dapat menurunkan "
                    "role akunnya sendiri."
                ),
            )

    # --------------------------------------------------------
    # Protect the last active administrator
    # --------------------------------------------------------

    removes_active_admin = (
        user.role == "admin"
        and user.is_active
        and (
            new_is_active is False
            or new_role != "admin"
        )
    )

    if removes_active_admin:
        if len(active_admin_ids) <= 1:
            db.rollback()

            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=(
                    "Tidak dapat menonaktifkan atau "
                    "menurunkan role satu-satunya "
                    "admin aktif."
                ),
            )

    # --------------------------------------------------------
    # Capture previous values for audit
    # --------------------------------------------------------

    previous_values = {
        "full_name": user.full_name,
        "role": user.role,
        "is_active": user.is_active,
    }

    previous_role = user.role

    # --------------------------------------------------------
    # Apply user changes
    # --------------------------------------------------------

    if "full_name" in changes:
        user.full_name = changes["full_name"]

    if "role" in changes:
        user.role = changes["role"]

    if "is_active" in changes:
        user.is_active = changes["is_active"]

    # --------------------------------------------------------
    # Synchronize patient assignments after role changes
    # --------------------------------------------------------

    deleted_assignment_ids = []
    updated_assignment_ids = []

    if new_role != previous_role:
        assignments = list(
            db.scalars(
                select(PatientAssignment)
                .where(
                    PatientAssignment.user_id == user.id
                )
                .with_for_update()
            ).all()
        )

        if new_role in {"annotator", "viewer"}:
            for assignment in assignments:
                assignment.access_role = new_role

                updated_assignment_ids.append(
                    str(assignment.id)
                )
        else:
            for assignment in assignments:
                deleted_assignment_ids.append(
                    str(assignment.id)
                )

                db.delete(assignment)

    # --------------------------------------------------------
    # Record audit event and commit
    # --------------------------------------------------------

    new_values = {
        "full_name": user.full_name,
        "role": user.role,
        "is_active": user.is_active,
    }

    changed_fields = {
        key: {
            "old": previous_values[key],
            "new": new_values[key],
        }
        for key in previous_values
        if previous_values[key] != new_values[key]
    }

    try:
        record_audit_log(
            db,
            actor_id=admin.id,
            action="user.updated",
            entity_type="user",
            entity_id=user.id,
            description=(
                f"Admin memperbarui akun "
                f"{user.full_name}."
            ),
            details={
                "email": user.email,
                "changes": changed_fields,
                "updated_assignments": (
                    updated_assignment_ids
                ),
                "deleted_assignments": (
                    deleted_assignment_ids
                ),
            },
        )

        db.commit()
        db.refresh(user)

    except IntegrityError:
        db.rollback()

        raise_conflict(
            "Perubahan pengguna tidak dapat "
            "disimpan karena konflik data."
        )

    return user


# ============================================================
# PATIENT ASSIGNMENT MANAGEMENT
# ============================================================

@router.get(
    "/admin/assignments",
    response_model=list[AssignmentResponse],
)
def list_assignments(
    db: Session = Depends(get_db),
    admin: User = Depends(require_admin),
):
    return list(
        db.scalars(
            select(PatientAssignment).order_by(
                PatientAssignment.created_at.desc()
            )
        ).all()
    )


@router.post(
    "/admin/assignments",
    response_model=AssignmentResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_assignment(
    payload: AssignmentCreate,
    db: Session = Depends(get_db),
    admin: User = Depends(require_admin),
):
    # --------------------------------------------------------
    # Validate patient
    # --------------------------------------------------------

    patient = db.get(
        Patient,
        payload.patient_id,
    )

    if patient is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Pasien tidak ditemukan.",
        )

    # --------------------------------------------------------
    # Lock and validate assigned user
    # --------------------------------------------------------

    user = db.scalar(
        select(User)
        .where(User.id == payload.user_id)
        .with_for_update()
    )

    if user is None or not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Pengguna aktif tidak ditemukan.",
        )

    if user.role not in {"annotator", "viewer"}:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=(
                "Assignment hanya dapat diberikan "
                "kepada annotator atau viewer."
            ),
        )

    if user.role != payload.access_role:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=(
                "access_role harus sama dengan "
                "role pengguna."
            ),
        )

    # --------------------------------------------------------
    # Check existing assignment
    # --------------------------------------------------------

    existing_assignment = db.scalar(
        select(PatientAssignment)
        .where(
            PatientAssignment.patient_id
            == payload.patient_id,
            PatientAssignment.user_id
            == payload.user_id,
        )
        .with_for_update()
    )

    if existing_assignment is not None:
        previous_role = existing_assignment.access_role
        previous_admin = existing_assignment.assigned_by_id

        existing_assignment.access_role = (
            payload.access_role
        )
        existing_assignment.assigned_by_id = admin.id

        try:
            record_audit_log(
                db,
                actor_id=admin.id,
                action="assignment.updated",
                entity_type="patient_assignment",
                entity_id=existing_assignment.id,
                description=(
                    "Admin memperbarui penugasan pasien."
                ),
                details={
                    "patient_id": str(payload.patient_id),
                    "user_id": str(payload.user_id),
                    "previous_access_role": previous_role,
                    "new_access_role": payload.access_role,
                    "previous_assigned_by_id": (
                        str(previous_admin)
                        if previous_admin
                        else None
                    ),
                    "assigned_by_id": str(admin.id),
                },
            )

            db.commit()
            db.refresh(existing_assignment)

        except IntegrityError:
            db.rollback()

            raise_conflict(
                "Perubahan assignment mengalami konflik data."
            )

        return existing_assignment

    # --------------------------------------------------------
    # Create new assignment
    # --------------------------------------------------------

    assignment = PatientAssignment(
        patient_id=payload.patient_id,
        user_id=payload.user_id,
        assigned_by_id=admin.id,
        access_role=payload.access_role,
    )

    try:
        db.add(assignment)
        db.flush()

        record_audit_log(
            db,
            actor_id=admin.id,
            action="assignment.created",
            entity_type="patient_assignment",
            entity_id=assignment.id,
            description=(
                "Admin membuat penugasan pasien baru."
            ),
            details={
                "patient_id": str(payload.patient_id),
                "user_id": str(payload.user_id),
                "access_role": payload.access_role,
                "assigned_by_id": str(admin.id),
            },
        )

        db.commit()
        db.refresh(assignment)

    except IntegrityError:
        db.rollback()

        # A concurrent request may have created
        # the same assignment first.
        existing_assignment = db.scalar(
            select(PatientAssignment).where(
                PatientAssignment.patient_id
                == payload.patient_id,
                PatientAssignment.user_id
                == payload.user_id,
            )
        )

        if existing_assignment is None:
            raise_conflict(
                "Assignment tidak dapat dibuat "
                "karena terjadi konflik data."
            )

        previous_role = existing_assignment.access_role
        previous_admin = existing_assignment.assigned_by_id

        existing_assignment.access_role = (
            payload.access_role
        )
        existing_assignment.assigned_by_id = admin.id

        try:
            record_audit_log(
                db,
                actor_id=admin.id,
                action="assignment.updated",
                entity_type="patient_assignment",
                entity_id=existing_assignment.id,
                description=(
                    "Admin memperbarui penugasan "
                    "setelah konflik pembuatan."
                ),
                details={
                    "patient_id": str(payload.patient_id),
                    "user_id": str(payload.user_id),
                    "previous_access_role": previous_role,
                    "new_access_role": payload.access_role,
                    "previous_assigned_by_id": (
                        str(previous_admin)
                        if previous_admin
                        else None
                    ),
                    "assigned_by_id": str(admin.id),
                    "reason": "concurrent_assignment",
                },
            )

            db.commit()
            db.refresh(existing_assignment)

        except IntegrityError:
            db.rollback()

            raise_conflict(
                "Assignment mengalami konflik data."
            )

        return existing_assignment

    return assignment


@router.delete(
    "/admin/assignments/{assignment_id}",
    status_code=status.HTTP_204_NO_CONTENT,
)
def delete_assignment(
    assignment_id: UUID,
    db: Session = Depends(get_db),
    admin: User = Depends(require_admin),
):
    assignment = db.scalar(
        select(PatientAssignment)
        .where(
            PatientAssignment.id == assignment_id
        )
        .with_for_update()
    )

    if assignment is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Penugasan tidak ditemukan.",
        )

    # Capture assignment information before deletion.
    assignment_details = {
        "patient_id": str(assignment.patient_id),
        "user_id": str(assignment.user_id),
        "access_role": assignment.access_role,
        "assigned_by_id": (
            str(assignment.assigned_by_id)
            if assignment.assigned_by_id
            else None
        ),
    }

    try:
        record_audit_log(
            db,
            actor_id=admin.id,
            action="assignment.deleted",
            entity_type="patient_assignment",
            entity_id=assignment.id,
            description=(
                "Admin menghapus penugasan pasien."
            ),
            details=assignment_details,
        )

        db.delete(assignment)
        db.commit()

    except IntegrityError:
        db.rollback()

        raise_conflict(
            "Penugasan tidak dapat dihapus "
            "karena terjadi konflik data."
        )

    return None


# ============================================================
# ADMIN AUDIT TRAIL
# ============================================================

@router.get(
    "/admin/audit-logs",
    response_model=AuditLogPageResponse,
)
def list_audit_logs(
    page: int = Query(
        default=1,
        ge=1,
    ),
    page_size: int = Query(
        default=20,
        ge=1,
        le=100,
    ),
    action: str | None = Query(
        default=None,
        max_length=80,
    ),
    entity_type: str | None = Query(
        default=None,
        max_length=80,
    ),
    actor_id: UUID | None = Query(
        default=None,
    ),
    db: Session = Depends(get_db),
    admin: User = Depends(require_admin),
):
    """
    Retrieve audit logs with filtering and pagination.

    Only administrators can access this endpoint.
    """

    filters = []

    if action:
        filters.append(
            AuditLog.action == action
        )

    if entity_type:
        filters.append(
            AuditLog.entity_type == entity_type
        )

    if actor_id:
        filters.append(
            AuditLog.actor_id == actor_id
        )

    # --------------------------------------------------------
    # Count matching records
    # --------------------------------------------------------

    total = db.scalar(
        select(func.count(AuditLog.id)).where(
            *filters
        )
    ) or 0

    # --------------------------------------------------------
    # Calculate pagination
    # --------------------------------------------------------

    total_pages = (
        (total + page_size - 1) // page_size
        if total > 0
        else 0
    )

    offset = (page - 1) * page_size

    # --------------------------------------------------------
    # Retrieve audit records
    # --------------------------------------------------------

    items = list(
        db.scalars(
            select(AuditLog)
            .where(*filters)
            .order_by(
                AuditLog.created_at.desc(),
                AuditLog.id.desc(),
            )
            .offset(offset)
            .limit(page_size)
        ).all()
    )

    return {
        "items": items,
        "total": total,
        "page": page,
        "page_size": page_size,
        "total_pages": total_pages,
    }
