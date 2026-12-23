import base64
import io
import logging
import signal
import threading
import time

from datetime import datetime, timezone
from uuid import UUID, uuid4

from sqlalchemy import func, or_, select, text, update
import numpy as np
from PIL import Image

from app.db.session import SessionLocal
from app.services.audit_log_service import record_activity

from app.models.inference_job import InferenceJob
from app.models.mri_image import MRIImage
from app.models.segmentation_result import SegmentationResult
from app.models.user import User

from app.schemas.segmentation import SegmentationCreate

from app.services.ai.inference_engine import run_inference
from app.services.ai.model_manager import ai_model_manager
from app.services.segmentation_service import (
    create_segmentation,
    read_mask_file,
    encode_mask,
)
from app.services.ai.worker_status import write_worker_status


# ============================================================
# CONFIGURATION
# ============================================================

POLL_INTERVAL_SECONDS = 2
HEARTBEAT_INTERVAL_SECONDS = 5

LEASE_DURATION_SECONDS = 30
MAX_JOB_ATTEMPTS = 3

logger = logging.getLogger("inference_worker")

STOP_WORKER = False
ACTIVE_JOB_ID: str | None = None

WORKER_ID = uuid4()
WORKER_NAME = "inference-worker"

WORKER_STATUS_LOCK = threading.Lock()
LOST_LEASE_EVENT = threading.Event()


# ============================================================
# EXCEPTIONS
# ============================================================

class LostJobLeaseError(RuntimeError):
    """Raised when this worker no longer owns an inference job."""


# ============================================================
# SIGNAL HANDLING
# ============================================================

def request_shutdown(signum, frame):
    global STOP_WORKER

    logger.info(
        "Shutdown signal received: %s",
        signum,
    )

    STOP_WORKER = True


try:
    signal.signal(signal.SIGINT, request_shutdown)
    signal.signal(signal.SIGTERM, request_shutdown)
except ValueError:
    # Signal registration is only allowed in the main thread.
    pass


# ============================================================
# DATETIME
# ============================================================

def utc_now():
    """
    Application UTC time.

    Lease ownership checks use PostgreSQL server time instead.
    """
    return datetime.now(timezone.utc)


# ============================================================
# WORKER STATUS
# ============================================================

def write_status(
    *,
    state: str,
    job_id: str | None = None,
    error: str | None = None,
):
    """
    Persist worker heartbeat and status.
    """

    with WORKER_STATUS_LOCK:
        write_worker_status(
            state=state,
            job_id=job_id,
            error=error,
            worker_id=WORKER_ID,
            worker_name=WORKER_NAME,
        )


# ============================================================
# LEASE EXPIRATION EXPRESSION
# ============================================================

def lease_expiration_expression():
    """
    Use PostgreSQL server time to avoid host clock differences.
    """

    return (
        func.now()
        + text(f"INTERVAL '{LEASE_DURATION_SECONDS} seconds'")
    )


# ============================================================
# CLAIM NEXT JOB
# ============================================================

