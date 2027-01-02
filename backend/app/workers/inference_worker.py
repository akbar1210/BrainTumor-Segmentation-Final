import base64
import io
import logging
import os
import signal
import threading
import time

from datetime import datetime, timezone
from uuid import UUID, uuid4

import numpy as np
from PIL import Image
from sqlalchemy import func, or_, select, text, update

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
MODEL_IDLE_UNLOAD_SECONDS = 600

LEASE_DURATION_SECONDS = 180
MAX_JOB_ATTEMPTS = 3

SUPPORTED_PROVIDERS = {"codespaces"}
VALID_JOB_STATUSES = {"queued", "running", "completed", "failed", "cancelled"}
TERMINAL_JOB_STATUSES = {"completed", "failed", "cancelled"}

logger = logging.getLogger("inference_worker")

STOP_WORKER = False
ACTIVE_JOB_ID: str | None = None

WORKER_ID = uuid4()
WORKER_NAME = "codespaces-ai-worker"

WORKER_STATUS_LOCK = threading.Lock()
ACTIVE_JOB_LOCK = threading.Lock()
LOST_LEASE_EVENT = threading.Event()


# ============================================================
# EXCEPTIONS
# ============================================================

class LostJobLeaseError(RuntimeError):
    """Raised when this worker no longer owns an inference job."""


# ============================================================
# PROVIDER VALIDATION
# ============================================================

def validate_provider(provider: str) -> str:
    """Validate the execution provider for this worker process."""

    normalized = str(provider).strip().lower()

    if normalized not in SUPPORTED_PROVIDERS:
        raise ValueError(
            f"Unsupported inference provider: {provider!r}. "
            f"Expected one of: {', '.join(sorted(SUPPORTED_PROVIDERS))}."
        )

    return normalized


# ============================================================
# SIGNAL HANDLING
# ============================================================

def request_shutdown(signum, frame):
    global STOP_WORKER

    logger.info("Shutdown signal received: %s", signum)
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
    """Application UTC time. Lease checks use PostgreSQL server time."""
    return datetime.now(timezone.utc)


# ============================================================
# ACTIVE JOB STATE
# ============================================================

def set_active_job(job_id: UUID | str | None) -> None:
    """Update the shared active-job value safely across threads."""
    global ACTIVE_JOB_ID

    with ACTIVE_JOB_LOCK:
        ACTIVE_JOB_ID = str(job_id) if job_id is not None else None


def get_active_job() -> str | None:
    """Read the shared active-job value safely across threads."""
    with ACTIVE_JOB_LOCK:
        return ACTIVE_JOB_ID


# ============================================================
# WORKER STATUS
# ============================================================

def write_status(
    *,
    state: str,
    job_id: str | None = None,
    error: str | None = None,
    provider: str = "codespaces",
):
    """Persist worker heartbeat and current AI model status."""

    validated_provider = validate_provider(provider)

    with WORKER_STATUS_LOCK:
        write_worker_status(
            state=state,
            job_id=job_id,
            error=error,
            models=ai_model_manager.get_status(),
            worker_id=WORKER_ID,
            worker_name=WORKER_NAME,
            provider=validated_provider,
        )


# ============================================================
# LEASE EXPIRATION EXPRESSION
# ============================================================

def lease_expiration_expression():
    """Use PostgreSQL server time to avoid host clock differences."""
    return (
        func.now()
        + text(f"INTERVAL '{LEASE_DURATION_SECONDS} seconds'")
    )


# ============================================================
# CLAIM NEXT JOB
# ============================================================

