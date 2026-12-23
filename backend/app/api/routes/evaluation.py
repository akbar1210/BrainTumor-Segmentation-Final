
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.dependencies import get_current_user
from app.db.session import get_db

from app.models.user import User
from app.models.evaluation_result import EvaluationResult

from app.schemas.evaluation import (
    EvaluationRequest,
    EvaluationRecordResponse,
)

from app.services.access_control import (
    require_mri_access,
    require_segmentation_access,
)

from app.services.audit_log_service import record_activity
from app.services.ai.evaluation_engine import (
    compare_saved_predictions,
)


router = APIRouter(
    prefix="/evaluation",
    tags=["Evaluation"],
)


def _get_evaluated_ground_truth_version(
    evaluation_data: dict,
    fallback_version: int,
) -> int:
    """
    Mengambil nomor versi ground truth dari snapshot evaluasi.
    """

    ground_truth = evaluation_data.get("ground_truth")

    if isinstance(ground_truth, dict):
        version = ground_truth.get("version")

        if isinstance(version, int) and version > 0:
            return version

    models = evaluation_data.get("models", [])

    if isinstance(models, list) and models:
        first_model = models[0]

        if isinstance(first_model, dict):
            ground_truth = first_model.get("ground_truth")

            if isinstance(ground_truth, dict):
                version = ground_truth.get("version")

                if isinstance(version, int) and version > 0:
                    return version

    version = evaluation_data.get("ground_truth_version")

    if isinstance(version, int) and version > 0:
        return version

    return fallback_version


