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

# This deployment is the primary Modal worker.
WORKER_PROVIDER = "modal"

app = modal.App(APP_NAME)


# =========================================================
# AI WORKER IMAGE
# Contains TensorFlow, PyTorch, Ultralytics and both models.
# =========================================================

worker_image = modal.Image.from_dockerfile(
    "Dockerfile.worker",
    context_dir="..",
)


# =========================================================
# LIGHTWEIGHT DISPATCH IMAGE
# Contains FastAPI only. Does not load AI models.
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
)
def process_one_job():
    """
    Process exactly one inference job assigned to Modal.

    Provider isolation:
    - claims only jobs with provider="modal"
    - processes only jobs with provider="modal"

    Uses the existing inference worker implementation:
    - claim_next_job(provider=...)
    - process_job(job_id, provider=...)
    - _heartbeat_loop()
    - write_status()
    """

    from app.workers import inference_worker as worker

    heartbeat_stop = threading.Event()
    heartbeat_thread = None
    job_id = None

    try:
        logger.info(
            "Starting %s inference worker.",
            WORKER_PROVIDER,
        )

        # -------------------------------------------------
        # RESET WORKER STATE
        # -------------------------------------------------

        worker.LOST_LEASE_EVENT.clear()
        worker.ACTIVE_JOB_ID = None

        # -------------------------------------------------
        # WRITE STARTING STATUS
        # -------------------------------------------------

        worker.write_status(
            state="starting",
            provider=WORKER_PROVIDER,
        )

        # -------------------------------------------------
        # CLAIM ONE MODAL JOB
        # -------------------------------------------------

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

        worker.ACTIVE_JOB_ID = str(job_id)

        # -------------------------------------------------
        # START LEASE HEARTBEAT
        # -------------------------------------------------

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

        # -------------------------------------------------
        # WRITE RUNNING STATUS
        # -------------------------------------------------

        worker.write_status(
            state="running",
            job_id=str(job_id),
            provider=WORKER_PROVIDER,
        )

        # -------------------------------------------------
        # PROCESS INFERENCE
        # -------------------------------------------------

        logger.info(
            "Processing %s inference job: %s",
            WORKER_PROVIDER,
            job_id,
        )

        worker.process_job(
            job_id,
            provider=WORKER_PROVIDER,
        )

        logger.info(
            "%s inference processing finished: %s",
            WORKER_PROVIDER,
            job_id,
        )

        return {
            "success": True,
            "processed": True,
            "provider": WORKER_PROVIDER,
            "job_id": str(job_id),
            "message": "Modal inference job processing finished.",
        }

    except Exception:
        logger.exception(
            "%s inference worker encountered an error.",
            WORKER_PROVIDER,
        )
        raise

    finally:
        # -------------------------------------------------
        # STOP HEARTBEAT
        # -------------------------------------------------

        heartbeat_stop.set()

        if heartbeat_thread is not None:
            heartbeat_thread.join(timeout=10)

        # -------------------------------------------------
        # RESET LOCAL WORKER STATE
        # -------------------------------------------------

        if worker is not None:
            worker.ACTIVE_JOB_ID = None
            worker.LOST_LEASE_EVENT.clear()

            # ---------------------------------------------
            # WRITE FINAL WORKER STATUS
            # ---------------------------------------------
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
    Authenticated HTTP endpoint.

    This endpoint only dispatches the Modal worker.
    AI inference runs in a separate Modal container.

    The worker claims only jobs whose provider is "modal".
    Kaggle jobs are not claimed by this endpoint.
    """

    # -----------------------------------------------------
    # VALIDATE WORKER TOKEN
    # -----------------------------------------------------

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

    # -----------------------------------------------------
    # DISPATCH ASYNCHRONOUS MODAL WORKER
    # -----------------------------------------------------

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
