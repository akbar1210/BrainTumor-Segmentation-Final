import json
import logging

from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen
from uuid import UUID

from fastapi import (
    APIRouter,
    Depends,
    HTTPException,
    Query,
    status,
)

from sqlalchemy.orm import Session

from app.api.dependencies import get_current_user
from app.db.session import get_db
from app.core.config import settings

from app.models.inference_job import InferenceJob
from app.models.mri_image import MRIImage
from app.models.user import User

from app.schemas.inference_job import InferenceJobCreate

from app.services.access_control import require_mri_access
from app.services.audit_log_service import record_activity
from app.services.segmentation_service import attach_dataset_provenance

from app.services.mri_storage_backend import (
    mri_file_exists,
)

from app.services.ai.model_manager import (
    ai_model_manager,
)

from app.services.ai_inference_service import (
    run_inference,
    run_compare,
)


logger = logging.getLogger(__name__)

router = APIRouter(
    prefix="/ai/inference",
    tags=["AI Inference"],
)


# ============================================================
# FREESTYLE VM DISPATCH
# ============================================================


def dispatch_freestyle_vm(job_id: UUID) -> bool:
    """
    Start or resume the dedicated Freestyle VM after the job is
    committed to Neon. The worker itself runs under systemd on the VM.
    """

    api_key = settings.freestyle_api_key
    vm_id = settings.freestyle_vm_id

    if not api_key or not vm_id:
        logger.error(
            "Freestyle dispatch configuration is missing "
            "FREESTYLE_API_KEY or FREESTYLE_VM_ID."
        )
        return False

    # VM IDs and slugs are path segments, not arbitrary URLs.
    from urllib.parse import quote

    vm_path = quote(vm_id, safe="")
    vm_url = (
        f"{settings.freestyle_api_base_url}/v5/vms/{vm_path}"
    )
    headers = {
        "Authorization": f"Bearer {api_key}",
        "Accept": "application/json",
        "User-Agent": "BrainTumor-Segmentation-Final",
    }

    try:
        get_request = Request(vm_url, headers=headers, method="GET")
        with urlopen(get_request, timeout=4) as response:
            vm_data = json.loads(response.read().decode("utf-8"))

        if not isinstance(vm_data, dict):
            logger.error("Freestyle returned an invalid VM response.")
            return False

        state = str(vm_data.get("state", "")).strip().lower()

        if state in {"running", "starting"}:
            logger.info(
                "Freestyle VM is already %s; inference job %s is queued.",
                state,
                job_id,
            )
            return True

        if state not in {"paused", "stopped"}:
            logger.warning(
                "Freestyle VM cannot be started from state=%r "
                "for job %s.",
                state,
                job_id,
            )
            return False

        start_request = Request(
            url=f"{vm_url}/start",
            data=b"{}",
            headers={
                **headers,
                "Content-Type": "application/json",
            },
            method="POST",
        )

        with urlopen(start_request, timeout=5) as response:
            if not 200 <= response.status < 300:
                logger.error(
                    "Freestyle start request returned HTTP %s.",
                    response.status,
                )
                return False

        logger.info(
            "Freestyle VM start/resume accepted for inference job %s.",
            job_id,
        )
        return True

    except HTTPError as error:
        logger.error(
            "Freestyle VM API returned HTTP %s for job %s.",
            error.code,
            job_id,
        )
        return False

    except (URLError, TimeoutError, OSError, ValueError) as error:
        logger.error(
            "Freestyle VM dispatch failed for job %s: %s",
            job_id,
            type(error).__name__,
        )
        return False


# ============================================================
# SYNCHRONOUS INFERENCE PROTECTION
# ============================================================

def require_synchronous_inference_enabled() -> None:
    """Keep heavyweight model execution out of the production API process."""

    if settings.environment == "production":
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=(
                "Inferensi sinkron dinonaktifkan pada deployment "
                "production. Gunakan endpoint job asynchronous "
                "/api/ai/inference/jobs yang diproses oleh "
                "dedicated AI worker."
            ),
        )


# ============================================================
# HELPERS
# ============================================================

def get_mri_file(
    image_id: UUID,
    db: Session,
    current_user: User,
) -> MRIImage:

    mri = require_mri_access(
        db=db,
        user=current_user,
        image_id=image_id,
        action="inference",
    )

    try:
        exists = mri_file_exists(
            mri.file_path,
        )

    except RuntimeError as error:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=(
                "Layanan penyimpanan MRI sementara "
                "tidak tersedia."
            ),
        ) from error

    except ValueError as error:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Lokasi penyimpanan MRI tidak valid.",
        ) from error

    if not exists:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=(
                "File MRI tidak ditemukan di penyimpanan."
            ),
        )

    return mri


def handle_inference_error(
    error: Exception,
) -> None:

    if isinstance(error, FileNotFoundError):
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=(
                "File MRI tidak ditemukan di penyimpanan."
            ),
        ) from error

    if isinstance(error, RuntimeError):
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=str(error) or (
                "Layanan AI atau penyimpanan "
                "sementara tidak tersedia."
            ),
        ) from error

    if isinstance(error, ValueError):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=str(error),
        ) from error

    raise HTTPException(
        status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
        detail=(
            "Terjadi kesalahan saat menjalankan "
            "inferensi AI."
        ),
    ) from error


