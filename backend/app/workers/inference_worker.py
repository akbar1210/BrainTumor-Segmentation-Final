import logging
import signal
import time
import threading

from datetime import datetime, timezone
from uuid import UUID

from sqlalchemy import select

from app.db.session import SessionLocal

from app.models.inference_job import InferenceJob
from app.models.mri_image import MRIImage
from app.models.user import User

from app.schemas.segmentation import SegmentationCreate

from app.services.ai.inference_engine import run_inference
from app.services.ai.model_manager import ai_model_manager
from app.services.segmentation_service import create_segmentation
from app.services.ai.worker_status import write_worker_status


# ============================================================
# CONFIGURATION
# ============================================================

POLL_INTERVAL_SECONDS = 2

logger = logging.getLogger("inference_worker")

STOP_WORKER = False
ACTIVE_JOB_ID: str | None = None
HEARTBEAT_INTERVAL_SECONDS = 5


# ============================================================
# SIGNAL HANDLING
# ============================================================

def request_shutdown(
    signum,
    frame,
):
    global STOP_WORKER

    logger.info(
        "Shutdown signal received: %s",
        signum,
    )

    STOP_WORKER = True


# This module can be imported by FastAPI during application startup.
# Signal handlers can only be registered from Python's main thread.
try:
    signal.signal(signal.SIGINT, request_shutdown)
    signal.signal(signal.SIGTERM, request_shutdown)
except ValueError:
    pass


# ============================================================
# DATETIME
# ============================================================

def utc_now():
    return datetime.now(timezone.utc)


# ============================================================
# CLAIM JOB
# ============================================================