@router.post(
    "/",
    response_model=EvaluationRecordResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_evaluation(
    payload: EvaluationRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """
    Membuat evaluasi satu atau dua model terhadap ground truth.

    Ground truth:
        result_type = manual / edited
        model_name = manual

    Prediction:
        result_type = prediction
        model_name = attention_unet / yolo11_seg / combined / combined

    Versi:
        ground_truth_version:
            Versi ground truth yang akan digunakan.
            None berarti versi terbaru.

        prediction_versions:
            Mapping ID prediksi ke nomor versi.
            ID yang tidak dicantumkan menggunakan versi terbaru.
    """

    # --------------------------------------------------
    # 1. Validasi akses MRI
    # --------------------------------------------------

    image = require_mri_access(
        db=db,
        user=current_user,
        image_id=payload.image_id,
        action="evaluate",
    )

    # --------------------------------------------------
    # 2. Validasi ID prediksi
    # --------------------------------------------------

    prediction_ids = payload.prediction_result_ids

    if len(set(prediction_ids)) != len(prediction_ids):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="ID hasil prediksi tidak boleh duplikat.",
        )

    if payload.ground_truth_result_id in prediction_ids:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Ground truth tidak boleh menjadi hasil prediksi.",
        )

    # Pastikan mapping versi hanya berisi ID prediksi
    # yang benar-benar dikirim dalam request.
    unknown_version_ids = (
        set(payload.prediction_versions.keys())
        - set(prediction_ids)
    )

    if unknown_version_ids:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=(
                "prediction_versions berisi ID yang tidak "
                "terdapat dalam prediction_result_ids."
            ),
        )

    # Validasi nomor versi prediksi.
    for prediction_id, version in payload.prediction_versions.items():
        if version < 1:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail=(
                    f"Versi prediksi {prediction_id} "
                    "harus lebih besar dari 0."
                ),
            )

    # --------------------------------------------------
    # 3. Ambil ground truth dan periksa akses
    # --------------------------------------------------

    ground_truth = require_segmentation_access(
        db=db,
        user=current_user,
        result_id=payload.ground_truth_result_id,
        action="read",
    )

    # --------------------------------------------------
    # 4. Enforce ground-truth and image identity at the API.
    #    Frontend filtering is not a security/data-integrity
    #    boundary: AI predictions must never be ground truth.
    # --------------------------------------------------

    if (
        ground_truth.model_name != "manual"
        or ground_truth.result_type not in {"manual", "edited"}
    ):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=(
                "Ground truth hanya boleh menggunakan anotasi "
                "manual atau edited dengan model_name 'manual'."
            ),
        )

    if ground_truth.image_id != image.id:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Ground truth harus berasal dari MRI yang dipilih.",
        )

    # --------------------------------------------------
    # 5. Ambil prediksi dan pastikan model/type/image cocok.
    # --------------------------------------------------

    predictions = []

    for prediction_id in prediction_ids:
        prediction = require_segmentation_access(
            db=db,
            user=current_user,
            result_id=prediction_id,
            action="read",
        )

        if (
            prediction.result_type != "prediction"
            or prediction.model_name not in {
                "attention_unet",
                "yolo11_seg",
                "combined",
            }
        ):
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail=(
                    "Hasil prediksi harus berupa record prediction "
                    "dari model segmentasi yang didukung."
                ),
            )

        if prediction.image_id != image.id:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail="Semua prediksi harus berasal dari MRI yang dipilih.",
            )

        predictions.append(prediction)

    # --------------------------------------------------
    # 5. Jalankan evaluasi berdasarkan snapshot versi
    # --------------------------------------------------

    try:
        evaluation_data = compare_saved_predictions(
            db=db,
            image=image,
            ground_truth_result=ground_truth,
            predictions=predictions,
            ground_truth_version=payload.ground_truth_version,
            prediction_versions=payload.prediction_versions,
        )

        # Nomor versi diambil dari hasil evaluasi yang
        # benar-benar digunakan oleh evaluation engine.
        evaluated_ground_truth_version = (
            _get_evaluated_ground_truth_version(
                evaluation_data=evaluation_data,
                fallback_version=ground_truth.version,
            )
        )

    except FileNotFoundError as error:
        db.rollback()

        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"File mask evaluasi tidak ditemukan: {error}",
        ) from error

    except LookupError as error:
        db.rollback()

        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(error),
        ) from error

    except ValueError as error:
        db.rollback()

        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=str(error),
        ) from error

    except Exception:
        db.rollback()
        raise

    # --------------------------------------------------
    # 6. Simpan snapshot evaluasi
    # --------------------------------------------------

    record = EvaluationResult(
        image_id=image.id,
        created_by_id=current_user.id,
        ground_truth_result_id=ground_truth.id,
        ground_truth_version=evaluated_ground_truth_version,
        evaluation_data=evaluation_data,
    )

    try:
        db.add(record)
        record_activity(
            db,
            actor_id=current_user.id,
            action="evaluation.completed",
            entity_type="evaluation_result",
            entity_id=record.id,
            description="Pengguna menyelesaikan evaluasi hasil segmentasi.",
            details={
                "image_id": str(image.id),
                "ground_truth_result_id": str(ground_truth.id),
                "prediction_count": len(predictions),
                "ground_truth_version": evaluated_ground_truth_version,
            },
        )
        db.commit()
        db.refresh(record)

    except Exception:
        db.rollback()
        raise

    return record


@router.get(
    "/image/{image_id}",
    response_model=list[EvaluationRecordResponse],
)
def get_image_evaluations(
    image_id: UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """
    Mengambil seluruh riwayat evaluasi sebuah MRI.
    """

    require_mri_access(
        db=db,
        user=current_user,
        image_id=image_id,
        action="read",
    )

    statement = (
        select(EvaluationResult)
        .where(
            EvaluationResult.image_id == image_id
        )
        .order_by(
            EvaluationResult.created_at.desc()
        )
    )

    return list(
        db.scalars(statement).all()
    )


@router.get(
    "/{evaluation_id}",
    response_model=EvaluationRecordResponse,
)
def get_evaluation_detail(
    evaluation_id: UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """
    Mengambil satu snapshot evaluasi.
    """

    record = db.get(
        EvaluationResult,
        evaluation_id,
    )

    if record is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Riwayat evaluasi tidak ditemukan.",
        )

    require_mri_access(
        db=db,
        user=current_user,
        image_id=record.image_id,
        action="read",
    )

    return record
