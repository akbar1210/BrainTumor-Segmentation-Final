
from fastapi import APIRouter, Depends
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.dependencies import get_current_user
from app.db.session import get_db
from app.models.audit_log import AuditLog
from app.models.mri_image import MRIImage
from app.models.patient import Patient
from app.models.patient_assignment import PatientAssignment
from app.models.segmentation_result import SegmentationResult
from app.models.user import User
from app.schemas.audit_log import AuditLogResponse
from app.services.access_control import validate_user_role


router = APIRouter(tags=["Dashboard"])


ROLE_DESCRIPTIONS = {
    "admin": (
        "Mengelola seluruh pengguna, pasien, MRI, "
        "hasil segmentasi, dan konfigurasi sistem."
    ),
    "researcher": (
        "Mengelola pasien dan MRI milik sendiri, "
        "menjalankan model AI, serta mengelola hasil segmentasi."
    ),
    "examiner": (
        "Mengelola pasien dan MRI milik sendiri, "
        "menjalankan model AI, serta mengelola hasil segmentasi."
    ),
    "annotator": (
        "Mengakses pasien yang ditugaskan dan membuat "
        "atau mengedit anotasi segmentasi."
    ),
    "viewer": (
        "Melihat pasien, MRI, dan hasil segmentasi "
        "yang ditugaskan tanpa mengubah data."
    ),
}


@router.get("/summary")
def dashboard_summary(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    validate_user_role(current_user)

    patients_query = select(Patient.id)

    if current_user.role == "admin":
        pass

    elif current_user.role in {"researcher", "examiner"}:
        patients_query = patients_query.where(
            Patient.created_by_id == current_user.id
        )

    elif current_user.role in {"annotator", "viewer"}:
        patients_query = (
            patients_query
            .join(
                PatientAssignment,
                PatientAssignment.patient_id == Patient.id,
            )
            .where(
                PatientAssignment.user_id == current_user.id,
                PatientAssignment.access_role == current_user.role,
            )
        )

    visible_patients = patients_query.distinct().subquery()

    visible_patient_ids = select(visible_patients.c.id)

    total_patients = (
        db.scalar(
            select(func.count())
            .select_from(visible_patients)
        )
        or 0
    )

    total_mri = (
        db.scalar(
            select(func.count())
            .select_from(MRIImage)
            .where(
                MRIImage.patient_id.in_(visible_patient_ids)
            )
        )
        or 0
    )

    total_segmentations = (
        db.scalar(
            select(func.count())
            .select_from(SegmentationResult)
            .join(
                MRIImage,
                MRIImage.id == SegmentationResult.image_id,
            )
            .where(
                MRIImage.patient_id.in_(visible_patient_ids)
            )
        )
        or 0
    )

    return {
        "role": current_user.role,
        "role_description": ROLE_DESCRIPTIONS[current_user.role],
        "total_patients": total_patients,
        "total_mri": total_mri,
        "total_segmentations": total_segmentations,
    }


@router.get(
    "/activity",
    response_model=list[AuditLogResponse],
)
def dashboard_activity(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """
    Return recent persisted activities.

    Administrators can see the global audit stream. Other roles only see
    events performed by their own account, preventing cross-user metadata
    leakage in the shared dashboard.
    """
    statement = select(AuditLog)

    if current_user.role != "admin":
        statement = statement.where(
            AuditLog.actor_id == current_user.id
        )

    activities = db.scalars(
        statement
        .order_by(
            AuditLog.created_at.desc(),
            AuditLog.id.desc(),
        )
        .limit(12)
    ).all()

    return list(activities)
