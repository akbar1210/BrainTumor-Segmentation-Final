
from datetime import datetime, timezone
from uuid import UUID

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.mri_image import MRIImage
from app.models.patient import Patient
from app.models.patient_assignment import PatientAssignment
from app.models.segmentation_result import SegmentationResult
from app.models.segmentation_review import (
    SegmentationReview,
    SegmentationReviewEvent,
)
from app.models.user import User
from app.services.access_control import (
    require_segmentation_access,
    validate_user_role,
)


ALLOWED_REVIEW_STATUSES = {
    "approved",
    "rejected",
}

VALID_QUEUE_STATUSES = {
    "pending",
    "approved",
    "rejected",
}

ALLOWED_REVIEWER_ROLES = {
    "admin",
    "researcher",
    "examiner",
}

MAX_REVIEW_NOTES_LENGTH = 5000


def _effective_status(
    result: SegmentationResult,
    review: SegmentationReview | None,
) -> str:
    """
    Review hanya berlaku untuk versi segmentasi yang diperiksa.

    Jika versi hasil segmentasi berubah setelah direview,
    status efektif otomatis kembali menjadi pending.
    """
    if review is None:
        return "pending"

    if review.reviewed_version != result.version:
        return "pending"

    return review.status


def _visible_results_query(
    db: Session,
    user: User,
):
    """
    Membatasi hasil segmentasi berdasarkan role pengguna.

    Admin:
        Semua hasil segmentasi.

    Researcher:
        Hasil dari pasien yang dibuat olehnya.

    Annotator:
        Hasil pasien yang ditugaskan kepadanya.

    Viewer:
        Hasil pasien yang ditugaskan kepadanya.
    """
    validate_user_role(user)

    query = (
        select(
            SegmentationResult,
            MRIImage,
            Patient,
            SegmentationReview,
        )
        .join(
            MRIImage,
            MRIImage.id == SegmentationResult.image_id,
        )
        .join(
            Patient,
            Patient.id == MRIImage.patient_id,
        )
        .outerjoin(
            SegmentationReview,
            SegmentationReview.segmentation_result_id
            == SegmentationResult.id,
        )
    )

    if user.role == "admin":
        return query

    if user.role in {"researcher", "examiner"}:
        return query.where(
            Patient.created_by_id == user.id,
        )

    if user.role in {"annotator", "viewer"}:
        assignment_exists = (
            select(PatientAssignment.id)
            .where(
                PatientAssignment.patient_id == Patient.id,
                PatientAssignment.user_id == user.id,
                PatientAssignment.access_role == user.role,
            )
            .exists()
        )

        return query.where(assignment_exists)

    raise HTTPException(
        status_code=status.HTTP_403_FORBIDDEN,
        detail="Role pengguna tidak memiliki akses Quality Control.",
    )


def _build_review_item(
    result: SegmentationResult,
    image: MRIImage,
    patient: Patient,
    review: SegmentationReview | None,
) -> dict:
    """
    Membentuk data review untuk response API.
    """
    current_review = (
        review is not None
        and review.reviewed_version == result.version
    )

    return {
        "result_id": result.id,
        "image_id": image.id,
        "patient_code": patient.patient_code,
        "subject_label": patient.subject_label,
        "original_filename": image.original_filename,
        "model_name": result.model_name,
        "result_type": result.result_type,
        "version": result.version,
        "width": image.width,
        "height": image.height,
        "status": _effective_status(result, review),
        "reviewer_id": (
            review.reviewer_id if current_review else None
        ),
        "reviewer_notes": (
            review.reviewer_notes if current_review else None
        ),
        "reviewed_at": (
            review.reviewed_at if current_review else None
        ),
        "created_at": result.created_at,
        "updated_at": result.updated_at,
    }


def _validate_review_notes(
    notes: str | None,
    new_status: str,
) -> str | None:
    """
    Validasi catatan reviewer.

    Penolakan wajib memiliki alasan.
    Persetujuan boleh tanpa catatan.
    """
    if notes is not None:
        notes = notes.strip() or None

    if len(notes or "") > MAX_REVIEW_NOTES_LENGTH:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=(
                "Catatan reviewer maksimal "
                f"{MAX_REVIEW_NOTES_LENGTH} karakter."
            ),
        )

    if new_status == "rejected" and not notes:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=(
                "Alasan penolakan wajib diisi "
                "sebelum hasil segmentasi ditolak."
            ),
        )

    return notes


def _require_review_permission(
    user: User,
) -> None:
    """
    Hanya Admin dan Researcher yang boleh mengambil
    keputusan persetujuan atau penolakan.
    """
    validate_user_role(user)

    if user.role not in ALLOWED_REVIEWER_ROLES:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=(
                "Hanya Admin dan Researcher yang dapat "
                "menyetujui atau menolak hasil."
            ),
        )