def claim_next_job() -> UUID | None:
    """
    Atomically claim either:

    1. A queued job.
    2. A running job whose lease has expired.

    Jobs that exhausted their retry limit are marked failed.
    """

    db = SessionLocal()

    try:
        # ----------------------------------------------------
        # Mark expired jobs that exhausted retry attempts.
        # ----------------------------------------------------

        db.execute(
            update(InferenceJob)
            .where(
                InferenceJob.status == "running",
                InferenceJob.lease_expires_at.is_not(None),
                InferenceJob.lease_expires_at <= func.now(),
                InferenceJob.attempt_count >= MAX_JOB_ATTEMPTS,
            )
            .values(
                status="failed",
                stage="Worker lease expired; retry limit reached",
                error_message=(
                    "Worker lease expired and maximum retry "
                    "attempts were reached."
                ),
                completed_at=func.now(),
                lease_expires_at=None,
                worker_id=None,
            )
        )

        # ----------------------------------------------------
        # Find queued or recoverable expired jobs.
        # ----------------------------------------------------

        job = db.scalar(
            select(InferenceJob)
            .where(
                or_(
                    InferenceJob.status == "queued",
                    (
                        (InferenceJob.status == "running")
                        & (
                            InferenceJob.lease_expires_at
                            <= func.now()
                        )
                        & (
                            InferenceJob.attempt_count
                            < MAX_JOB_ATTEMPTS
                        )
                    ),
                )
            )
            .order_by(
                InferenceJob.created_at.asc()
            )
            .with_for_update(
                skip_locked=True,
            )
            .limit(1)
        )

        if job is None:
            db.commit()
            return None

        # ----------------------------------------------------
        # Assign ownership and renew lease.
        # ----------------------------------------------------

        job.status = "running"
        job.worker_id = WORKER_ID
        job.lease_expires_at = lease_expiration_expression()

        job.attempt_count += 1

        job.progress = 1
        job.stage = "Preparing inference"

        job.started_at = func.now()
        job.completed_at = None
        job.error_message = None

        db.commit()

        job_id = job.id
        attempt_count = job.attempt_count

        logger.info(
            "Worker %s claimed job %s (attempt %s/%s)",
            WORKER_ID,
            job_id,
            attempt_count,
            MAX_JOB_ATTEMPTS,
        )

        return job_id

    except Exception:
        db.rollback()

        logger.exception(
            "Failed to claim inference job."
        )

        raise

    finally:
        db.close()


# ============================================================
# RENEW JOB LEASE
# ============================================================

def renew_job_lease(job_id: UUID) -> bool:
    """
    Extend the lease only if this worker still owns
    a running job and its current lease has not expired.
    """

    db = SessionLocal()

    try:
        result = db.execute(
            update(InferenceJob)
            .where(
                InferenceJob.id == job_id,
                InferenceJob.worker_id == WORKER_ID,
                InferenceJob.status == "running",
                InferenceJob.lease_expires_at > func.now(),
            )
            .values(
                lease_expires_at=lease_expiration_expression(),
            )
        )

        db.commit()

        return result.rowcount == 1

    except Exception:
        db.rollback()

        logger.exception(
            "Failed to renew lease for job %s",
            job_id,
        )

        raise

    finally:
        db.close()


# ============================================================
# UPDATE JOB
# ============================================================

def update_job(
    job_id: UUID,
    *,
    progress: int | None = None,
    stage: str | None = None,
    status_value: str | None = None,
    result_ids: list[str] | None = None,
    error_message: str | None = None,
    completed: bool = False,
) -> bool:
    """
    Update a job only when this worker still owns
    a valid lease according to PostgreSQL server time.
    """

    db = SessionLocal()

    try:
        job = db.scalar(
            select(InferenceJob)
            .where(
                InferenceJob.id == job_id,
                InferenceJob.worker_id == WORKER_ID,
                InferenceJob.status == "running",
                InferenceJob.lease_expires_at > func.now(),
            )
            .with_for_update()
        )

        if job is None:
            logger.warning(
                "Job %s is missing, expired, or no longer owned.",
                job_id,
            )
            db.rollback()
            return False

        if progress is not None:
            job.progress = max(
                0,
                min(100, progress),
            )

        if stage is not None:
            job.stage = stage

        if result_ids is not None:
            job.result_ids = list(result_ids)

        if error_message is not None:
            job.error_message = error_message[:4000]

        if status_value is not None:
            job.status = status_value

        if completed:
            job.completed_at = func.now()
            job.lease_expires_at = None

            if status_value in {"completed", "failed"}:
                record_activity(
                    db,
                    actor_id=job.created_by_id,
                    action=f"inference.{status_value}",
                    entity_type="inference_job",
                    entity_id=job.id,
                    description=(
                        "Pekerjaan inferensi AI selesai."
                        if status_value == "completed"
                        else "Pekerjaan inferensi AI gagal."
                    ),
                    details={
                        "image_id": str(job.image_id),
                        "requested_model": job.requested_model,
                        "result_count": len(job.result_ids or []),
                    },
                )
        else:
            # Progress updates also renew the lease.
            job.lease_expires_at = lease_expiration_expression()

        db.commit()

        return True

    except Exception:
        db.rollback()

        logger.exception(
            "Failed to update inference job %s",
            job_id,
        )

        raise

    finally:
        db.close()


