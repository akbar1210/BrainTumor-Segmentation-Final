import logging
import time
from datetime import datetime, timezone
from typing import Any

import psutil

from fastapi import APIRouter, Depends, Query
from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

from app.api.dependencies import require_admin
from app.db.session import get_db
from app.models.user import User
from app.models.inference_job import InferenceJob
from app.services.ai.model_manager import ai_model_manager
from app.services.monitoring_service import monitoring_service


logger = logging.getLogger(__name__)

router = APIRouter(
    prefix="/monitoring",
    tags=["System Monitoring"],
)


def get_database_status(db: Session) -> dict[str, Any]:
    started_at = time.perf_counter()

    try:
        db.execute(text("SELECT 1"))

        latency_ms = (
            time.perf_counter() - started_at
        ) * 1000

        return {
            "status": "online",
            "latency_ms": round(latency_ms, 2),
            "error": None,
        }

    except Exception as error:
        logger.exception(
            "Monitoring gagal memeriksa database."
        )

        return {
            "status": "offline",
            "latency_ms": None,
            "error": str(error),
        }


def get_system_metrics() -> dict[str, Any]:
    try:
        process = psutil.Process()

        virtual_memory = psutil.virtual_memory()
        process_memory = process.memory_info()

        return {
            "cpu_percent": psutil.cpu_percent(
                interval=0.1
            ),
            "memory_percent": virtual_memory.percent,
            "memory_used_mb": round(
                virtual_memory.used / (1024 * 1024),
                2,
            ),
            "memory_total_mb": round(
                virtual_memory.total / (1024 * 1024),
                2,
            ),
            "process_memory_mb": round(
                process_memory.rss / (1024 * 1024),
                2,
            ),
            "process_cpu_percent": process.cpu_percent(
                interval=None
            ),
            "status": "available",
        }

    except Exception as error:
        logger.exception(
            "Gagal mengambil system metrics."
        )

        return {
            "cpu_percent": None,
            "memory_percent": None,
            "memory_used_mb": None,
            "memory_total_mb": None,
            "process_memory_mb": None,
            "process_cpu_percent": None,
            "status": "unavailable",
            "error": str(error),
        }


def get_ai_model_status() -> dict[str, Any]:
    try:
        model_status = ai_model_manager.get_status()

        models = model_status.get("models", {})

        attention_unet = models.get(
            "attention_unet",
            {},
        )

        yolo11_seg = models.get(
            "yolo11_seg",
            {},
        )

        return {
            "device": model_status.get(
                "device",
                "unknown",
            ),
            "attention_unet": {
                "loaded": bool(
                    attention_unet.get("loaded", False)
                ),
                "path": attention_unet.get("path"),
                "error": attention_unet.get("error"),
            },
            "yolo11_seg": {
                "loaded": bool(
                    yolo11_seg.get("loaded", False)
                ),
                "path": yolo11_seg.get("path"),
                "error": yolo11_seg.get("error"),
            },
        }

    except Exception as error:
        logger.exception(
            "Gagal mengambil status model AI."
        )

        return {
            "device": "unknown",
            "attention_unet": {
                "loaded": False,
                "path": None,
                "error": str(error),
            },
            "yolo11_seg": {
                "loaded": False,
                "path": None,
                "error": str(error),
            },
        }


def get_inference_queue_status(db: Session) -> dict[str, Any]:
    """Return persisted queue counters; this does not claim worker liveness."""
    try:
        status_counts = (
            select(
                InferenceJob.status,
                func.count(InferenceJob.id),
            )
            .group_by(InferenceJob.status)
        )

        counts = {
            row[0]: int(row[1])
            for row in db.execute(status_counts).all()
        }

        oldest_queued_at = db.scalar(
            select(func.min(InferenceJob.created_at)).where(
                InferenceJob.status == "queued"
            )
        )

        oldest_seconds = None
        if oldest_queued_at is not None:
            now = datetime.now(timezone.utc)
            if oldest_queued_at.tzinfo is None:
                oldest_queued_at = oldest_queued_at.replace(
                    tzinfo=timezone.utc
                )
            delta_seconds = (
                now - oldest_queued_at
            ).total_seconds()
            oldest_seconds = max(0, int(delta_seconds))

        return {
            "status": "available",
            "queued": counts.get("queued", 0),
            "running": counts.get("running", 0),
            "completed": counts.get("completed", 0),
            "failed": counts.get("failed", 0),
            "cancelled": counts.get("cancelled", 0),
            "oldest_queued_seconds": oldest_seconds,
            "worker_liveness": "not_exposed",
            "error": None,
        }
    except Exception as error:
        logger.exception(
            "Monitoring gagal membaca inference queue."
        )
        return {
            "status": "unavailable",
            "queued": None,
            "running": None,
            "completed": None,
            "failed": None,
            "cancelled": None,
            "oldest_queued_seconds": None,
            "worker_liveness": "not_exposed",
            "error": str(error),
        }


@router.get("/overview")
def get_monitoring_overview(
    db: Session = Depends(get_db),
    admin: User = Depends(require_admin),
):
    """
    Mengambil ringkasan monitoring sistem.

    Hanya dapat diakses oleh Admin.
    """

    database = get_database_status(db)
    models = get_ai_model_status()
    system = get_system_metrics()
    requests = monitoring_service.get_metrics()
    inference_queue = get_inference_queue_status(db)

    backend_status = "online"

    if database["status"] != "online":
        backend_status = "degraded"

    return {
        "generated_at": datetime.now(
            timezone.utc
        ).isoformat(),

        "backend": {
            "status": backend_status,
            "application": "BrainTumor-Segmentation",
        },

        "database": database,

        "models": models,

        "system": system,

        "requests": requests,
        "inference_queue": inference_queue,
    }


@router.get("/errors")
def get_monitoring_errors(
    limit: int = Query(
        default=20,
        ge=1,
        le=100,
    ),
    admin: User = Depends(require_admin),
):
    """
    Mengambil riwayat error aplikasi.

    Maksimal 100 error terakhir.
    Hanya dapat diakses oleh Admin.
    """

    errors = monitoring_service.get_errors(
        limit=limit
    )

    return {
        "items": errors,
        "total": len(errors),
    }