def list_review_queue(
    db: Session,
    user: User,
    review_status: str | None = None,
    search: str | None = None,
) -> list[dict]:
    """
    Mengambil antrean review sesuai hak akses pengguna.
    """
    validate_user_role(user)

    if (
        review_status is not None
        and review_status not in VALID_QUEUE_STATUSES
    ):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Status review tidak valid.",
        )

    query = _visible_results_query(
        db=db,
        user=user,
    ).order_by(
        SegmentationResult.updated_at.desc(),
    )

    rows = db.execute(query).all()

    items: list[dict] = []

    keyword = search.strip().casefold() if search else None

    for result, image, patient, review in rows:
        item = _build_review_item(
            result=result,
            image=image,
            patient=patient,
            review=review,
        )

        if review_status and item["status"] != review_status:
            continue

        if keyword:
            searchable = " ".join(
                [
                    patient.patient_code or "",
                    patient.subject_label or "",
                    image.original_filename or "",
                    result.model_name or "",
                ]
            ).casefold()

            if keyword not in searchable:
                continue

        items.append(item)

    return items


def get_review_detail(
    db: Session,
    user: User,
    result_id: UUID,
) -> dict:
    """
    Mengambil detail review dan seluruh riwayat audit.

    Pemeriksaan akses menggunakan access_control pusat.
    """
    validate_user_role(user)

    require_segmentation_access(
        db=db,
        user=user,
        result_id=result_id,
        action="read",
    )

    row = db.execute(
        _visible_results_query(db, user).where(
            SegmentationResult.id == result_id,
        )
    ).first()

    if row is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Hasil segmentasi tidak ditemukan.",
        )

    result, image, patient, review = row

    item = _build_review_item(
        result=result,
        image=image,
        patient=patient,
        review=review,
    )

    events = []

    if review is not None:
        events = list(
            db.scalars(
                select(SegmentationReviewEvent)
                .where(
                    SegmentationReviewEvent.review_id == review.id,
                )
                .order_by(
                    SegmentationReviewEvent.created_at.desc(),
                )
            ).all()
        )

    item["events"] = events

    return item


def get_review_summary(
    db: Session,
    user: User,
) -> dict:
    """
    Menghitung ringkasan status review berdasarkan data
    yang dapat diakses pengguna.
    """
    items = list_review_queue(
        db=db,
        user=user,
    )

    return {
        "total": len(items),
        "pending": sum(
            item["status"] == "pending"
            for item in items
        ),
        "approved": sum(
            item["status"] == "approved"
            for item in items
        ),
        "rejected": sum(
            item["status"] == "rejected"
            for item in items
        ),
    }


def update_review_status(
    db: Session,
    user: User,
    result_id: UUID,
    new_status: str,
    notes: str | None,
) -> dict:
    """
    Menyetujui atau menolak hasil segmentasi.

    Ketentuan:
    - Hanya Admin dan Researcher yang dapat mengambil keputusan.
    - Researcher hanya dapat memutuskan hasil miliknya.
    - Penolakan wajib memiliki alasan.
    - Catatan maksimal 5.000 karakter.
    - Review terikat pada versi segmentasi tertentu.
    - Setiap keputusan dicatat dalam audit trail.
    """

    # 1. Validasi role dan status akun.

    _require_review_permission(user)

    # 2. Validasi status keputusan.

    if new_status not in ALLOWED_REVIEW_STATUSES:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=(
                "Status review harus berupa "
                "'approved' atau 'rejected'."
            ),
        )

    # 3. Validasi catatan reviewer.

    notes = _validate_review_notes(
        notes=notes,
        new_status=new_status,
    )

    try:
        # 4. Periksa akses menggunakan aturan pusat.
        #
        # Admin dapat mengelola seluruh hasil.
        # Researcher hanya dapat mengelola hasil
        # dari pasien yang dibuat olehnya.

        require_segmentation_access(
            db=db,
            user=user,
            result_id=result_id,
            action="manage",
        )

        # 5. Ambil dan kunci hasil segmentasi.
        #
        # Parent row dikunci agar keputusan review untuk
        # hasil yang sama diproses secara berurutan.

        row = db.execute(
            _visible_results_query(db, user)
            .where(
                SegmentationResult.id == result_id,
            )
            .with_for_update(
                of=SegmentationResult,
            )
        ).first()

        if row is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=(
                    "Hasil segmentasi tidak ditemukan "
                    "atau tidak dapat diakses."
                ),
            )

        result, _image, _patient, _joined_review = row

        # 6. Ambil ulang review setelah parent row terkunci.

        review = db.scalar(
            select(SegmentationReview)
            .where(
                SegmentationReview.segmentation_result_id
                == result.id,
            )
            .with_for_update()
        )

        # 7. Buat review jika belum tersedia.

        if review is None:
            review = SegmentationReview(
                segmentation_result_id=result.id,
                status="pending",
            )

            db.add(review)
            db.flush()

        # 8. Simpan status sebelumnya.

        previous_status = _effective_status(
            result=result,
            review=review,
        )

        now = datetime.now(timezone.utc)

        # 9. Perbarui review sesuai versi saat ini.

        review.status = new_status
        review.reviewed_version = result.version
        review.reviewer_id = user.id
        review.reviewer_notes = notes
        review.reviewed_at = now

        # 10. Simpan audit event.

        event = SegmentationReviewEvent(
            review_id=review.id,
            actor_id=user.id,
            previous_status=previous_status,
            new_status=new_status,
            segmentation_version=result.version,
            notes=notes,
        )

        db.add(event)

        # 11. Commit transaksi.

        db.commit()

    except Exception:
        db.rollback()
        raise

    # 12. Ambil detail terbaru setelah transaksi selesai.

    return get_review_detail(
        db=db,
        user=user,
        result_id=result_id,
    )