# ============================================================
# REQUIRE VALID JOB OWNERSHIP
# ============================================================

def require_job_lease(job_id: UUID):
    """
    Stop processing immediately when ownership is lost.
    Uses PostgreSQL server time for lease validation.
    """

    if LOST_LEASE_EVENT.is_set():
        raise LostJobLeaseError(
            f"Worker lost lease for job {job_id}."
        )

    db = SessionLocal()

    try:
        valid_job = db.scalar(
            select(InferenceJob.id).where(
                InferenceJob.id == job_id,
                InferenceJob.worker_id == WORKER_ID,
                InferenceJob.status == "running",
                InferenceJob.lease_expires_at > func.now(),
            )
        )

        if valid_job is None:
            raise LostJobLeaseError(
                f"Worker no longer owns job {job_id}."
            )

    finally:
        db.close()


# ============================================================
# LOAD REQUIRED MODEL
# ============================================================

def ensure_model_loaded(model_name: str):
    """
    Load models inside the worker process.
    """

    if model_name == "attention_unet":
        loaded = ai_model_manager.load_attention_unet()

    elif model_name == "yolo11_seg":
        loaded = ai_model_manager.load_yolo11()

    elif model_name == "combined":
        loaded = (
            ai_model_manager.load_attention_unet()
            and ai_model_manager.load_yolo11()
        )

    else:
        raise ValueError(
            f"Unsupported model: {model_name}"
        )

    if not loaded:
        model_status = ai_model_manager.get_status()

        model_info = model_status["models"].get(
            model_name,
            {},
        )

        error = model_info.get("error")

        raise RuntimeError(
            error or f"Failed to load model {model_name}."
        )


# ============================================================
# EXISTING RESULT LOOKUP
# ============================================================

def find_existing_segmentation(
    db,
    job_id: UUID,
    model_name: str,
) -> SegmentationResult | None:
    """
    Find an already persisted result for this job-model pair.
    """

    return db.scalar(
        select(SegmentationResult).where(
            SegmentationResult.inference_job_id == job_id,
            SegmentationResult.model_key == model_name,
        )
    )


# ============================================================
# RUN SINGLE MODEL
# ============================================================

