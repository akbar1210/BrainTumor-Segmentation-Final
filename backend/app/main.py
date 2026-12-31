import logging
import os
import threading
import time

from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import func, select

from app.api.router import api_router
from app.core.auth_security import hash_password
from app.core.config import settings
from app.db.session import SessionLocal
from app.middleware.request_size import RequestBodyLimitMiddleware
from app.middleware.security import security_middleware
from app.models.user import User
from app.services.monitoring_service import monitoring_service
from app.services.ai.model_manager import ai_model_manager


logger = logging.getLogger(__name__)


def bootstrap_initial_admin() -> None:
    if not settings.admin_bootstrap_enabled:
        logger.info("Initial Admin Bootstrap dinonaktifkan.")
        return

    email = settings.admin_initial_email.strip().lower()
    full_name = settings.admin_initial_full_name.strip()
    password = settings.admin_initial_password

    if not email:
        raise RuntimeError("ADMIN_INITIAL_EMAIL wajib diisi.")

    if len(full_name) < 2:
        raise RuntimeError(
            "ADMIN_INITIAL_FULL_NAME minimal 2 karakter."
        )

    if len(password) < 12:
        raise RuntimeError(
            "ADMIN_INITIAL_PASSWORD minimal 12 karakter."
        )

    db = SessionLocal()

    try:
        existing_admin = db.scalar(
            select(User).where(
                User.role == "admin",
                User.is_active.is_(True),
            )
        )

        if existing_admin:
            logger.info("Admin aktif sudah tersedia.")
            return

        existing_user = db.scalar(
            select(User).where(
                func.lower(User.email) == email
            )
        )

        if existing_user:
            logger.error(
                "Bootstrap Admin dibatalkan: email sudah digunakan."
            )
            return

        admin = User(
            email=email,
            full_name=full_name,
            password_hash=hash_password(password),
            role="admin",
            is_active=True,
        )

        db.add(admin)
        db.commit()

        logger.info("Initial Admin berhasil dibuat.")

    except Exception:
        db.rollback()
        logger.exception("Gagal membuat Initial Admin.")
        raise

    finally:
        db.close()


@asynccontextmanager
async def lifespan(app: FastAPI):
    """
    Application startup and shutdown lifecycle.
    """

    # ========================================================
    # INITIAL ADMIN
    # ========================================================

    bootstrap_initial_admin()

    # ========================================================
    # AI MODEL INITIALIZATION
    # Development: load models in API process.
    # Production: model loading should be handled by the
    # dedicated inference worker process.
    # ========================================================

    if settings.environment not in {"production", "testing"}:
        try:
            logger.info("Initializing AI models...")

            model_status = ai_model_manager.load_all()
            models = model_status.get("models", {})

            for model_name, model_info in models.items():
                if model_info.get("loaded"):
                    logger.info(
                        "AI model %s loaded successfully.",
                        model_name,
                    )
                else:
                    logger.error(
                        "AI model %s failed to load: %s",
                        model_name,
                        model_info.get("error"),
                    )

        except Exception:
            logger.exception(
                "AI model initialization failed."
            )

    # ========================================================
    # INFERENCE WORKER
    # ========================================================

    worker_module = None
    worker_thread = None

    default_worker_flag = (
        "false"
        if settings.environment == "production"
        else "true"
    )

    raw_worker_flag = os.getenv(
        "INFERENCE_WORKER_ENABLED",
        default_worker_flag,
    )

    worker_enabled = raw_worker_flag.strip().lower() in {
        "1",
        "true",
        "yes",
        "on",
    }

    # Production API is deployed on Vercel. The dedicated Freestyle VM
    # starts the worker directly through systemd, never as an API thread.
    if settings.environment in {"production", "testing"}:
        if worker_enabled and settings.environment == "production":
            logger.warning(
                "INFERENCE_WORKER_ENABLED=true ignored in production API; "
                "the worker must run only on the Freestyle VM."
            )
        worker_enabled = False

    if worker_enabled:
        try:
            from app.workers import inference_worker as worker_module

            worker_module.STOP_WORKER = False

            worker_thread = threading.Thread(
                target=worker_module.run_worker,
                name="brain-tumor-inference-worker",
                daemon=True,
            )

            worker_thread.start()

            logger.info(
                "Inference worker background thread started."
            )

        except Exception:
            logger.exception(
                "Inference worker gagal dijalankan saat startup."
            )

    else:
        logger.info(
            "Inference worker dinonaktifkan melalui konfigurasi."
        )

    # ========================================================
    # APPLICATION RUNNING
    # ========================================================

    try:
        yield

    finally:
        # ====================================================
        # WORKER SHUTDOWN
        # ====================================================

        if worker_module is not None and worker_thread is not None:
            worker_module.STOP_WORKER = True

            worker_thread.join(timeout=30)

            if worker_thread.is_alive():
                logger.warning(
                    "Inference worker belum berhenti setelah 30 detik."
                )
            else:
                logger.info(
                    "Inference worker stopped cleanly."
                )


# ============================================================
# FASTAPI APPLICATION
# ============================================================

is_production = settings.environment == "production"

app = FastAPI(
    title=settings.app_name,
    version=settings.app_version,
    description=(
        "Research platform for 2D brain MRI tumor segmentation."
    ),
    lifespan=lifespan,
    docs_url=None if is_production else "/docs",
    redoc_url=None if is_production else "/redoc",
    openapi_url=None if is_production else "/openapi.json",
)


# ============================================================
# REQUEST BODY LIMIT
# ============================================================

app.add_middleware(
    RequestBodyLimitMiddleware,
    max_body_bytes=settings.max_request_body_bytes,
)


# ============================================================
# SECURITY MIDDLEWARE
# ============================================================

app.middleware("http")(security_middleware)


# ============================================================
# SYSTEM MONITORING MIDDLEWARE
# ============================================================

@app.middleware("http")
async def monitoring_middleware(
    request: Request,
    call_next,
):
    started_at = time.perf_counter()

    method = request.method
    path = request.url.path

    try:
        response = await call_next(request)

        duration_ms = (
            time.perf_counter() - started_at
        ) * 1000

        monitoring_service.record_request(
            method=method,
            path=path,
            status_code=response.status_code,
            duration_ms=duration_ms,
        )

        return response

    except Exception:
        duration_ms = (
            time.perf_counter() - started_at
        ) * 1000

        monitoring_service.record_error(
            message="Unhandled application error",
            path=path,
            method=method,
            status_code=500,
        )

        logger.exception(
            "Unhandled application error: %s %s",
            method,
            path,
        )

        raise


# ============================================================
# CORS
# ============================================================

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=False,
    allow_methods=[
        "GET",
        "POST",
        "PUT",
        "PATCH",
        "DELETE",
        "OPTIONS",
    ],
    allow_headers=[
        "Authorization",
        "Content-Type",
        "Accept",
    ],
    expose_headers=[
        "Content-Disposition",
    ],
    max_age=600,
)


# ============================================================
# API ROUTER
# ============================================================

app.include_router(api_router)


# ============================================================
# ROOT
# ============================================================

@app.get("/")
def root():
    return {
        "name": settings.app_name,
        "version": settings.app_version,
        "status": "running",
    }