def claim_next_job(provider: str = "codespaces") -> UUID | None:
    """
    Atomically claim a job assigned to this provider.

    Eligible jobs:
    - queued jobs below the retry limit;
    - running jobs whose lease expired and are below the retry limit.

    Exhausted queued and expired-running jobs are marked failed.
    Provider isolation is enforced in every query.
    """

    provider = validate_provider(provider)
    db = SessionLocal()

    try:
        # A queued job can also exhaust its retry limit if it was
        # explicitly requeued by an administrative/recovery process.
        db.execute(
            update(InferenceJob)
            .where(
                InferenceJob.provider == provider,
                InferenceJob.status == "queued",
                InferenceJob.attempt_count >= MAX_JOB_ATTEMPTS,
            )
            .values(
                status="failed",
                stage="Retry limit reached",
                error_message=(
                    "Maximum inference job attempts were reached."
                ),
                completed_at=func.now(),
                lease_expires_at=None,
                worker_id=None,
            )
        )

        # An expired running job cannot be retried after the limit.
        db.execute(
            update(InferenceJob)
            .where(
                InferenceJob.provider == provider,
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

        job = db.scalar(
            select(InferenceJob)
            .where(
                InferenceJob.provider == provider,
                InferenceJob.attempt_count < MAX_JOB_ATTEMPTS,
                or_(
                    InferenceJob.status == "queued",
                    (
                        (InferenceJob.status == "running")
                        & InferenceJob.lease_expires_at.is_not(None)
                        & (InferenceJob.lease_expires_at <= func.now())
                    ),
                ),
            )
            .order_by(InferenceJob.created_at.asc())
            .with_for_update(skip_locked=True)
            .limit(1)
        )

        if job is None:
            db.commit()
            return None

        job.status = "running"
        job.worker_id = WORKER_ID
        job.lease_expires_at = lease_expiration_expression()
        job.attempt_count += 1
        job.progress = 1
        job.stage = f"Preparing inference ({provider})"
        job.started_at = func.now()
        job.completed_at = None
        job.error_message = None

        db.commit()

        job_id = job.id
        attempt_count = job.attempt_count

        logger.info(
            "Worker %s (%s) claimed job %s (attempt %s/%s)",
            WORKER_ID,
            provider,
            job_id,
            attempt_count,
            MAX_JOB_ATTEMPTS,
        )
        return job_id

    except Exception:
        db.rollback()
        logger.exception(
            "Failed to claim inference job for provider %s.",
            provider,
        )
        raise

    finally:
        db.close()


# ============================================================
# RENEW JOB LEASE
# ============================================================

def renew_job_lease(job_id: UUID) -> bool:
    """Extend the lease only while this worker owns a valid lease."""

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
        logger.exception("Failed to renew lease for job %s", job_id)
        raise

    finally:
        db.close()


def get_job_state(job_id: UUID) -> tuple[str | None, UUID | None]:
    """Return current database status and owner for heartbeat race checks."""

    db = SessionLocal()
    try:
        row = db.execute(
            select(InferenceJob.status, InferenceJob.worker_id)
            .where(InferenceJob.id == job_id)
        ).first()

        if row is None:
            return None, None

        return row[0], row[1]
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
    """Update a job only while this worker owns a valid lease."""

    if status_value is not None and status_value not in VALID_JOB_STATUSES:
        raise ValueError(f"Invalid inference job status: {status_value}")

    if completed and status_value not in TERMINAL_JOB_STATUSES:
        raise ValueError(
            "A completed update must use a terminal status "
            "(completed, failed, or cancelled)."
        )

    if not completed and status_value in TERMINAL_JOB_STATUSES:
        raise ValueError(
            "Terminal job status requires completed=True."
        )

    # A running worker must never requeue its own job. Requeueing is
    # an explicit recovery/admin operation, not a worker status update.
    if status_value == "queued":
        raise ValueError("A worker cannot move a job back to queued.")

    if status_value not in {None, "running"} and not completed:
        raise ValueError(
            "Non-terminal worker updates may only retain running status."
        )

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
            job.progress = max(0, min(100, int(progress)))

        if stage is not None:
            job.stage = stage[:100]

        if result_ids is not None:
            # Preserve order while preventing duplicate IDs.
            job.result_ids = list(dict.fromkeys(str(x) for x in result_ids))

        if error_message is not None:
            job.error_message = str(error_message)[:4000]

        if status_value is not None:
            job.status = status_value

        if completed:
            job.completed_at = func.now()
            job.lease_expires_at = None
            job.worker_id = None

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
                        "provider": job.provider,
                    },
                )
        else:
            job.lease_expires_at = lease_expiration_expression()

        db.commit()
        return True

    except Exception:
        db.rollback()
        logger.exception("Failed to update inference job %s", job_id)
        raise

    finally:
        db.close()