def run_single_model(
    *,
    db,
    job: InferenceJob,
    mri: MRIImage,
    user: User,
    model_name: str,
    confidence: float,
    attention_threshold: float | None,
) -> str:
    """
    Execute one model and persist its result idempotently.

    If a previous worker already saved this job-model result,
    reuse it instead of running inference again.
    """

    require_job_lease(job.id)

    # --------------------------------------------------------
    # 1. Recover previously saved result
    # --------------------------------------------------------

    existing_result = find_existing_segmentation(
        db,
        job.id,
        model_name,
    )

    if existing_result is not None:
        logger.info(
            "Reusing existing segmentation %s for job %s (%s)",
            existing_result.id,
            job.id,
            model_name,
        )

        return str(existing_result.id)

    # --------------------------------------------------------
    # 2. Load model and run inference
    # --------------------------------------------------------

    ensure_model_loaded(model_name)

    require_job_lease(job.id)

    result = run_inference(
        file_path=mri.file_path,
        model_name=model_name,
        confidence=confidence,
        attention_threshold=attention_threshold,
    )

    require_job_lease(job.id)

    mask = result.get("mask")

    if not isinstance(mask, dict):
        raise RuntimeError(
            "Model output does not contain mask data."
        )

    mask_base64 = mask.get("data")

    if not mask_base64:
        raise RuntimeError(
            "Model generated an empty mask."
        )

    class_statistics = {
        "classes": result.get(
            "classes",
            result.get("class_statistics", []),
        ),
        "detected_classes": result.get(
            "detected_classes",
            [],
        ),
        "instance_count": len(
            result.get("instances", [])
        ),
        "has_foreground": bool(
            result.get("has_foreground", False)
        ),
        "empty_mask_reason": result.get(
            "empty_mask_reason"
        ),
        "diagnostics": result.get("diagnostics", {}),
    }

    parameters = {
        "inference_job_id": str(job.id),
        "requested_model": job.requested_model,
        "model_key": model_name,
        "attention_threshold": (
            attention_threshold
            if model_name in {"attention_unet", "combined"}
            else None
        ),
        "confidence_threshold": (
            confidence
            if model_name in {"yolo11_seg", "combined"}
            else None
        ),
        "model_name": result.get(
            "model",
            model_name,
        ),
        "source_image": result.get(
            "source_image",
            {},
        ),
        "image": result.get(
            "image",
            {},
        ),
        "class_mapping": result.get(
            "class_mapping",
            {},
        ),
        "instances": result.get(
            "instances",
            [],
        ),
        "mask_format": mask.get(
            "format",
            "PNG",
        ),
        "mask_width": mask.get("width"),
        "mask_height": mask.get("height"),
        "mask_label_schema": mask.get(
            "label_schema",
            "with_background",
        ),
        "probability_map": result.get(
            "probability_map"
        ),
        "recommended_threshold": result.get(
            "recommended_threshold"
        ),
        "has_foreground": bool(
            result.get("has_foreground", False)
        ),
        "empty_mask_reason": result.get(
            "empty_mask_reason"
        ),
        "diagnostics": result.get("diagnostics", {}),
    }

    payload = SegmentationCreate(
        image_id=mri.id,
        dataset_version_image_id=job.dataset_version_image_id,
        model_name=model_name,
        result_type="prediction",
        mask_png_base64=mask_base64,
        class_statistics=class_statistics,
        parameters=parameters,
        inference_time_ms=result.get(
            "inference_time_ms"
        ),
        confidence=(
            confidence
            if model_name in {"yolo11_seg", "combined"}
            else None
        ),
    )

    require_job_lease(job.id)

    # --------------------------------------------------------
    # 3. Persist with database-enforced idempotency
    # --------------------------------------------------------

    segmentation = create_segmentation(
        db=db,
        user=user,
        payload=payload,
        inference_job_id=job.id,
        model_key=model_name,
    )

    logger.info(
        "Segmentation saved or reused: %s (%s)",
        segmentation.id,
        model_name,
    )

    return str(segmentation.id)


# ============================================================
# PROCESS JOB
# ============================================================

