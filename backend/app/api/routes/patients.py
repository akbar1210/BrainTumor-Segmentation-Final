
import uuid

from fastapi import (
    APIRouter,
    Depends,
    HTTPException,
    status,
)
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.db.session import get_db
from app.models.patient import Patient
from app.models.patient_assignment import PatientAssignment
from app.models.user import User
from app.schemas.patient import (
    PatientCreate,
    PatientResponse,
    PatientUpdate,
)
from app.services.audit_log_service import record_activity
from app.services.access_control import (
    require_patient_access,
    validate_user_role,
)


router = APIRouter()


# =========================================================
# CREATE PATIENT
# Admin, researcher, dan examiner dapat membuat pasien.
# Pasien baru otomatis menjadi milik pembuatnya.
# =========================================================

@router.post(
    "/",
    response_model=PatientResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_patient(
    payload: PatientCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    validate_user_role(current_user)

    if current_user.role not in {"admin", "researcher", "examiner"}:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Anda tidak memiliki izin untuk membuat data pasien.",
        )

    patient = Patient(
        created_by_id=current_user.id,
        subject_label=payload.subject_label,
        age=payload.age,
        notes=payload.notes,
    )

    db.add(patient)
    record_activity(
        db,
        actor_id=current_user.id,
        action="patient.created",
        entity_type="patient",
        entity_id=patient.id,
        description="Pengguna membuat data pasien baru.",
        details={"role": current_user.role},
    )
    db.commit()
    db.refresh(patient)

    return patient


# =========================================================
# LIST PATIENTS
#
# Admin       : seluruh pasien.
# Researcher  : pasien miliknya sendiri.
# Annotator   : pasien yang ditugaskan kepadanya.
# Viewer      : pasien yang ditugaskan kepadanya.
# =========================================================

@router.get(
    "/",
    response_model=list[PatientResponse],
)
def list_patients(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    validate_user_role(current_user)

    statement = select(Patient)

    if current_user.role == "admin":
        pass

    elif current_user.role in {"researcher", "examiner"}:
        statement = statement.where(
            Patient.created_by_id == current_user.id
        )

    elif current_user.role in {"annotator", "viewer"}:
        statement = (
            statement
            .join(
                PatientAssignment,
                PatientAssignment.patient_id == Patient.id,
            )
            .where(
                PatientAssignment.user_id == current_user.id,
                PatientAssignment.access_role == current_user.role,
            )
            .distinct()
        )

    else:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Role pengguna tidak memiliki akses.",
        )

    statement = statement.order_by(
        Patient.created_at.desc()
    )

    return list(db.scalars(statement).all())


# =========================================================
# GET PATIENT DETAIL
# Semua role dapat membaca pasien sesuai hak aksesnya.
# =========================================================

@router.get(
    "/{patient_id}",
    response_model=PatientResponse,
)
def get_patient(
    patient_id: uuid.UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    patient = require_patient_access(
        db=db,
        user=current_user,
        patient_id=patient_id,
        action="read",
    )

    return patient


# =========================================================
# UPDATE PATIENT
# Admin, researcher, dan examiner pemilik data dapat mengubah pasien.
# Annotator dan viewer tidak dapat mengubah data pasien.
# =========================================================

@router.patch(
    "/{patient_id}",
    response_model=PatientResponse,
)
def update_patient(
    patient_id: uuid.UUID,
    payload: PatientUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    patient = require_patient_access(
        db=db,
        user=current_user,
        patient_id=patient_id,
        action="manage",
    )

    update_data = payload.model_dump(
        exclude_unset=True
    )

    for field, value in update_data.items():
        setattr(patient, field, value)

    record_activity(
        db,
        actor_id=current_user.id,
        action="patient.updated",
        entity_type="patient",
        entity_id=patient.id,
        description="Pengguna memperbarui data pasien.",
        details={"updated_fields": sorted(update_data.keys())},
    )
    db.commit()
    db.refresh(patient)

    return patient


# =========================================================
# DELETE PATIENT
# Admin, researcher, dan examiner pemilik data dapat menghapus pasien.
# =========================================================

@router.delete(
    "/{patient_id}",
    status_code=status.HTTP_204_NO_CONTENT,
)
def delete_patient(
    patient_id: uuid.UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    patient = require_patient_access(
        db=db,
        user=current_user,
        patient_id=patient_id,
        action="manage",
    )

    record_activity(
        db,
        actor_id=current_user.id,
        action="patient.deleted",
        entity_type="patient",
        entity_id=patient.id,
        description="Pengguna menghapus data pasien.",
        details=None,
    )
    db.delete(patient)
    db.commit()

    return None
