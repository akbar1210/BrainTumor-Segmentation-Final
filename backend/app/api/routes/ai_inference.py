import json
import logging
import os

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
# MODAL WORKER DISPATCH
# ============================================================

def dispatch_modal_worker() -> bool:
    """
    Trigger Modal serverless worker through its HTTP endpoint.

    The inference job must already be committed to the database
    before this function is called.
    """

    modal_url = os.getenv(
        "MODAL_WORKER_URL",
        "",
    ).strip()

    worker_token = os.getenv(
        "WORKER_TRIGGER_TOKEN",
        "",
    ).strip()

    if not modal_url or not worker_token:
        logger.error(
            "Modal dispatch configuration is missing."
        )
        return False

    if not modal_url.startswith("https://"):
        logger.error(
            "Modal worker URL must use HTTPS."
        )
        return False

    request = Request(
        url=modal_url,
        data=json.dumps({}).encode("utf-8"),
        headers={
            "Authorization": f"Bearer {worker_token}",
            "Content-Type": "application/json",
        },
        method="POST",
    )

    try:
        with urlopen(
            request,
            timeout=20,
        ) as response:

            response_body = response.read().decode(
                "utf-8"
            )

            result = json.loads(response_body)

            dispatched = (
                200 <= response.status < 300
                and isinstance(result, dict)
                and result.get("success") is True
                and result.get("dispatched") is True
            )

            if dispatched:
                logger.info(
                    "Modal worker dispatch accepted."
                )
            else:
                logger.error(
                    "Modal endpoint did not confirm dispatch."
                )

            return dispatched

    except HTTPError as error:
        logger.error(
            "Modal dispatch HTTP error: %s",
            error.code,
        )
        return False

    except (URLError, TimeoutError, OSError, ValueError) as error:
        logger.error(
            "Modal dispatch failed: %s",
            type(error).__name__,
        )
        return False


# ============================================================
# GITHUB ACTIONS -> KAGGLE WORKER DISPATCH
# ============================================================

def dispatch_kaggle_workflow(job_id: UUID) -> bool:
    """
    Trigger the GitHub Actions workflow that runs the existing
    Kaggle inference notebook.

    The inference job must already be committed to Neon.
    """

    github_token = os.getenv(
        "GITHUB_ACTIONS_TOKEN",
        "",
    ).strip()

    repository = os.getenv(
        "GITHUB_REPOSITORY",
        "akbar1210/BrainTumor-Segmentation-Final",
    ).strip()

    workflow_file = os.getenv(
        "GITHUB_WORKFLOW_FILE",
        "kaggle-inference.yml",
    ).strip()

    workflow_ref = os.getenv(
        "GITHUB_WORKFLOW_REF",
        "deployment-prep",
    ).strip()

    if not github_token:
        logger.error(
            "Kaggle dispatch configuration is missing "
            "GITHUB_ACTIONS_TOKEN."
        )
        return False

    if (
        not repository
        or "/" not in repository
        or not workflow_file
        or not workflow_ref
    ):
        logger.error(
            "Kaggle GitHub Actions dispatch configuration is invalid."
        )
        return False

    # Keep the repository identifier and workflow path within the
    # GitHub API path.
    if any(
        part in repository
        for part in ("..", "\\", "?", "#")
    ):
        logger.error(
            "GITHUB_REPOSITORY contains an invalid path."
        )
        return False

    if any(
        part in workflow_file
        for part in ("..", "\\", "?", "#")
    ):
        logger.error(
            "GITHUB_WORKFLOW_FILE contains an invalid path."
        )
        return False

    dispatch_url = (
        "https://api.github.com/repos/"
        f"{repository}/actions/workflows/"
        f"{workflow_file}/dispatches"
    )

    payload = {
        "ref": workflow_ref,
        "inputs": {
            "reason": f"inference job {job_id}",
        },
    }

    request = Request(
        url=dispatch_url,
        data=json.dumps(payload).encode("utf-8"),
        headers={
            "Accept": "application/vnd.github+json",
            "Authorization": f"Bearer {github_token}",
            "X-GitHub-Api-Version": "2022-11-28",
            "Content-Type": "application/json",
            "User-Agent": "BrainTumor-Segmentation-Final",
        },
        method="POST",
    )

    try:
        with urlopen(request, timeout=20) as response:
            dispatched = 200 <= response.status < 300

            if dispatched:
                logger.info(
                    "GitHub Actions accepted Kaggle dispatch "
                    "for inference job %s.",
                    job_id,
                )

            return dispatched

    except HTTPError as error:
        logger.error(
            "GitHub workflow dispatch HTTP error: %s",
            error.code,
        )
        return False

    except (URLError, TimeoutError, OSError, ValueError) as error:
        logger.error(
            "GitHub workflow dispatch failed: %s",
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
            "worker_status_scope": "local_container_only",
            "queued_inference_supported": True,
            "models": models,
            "api_models_ready": (
                attention_loaded and yolo_loaded
            ),
            "worker": worker,
            "worker_ready": worker.get("online", False),
            "ready": (
                attention_loaded and yolo_loaded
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
    # 5. Dispatch according to the selected provider.
    # The database commit above must complete before either
    # provider is triggered.
    # --------------------------------------------------------

    if job.provider == "modal":
        dispatched = dispatch_modal_worker()

        if dispatched:
            message = (
                "Inference job dibuat dan dispatch Modal "
                "diterima. Ini belum berarti inferensi sudah "
                "selesai."
            )
            dispatch_status = "dispatched"
        else:
            message = (
                "Inference job tersimpan, tetapi dispatch "
                "Modal gagal. Job tetap queued dan perlu "
                "dicoba kembali."
            )
            dispatch_status = "pending"
            logger.warning(
                "Inference job %s remains queued; "
                "Modal dispatch failed.",
                job.id,
            )

    elif job.provider == "kaggle":
        dispatched = dispatch_kaggle_workflow(job.id)

        if dispatched:
            message = (
                "Inference job tersimpan dan trigger GitHub Actions "
                "diterima untuk menjalankan Kaggle worker. "
                "Ini belum berarti inferensi sudah selesai."
            )
            dispatch_status = "dispatched_to_github_actions"
        else:
            message = (
                "Inference job tersimpan, tetapi trigger GitHub Actions "
                "belum berhasil. Job tetap queued di Neon dan perlu "
                "dicoba kembali setelah konfigurasi GitHub diperiksa."
            )
            dispatch_status = "pending_github_actions"

            logger.warning(
                "Inference job %s remains queued; "
                "GitHub Actions dispatch failed.",
                job.id,
            )

    else:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Inference provider tidak valid.",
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