def process_job(job_id: UUID):
    """
    Execute one inference job.
    """

    db = SessionLocal()

    try:
        job = db.get(
            InferenceJob,
            job_id,
        )

        if job is None:
            logger.warning(
                "Job %s not found.",
                job_id,
            )
            return

        if (
            job.status != "running"
            or job.worker_id != WORKER_ID
        ):
            logger.warning(
                "Worker does not own job %s.",
                job_id,
            )
            return

        require_job_lease(job_id)

        mri = db.get(
            MRIImage,
            job.image_id,
        )

        if mri is None:
            raise RuntimeError(
                "MRI image not found."
            )

        if job.created_by_id is None:
            raise RuntimeError(
                "Inference job owner is unavailable."
            )

        user = db.get(
            User,
            job.created_by_id,
        )

        if user is None:
            raise RuntimeError(
                "Inference job creator not found."
            )

        if not user.is_active:
            raise RuntimeError(
                "User account is inactive."
            )

        requested_model = job.requested_model

        if requested_model not in {
            "attention_unet",
            "yolo11_seg",
            "both",
            "ensemble",
        }:
            raise ValueError(
                f"Unsupported requested model: {requested_model}"
            )

        confidence = (
            job.confidence
            if job.confidence is not None
            else 0.25
        )
        attention_threshold = job.attention_threshold

        # ----------------------------------------------------
        # Recover all existing results before running models.
        # ----------------------------------------------------

        result_ids: list[str] = []

        if requested_model in {
            "attention_unet",
            "both",
            "ensemble",
        }:
            existing = find_existing_segmentation(
                db,
                job_id,
                "attention_unet",
            )

            if existing is not None:
                result_ids.append(str(existing.id))

        if requested_model in {
            "yolo11_seg",
            "both",
            "ensemble",
        }:
            existing = find_existing_segmentation(
                db,
                job_id,
                "yolo11_seg",
            )

            if existing is not None:
                result_ids.append(str(existing.id))

        if result_ids:
            if not update_job(
                job_id,
                stage="Recovering previously saved results",
                result_ids=result_ids,
            ):
                raise LostJobLeaseError(
                    "Could not update recovered result IDs."
                )

        # ----------------------------------------------------
        # ATTENTION U-NET
        # ----------------------------------------------------

        if requested_model in {
            "attention_unet",
            "both",
            "ensemble",
        }:

            require_job_lease(job_id)

            if not update_job(
                job_id,
                progress=10,
                stage="Running Attention U-Net",
                result_ids=result_ids,
            ):
                raise LostJobLeaseError(
                    "Could not update Attention U-Net stage."
                )

            result_id = run_single_model(
                db=db,
                job=job,
                mri=mri,
                user=user,
                model_name="attention_unet",
                confidence=confidence,
                attention_threshold=attention_threshold,
            )

            if result_id not in result_ids:
                result_ids.append(result_id)

            if not update_job(
                job_id,
                progress=(
                    50
                    if requested_model in {"both", "ensemble"}
                    else 90
                ),
                stage="Attention U-Net completed",
                result_ids=result_ids,
            ):
                raise LostJobLeaseError(
                    "Lost ownership after Attention U-Net."
                )

        # ----------------------------------------------------
        # YOLO11-SEG
        # ----------------------------------------------------

        if requested_model in {
            "yolo11_seg",
            "both",
            "ensemble",
        }:

            require_job_lease(job_id)

            if not update_job(
                job_id,
                progress=(
                    55
                    if requested_model in {"both", "ensemble"}
                    else 10
                ),
                stage="Running YOLO11-Seg",
                result_ids=result_ids,
            ):
                raise LostJobLeaseError(
                    "Could not update YOLO11-Seg stage."
                )

            result_id = run_single_model(
                db=db,
                job=job,
                mri=mri,
                user=user,
                model_name="yolo11_seg",
                confidence=confidence,
                attention_threshold=attention_threshold,
            )

            if result_id not in result_ids:
                result_ids.append(result_id)

            if not update_job(
                job_id,
                progress=90,
                stage="YOLO11-Seg completed",
                result_ids=result_ids,
            ):
                raise LostJobLeaseError(
                    "Lost ownership after YOLO11-Seg."
                )

        # ----------------------------------------------------
        # ENSEMBLE (strict intersection; reuse both saved predictions)
        # ----------------------------------------------------

        if requested_model == "ensemble":
            require_job_lease(job_id)
            existing_combined = find_existing_segmentation(
                db,
                job_id,
                "combined",
            )
            if existing_combined is not None:
                combined_id = str(existing_combined.id)
            else:
                attention_saved = find_existing_segmentation(
                    db,
                    job_id,
                    "attention_unet",
                )
                yolo_saved = find_existing_segmentation(
                    db,
                    job_id,
                    "yolo11_seg",
                )
                if attention_saved is None or yolo_saved is None:
                    raise RuntimeError(
                        "Ensemble membutuhkan hasil tersimpan "
                        "dari kedua model."
                    )

                attention_png = base64.b64decode(
                    read_mask_file(attention_saved.mask_path)
                )
                yolo_png = base64.b64decode(
                    read_mask_file(yolo_saved.mask_path)
                )
                with Image.open(io.BytesIO(attention_png)) as source:
                    attention_mask = np.asarray(
                        source.convert("L"),
                        dtype=np.uint8,
                    )
                with Image.open(io.BytesIO(yolo_png)) as source:
                    yolo_mask = np.asarray(
                        source.convert("L"),
                        dtype=np.uint8,
                    )
                expected_shape = (
                    int(mri.height),
                    int(mri.width),
                )
                if (
                    attention_mask.shape != expected_shape
                    or yolo_mask.shape != expected_shape
                ):
                    raise RuntimeError(
                        "Dimensi mask komponen Ensemble tidak "
                        "sama dengan MRI asli."
                    )

                # Keep YOLO's semantic class only where Attention
                # predicts foreground.
                combined_mask = np.where(
                    attention_mask > 0,
                    yolo_mask,
                    0,
                ).astype(np.uint8)
                class_names = [
                    "Background",
                    "Glioma",
                    "Meningioma",
                    "Pituitary",
                ]
                class_stats = []
                for class_id, class_name in enumerate(class_names):
                    pixels = int(
                        np.count_nonzero(
                            combined_mask == class_id
                        )
                    )
                    percentage = (
                        round(
                            pixels / combined_mask.size * 100,
                            4,
                        )
                        if combined_mask.size
                        else 0.0
                    )
                    class_stats.append(
                        {
                            "class_id": class_id,
                            "class_name": class_name,
                            "pixel_count": pixels,
                            "percentage": percentage,
                        }
                    )
                has_foreground = bool(
                    np.any(combined_mask > 0)
                )
                combined_payload = SegmentationCreate(
                    image_id=mri.id,
                    dataset_version_image_id=(
                        job.dataset_version_image_id
                    ),
                    model_name="combined",
                    result_type="prediction",
                    mask_png_base64=encode_mask(combined_mask),
                    class_statistics={
                        "classes": class_stats,
                        "detected_classes": [
                            item["class_name"]
                            for item in class_stats
                            if item["class_id"] > 0
                            and item["pixel_count"] > 0
                        ],
                        "has_foreground": has_foreground,
                        "empty_mask_reason": (
                            None
                            if has_foreground
                            else (
                                "Tidak ada irisan foreground "
                                "dari kedua model."
                            )
                        ),
                    },
                    parameters={
                        "inference_job_id": str(job.id),
                        "requested_model": "ensemble",
                        "model_key": "combined",
                        "ensemble_method": "strict_intersection",
                        "attention_threshold": (
                            attention_threshold
                        ),
                        "confidence_threshold": confidence,
                        "class_source": (
                            "YOLO classes retained only within "
                            "Attention U-Net foreground"
                        ),
                        "has_foreground": has_foreground,
                    },
                    confidence=confidence,
                    inference_time_ms=(
                        float(
                            attention_saved.inference_time_ms
                            or 0.0
                        )
                        + float(
                            yolo_saved.inference_time_ms
                            or 0.0
                        )
                    ),
                )
                combined_result = create_segmentation(
                    db=db,
                    user=user,
                    payload=combined_payload,
                    inference_job_id=job.id,
                    model_key="combined",
                )
                combined_id = str(combined_result.id)

            if combined_id not in result_ids:
                result_ids.append(combined_id)
            if not update_job(
                job_id,
                progress=95,
                stage="Ensemble completed",
                result_ids=result_ids,
            ):
                raise LostJobLeaseError(
                    "Lost ownership after Ensemble."
                )

        # ----------------------------------------------------
        # COMPLETED
        # ----------------------------------------------------

        if not update_job(
            job_id,
            progress=100,
            stage="Inference completed",
            status_value="completed",
            result_ids=result_ids,
            completed=True,
        ):
            raise LostJobLeaseError(
                "Could not complete job because ownership was lost."
            )

        logger.info(
            "Inference job completed: %s",
            job_id,
        )

    except LostJobLeaseError:
        logger.warning(
            "Stopping job %s because its lease was lost.",
            job_id,
        )

    except Exception as error:
        logger.exception(
            "Inference job failed: %s",
            job_id,
        )

        try:
            if not update_job(
                job_id,
                progress=100,
                stage="Inference failed",
                status_value="failed",
                error_message=str(error),
                completed=True,
            ):
                logger.warning(
                    "Could not mark job %s as failed: "
                    "worker no longer owns it.",
                    job_id,
                )

        except Exception:
            logger.exception(
                "Could not mark job as failed: %s",
                job_id,
            )

    finally:
        db.close()