# ============================================================
# REQUIRE VALID JOB OWNERSHIP
# ============================================================

def require_job_lease(job_id: UUID):
    """Stop processing immediately when ownership is lost."""

    if LOST_LEASE_EVENT.is_set():
        raise LostJobLeaseError(f"Worker lost lease for job {job_id}.")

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

def ensure_model_loaded(model_name: str) -> None:
    """
    Load and verify the requested model(s) inside the worker.

    Combined/all means both independent models must be loaded
    and verified before inference proceeds.
    """

    requested_models = {
        "attention_unet": ("attention_unet",),
        "yolo11_seg": ("yolo11_seg",),
        "combined": ("attention_unet", "yolo11_seg"),
        "all": ("attention_unet", "yolo11_seg"),
    }

    if model_name not in requested_models:
        raise ValueError(
            f"Unsupported model: {model_name}. Supported models: "
            f"{', '.join(requested_models.keys())}."
        )

    loaders = {
        "attention_unet": ai_model_manager.load_attention_unet,
        "yolo11_seg": ai_model_manager.load_yolo11,
    }

    for name in requested_models[model_name]:
        current_status = ai_model_manager.get_status()
        model_info = current_status.get("models", {}).get(name, {})

        if (
            model_info.get("loaded") is True
            and model_info.get("verified") is True
        ):
            logger.info("AI model already loaded and verified: %s", name)
            continue

        logger.info("Loading AI model: %s", name)

        try:
            loaded = loaders[name]()
        except Exception as error:
            logger.exception("Unexpected error loading model %s.", name)
            raise RuntimeError(
                f"Unexpected error loading {name}: {error}"
            ) from error

        if not loaded:
            latest_status = ai_model_manager.get_status()
            latest_info = latest_status.get("models", {}).get(name, {})
            raise RuntimeError(
                latest_info.get("error")
                or f"Failed to load AI model: {name}."
            )

        latest_status = ai_model_manager.get_status()
        latest_info = latest_status.get("models", {}).get(name, {})

        if (
            latest_info.get("loaded") is not True
            or latest_info.get("verified") is not True
        ):
            raise RuntimeError(
                f"Model {name} reported successful loading "
                "but failed its verification check."
            )

        logger.info("AI model successfully loaded and verified: %s", name)

    logger.info(
        "All required AI models are ready: %s",
        ", ".join(requested_models[model_name]),
    )


# ============================================================
# EXISTING RESULT LOOKUP
# ============================================================

def find_existing_segmentation(
    db,
    job_id: UUID,
    model_name: str,
) -> SegmentationResult | None:
    """Find an already persisted result for this job-model pair."""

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
    """Execute one model and persist its result idempotently."""

    require_job_lease(job.id)

    existing_result = find_existing_segmentation(db, job.id, model_name)
    if existing_result is not None:
        logger.info(
            "Reusing existing segmentation %s for job %s (%s)",
            existing_result.id,
            job.id,
            model_name,
        )
        return str(existing_result.id)

    ensure_model_loaded(model_name)
    require_job_lease(job.id)

    result = run_inference(
        file_path=mri.file_path,
        model_name=model_name,
        confidence=confidence,
        attention_threshold=attention_threshold,
    )

    require_job_lease(job.id)

    if not isinstance(result, dict):
        raise RuntimeError("Inference engine returned an invalid result.")

    mask = result.get("mask")
    if not isinstance(mask, dict):
        raise RuntimeError("Model output does not contain mask data.")

    mask_base64 = mask.get("data")
    if not isinstance(mask_base64, str) or not mask_base64.strip():
        raise RuntimeError("Model generated an empty or invalid mask.")

    class_statistics = {
        "classes": result.get(
            "classes",
            result.get("class_statistics", []),
        ),
        "detected_classes": result.get("detected_classes", []),
        "instance_count": len(result.get("instances", [])),
        "has_foreground": bool(result.get("has_foreground", False)),
        "empty_mask_reason": result.get("empty_mask_reason"),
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
        "model_name": result.get("model", model_name),
        "source_image": result.get("source_image", {}),
        "image": result.get("image", {}),
        "class_mapping": result.get("class_mapping", {}),
        "instances": result.get("instances", []),
        "mask_format": mask.get("format", "PNG"),
        "mask_width": mask.get("width"),
        "mask_height": mask.get("height"),
        "mask_label_schema": mask.get(
            "label_schema",
            "with_background",
        ),
        "probability_map": result.get("probability_map"),
        "recommended_threshold": result.get("recommended_threshold"),
        "has_foreground": bool(result.get("has_foreground", False)),
        "empty_mask_reason": result.get("empty_mask_reason"),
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
        inference_time_ms=result.get("inference_time_ms"),
        confidence=(
            confidence
            if model_name in {"yolo11_seg", "combined"}
            else None
        ),
    )

    require_job_lease(job.id)

    segmentation = create_segmentation(
        db=db,
        user=user,
        payload=payload,
        inference_job_id=job.id,
        model_key=model_name,
        worker_id=WORKER_ID,
    )

    # Persistence can take time. Verify ownership again before
    # allowing the caller to advance the job state.
    require_job_lease(job.id)

    logger.info(
        "Segmentation saved or reused: %s (%s)",
        segmentation.id,
        model_name,
    )
    return str(segmentation.id)


