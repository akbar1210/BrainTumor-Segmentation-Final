import base64
import binascii
import copy
import io
import uuid

from pathlib import Path

import numpy as np
from PIL import Image, UnidentifiedImageError

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import settings

from app.models.inference_job import InferenceJob
from app.models.mri_image import MRIImage
from app.models.segmentation_result import SegmentationResult
from app.models.segmentation_version import SegmentationVersion
from app.models.dataset import Dataset
from app.models.dataset_version import DatasetVersion
from app.models.dataset_version_image import DatasetVersionImage
from app.models.user import User

from app.schemas.segmentation import (
    SegmentationCreate,
    SegmentationUpdate,
)

from app.services.audit_log_service import record_activity
from app.services.storage_service import (
    store_object_bytes,
    read_object_bytes,
    delete_object,
)


# ============================================================
# STORAGE CONFIGURATION
# ============================================================

SEGMENTATION_STORAGE_DIR = (
    Path(settings.storage_path) / "segmentations"
)

SEGMENTATION_NAMESPACE = "segmentations"

VALID_MASK_LABELS = [0, 1, 2, 3]

VALID_INFERENCE_MODELS = {
    "attention_unet",
    "yolo11_seg",
    "combined",
}


# ============================================================
# MASK VALIDATION
# ============================================================

def decode_and_validate_mask(
    encoded: str,
    expected_width: int,
    expected_height: int,
) -> np.ndarray:
    """
    Decode PNG Base64 dan validasi dimensi serta label mask.

    Label:
        0 = Background
        1 = Glioma
        2 = Meningioma
        3 = Pituitary
    """

    if not encoded:
        raise ValueError("Data mask tidak boleh kosong.")

    if expected_width <= 0 or expected_height <= 0:
        raise ValueError("Dimensi MRI tidak valid.")

    if encoded.startswith("data:image/"):
        try:
            header, encoded = encoded.split(",", 1)

            if ";base64" not in header.lower():
                raise ValueError(
                    "Mask data URI harus menggunakan Base64."
                )

        except ValueError as error:
            raise ValueError(
                "Format data URI mask tidak valid."
            ) from error

    try:
        raw = base64.b64decode(
            encoded,
            validate=True,
        )
    except (binascii.Error, ValueError) as error:
        raise ValueError(
            "Mask Base64 tidak valid."
        ) from error

    try:
        with Image.open(io.BytesIO(raw)) as image:
            if image.format != "PNG":
                raise ValueError(
                    "Mask harus berformat PNG."
                )

            image.load()

            mask = np.asarray(
                image.convert("L"),
                dtype=np.uint8,
            )

    except (
        UnidentifiedImageError,
        OSError,
    ) as error:
        raise ValueError(
            "File mask PNG tidak dapat dibaca."
        ) from error

    if mask.shape != (
        expected_height,
        expected_width,
    ):
        raise ValueError(
            "Dimensi mask tidak sesuai dengan gambar MRI. "
            f"Mask: {mask.shape[1]}x{mask.shape[0]}, "
            f"MRI: {expected_width}x{expected_height}."
        )

    if not np.isin(mask, VALID_MASK_LABELS).all():
        raise ValueError(
            "Mask harus menggunakan label kelas 0, 1, 2, atau 3."
        )

    return mask


# ============================================================
# MASK ENCODING
# ============================================================

def encode_mask(mask: np.ndarray) -> str:
    """
    Encode array mask menjadi PNG Base64.
    """

    if not isinstance(mask, np.ndarray):
        raise TypeError(
            "Mask harus berupa numpy.ndarray."
        )

    if mask.ndim != 2:
        raise ValueError(
            "Mask harus berupa array 2D."
        )

    if not np.isin(mask, VALID_MASK_LABELS).all():
        raise ValueError(
            "Mask memiliki label kelas yang tidak valid."
        )

    buffer = io.BytesIO()

    image = Image.fromarray(
        mask.astype(np.uint8),
        mode="L",
    )

    image.save(
        buffer,
        format="PNG",
        optimize=True,
    )

    return base64.b64encode(
        buffer.getvalue()
    ).decode("utf-8")


# ============================================================
# MASK STORAGE
# ============================================================