def build_mri_metadata(
    mri: MRIImage,
) -> dict:

    return {
        "image_id": str(mri.id),
        "patient_id": str(mri.patient_id),
        "slice_number": mri.slice_number,
        "original_filename": mri.original_filename,
    }


def build_job_response(
    job: InferenceJob,
) -> dict:

    return {
        "id": str(job.id),
        "image_id": str(job.image_id),
        "created_by_id": (
            str(job.created_by_id)
            if job.created_by_id
            else None
        ),
        "requested_model": job.requested_model,
        "provider": job.provider,
        "confidence": job.confidence,
        "attention_threshold": job.attention_threshold,
        "dataset_version_image_id": (
            str(job.dataset_version_image_id)
            if job.dataset_version_image_id
            else None
        ),
        "status": job.status,
        "progress": job.progress,
        "stage": job.stage,
        "result_ids": job.result_ids,
        "error_message": job.error_message,
        "started_at": job.started_at,
        "completed_at": job.completed_at,
        "created_at": job.created_at,
        "updated_at": job.updated_at,
    }


def get_accessible_job(
    db: Session,
    job_id: UUID,
    current_user: User,
) -> InferenceJob:

    job = db.get(
        InferenceJob,
        job_id,
    )

    if job is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Inference job tidak ditemukan.",
        )

    if (
        current_user.role != "admin"
        and job.created_by_id != current_user.id
    ):
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Inference job tidak ditemukan.",
        )

    require_mri_access(
        db=db,
        user=current_user,
        image_id=job.image_id,
        action="read",
    )

    return job


# ============================================================
# HEALTH
# ============================================================

@router.get("/health")
def inference_health(
    current_user: User = Depends(get_current_user),
):

    try:
        status_data = ai_model_manager.get_status()

        models = status_data["models"]

        attention_loaded = (
            models["attention_unet"]["loaded"]
        )

        yolo_loaded = (
            models["yolo11_seg"]["loaded"]
        )

        from app.services.ai.worker_status import (
            read_worker_status,
        )

        worker = read_worker_status()

        return {
            "success": True,
            "service": "AI Inference Engine",
            "device": status_data["device"],
            "execution_mode": (
                "dedicated_worker"
                if settings.environment == "production"
                else "in_process"
            ),
            "model_status_scope": "api_process",
            "worker_status_scope": "database_global",
            "queued_inference_supported": True,
            "models": models,
            # These flags describe models loaded inside the API process.
            # In production, model execution belongs to the Freestyle VM.
            "api_models_ready": (
                attention_loaded and yolo_loaded
            ),
            "worker": worker,
            "worker_ready": (
                worker.get("online", False)
                and worker.get("provider") == "freestyle"
                and worker.get("state") in {"starting", "idle", "running"}
            ),
            # Production readiness is based on a fresh, non-error
            # Freestyle heartbeat, never on model objects inside Vercel.
            "ready": (
                (
                    worker.get("online", False)
                    and worker.get("provider") == "freestyle"
                    and worker.get("state") in {
                        "starting", "idle", "running"
                    }
                )
                if settings.environment == "production"
                else attention_loaded and yolo_loaded
            ),
        }

    except Exception as error:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=(
                "Status layanan AI tidak dapat diperiksa."
            ),
        ) from error


# ============================================================
# SYNCHRONOUS ATTENTION U-NET
# ============================================================

@router.post("/attention-unet/{image_id}")
def infer_attention_unet(
    image_id: UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):

    require_synchronous_inference_enabled()

    mri = get_mri_file(
        image_id=image_id,
        db=db,
        current_user=current_user,
    )

    try:
        result = run_inference(
            file_path=mri.file_path,
            model_name="attention_unet",
        )

        result["mri"] = build_mri_metadata(mri)

        return result

    except Exception as error:
        handle_inference_error(error)


# ============================================================
# SYNCHRONOUS YOLO11
# ============================================================

@router.post("/yolo11/{image_id}")
def infer_yolo11(
    image_id: UUID,

    confidence: float = Query(
        default=0.25,
        ge=0.01,
        le=1.0,
    ),

    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):

    require_synchronous_inference_enabled()

    mri = get_mri_file(
        image_id=image_id,
        db=db,
        current_user=current_user,
    )

    try:
        result = run_inference(
            file_path=mri.file_path,
            model_name="yolo11_seg",
            confidence=confidence,
        )

        result["mri"] = build_mri_metadata(mri)

        return result

    except Exception as error:
        handle_inference_error(error)


# ============================================================
# SYNCHRONOUS MODEL COMPARISON
# ============================================================

