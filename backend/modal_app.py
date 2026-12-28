import hmac
import logging
import os
import threading

import modal
from fastapi import Request
from fastapi.responses import JSONResponse


# =========================================================
# LOGGING
# =========================================================

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(levelname)s - %(message)s",
)

logger = logging.getLogger(__name__)


# =========================================================
# MODAL CONFIGURATION
# =========================================================

APP_NAME = "brain-tumor-segmentation"
SECRET_NAME = "brain-tumor-worker-secrets"
WORKER_TOKEN_ENV = "WORKER_TRIGGER_TOKEN"
WORKER_PROVIDER = "modal"

# Default: CPU for the first connectivity/inference smoke test.
# GPU can be selected at deploy time by setting MODAL_GPU in the
# local shell, for example T4 or A10G. Do not enable GPU until the
# CPU connectivity test passes and the Modal cost is understood.
MODAL_GPU = os.getenv("MODAL_GPU", "").strip() or None

app = modal.App(APP_NAME)


# =========================================================
# AI WORKER IMAGE
# Run `modal deploy modal_app.py` from the backend directory.
# context_dir=".." points Docker COPY commands to project root.
# =========================================================

worker_image = modal.Image.from_dockerfile(
    "Dockerfile.worker",
    context_dir="..",
)


# =========================================================
# LIGHTWEIGHT DISPATCH IMAGE
# =========================================================

dispatch_image = modal.Image.debian_slim(
    python_version="3.11",
).pip_install(
    "fastapi[standard]",
)


# =========================================================
# WORKER SECRETS
# =========================================================

worker_secrets = modal.Secret.from_name(
    SECRET_NAME,
    required_keys=[
        "DATABASE_URL",
        "JWT_SECRET_KEY",
        "MRI_STORAGE_BACKEND",
        "BLOMP_BUCKET",
        "BLOMP_S3_ACCESS_KEY_ID",
        "BLOMP_S3_SECRET_ACCESS_KEY",
        WORKER_TOKEN_ENV,
    ],
)


# =========================================================
# SINGLE JOB WORKER
# =========================================================

@app.function(
    image=worker_image,
    secrets=[worker_secrets],
    timeout=3600,
    startup_timeout=900,
    max_containers=5,
    gpu=MODAL_GPU,
)
def process_one_job():
    """
    Process one queued job assigned to provider="modal".

    Job status in Neon remains the source of truth. The function
    checks the final database status after process_job returns,
    because process_job handles inference errors internally and
    can mark a job failed without raising an exception here.
    """

    worker = None
    heartbeat_stop = threading.Event()
    heartbeat_thread = None
    job_id = None

    try:
        # Import inside try so cleanup is safe if import fails.
        from app.workers import inference_worker as worker

        logger.info(
            "Starting %s inference worker. GPU=%s",
            WORKER_PROVIDER,
            MODAL_GPU or "disabled (CPU)",
        )

        worker.LOST_LEASE_EVENT.clear()
        worker.set_active_job(None)

        worker.write_status(
            state="starting",
            provider=WORKER_PROVIDER,
        )

        # Claim only Modal jobs. Kaggle jobs remain isolated.
        job_id = worker.claim_next_job(
            provider=WORKER_PROVIDER,
        )

        if job_id is None:
            logger.info(
                "No queued %s inference job available.",
                WORKER_PROVIDER,
            )

            worker.write_status(
                state="idle",
                provider=WORKER_PROVIDER,
            )

            return {
                "success": True,
                "processed": False,
                "provider": WORKER_PROVIDER,
                "message": "No queued Modal inference job.",
            }

        logger.info(
            "Claimed %s inference job: %s",
            WORKER_PROVIDER,
            job_id,
        )

        worker.set_active_job(job_id)

        heartbeat_thread = threading.Thread(
            target=worker._heartbeat_loop,
            kwargs={
                "stop_event": heartbeat_stop,
                "provider": WORKER_PROVIDER,
            },
            name="modal-inference-heartbeat",
            daemon=True,
        )
        heartbeat_thread.start()

        worker.write_status(
            state="running",
            job_id=str(job_id),
            provider=WORKER_PROVIDER,
        )

        logger.info(
            "Processing %s inference job: %s",
            WORKER_PROVIDER,
            job_id,
        )

        worker.process_job(
            job_id,
            provider=WORKER_PROVIDER,
        )

        # process_job catches inference exceptions and persists
        # failed status. Read Neon to avoid falsely reporting
        # success merely because the Python function returned.
        final_status, _owner_id = worker.get_job_state(job_id)

        completed = final_status == "completed"

        if not completed:
            logger.error(
                "Modal job %s ended with database status=%s",
                job_id,
                final_status,
            )
        else:
            logger.info(
                "Modal inference job completed: %s",
                job_id,
            )

        return {
            "success": completed,
            "processed": True,
            "provider": WORKER_PROVIDER,
            "job_id": str(job_id),
            "job_status": final_status,
            "message": (
                "Modal inference completed."
                if completed
                else (
                    "Modal worker returned; inspect the "
                    "inference job status in Neon."
                )
            ),
        }

    except Exception:
        logger.exception(
            "%s inference worker encountered an error.",
            WORKER_PROVIDER,
        )
        raise

    finally:
        heartbeat_stop.set()

        if heartbeat_thread is not None:
            heartbeat_thread.join(timeout=10)

        if worker is not None:
            worker.set_active_job(None)
            worker.LOST_LEASE_EVENT.clear()

            try:
                worker.write_status(
                    state="stopped",
                    provider=WORKER_PROVIDER,
                )
            except Exception:
                logger.exception(
                    "Could not persist final %s worker status.",
                    WORKER_PROVIDER,
                )


# =========================================================
# HTTP DISPATCH ENDPOINT
# =========================================================

@app.function(
    image=dispatch_image,
    secrets=[worker_secrets],
    timeout=60,
)
@modal.fastapi_endpoint(
    method="POST",
    label="braintumor-dispatch",
)
def dispatch_inference(request: Request):
    """
    Authenticated endpoint. It dispatches the Modal worker only.
    It does not execute AI inference inside the lightweight endpoint.
    """

    expected_token = os.environ.get(
        WORKER_TOKEN_ENV,
        "",
    )

    authorization = request.headers.get(
        "authorization",
        "",
    )

    supplied_token = authorization.removeprefix(
        "Bearer "
    ).strip()

    if (
        not expected_token
        or not supplied_token
        or not hmac.compare_digest(
            supplied_token,
            expected_token,
        )
    ):
        logger.warning(
            "Rejected unauthorized worker dispatch request."
        )

        return JSONResponse(
            status_code=401,
            content={
                "success": False,
                "dispatched": False,
                "message": "Unauthorized",
            },
        )

    try:
        process_one_job.spawn()

        logger.info(
            "%s inference worker dispatched successfully.",
            WORKER_PROVIDER,
        )

        return {
            "success": True,
            "dispatched": True,
            "provider": WORKER_PROVIDER,
            "message": "Modal inference worker dispatched.",
        }

    except Exception:
        logger.exception(
            "Failed to dispatch %s inference worker.",
            WORKER_PROVIDER,
        )

        return JSONResponse(
            status_code=503,
            content={
                "success": False,
                "dispatched": False,
                "provider": WORKER_PROVIDER,
                "message": "Worker dispatch failed.",
            },
        )
