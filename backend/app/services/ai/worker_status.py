import os
import socket
from datetime import datetime, timezone
from uuid import UUID

from sqlalchemy import select

from app.db.session import SessionLocal
from app.models.worker_instance import WorkerInstance


DEFAULT_STALE_AFTER_SECONDS = 20
SUPPORTED_PROVIDERS = {"modal", "kaggle"}


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


def _parse_uuid(value: str | UUID | None) -> UUID | None:
    if value is None:
        return None

    if isinstance(value, UUID):
        return value

    try:
        return UUID(str(value))
    except (ValueError, TypeError, AttributeError):
        return None


def _validate_provider(provider: str) -> str:
    normalized = str(provider).strip().lower()

    if normalized not in SUPPORTED_PROVIDERS:
        raise ValueError(
            f"Unsupported worker provider: {provider!r}"
        )

    return normalized


def write_worker_status(
    *,
    state: str,
    provider: str = "modal",
    job_id: str | UUID | None = None,
    error: str | None = None,
    models: dict | None = None,
    worker_id: UUID | None = None,
    worker_name: str = "inference-worker",
) -> None:
    """Persist provider-specific worker heartbeat."""

    if state not in {
        "starting",
        "idle",
        "running",
        "error",
        "stopped",
    }:
        raise ValueError(f"Invalid worker state: {state}")

    provider = _validate_provider(provider)

    if worker_id is None:
        raise ValueError(
            "worker_id is required for database heartbeat"
        )

    db = SessionLocal()

    try:
        now = _utc_now()
        worker = db.get(WorkerInstance, worker_id)

        if worker is None:
            worker = WorkerInstance(
                id=worker_id,
                provider=provider,
                worker_name=worker_name,
                hostname=socket.gethostname(),
                process_id=os.getpid(),
                status=state,
                active_job_id=_parse_uuid(job_id),
                last_heartbeat_at=now,
                started_at=now,
                error_message=error,
                model_status=models or {},
                stopped_at=now if state == "stopped" else None,
            )
            db.add(worker)

        else:
            worker.provider = provider
            worker.status = state
            worker.active_job_id = _parse_uuid(job_id)
            worker.last_heartbeat_at = now
            worker.error_message = error
            worker.model_status = models or {}

            if state == "stopped":
                worker.stopped_at = now
            else:
                worker.stopped_at = None

        db.commit()

    except Exception:
        db.rollback()
        raise

    finally:
        db.close()


def read_worker_status(
    stale_after_seconds: int = DEFAULT_STALE_AFTER_SECONDS,
) -> dict:
    """Read globally visible worker status grouped by provider."""

    db = SessionLocal()

    try:
        workers = db.scalars(
            select(WorkerInstance).order_by(
                WorkerInstance.last_heartbeat_at.desc()
            )
        ).all()

        now = _utc_now()
        worker_data = []

        for worker in workers:
            heartbeat = worker.last_heartbeat_at

            if heartbeat.tzinfo is None:
                heartbeat = heartbeat.replace(
                    tzinfo=timezone.utc
                )

            age = max(
                0,
                (
                    now - heartbeat.astimezone(timezone.utc)
                ).total_seconds(),
            )

            online = (
                age <= stale_after_seconds
                and worker.status != "stopped"
            )

            worker_data.append({
                "worker_id": str(worker.id),
                "provider": worker.provider,
                "worker_name": worker.worker_name,
                "hostname": worker.hostname,
                "pid": worker.process_id,
                "online": online,
                "state": (
                    worker.status if online else "offline"
                ),
                "job_id": (
                    str(worker.active_job_id)
                    if online and worker.active_job_id
                    else None
                ),
                "updated_at": heartbeat.isoformat(),
                "heartbeat_age_seconds": round(age, 2),
                "stopped_at": (
                    worker.stopped_at.isoformat()
                    if worker.stopped_at
                    else None
                ),
                "error": worker.error_message,
                "models": worker.model_status or {},
            })

        active_workers = [
            worker
            for worker in worker_data
            if worker["online"]
        ]

        latest = active_workers[0] if active_workers else None

        modal_workers = [
            worker
            for worker in active_workers
            if worker["provider"] == "modal"
        ]

        kaggle_workers = [
            worker
            for worker in active_workers
            if worker["provider"] == "kaggle"
        ]

        return {
            "online": bool(active_workers),
            "state": latest["state"] if latest else "offline",
            "provider": (
                latest["provider"] if latest else None
            ),
            "job_id": latest["job_id"] if latest else None,
            "pid": latest["pid"] if latest else None,
            "updated_at": (
                latest["updated_at"] if latest else None
            ),
            "heartbeat_age_seconds": (
                latest["heartbeat_age_seconds"]
                if latest
                else None
            ),
            "error": latest["error"] if latest else None,
            "models": latest["models"] if latest else {},
            "workers": worker_data,
            "worker_count": len(active_workers),
            "providers": {
                "modal": {
                    "online": bool(modal_workers),
                    "worker_count": len(modal_workers),
                    "workers": modal_workers,
                },
                "kaggle": {
                    "online": bool(kaggle_workers),
                    "worker_count": len(kaggle_workers),
                    "workers": kaggle_workers,
                },
            },
            "message": (
                "Inference worker aktif."
                if active_workers
                else (
                    "Tidak ada inference worker mengirim "
                    "heartbeat aktif."
                )
            ),
        }

    except Exception as error:
        db.rollback()

        return {
            "online": False,
            "state": "unknown",
            "provider": None,
            "job_id": None,
            "pid": None,
            "updated_at": None,
            "workers": [],
            "worker_count": 0,
            "providers": {
                "modal": {
                    "online": False,
                    "worker_count": 0,
                    "workers": [],
                },
                "kaggle": {
                    "online": False,
                    "worker_count": 0,
                    "workers": [],
                },
            },
            "message": (
                f"Status worker tidak dapat dibaca: {error}"
            ),
        }

    finally:
        db.close()


# ============================================================
# IMPORTANT: MODAL APP CALL-SITE CHANGE
# ============================================================
#
# In backend/modal_app.py, find:
#
#     worker._heartbeat_loop(heartbeat_stop)
#
# Replace it with:
#
#     worker._heartbeat_loop(
#         heartbeat_stop,
#         provider=WORKER_PROVIDER,
#     )
#
# This call-site change is required because the heartbeat
# function now accepts and persists the provider explicitly.