@router.post("/compare/{image_id}")
def compare_models(
    image_id: UUID,

    confidence: float = Query(
        default=0.25,
        ge=0.01,
        le=1.0,
    ),

    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):

    require_synchronous_inference_enabled()

    mri = get_mri_file(
        image_id=image_id,
        db=db,
        current_user=current_user,
    )

    try:
        result = run_compare(
            file_path=mri.file_path,
            confidence=confidence,
        )

        result["mri"] = build_mri_metadata(mri)

        return result

    except Exception as error:
        handle_inference_error(error)


# ============================================================
# ASYNCHRONOUS JOB CREATION
# ============================================================

@router.post(
    "/jobs",
    status_code=status.HTTP_202_ACCEPTED,
)
def create_inference_job(
    payload: InferenceJobCreate,

    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):

    # --------------------------------------------------------
    # 1. Validate access and MRI storage
    # --------------------------------------------------------

    mri = get_mri_file(
        image_id=payload.image_id,
        db=db,
        current_user=current_user,
    )

    # --------------------------------------------------------
    # 2. Validate optional dataset provenance
    # --------------------------------------------------------

    if payload.dataset_version_image_id is not None:
        try:
            attach_dataset_provenance(
                db=db,
                user=current_user,
                image_id=mri.id,
                dataset_version_image_id=(
                    payload.dataset_version_image_id
                ),
                parameters=None,
            )

        except PermissionError as error:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=str(error),
            ) from error

        except ValueError as error:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail=str(error),
            ) from error

    # --------------------------------------------------------
    # 3. Validate requested model
    # --------------------------------------------------------

    if payload.requested_model not in {
        "attention_unet",
        "yolo11_seg",
        "both",
        "ensemble",
    }:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Model inference tidak valid.",
        )

    # --------------------------------------------------------
    # 4. Create queued job
    # --------------------------------------------------------

    job = InferenceJob(
        image_id=mri.id,
        created_by_id=current_user.id,
        requested_model=payload.requested_model,
        provider=payload.provider,
        confidence=payload.confidence,
        attention_threshold=payload.attention_threshold,
        dataset_version_image_id=(
            payload.dataset_version_image_id
        ),
        status="queued",
        progress=0,
        stage="Waiting for worker",
        result_ids=[],
        error_message=None,
    )

    try:
        db.add(job)

        record_activity(
            db,
            actor_id=current_user.id,
            action="inference.queued",
            entity_type="inference_job",
            entity_id=job.id,
            description=(
                "Pengguna mengirim pekerjaan inferensi AI."
            ),
            details={
                "image_id": str(mri.id),
                "requested_model": job.requested_model,
                "status": job.status,
            },
        )

        db.commit()
        db.refresh(job)

    except Exception:
        db.rollback()
        raise

    # --------------------------------------------------------
    # 5. Wake the Freestyle VM after the job is committed.
    # A successful dispatch means the VM API accepted the
    # start/resume request; it does not mean inference completed.
    # --------------------------------------------------------

    if job.provider != "freestyle":
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Inference provider tidak valid.",
        )

    dispatched = dispatch_freestyle_vm(job.id)

    if dispatched:
        message = (
            "Inference job tersimpan. Freestyle VM sudah aktif "
            "atau permintaan start/resume diterima. "
            "Ini belum berarti inferensi sudah selesai."
        )
        dispatch_status = "freestyle_vm_ready_or_starting"
    else:
        message = (
            "Inference job tersimpan di Neon, tetapi Freestyle VM "
            "belum berhasil dibangunkan. Job tetap queued dan "
            "perlu dicoba kembali setelah konfigurasi VM diperiksa."
        )
        dispatch_status = "pending_freestyle_vm"

        logger.warning(
            "Inference job %s remains queued; "
            "Freestyle VM dispatch failed.",
            job.id,
        )

    return {
        "success": True,
        "message": message,
        "dispatch_status": dispatch_status,
        "job": build_job_response(job),
    }


# ============================================================
# GET JOB STATUS
# ============================================================

@router.get("/jobs/{job_id}")
def get_inference_job(
    job_id: UUID,

    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):

    job = get_accessible_job(
        db=db,
        job_id=job_id,
        current_user=current_user,
    )

    return {
        "success": True,
        "job": build_job_response(job),
    }


# ============================================================
# LIST CURRENT USER JOBS
# ============================================================

@router.get("/jobs")
def list_inference_jobs(
    limit: int = Query(
        default=20,
        ge=1,
        le=100,
    ),

    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):

    from sqlalchemy import select

    query = (
        select(InferenceJob)
        .where(
            InferenceJob.created_by_id == current_user.id
        )
        .order_by(
            InferenceJob.created_at.desc()
        )
        .limit(limit)
    )

    jobs = list(
        db.scalars(query).all()
    )

    return {
        "success": True,
        "total": len(jobs),
        "jobs": [
            build_job_response(job)
            for job in jobs
        ],
    }


# ============================================================
# INFERENCE WORKER STATUS
# ============================================================

@router.get("/worker-status")
def get_inference_worker_status(
    current_user: User = Depends(get_current_user),
):
    """Return worker heartbeats stored globally in the database."""

    from app.services.ai.worker_status import (
        read_worker_status,
    )

    return {
        "success": True,
        "worker": read_worker_status(),
        "scope": "database_global",
    }