# ============================================================
# PROCESS JOB
# ============================================================

def process_job(
    job_id: UUID,
    *,
    provider: str = "codespaces",
):
    """Execute a job only when its assigned provider matches."""

    provider = validate_provider(provider)
    db = SessionLocal()

    try:
        job = db.get(InferenceJob, job_id)

        if job is None:
            logger.warning("Job %s not found.", job_id)
            return

        if job.provider != provider:
            logger.warning(
                "Provider mismatch for job %s: job provider=%s, "
                "worker provider=%s. Job will not be processed.",
                job_id,
                job.provider,
                provider,
            )
            return

        if job.status != "running" or job.worker_id != WORKER_ID:
            logger.warning("Worker does not own job %s.", job_id)
            return

        require_job_lease(job_id)

        mri = db.get(MRIImage, job.image_id)
        if mri is None:
            raise RuntimeError("MRI image not found.")

        if job.created_by_id is None:
            raise RuntimeError("Inference job owner is unavailable.")

        user = db.get(User, job.created_by_id)
        if user is None:
            raise RuntimeError("Inference job creator not found.")

        if not user.is_active:
            raise RuntimeError("User account is inactive.")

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

        confidence = job.confidence if job.confidence is not None else 0.25
        attention_threshold = job.attention_threshold
        result_ids: list[str] = []

        # Recover already persisted component results first.
        if requested_model in {"attention_unet", "both", "ensemble"}:
            existing = find_existing_segmentation(
                db, job_id, "attention_unet"
            )
            if existing is not None:
                result_ids.append(str(existing.id))

        if requested_model in {"yolo11_seg", "both", "ensemble"}:
            existing = find_existing_segmentation(
                db, job_id, "yolo11_seg"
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

        # ATTENTION U-NET
        if requested_model in {"attention_unet", "both", "ensemble"}:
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
                    50 if requested_model in {"both", "ensemble"} else 90
                ),
                stage="Attention U-Net completed",
                result_ids=result_ids,
            ):
                raise LostJobLeaseError(
                    "Lost ownership after Attention U-Net."
                )

        # YOLO11-SEG
        if requested_model in {"yolo11_seg", "both", "ensemble"}:
            require_job_lease(job_id)

            if not update_job(
                job_id,
                progress=(
                    55 if requested_model in {"both", "ensemble"} else 10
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

        # ENSEMBLE
        if requested_model == "ensemble":
            require_job_lease(job_id)

            existing_combined = find_existing_segmentation(
                db, job_id, "combined"
            )

            if existing_combined is not None:
                combined_id = str(existing_combined.id)
            else:
                attention_saved = find_existing_segmentation(
                    db, job_id, "attention_unet"
                )
                yolo_saved = find_existing_segmentation(
                    db, job_id, "yolo11_seg"
                )

                if attention_saved is None or yolo_saved is None:
                    raise RuntimeError(
                        "Ensemble membutuhkan hasil tersimpan "
                        "dari kedua model."
                    )

                attention_png = base64.b64decode(
                    read_mask_file(attention_saved.mask_path),
                    validate=True,
                )
                yolo_png = base64.b64decode(
                    read_mask_file(yolo_saved.mask_path),
                    validate=True,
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

                expected_shape = (int(mri.height), int(mri.width))
                if (
                    attention_mask.shape != expected_shape
                    or yolo_mask.shape != expected_shape
                ):
                    raise RuntimeError(
                        "Dimensi mask komponen Ensemble tidak "
                        "sama dengan MRI asli."
                    )

                # Preserve the existing algorithm:
                # YOLO semantic labels are retained only where
                # Attention U-Net predicts foreground.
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
                        np.count_nonzero(combined_mask == class_id)
                    )
                    percentage = (
                        round(pixels / combined_mask.size * 100, 4)
                        if combined_mask.size
                        else 0.0
                    )
                    class_stats.append({
                        "class_id": class_id,
                        "class_name": class_name,
                        "pixel_count": pixels,
                        "percentage": percentage,
                    })

                has_foreground = bool(np.any(combined_mask > 0))

                combined_payload = SegmentationCreate(
                    image_id=mri.id,
                    dataset_version_image_id=job.dataset_version_image_id,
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
                                "Tidak ada foreground YOLO "
                                "di dalam area foreground Attention U-Net."
                            )
                        ),
                    },
                    parameters={
                        "inference_job_id": str(job.id),
                        "requested_model": "ensemble",
                        "model_key": "combined",
                        "ensemble_method": (
                            "attention_foreground_gated_yolo"
                        ),
                        "attention_threshold": attention_threshold,
                        "confidence_threshold": confidence,
                        "class_source": (
                            "YOLO classes retained only within "
                            "Attention U-Net foreground"
                        ),
                        "has_foreground": has_foreground,
                    },
                    confidence=confidence,
                    inference_time_ms=(
                        float(attention_saved.inference_time_ms or 0.0)
                        + float(yolo_saved.inference_time_ms or 0.0)
                    ),
                )

                require_job_lease(job_id)
                combined_result = create_segmentation(
                    db=db,
                    user=user,
                    payload=combined_payload,
                    inference_job_id=job.id,
                    model_key="combined",
                    worker_id=WORKER_ID,
                )
                require_job_lease(job_id)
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

        # COMPLETED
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
            "Inference job completed: %s (provider=%s)",
            job_id,
            provider,
        )

    except LostJobLeaseError:
        logger.warning(
            "Stopping job %s because its lease was lost.",
            job_id,
        )

    except Exception as error:
        logger.exception("Inference job failed: %s", job_id)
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
            logger.exception("Could not mark job as failed: %s", job_id)

    finally:
        db.close()