# ============================================================
# HEARTBEAT LOOP
# ============================================================

def _heartbeat_loop(
    stop_event: threading.Event,
) -> None:
    """
    Refresh worker heartbeat and active job lease.
    """

    while not stop_event.wait(
        HEARTBEAT_INTERVAL_SECONDS
    ):

        current_job_id = ACTIVE_JOB_ID

        try:
            if current_job_id:
                job_uuid = UUID(current_job_id)

                renewed = renew_job_lease(job_uuid)

                if not renewed:
                    LOST_LEASE_EVENT.set()

                    logger.error(
                        "Worker lost lease for job %s.",
                        current_job_id,
                    )

                    write_status(
                        state="error",
                        job_id=current_job_id,
                        error="Inference job lease lost.",
                    )

                    continue

            write_status(
                state=(
                    "running"
                    if current_job_id
                    else "idle"
                ),
                job_id=current_job_id,
            )

        except Exception:
            logger.exception(
                "Could not refresh worker heartbeat or job lease."
            )

            # If the lease cannot be renewed, stop trusting ownership.
            if current_job_id:
                LOST_LEASE_EVENT.set()


# ============================================================
# WORKER LOOP
# ============================================================

def run_worker():
    global ACTIVE_JOB_ID

    logger.info(
        "BrainTumor-Segmentation inference worker started. "
        "Worker ID: %s",
        WORKER_ID,
    )

    write_status(
        state="starting",
    )

    heartbeat_stop = threading.Event()

    heartbeat_thread = threading.Thread(
        target=_heartbeat_loop,
        args=(heartbeat_stop,),
        name="brain-tumor-worker-heartbeat",
        daemon=True,
    )

    heartbeat_thread.start()

    try:
        write_status(
            state="idle",
        )

        while not STOP_WORKER:

            try:
                LOST_LEASE_EVENT.clear()

                job_id = claim_next_job()

                if job_id is None:
                    time.sleep(
                        POLL_INTERVAL_SECONDS
                    )
                    continue

                ACTIVE_JOB_ID = str(job_id)

                write_status(
                    state="running",
                    job_id=ACTIVE_JOB_ID,
                )

                try:
                    process_job(job_id)

                finally:
                    ACTIVE_JOB_ID = None
                    LOST_LEASE_EVENT.clear()

                    write_status(
                        state="idle",
                    )

            except Exception as error:
                logger.exception(
                    "Worker loop error."
                )

                try:
                    write_status(
                        state="error",
                        error=str(error)[:1000],
                    )

                except Exception:
                    logger.exception(
                        "Could not write worker heartbeat."
                    )

                time.sleep(
                    POLL_INTERVAL_SECONDS
                )

    finally:
        ACTIVE_JOB_ID = None

        heartbeat_stop.set()

        heartbeat_thread.join(
            timeout=10,
        )

        try:
            write_status(
                state="stopped",
            )

        except Exception:
            logger.exception(
                "Could not write final worker status."
            )

    logger.info(
        "Inference worker stopped. Worker ID: %s",
        WORKER_ID,
    )


# ============================================================
# ENTRY POINT
# ============================================================

if __name__ == "__main__":
    logging.basicConfig(
        level=logging.INFO,
        format=(
            "%(asctime)s | %(levelname)s | "
            "%(name)s | %(message)s"
        ),
    )

    run_worker()
