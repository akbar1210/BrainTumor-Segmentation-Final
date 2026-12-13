import json
import os
import tempfile
from datetime import datetime, timezone

from app.core.config import settings


STATUS_PATH = settings.storage_path.parent / "inference_worker_status.json"


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def write_worker_status(
    *,
    state: str,
    job_id: str | None = None,
    error: str | None = None,
    models: dict | None = None,
) -> None:
    """Atomically write worker heartbeat to the shared local filesystem."""
    STATUS_PATH.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "pid": os.getpid(),
        "state": state,
        "job_id": job_id,
        "error": error,
        "models": models or {},
        "updated_at": _utc_now(),
    }
    fd, temporary_path = tempfile.mkstemp(
        prefix="worker-status-",
        suffix=".tmp",
        dir=str(STATUS_PATH.parent),
    )
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as stream:
            json.dump(payload, stream)
        os.replace(temporary_path, STATUS_PATH)
    finally:
        if os.path.exists(temporary_path):
            os.unlink(temporary_path)


def read_worker_status(stale_after_seconds: int = 20) -> dict:
    """Return online/offline status; stale heartbeat is never called online."""
    if not STATUS_PATH.is_file():
        return {
            "online": False,
            "state": "offline",
            "job_id": None,
            "pid": None,
            "updated_at": None,
            "message": "Inference worker belum mengirim heartbeat.",
        }

    try:
        with STATUS_PATH.open("r", encoding="utf-8") as stream:
            payload = json.load(stream)
        timestamp = datetime.fromisoformat(
            str(payload["updated_at"]).replace("Z", "+00:00")
        )
        age = (
            datetime.now(timezone.utc) - timestamp.astimezone(timezone.utc)
        ).total_seconds()
        pid = int(payload["pid"])
        process_alive = _is_process_alive(pid)
        online = age <= stale_after_seconds and process_alive
        return {
            "online": online,
            "state": payload.get("state", "unknown") if online else "offline",
            "job_id": payload.get("job_id") if online else None,
            "pid": pid if online else None,
            "updated_at": payload.get("updated_at"),
            "heartbeat_age_seconds": max(0, round(age, 2)),
            "error": payload.get("error"),
            "models": payload.get("models", {}),
            "message": (
                "Inference worker aktif."
                if online
                else "Heartbeat worker kedaluwarsa."
            ),
        }
    except Exception as error:
        return {
            "online": False,
            "state": "unknown",
            "job_id": None,
            "pid": None,
            "updated_at": None,
            "message": f"Status worker tidak dapat dibaca: {error}",
        }


def _is_process_alive(pid: int) -> bool:
    try:
        os.kill(pid, 0)
        return True
    except OSError:
        return False