# ============================================================
# HEARTBEAT LOOP
# ============================================================

def _heartbeat_loop(
    stop_event: threading.Event,
    provider: str = "codespaces",
) -> None:
    """Refresh worker heartbeat and active inference job lease."""

    provider = validate_provider(provider)

    while not stop_event.wait(HEARTBEAT_INTERVAL_SECONDS):
        current_job_id = get_active_job()

        # Handle job lease renewal independently from worker status.
        if current_job_id:
            try:
                job_uuid = UUID(current_job_id)
                renewed = renew_job_lease(job_uuid)

                if not renewed:
                    # A terminal update clears worker_id and lease.
                    # That is a normal completion, not lease loss.
                    current_status, current_owner = get_job_state(
                        job_uuid
                    )

                    if current_status in TERMINAL_JOB_STATUSES:
                        continue

                    LOST_LEASE_EVENT.set()

                    logger.error(
                        "Worker (%s) lost lease for job %s "
                        "(status=%s, owner=%s).",
                        provider,
                        current_job_id,
                        current_status,
                        current_owner,
                    )

                    try:
                        write_status(
                            state="error",
                            job_id=current_job_id,
                            error="Inference job lease lost.",
                            provider=provider,
                        )
                    except Exception:
                        logger.exception(
                            "Could not persist worker status "
                            "after lease loss (job_id=%s).",
                            current_job_id,
                        )

                    continue

            except Exception:
                logger.exception(
                    "Could not renew inference job lease "
                    "(provider=%s, job_id=%s).",
                    provider,
                    current_job_id,
                )

                # Renewal failure means lease ownership cannot
                # be confirmed. Stop processing this job.
                LOST_LEASE_EVENT.set()
                continue

        # Worker-status persistence is independent of job lease.
        try:
            write_status(
                state="running" if current_job_id else "idle",
                job_id=current_job_id,
                provider=provider,
            )
        except Exception:
            logger.exception(
                "Could not refresh worker status "
                "(provider=%s, job_id=%s).",
                provider,
                current_job_id,
            )


