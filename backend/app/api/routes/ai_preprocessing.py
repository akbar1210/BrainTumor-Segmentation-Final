
from __future__ import annotations

import base64
import hashlib
import uuid

from fastapi import (
    APIRouter,
    Depends,
    HTTPException,
    status,
)
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.dependencies import get_current_user
from app.db.session import get_db
from app.models.mri_image import MRIImage
from app.models.dataset_version_image import DatasetVersionImage
from app.models.evaluation_result import EvaluationResult
from app.models.inference_job import InferenceJob
from app.models.segmentation_result import SegmentationResult
from app.models.user import User
from app.schemas.mri import MRIImageResponse
from app.schemas.preprocessing import MRI2DPreprocessingRequest
from app.services.access_control import require_mri_access
from app.services.ai.model_config import ATTENTION_UNET_INPUT_SIZE
from app.services.ai.preprocessing import (
    encode_image_png,
    load_mri_image,
    process_mri_preview,
)
from app.services.mri_service import validate_image_content
from app.services.audit_log_service import record_activity
from app.services.mri_storage_backend import (
    delete_stored_mri,
    store_mri_bytes,
)


router = APIRouter(
    prefix="/ai/preprocessing",
    tags=["MRI 2D Preprocessing"],
)


# ============================================================
# INTERNAL HELPERS
# ============================================================

def _process_source(
    mri: MRIImage,
    payload: MRI2DPreprocessingRequest,
):
    """
    Load MRI source from storage and apply preprocessing.

    load_mri_image() must support the Blomp URI stored in
    MRIImage.file_path.
    """

    rgb_image, original_width, original_height = load_mri_image(
        mri.file_path
    )

    processed, metadata = process_mri_preview(
        rgb_image,
        profile=payload.profile,
        normalization=payload.normalization,
        contrast=payload.contrast,
        denoise=payload.denoise,
        grayscale=payload.grayscale,
        resize_width=payload.resize_width,
        resize_height=payload.resize_height,
        denoise_kernel_size=payload.denoise_kernel_size,
        attention_input_size=ATTENTION_UNET_INPUT_SIZE,
    )

    return (
        processed,
        metadata,
        original_width,
        original_height,
    )


def _encode_png_bytes(processed) -> bytes:
    """
    Convert processed image into PNG bytes.
    """

    encoded = encode_image_png(processed)

    return base64.b64decode(
        encoded,
        validate=True,
    )


def _cleanup_stored_file(stored_path: str | None) -> None:
    """
    Remove an uploaded object from Blomp when database
    persistence fails.

    Cleanup errors must not hide the original exception.
    """

    if not stored_path:
        return

    try:
        delete_stored_mri(stored_path)
    except Exception:
        # The original exception is more important.
        pass


# ============================================================
# 1. PREVIEW PREPROCESSING
# ============================================================

@router.post("/preview/{image_id}")
def preview_mri_preprocessing(
    image_id: uuid.UUID,
    payload: MRI2DPreprocessingRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """
    Generate an MRI preprocessing preview.

    This endpoint does not save a new MRI record.
    """

    mri = require_mri_access(
        db=db,
        user=current_user,
        image_id=image_id,
        action="read",
    )

    try:
        (
            processed,
            metadata,
            width,
            height,
        ) = _process_source(
            mri,
            payload,
        )

        return {
            "success": True,
            "image_id": str(image_id),
            "original_filename": mri.original_filename,
            "preview_format": "PNG",
            "preview_encoding": "base64",
            "preview_image_base64": encode_image_png(
                processed
            ),
            "metadata": metadata,
            "source": {
                "width": width,
                "height": height,
                "mime_type": mri.mime_type,
            },
            "saved": False,
        }

    except FileNotFoundError as error:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="File MRI tidak ditemukan di storage.",
        ) from error

    except ValueError as error:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=str(error),
        ) from error

    except RuntimeError as error:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=str(error),
        ) from error


# ============================================================
# 2. SAVE PREPROCESSED MRI
# ============================================================

@router.post(
    "/save/{image_id}",
    response_model=MRIImageResponse,
    status_code=status.HTTP_201_CREATED,
)
def save_preprocessed_mri(
    image_id: uuid.UUID,
    payload: MRI2DPreprocessingRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """
    Process the source MRI and save the result as a new MRI.

    The original MRI is never overwritten.
    The processed image is stored in Blomp.
    """

    source = require_mri_access(
        db=db,
        user=current_user,
        image_id=image_id,
        action="manage",
    )

    stored_path: str | None = None
    committed = False

    try:
        (
            processed,
            metadata,
            _,
            _,
        ) = _process_source(
            source,
            payload,
        )

        # Convert processed image to PNG bytes.
        content = _encode_png_bytes(processed)

        # Validate generated image.
        image_format, width, height = validate_image_content(
            content
        )

        # Generate unique storage filename.
        stored_filename = f"{uuid.uuid4().hex}.png"
        mime_type = "image/png"

        # Store image in Blomp.
        stored_path = store_mri_bytes(
            content=content,
            stored_filename=stored_filename,
            mime_type=mime_type,
        )

        # Enforce Blomp-only storage.
        if (
            not isinstance(stored_path, str)
            or not stored_path.startswith("blomp://")
        ):
            raise RuntimeError(
                "Storage tidak menghasilkan Blomp URI."
            )

        # Create new MRI database record.
        record = MRIImage(
            patient_id=source.patient_id,
            original_filename=(
                f"processed_{source.original_filename}"
            )[:255],
            stored_filename=stored_filename,
            file_path=stored_path,
            mime_type=mime_type,
            file_size=len(content),
            width=width,
            height=height,
            slice_number=source.slice_number,
            sha256=hashlib.sha256(content).hexdigest(),
            image_type="preprocessed",
            source_image_id=source.id,
            preprocessing_profile=payload.profile,
            preprocessing_metadata={
                **metadata,
                "source_image_id": str(source.id),
                "source_filename": source.original_filename,
                "operations_request": payload.model_dump(),
                "output_format": image_format,
            },
            created_by_id=current_user.id,
        )

        db.add(record)
        record_activity(
            db,
            actor_id=current_user.id,
            action="mri.preprocessed",
            entity_type="mri_image",
            entity_id=record.id,
            description="Pengguna menyimpan hasil preprocessing MRI.",
            details={
                "source_image_id": str(source.id),
                "profile": payload.profile,
                "output_width": record.width,
                "output_height": record.height,
            },
        )
        db.commit()
        committed = True

        db.refresh(record)

        return record

    except HTTPException:
        db.rollback()
        raise

    except FileNotFoundError as error:
        db.rollback()

        if not committed:
            _cleanup_stored_file(stored_path)

        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="File MRI sumber tidak ditemukan.",
        ) from error

    except ValueError as error:
        db.rollback()

        if not committed:
            _cleanup_stored_file(stored_path)

        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=str(error),
        ) from error

    except RuntimeError as error:
        db.rollback()

        if not committed:
            _cleanup_stored_file(stored_path)

        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=str(error),
        ) from error

    except Exception as error:
        db.rollback()

        if not committed:
            _cleanup_stored_file(stored_path)

        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Gagal menyimpan hasil preprocessing.",
        ) from error