def claim_next_job() -> UUID | None:
    """
    Mengambil satu queued job secara atomik.

    FOR UPDATE SKIP LOCKED mencegah dua worker
    mengambil job yang sama secara bersamaan.
    """

    db = SessionLocal()

    try:
        job = db.scalar(
            select(InferenceJob)
            .where(
                InferenceJob.status == "queued"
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
            return None

        job.status = "running"
        job.progress = 1
        job.stage = "Preparing inference"
        job.started_at = utc_now()
        job.error_message = None

        db.commit()

        job_id = job.id

        logger.info(
            "Claimed inference job %s",
            job_id,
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
):
    db = SessionLocal()

    try:
        job = db.get(
            InferenceJob,
            job_id,
        )

        if job is None:
            logger.error(
                "Inference job %s no longer exists.",
                job_id,
            )
            return

        if progress is not None:
            job.progress = max(
                0,
                min(100, progress),
            )

        if stage is not None:
            job.stage = stage

        if status_value is not None:
            job.status = status_value

        if result_ids is not None:
            job.result_ids = list(result_ids)

        if error_message is not None:
            job.error_message = error_message[:4000]

        if completed:
            job.completed_at = utc_now()

        db.commit()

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
# LOAD REQUIRED MODEL
# ============================================================

def ensure_model_loaded(
    model_name: str,
):
    """
    Model dimuat di proses worker, bukan di request API.
    """

    if model_name == "attention_unet":
        loaded = ai_model_manager.load_attention_unet()

    elif model_name == "yolo11_seg":
        loaded = ai_model_manager.load_yolo11()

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
            error or (
                f"Gagal memuat model {model_name}."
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
) -> str:
    """
    Menjalankan model dan menyimpan hasilnya.

    Returns:
        SegmentationResult ID.
    """

    ensure_model_loaded(model_name)

    result = run_inference(
        file_path=mri.file_path,
        model_name=model_name,
        confidence=confidence,
    )

    mask = result.get("mask")

    if not isinstance(mask, dict):
        raise RuntimeError(
            "Output model tidak memiliki data mask."
        )

    mask_base64 = mask.get("data")

    if not mask_base64:
        raise RuntimeError(
            "Model menghasilkan mask kosong."
        )

    # Attention U-Net returns `classes`, while the YOLO adapter
    # returns `class_statistics`. Normalize both into the same
    # persisted schema so the Model Performance panel can render
    # statistics for either model.
    class_statistics = {
        "classes": result.get(
            "classes",
            result.get("class_statistics", []),
        ),
        "detected_classes": result.get(
            "detected_classes",
            [],
        ),
        "instance_count": len(result.get("instances", [])),
    }

    parameters = {
        "inference_job_id": str(job.id),
        "requested_model": job.requested_model,
        "model_key": model_name,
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
            if model_name == "yolo11_seg"
            else None
        ),
    )

    segmentation = create_segmentation(
        db=db,
        user=user,
        payload=payload,
    )

    logger.info(
        "Segmentation saved: %s (%s)",
        segmentation.id,
        model_name,
    )

    return str(segmentation.id)


# ============================================================
# PROCESS JOB
# ============================================================

def process_job(
    job_id: UUID,
):
    """
    Menjalankan satu inference job.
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

        if job.status != "running":
            logger.warning(
                "Job %s is not running.",
                job_id,
            )
            return

        mri = db.get(
            MRIImage,
            job.image_id,
        )

        if mri is None:
            raise RuntimeError(
                "MRI image tidak ditemukan."
            )

        if job.created_by_id is None:
            raise RuntimeError(
                "Pemilik inference job sudah tidak tersedia."
            )

        user = db.get(
            User,
            job.created_by_id,
        )

        if user is None:
            raise RuntimeError(
                "Pengguna pembuat job tidak ditemukan."
            )

        if not user.is_active:
            raise RuntimeError(
                "Akun pengguna tidak aktif."
            )

        requested_model = job.requested_model

        confidence = (
            job.confidence
            if job.confidence is not None
            else 0.25
        )

        result_ids = []

        # ----------------------------------------------------
        # ATTENTION U-NET
        # ----------------------------------------------------

        if requested_model in {
            "attention_unet",
            "both",
        }:

            update_job(
                job_id,
                progress=10,
                stage="Running Attention U-Net",
            )

            result_id = run_single_model(
                db=db,
                job=job,
                mri=mri,
                user=user,
                model_name="attention_unet",
                confidence=confidence,
            )

            result_ids.append(result_id)

            update_job(
                job_id,
                progress=50 if requested_model == "both" else 90,
                stage="Attention U-Net completed",
                result_ids=result_ids,
            )

        # ----------------------------------------------------
        # YOLO11-SEG
        # ----------------------------------------------------

        if requested_model in {
            "yolo11_seg",
            "both",
        }:

            update_job(
                job_id,
                progress=55 if requested_model == "both" else 10,
                stage="Running YOLO11-Seg",
                result_ids=result_ids,
            )

            result_id = run_single_model(
                db=db,
                job=job,
                mri=mri,
                user=user,
                model_name="yolo11_seg",
                confidence=confidence,
            )

            result_ids.append(result_id)

            update_job(
                job_id,
                progress=90,
                stage="YOLO11-Seg completed",
                result_ids=result_ids,
            )

        # ----------------------------------------------------
        # COMPLETED
        # ----------------------------------------------------

        update_job(
            job_id,
            progress=100,
            stage="Inference completed",
            status_value="completed",
            result_ids=result_ids,
            completed=True,
        )

        logger.info(
            "Inference job completed: %s",
            job_id,
        )

    except Exception as error:

        logger.exception(
            "Inference job failed: %s",
            job_id,
        )

        try:
            update_job(
                job_id,
                progress=100,
                stage="Inference failed",
                status_value="failed",
                error_message=str(error),
                completed=True,
            )

        except Exception:
            logger.exception(
                "Could not mark job as failed: %s",
                job_id,
            )

    finally:
        db.close()


# ============================================================
# WORKER LOOP
# ============================================================

def _heartbeat_loop(stop_event: threading.Event) -> None:
    """Refresh the local worker heartbeat while long inference runs."""
    while not stop_event.wait(HEARTBEAT_INTERVAL_SECONDS):
        try:
            write_worker_status(
                state="running" if ACTIVE_JOB_ID else "idle",
                job_id=ACTIVE_JOB_ID,
            )
        except Exception:
            logger.exception("Could not refresh worker heartbeat.")


def run_worker():
    global ACTIVE_JOB_ID

    logger.info(
        "BrainTumor-Segmentation inference worker started."
    )
    write_worker_status(state="idle")

    heartbeat_stop = threading.Event()
    heartbeat_thread = threading.Thread(
        target=_heartbeat_loop,
        args=(heartbeat_stop,),
        name="brain-tumor-worker-heartbeat",
        daemon=True,
    )
    heartbeat_thread.start()

    try:
        while not STOP_WORKER:
            try:
                job_id = claim_next_job()

                if job_id is None:
                    time.sleep(POLL_INTERVAL_SECONDS)
                    continue

                ACTIVE_JOB_ID = str(job_id)
                write_worker_status(
                    state="running",
                    job_id=ACTIVE_JOB_ID,
                )

                try:
                    process_job(job_id)
                finally:
                    ACTIVE_JOB_ID = None
                    write_worker_status(state="idle")

            except Exception as error:
                logger.exception("Worker loop error.")
                try:
                    write_worker_status(
                        state="error",
                        error=str(error)[:1000],
                    )
                except Exception:
                    logger.exception("Could not write worker heartbeat.")
                time.sleep(POLL_INTERVAL_SECONDS)
    finally:
        ACTIVE_JOB_ID = None
        heartbeat_stop.set()
        heartbeat_thread.join(timeout=10)
        write_worker_status(state="stopped")

    logger.info(
        "Inference worker stopped."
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