# ============================================================
# WORKER LOOP
# ============================================================

def run_worker(provider: str | None = None):
    global STOP_WORKER

    provider = validate_provider(
        provider or os.getenv("INFERENCE_WORKER_PROVIDER", "codespaces")
    )

    STOP_WORKER = False
    LOST_LEASE_EVENT.clear()
    set_active_job(None)

    logger.info(
        "BrainTumor-Segmentation inference worker started. "
        "Worker ID: %s | Provider: %s",
        WORKER_ID,
        provider,
    )

    write_status(state="starting", provider=provider)

    heartbeat_stop = threading.Event()
    heartbeat_thread = threading.Thread(
        target=_heartbeat_loop,
        kwargs={
            "stop_event": heartbeat_stop,
            "provider": provider,
        },
        name=f"brain-tumor-worker-heartbeat-{provider}",
        daemon=True,
    )
    heartbeat_thread.start()

    try:
        # Preload both models when the worker starts.
        logger.info("Preloading both AI segmentation models...")

        preload_result = ai_model_manager.load_all()

        if preload_result.get("success"):
            logger.info("Both AI models successfully preloaded.")
        else:
            logger.error(
                "One or more AI models failed to preload. "
                "The worker remains available for inference retries."
            )

        idle_since = time.monotonic()
        write_status(state="idle", provider=provider)

        while not STOP_WORKER:
            try:
                LOST_LEASE_EVENT.clear()
                job_id = claim_next_job(provider=provider)

                if job_id is None:
                    idle_duration = time.monotonic() - idle_since

                    model_status = ai_model_manager.get_status()
                    any_model_loaded = any(
                        item.get("loaded", False)
                        for item in model_status["models"].values()
                    )

                    if (
                        any_model_loaded
                        and idle_duration >= MODEL_IDLE_UNLOAD_SECONDS
                    ):
                        logger.info(
                            "Worker idle for %s seconds. "
                            "Unloading AI models.",
                            MODEL_IDLE_UNLOAD_SECONDS,
                        )

                        ai_model_manager.unload_all()

                        write_status(
                            state="idle",
                            provider=provider,
                        )

                        logger.info("AI models unloaded.")

                    time.sleep(POLL_INTERVAL_SECONDS)
                    continue

                set_active_job(job_id)

                write_status(
                    state="running",
                    job_id=str(job_id),
                    provider=provider,
                )

                try:
                    process_job(job_id, provider=provider)

                finally:
                    set_active_job(None)
                    LOST_LEASE_EVENT.clear()
                    idle_since = time.monotonic()

                    write_status(
                        state="idle",
                        provider=provider,
                    )

            except Exception as error:
                logger.exception(
                    "Worker loop error (provider=%s).",
                    provider,
                )

                try:
                    write_status(
                        state="error",
                        error=str(error)[:1000],
                        provider=provider,
                    )
                except Exception:
                    logger.exception(
                        "Could not write worker heartbeat."
                    )

                time.sleep(POLL_INTERVAL_SECONDS)

    finally:
        set_active_job(None)
        heartbeat_stop.set()
        heartbeat_thread.join(timeout=10)

        try:
            ai_model_manager.unload_all()
        except Exception:
            logger.exception(
                "Could not unload AI models during shutdown."
            )

        try:
            write_status(
                state="stopped",
                provider=provider,
            )
        except Exception:
            logger.exception(
                "Could not write final worker status."
            )

    logger.info(
        "Inference worker stopped. Worker ID: %s | Provider: %s",
        WORKER_ID,
        provider,
    )


# ============================================================
# ENTRY POINT
# ============================================================

if __name__ == "__main__":
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
    )
    run_worker()