def save_mask_file(mask: np.ndarray) -> str:
    """
    Simpan segmentation mask sebagai PNG pada storage
    yang dikonfigurasi melalui storage_service.
    """

    if not isinstance(mask, np.ndarray):
        raise TypeError(
            "Mask harus berupa numpy.ndarray."
        )

    if mask.ndim != 2:
        raise ValueError(
            "Mask harus berupa array 2D."
        )

    if not np.isin(mask, VALID_MASK_LABELS).all():
        raise ValueError(
            "Mask hanya boleh menggunakan label 0, 1, 2, atau 3."
        )

    buffer = io.BytesIO()

    image = Image.fromarray(
        mask.astype(np.uint8),
        mode="L",
    )

    image.save(
        buffer,
        format="PNG",
        optimize=True,
    )

    filename = f"{uuid.uuid4().hex}.png"

    return store_object_bytes(
        content=buffer.getvalue(),
        namespace=SEGMENTATION_NAMESPACE,
        filename=filename,
        mime_type="image/png",
    )


def read_mask_file(mask_path: str) -> str:
    """
    Membaca segmentation mask dari local storage atau Blomp.

    Returns:
        PNG Base64 tanpa data URI prefix.
    """

    if not mask_path:
        raise ValueError(
            "Lokasi mask tidak tersedia."
        )

    content = read_object_bytes(mask_path)

    try:
        with Image.open(io.BytesIO(content)) as image:
            if image.format != "PNG":
                raise ValueError(
                    "File segmentation mask harus berformat PNG."
                )

            image.load()

            mask = np.asarray(
                image.convert("L"),
                dtype=np.uint8,
            )

    except (
        UnidentifiedImageError,
        OSError,
    ) as error:
        raise ValueError(
            "File segmentation mask tidak dapat dibaca."
        ) from error

    if not np.isin(mask, VALID_MASK_LABELS).all():
        raise ValueError(
            "File segmentation mask memiliki label kelas tidak valid."
        )

    return encode_mask(mask)


def _delete_mask_file(
    mask_path: str | None,
) -> None:
    """
    Hapus file mask baru ketika transaksi database gagal.

    Error cleanup tidak boleh menutupi error utama.
    """

    if not mask_path:
        return

    try:
        delete_object(mask_path)
    except Exception:
        pass


# ============================================================
# DATASET PROVENANCE
# ============================================================

def attach_dataset_provenance(
    db: Session,
    user: User,
    image_id,
    dataset_version_image_id,
    parameters: dict | None,
) -> dict:
    """
    Tambahkan sumber dataset yang dipilih secara eksplisit
    ke parameter hasil segmentasi.
    """

    output = copy.deepcopy(parameters or {})

    # Jangan menerima provenance buatan frontend.
    output.pop("dataset_provenance", None)

    if dataset_version_image_id is None:
        output["dataset_provenance"] = None
        return output

    record = db.execute(
        select(
            DatasetVersionImage,
            DatasetVersion,
            Dataset,
        )
        .join(
            DatasetVersion,
            DatasetVersion.id
            == DatasetVersionImage.dataset_version_id,
        )
        .join(
            Dataset,
            Dataset.id == DatasetVersion.dataset_id,
        )
        .where(
            DatasetVersionImage.id == dataset_version_image_id,
            DatasetVersionImage.image_id == image_id,
        )
    ).one_or_none()

    if record is None:
        raise ValueError(
            "Snapshot dataset tidak ditemukan "
            "atau tidak berisi MRI yang dipilih."
        )

    snapshot_image, version, dataset = record

    if (
        user.role in {"researcher", "examiner"}
        and dataset.owner_id != user.id
    ):
        raise PermissionError(
            "Anda tidak memiliki akses ke dataset tersebut."
        )

    output["dataset_provenance"] = {
        "dataset_version_image_id": str(snapshot_image.id),
        "dataset_version_id": str(version.id),
        "dataset_id": str(dataset.id),
        "dataset_name": dataset.name,
        "version_number": version.version_number,
        "sha256": snapshot_image.sha256,
        "original_filename": snapshot_image.original_filename,
    }

    return output


