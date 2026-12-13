
from fastapi import APIRouter, Depends, HTTPException

from app.api.dependencies import get_current_user, require_admin
from app.core.config import settings
from app.models.user import User
from app.services.ai.model_manager import ai_model_manager


router = APIRouter(
    prefix="/ai/models",
    tags=["AI Models"],
)


@router.get("/status")
def get_model_status(
    current_user: User = Depends(get_current_user),
):
    status_data = ai_model_manager.get_status()
    status_data["scope"] = "api_process"
    status_data["execution_mode"] = (
        "dedicated_worker"
        if settings.environment == "production"
        else "in_process"
    )
    if settings.environment == "production":
        status_data["note"] = (
            "Model runtime berada pada dedicated AI worker. "
            "Status ini hanya melaporkan proses API."
        )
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