# ============================================================
# 3. PREPROCESSING HISTORY
# ============================================================

@router.get(
    "/history/{image_id}",
    response_model=list[MRIImageResponse],
)
def get_preprocessing_history(
    image_id: uuid.UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """
    Get all preprocessing results associated with
    a particular source MRI.
    """

    source = require_mri_access(
        db=db,
        user=current_user,
        image_id=image_id,
        action="read",
    )

    records = db.scalars(
        select(MRIImage)
        .where(
            MRIImage.source_image_id == source.id,
            MRIImage.image_type == "preprocessed",
        )
        .order_by(
            MRIImage.created_at.desc()
        )
    ).all()

    return records


# ============================================================
# 4. DELETE PREPROCESSED MRI
# ============================================================

@router.delete("/results/{processed_image_id}")
def delete_preprocessed_mri(
    processed_image_id: uuid.UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """
    Delete one derived MRI without touching its source MRI.

    A derived MRI is protected while it is referenced by another
    derivative, a segmentation, an evaluation, a dataset snapshot,
    or an active inference job.

    The database row is committed before object cleanup so a
    storage outage cannot leave a live database record pointing
    to a missing object.
    """

    record = require_mri_access(
        db=db,
        user=current_user,
        image_id=processed_image_id,
        action="manage",
    )

    # Never allow deletion of an original MRI.
    if (
        record.image_type != "preprocessed"
        or record.source_image_id is None
    ):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Hanya MRI hasil preprocessing yang dapat dihapus.",
        )

    stored_path = record.file_path

    try:
        # Lock the MRI row while checking references.
        locked_record = db.scalar(
            select(MRIImage)
            .where(MRIImage.id == processed_image_id)
            .with_for_update()
        )

        if locked_record is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="MRI hasil preprocessing tidak ditemukan.",
            )

        dependency_checks = (
            (
                "MRI turunan lain",
                select(MRIImage.id)
                .where(
                    MRIImage.source_image_id == processed_image_id
                )
                .limit(1),
            ),
            (
                "hasil segmentasi",
                select(SegmentationResult.id)
                .where(
                    SegmentationResult.image_id == processed_image_id
                )
                .limit(1),
            ),
            (
                "hasil evaluasi",
                select(EvaluationResult.id)
                .where(
                    EvaluationResult.image_id == processed_image_id
                )
                .limit(1),
            ),
            (
                "snapshot dataset",
                select(DatasetVersionImage.id)
                .where(
                    DatasetVersionImage.image_id == processed_image_id
                )
                .limit(1),
            ),
            (
                "job inferensi aktif",
                select(InferenceJob.id)
                .where(
                    InferenceJob.image_id == processed_image_id,
                    InferenceJob.status.in_(["queued", "running"]),
                )
                .limit(1),
            ),
        )

        # Stop after the first dependency is found.
        # This avoids unnecessary database queries and ensures
        # the endpoint returns HTTP 409 when a reference exists.
        dependencies = []

        for label, statement in dependency_checks:
            if db.scalar(statement) is not None:
                dependencies.append(label)
                break

        if dependencies:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=(
                    "MRI tidak dapat dihapus karena masih digunakan oleh: "
                    + ", ".join(dependencies)
                    + ". Hapus atau lepaskan referensinya terlebih dahulu."
                ),
            )

        # Delete only the derived MRI database record.
        db.delete(locked_record)
        db.commit()

    except HTTPException:
        db.rollback()
        raise

    except Exception as error:
        db.rollback()

        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Gagal menghapus metadata MRI hasil preprocessing.",
        ) from error

    # Clean up the Blomp object after successful database commit.
    cleanup_warning = False

    try:
        delete_stored_mri(stored_path)
    except Exception:
        # The database record is already deleted.
        # Report the cleanup issue for later reconciliation.
        cleanup_warning = True

    return {
        "success": True,
        "storage_cleanup_warning": cleanup_warning,
        "message": (
            "Metadata MRI berhasil dihapus. "
            + (
                "Objek storage belum berhasil dibersihkan."
                if cleanup_warning
                else "File hasil preprocessing juga berhasil dihapus."
            )
        ),
    }