def _preserve_dataset_provenance(
    previous_parameters: dict | None,
    updated_parameters: dict | None,
) -> dict:
    """
    Pertahankan provenance ketika hasil segmentasi diedit.
    """

    output = copy.deepcopy(updated_parameters or {})
    previous = previous_parameters or {}

    previous_provenance = previous.get("dataset_provenance")

    output.pop("dataset_provenance", None)

    if previous_provenance is not None:
        output["dataset_provenance"] = copy.deepcopy(
            previous_provenance
        )
    else:
        output["dataset_provenance"] = None

    return output


# ============================================================
# SEGMENTATION VERSION SNAPSHOT
# ============================================================

def _create_version_snapshot(
    result: SegmentationResult,
    user: User,
) -> SegmentationVersion:
    """
    Buat snapshot permanen dari versi mask.
    """

    return SegmentationVersion(
        segmentation_result_id=result.id,
        version_number=result.version,
        mask_path=result.mask_path,
        class_statistics=copy.deepcopy(
            result.class_statistics
        ),
        parameters=copy.deepcopy(
            result.parameters
        ),
        created_by_id=user.id,
    )


# ============================================================
# DATABASE QUERIES
# ============================================================

def get_mri_image(
    db: Session,
    image_id,
) -> MRIImage | None:
    return db.scalar(
        select(MRIImage).where(
            MRIImage.id == image_id
        )
    )


def get_segmentation_result(
    db: Session,
    result_id,
) -> SegmentationResult | None:
    return db.scalar(
        select(SegmentationResult).where(
            SegmentationResult.id == result_id
        )
    )


def get_inference_segmentation(
    db: Session,
    inference_job_id: uuid.UUID,
    model_key: str,
) -> SegmentationResult | None:
    """
    Cari hasil prediction berdasarkan identitas job dan model.
    """

    return db.scalar(
        select(SegmentationResult).where(
            SegmentationResult.inference_job_id
            == inference_job_id,
            SegmentationResult.model_key == model_key,
        )
    )


# ============================================================
# CREATE SEGMENTATION
# ============================================================

