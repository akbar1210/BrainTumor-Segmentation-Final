
from typing import Literal
from uuid import UUID

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.mri_image import MRIImage
from app.models.patient import Patient
from app.models.patient_assignment import PatientAssignment
from app.models.segmentation_result import SegmentationResult
from app.models.user import User


AccessAction = Literal[
    "read",
    "manage",
    "inference",
    "annotate",
    "evaluate",
]


VALID_ROLES = {
    "admin",
    "researcher",
    "examiner",
    "annotator",
    "viewer",
}


ROLE_PERMISSIONS: dict[str, set[str]] = {
    "admin": {
        "read",
        "manage",
        "inference",
        "annotate",
        "evaluate",
    },
    "researcher": {
        "read",
        "manage",
        "inference",
        "annotate",
        "evaluate",
    },
    "examiner": {
        "read",
        "manage",
        "inference",
        "annotate",
        "evaluate",
    },
    "annotator": {
        "read",
        "annotate",
        "evaluate",
    },
    "viewer": {
        "read",
    },
}


# ============================================================
# USER VALIDATION
# ============================================================

def validate_user_role(user: User) -> None:
    """
    Validate account status and assigned role.
    """

    if not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Akun pengguna tidak aktif.",
        )

    if user.role not in VALID_ROLES:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Role pengguna tidak valid.",
        )


def validate_access_action(action: str) -> None:
    """
    Prevent unsupported access actions.
    """

    allowed_actions = {
        "read",
        "manage",
        "inference",
        "annotate",
        "evaluate",
    }

    if action not in allowed_actions:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Jenis tindakan akses tidak valid.",
        )


# ============================================================
# PATIENT ASSIGNMENT
# ============================================================

def get_patient_assignment(
    db: Session,
    user: User,
    patient_id: UUID,
) -> PatientAssignment | None:
    """
    Retrieve assignment belonging to a user.

    The assignment role must match the user's current role.
    """

    return db.scalar(
        select(PatientAssignment).where(
            PatientAssignment.patient_id == patient_id,
            PatientAssignment.user_id == user.id,
            PatientAssignment.access_role == user.role,
        )
    )


def has_patient_assignment(
    db: Session,
    user: User,
    patient_id: UUID,
) -> bool:
    return (
        get_patient_assignment(
            db=db,
            user=user,
            patient_id=patient_id,
        )
        is not None
    )


# ============================================================
# ACCESS CONTROL
# ============================================================

def can_access_patient(
    db: Session,
    user: User,
    patient: Patient,
    action: AccessAction,
) -> bool:
    """
    Determine whether a user can perform an action
    on a particular patient.

    Rules:
    - Admin: full access.
    - Researcher: access to own patients.
    - Annotator: assigned patients, annotation and evaluation.
    - Viewer: assigned patients, read-only.
    """

    validate_user_role(user)
    validate_access_action(action)

    # --------------------------------------------------------
    # Check role permission
    # --------------------------------------------------------

    permissions = ROLE_PERMISSIONS.get(
        user.role,
        set(),
    )

    if action not in permissions:
        return False

    # --------------------------------------------------------
    # Administrator has full access
    # --------------------------------------------------------

    if user.role == "admin":
        return True

    # --------------------------------------------------------
    # Researcher can access only their own patients
    # --------------------------------------------------------

    if user.role in {"researcher", "examiner"}:
        return patient.created_by_id == user.id

    # --------------------------------------------------------
    # Annotator and viewer require patient assignment
    # --------------------------------------------------------

    if user.role in {
        "annotator",
        "viewer",
    }:
        return has_patient_assignment(
            db=db,
            user=user,
            patient_id=patient.id,
        )

    return False


# ============================================================
# REQUIRE PATIENT ACCESS
# ============================================================

def require_patient_access(
    db: Session,
    user: User,
    patient_id: UUID,
    action: AccessAction = "read",
) -> Patient:
    """
    Retrieve a patient after validating access permission.
    """

    validate_user_role(user)

    patient = db.get(
        Patient,
        patient_id,
    )

    if patient is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Data pasien tidak ditemukan.",
        )

    if not can_access_patient(
        db=db,
        user=user,
        patient=patient,
        action=action,
    ):
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Data pasien tidak ditemukan.",
        )

    return patient


# ============================================================
# REQUIRE MRI ACCESS
# ============================================================

def require_mri_access(
    db: Session,
    user: User,
    image_id: UUID,
    action: AccessAction = "read",
) -> MRIImage:
    """
    Retrieve an MRI image after validating patient access.
    """

    validate_user_role(user)

    mri = db.get(
        MRIImage,
        image_id,
    )

    if mri is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="MRI tidak ditemukan.",
        )

    require_patient_access(
        db=db,
        user=user,
        patient_id=mri.patient_id,
        action=action,
    )

    return mri


# ============================================================
# REQUIRE SEGMENTATION ACCESS
# ============================================================

def require_segmentation_access(
    db: Session,
    user: User,
    result_id: UUID,
    action: AccessAction = "read",
) -> SegmentationResult:
    """
    Retrieve segmentation result after validating
    access to its associated MRI image.
    """

    validate_user_role(user)

    result = db.get(
        SegmentationResult,
        result_id,
    )

    if result is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Hasil segmentasi tidak ditemukan.",
        )

    require_mri_access(
        db=db,
        user=user,
        image_id=result.image_id,
        action=action,
    )

    return result


# ============================================================
# SPECIALIZED ACCESS HELPERS
# ============================================================

def require_patient_management(
    db: Session,
    user: User,
    patient_id: UUID,
) -> Patient:
    return require_patient_access(
        db=db,
        user=user,
        patient_id=patient_id,
        action="manage",
    )


def require_patient_annotation(
    db: Session,
    user: User,
    patient_id: UUID,
) -> Patient:
    return require_patient_access(
        db=db,
        user=user,
        patient_id=patient_id,
        action="annotate",
    )


def require_patient_evaluation(
    db: Session,
    user: User,
    patient_id: UUID,
) -> Patient:
    return require_patient_access(
        db=db,
        user=user,
        patient_id=patient_id,
        action="evaluate",
    )


def require_patient_inference(
    db: Session,
    user: User,
    patient_id: UUID,
) -> Patient:
    return require_patient_access(
        db=db,
        user=user,
        patient_id=patient_id,
        action="inference",
    )
