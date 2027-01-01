
from fastapi import APIRouter, Depends, HTTPException

from app.api.dependencies import get_current_user, require_admin
from app.core.config import settings
from app.models.user import User
from app.services.ai.model_manager import ai_model_manager


router = APIRouter(
    prefix="/ai/models",
    tags=["AI Models"],
)


def _empty_model_status(error: str) -> dict:
    return {
        "attention_unet": {
            "loaded": False,
            "error": error,
        },
        "yolo11_seg": {
            "loaded": False,
            "error": error,
        },
    }


@router.get("/status")
def get_model_status(
    current_user: User = Depends(get_current_user),
):
    if settings.environment == "production":
        from app.services.ai.worker_status import read_worker_status

        worker_status = read_worker_status()
        worker_online = bool(worker_status.get("online"))

        if not worker_online:
            return {
                "device": "unknown",
                "source": "codespaces_worker",
                "ready": False,
                "models": _empty_model_status(
                    "Inference worker Codespaces offline atau belum mengirim status model."
                ),
                "scope": "worker_database",
                "execution_mode": "dedicated_worker",
                "worker_online": False,
            }

        model_status = worker_status.get("models") or {}

        # Pastikan bentuk respons selalu sesuai dengan frontend.
        models = model_status.get("models") or {}

        if not models:
            models = _empty_model_status(
                "Worker online, tetapi status model belum tersedia."
            )

        attention_loaded = bool(
            models.get("attention_unet", {}).get("loaded", False)
        )
        yolo_loaded = bool(
            models.get("yolo11_seg", {}).get("loaded", False)
        )

        return {
            "device": model_status.get("device", "unknown"),
            "source": model_status.get(
                "source",
                "codespaces_worker",
            ),
            "ready": attention_loaded and yolo_loaded,
            "models": models,
            "scope": "worker_database",
            "execution_mode": "dedicated_worker",
            "worker_online": True,
        }

    # Development: status dibaca dari proses API lokal.
    status_data = ai_model_manager.get_status()
    status_data["scope"] = "api_process"
    status_data["execution_mode"] = "in_process"

    return status_data


@router.post("/load")
def load_models(
    admin: User = Depends(require_admin),
):
    if settings.environment == "production":
        raise HTTPException(
            status_code=503,
            detail=(
                "Model tidak boleh dimuat ke proses API production. "
                "Jalankan dedicated AI worker."
            ),
        )

    try:
        return ai_model_manager.load_all()

    except Exception as error:
        raise HTTPException(
            status_code=503,
            detail=f"Gagal memuat model AI: {error}",
        ) from error


@router.get("/attention-unet/metadata")
def attention_metadata(
    current_user: User = Depends(get_current_user),
):
    try:
        return ai_model_manager.get_attention_metadata()

    except Exception as error:
        raise HTTPException(
            status_code=503,
            detail=str(error),
        ) from error


@router.get("/yolo11/metadata")
def yolo_metadata(
    current_user: User = Depends(get_current_user),
):
    try:
        return ai_model_manager.get_yolo_metadata()

    except Exception as error:
        raise HTTPException(
            status_code=503,
            detail=str(error),
        ) from error