def create_segmentation(
    db: Session,
    user: User,
    payload: SegmentationCreate,
    *,
    inference_job_id: uuid.UUID | None = None,
    model_key: str | None = None,
    worker_id: uuid.UUID | None = None,
) -> SegmentationResult:
    """
    Buat hasil segmentasi dan snapshot versi pertama.

    Untuk prediksi worker:
        inference_job_id + model_key menjadi idempotency key.
        worker_id wajib diberikan dan baris job dikunci sampai commit.

    Untuk segmentasi manual:
        inference_job_id, model_key, dan worker_id harus None.
    """

    # --------------------------------------------------------
    # 0. Validate idempotency identity
    # --------------------------------------------------------

    if (inference_job_id is None) != (model_key is None):
        raise ValueError(
            "inference_job_id dan model_key harus diberikan bersama."
        )

    if inference_job_id is None and worker_id is not None:
        raise ValueError(
            "worker_id hanya boleh diberikan untuk hasil inference."
        )

    if inference_job_id is not None:
        if payload.result_type != "prediction":
            raise ValueError(
                "Identitas inference job hanya untuk hasil prediction."
            )

        if model_key not in VALID_INFERENCE_MODELS:
            raise ValueError(
                "Model key untuk inference job tidak valid."
            )

        if payload.model_name != model_key:
            raise ValueError(
                "model_key harus sama dengan payload.model_name."
            )

        if worker_id is None:
            raise ValueError(
                "worker_id wajib diberikan untuk hasil inference."
            )

        # Lock the job row for the complete segmentation transaction.
        # This prevents another worker from reclaiming the job while
        # the mask and its database records are being persisted.
        owned_job = db.scalar(
            select(InferenceJob)
            .where(
                InferenceJob.id == inference_job_id,
                InferenceJob.worker_id == worker_id,
                InferenceJob.status == "running",
                InferenceJob.lease_expires_at > func.now(),
            )
            .with_for_update()
            .execution_options(populate_existing=True)
        )

        if owned_job is None:
            raise PermissionError(
                "Worker tidak lagi memiliki lease inference job."
            )

        # Fast path: reuse result from an earlier attempt.
        existing_result = get_inference_segmentation(
            db,
            inference_job_id,
            model_key,
        )

        if existing_result is not None:
            # Release the job-row lock before returning an idempotent
            # result so the worker can update the job in another session.
            db.commit()
            return existing_result

    # --------------------------------------------------------
    # 1. Validate MRI
    # --------------------------------------------------------

    mri = get_mri_image(
        db=db,
        image_id=payload.image_id,
    )

    if mri is None:
        raise LookupError(
            "MRI image tidak ditemukan."
        )

    if not mri.width or not mri.height:
        raise ValueError(
            "Dimensi gambar MRI belum tersedia."
        )

    # --------------------------------------------------------
    # 2. Validate mask
    # --------------------------------------------------------

    mask = decode_and_validate_mask(
        payload.mask_png_base64,
        expected_width=mri.width,
        expected_height=mri.height,
    )

    # --------------------------------------------------------
    # 3. Validate dataset provenance
    # --------------------------------------------------------

    parameters = attach_dataset_provenance(
        db=db,
        user=user,
        image_id=mri.id,
        dataset_version_image_id=(
            payload.dataset_version_image_id
        ),
        parameters=payload.parameters,
    )

    # --------------------------------------------------------
    # 4. Store mask
    # --------------------------------------------------------

    mask_path = save_mask_file(mask)
    committed = False

    try:
        # ----------------------------------------------------
        # 5. Create segmentation result
        # ----------------------------------------------------

        result = SegmentationResult(
            image_id=mri.id,
            created_by_id=user.id,
            inference_job_id=inference_job_id,
            model_key=model_key,
            model_name=payload.model_name,
            result_type=payload.result_type,
            mask_path=mask_path,
            class_statistics=copy.deepcopy(
                payload.class_statistics
            ),
            parameters=parameters,
            inference_time_ms=payload.inference_time_ms,
            confidence=payload.confidence,
            version=1,
        )

        db.add(result)
        db.flush()

        # ----------------------------------------------------
        # 6. Create first version snapshot
        # ----------------------------------------------------

        snapshot = _create_version_snapshot(
            result=result,
            user=user,
        )

        db.add(snapshot)
        record_activity(
            db,
            actor_id=user.id,
            action=(
                "segmentation.prediction_created"
                if result.result_type == "prediction"
                else "segmentation.annotation_created"
            ),
            entity_type="segmentation_result",
            entity_id=result.id,
            description=(
                "Prediksi segmentasi AI berhasil disimpan."
                if result.result_type == "prediction"
                else "Anotasi ground truth berhasil dibuat."
            ),
            details={
                "image_id": str(mri.id),
                "result_type": result.result_type,
                "model_name": result.model_name,
                "version": result.version,
            },
        )

        # ----------------------------------------------------
        # 7. Commit transaction
        # ----------------------------------------------------

        db.commit()
        committed = True

        db.refresh(result)

        return result

    except IntegrityError:
        db.rollback()

        if not committed:
            _delete_mask_file(mask_path)

        # A concurrent worker may have inserted the same
        # job-model pair. Reuse only if that exact result exists.
        if inference_job_id is not None:
            existing_result = get_inference_segmentation(
                db,
                inference_job_id,
                model_key,
            )

            if existing_result is not None:
                return existing_result

        raise

    except Exception:
        db.rollback()

        if not committed:
            _delete_mask_file(mask_path)

        raise


# ============================================================
# LIST SEGMENTATION RESULTS
# ============================================================

def list_segmentation_results(
    db: Session,
    image_id,
) -> list[SegmentationResult]:
    """
    Ambil seluruh hasil segmentasi untuk satu MRI.
    """

    return list(
        db.scalars(
            select(SegmentationResult)
            .where(
                SegmentationResult.image_id == image_id
            )
            .order_by(
                SegmentationResult.created_at.desc()
            )
        ).all()
    )


# ============================================================
# UPDATE SEGMENTATION
# ============================================================

def update_segmentation(
    db: Session,
    result: SegmentationResult,
    payload: SegmentationUpdate,
    user: User,
) -> SegmentationResult:
    """
    Perbarui mask dan simpan snapshot versi baru.

    Identitas inference_job_id dan model_key tidak diubah.
    """

    # --------------------------------------------------------
    # 1. Lock segmentation result
    # --------------------------------------------------------

    locked_result = db.scalar(
        select(SegmentationResult)
        .where(
            SegmentationResult.id == result.id
        )
        .with_for_update()
        .execution_options(
            populate_existing=True,
        )
    )

    if locked_result is None:
        raise LookupError(
            "Hasil segmentasi tidak ditemukan."
        )

    # --------------------------------------------------------
    # 2. Validate MRI
    # --------------------------------------------------------

    mri = get_mri_image(
        db=db,
        image_id=locked_result.image_id,
    )

    if mri is None:
        raise LookupError(
            "MRI image tidak ditemukan."
        )

    if not mri.width or not mri.height:
        raise ValueError(
            "Dimensi gambar MRI belum tersedia."
        )

    # --------------------------------------------------------
    # 3. Validate new mask
    # --------------------------------------------------------

    mask = decode_and_validate_mask(
        payload.mask_png_base64,
        expected_width=mri.width,
        expected_height=mri.height,
    )

    # --------------------------------------------------------
    # 4. Preserve dataset provenance
    # --------------------------------------------------------

    updated_parameters = _preserve_dataset_provenance(
        previous_parameters=locked_result.parameters,
        updated_parameters=payload.parameters,
    )

    # --------------------------------------------------------
    # 5. Editing an AI prediction creates a separate annotation.
    #    The original prediction remains immutable and selectable
    #    as a prediction in Evaluation Configuration.
    # --------------------------------------------------------

    if locked_result.model_name != "manual":
        new_mask_path = save_mask_file(mask)
        committed = False

        annotation_parameters = copy.deepcopy(updated_parameters)
        annotation_parameters.update({
            "annotation_source": "edited_prediction",
            "source_result_id": str(locked_result.id),
            "source_model_name": locked_result.model_name,
            "source_result_version": locked_result.version,
        })

        try:
            annotation = SegmentationResult(
                image_id=locked_result.image_id,
                created_by_id=user.id,
                inference_job_id=None,
                model_key=None,
                model_name="manual",
                result_type="edited",
                mask_path=new_mask_path,
                class_statistics=copy.deepcopy(
                    payload.class_statistics
                ),
                parameters=annotation_parameters,
                inference_time_ms=0,
                confidence=1,
                version=1,
            )
            db.add(annotation)
            db.flush()

            db.add(
                _create_version_snapshot(
                    result=annotation,
                    user=user,
                )
            )
            record_activity(
                db,
                actor_id=user.id,
                action="segmentation.annotation_created",
                entity_type="segmentation_result",
                entity_id=annotation.id,
                description="Pengguna membuat anotasi dari hasil prediksi.",
                details={
                    "image_id": str(locked_result.image_id),
                    "source_result_id": str(locked_result.id),
                    "source_model_name": locked_result.model_name,
                    "result_type": annotation.result_type,
                    "version": annotation.version,
                },
            )
            db.commit()
            committed = True
            db.refresh(annotation)
            return annotation

        except Exception:
            db.rollback()
            if not committed:
                _delete_mask_file(new_mask_path)
            raise

    # --------------------------------------------------------
    # 6. Editing an existing manual annotation updates that
    #    annotation and records an immutable version snapshot.
    # --------------------------------------------------------

    new_mask_path = save_mask_file(mask)
    committed = False

    try:
        locked_result.mask_path = new_mask_path
        locked_result.result_type = "edited"
        locked_result.class_statistics = copy.deepcopy(
            payload.class_statistics
        )
        locked_result.parameters = updated_parameters
        locked_result.version += 1

        snapshot = _create_version_snapshot(
            result=locked_result,
            user=user,
        )
        db.add(snapshot)
        record_activity(
            db,
            actor_id=user.id,
            action="segmentation.annotation_updated",
            entity_type="segmentation_result",
            entity_id=locked_result.id,
            description="Pengguna memperbarui anotasi ground truth.",
            details={
                "image_id": str(locked_result.image_id),
                "result_type": locked_result.result_type,
                "version": locked_result.version,
            },
        )
        db.commit()
        committed = True
        db.refresh(locked_result)
        return locked_result

    except Exception:
        db.rollback()
        if not committed:
            _delete_mask_file(new_mask_path)
        raise
