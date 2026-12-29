
from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


# ============================================================
# INFERENCE PROVIDER CONFIGURATION
# ============================================================

InferenceProvider = Literal["modal", "kaggle"]


# ============================================================
# INFERENCE MODEL CONFIGURATION
# ============================================================

RequestedModel = Literal[
    "attention_unet",
    "yolo11_seg",
    "both",
    "ensemble",
]


# ============================================================
# CREATE INFERENCE JOB
# ============================================================

class InferenceJobCreate(BaseModel):
    image_id: UUID

    requested_model: RequestedModel

    # Kaggle menjadi provider default.
    # Modal tetap tersedia sebagai fallback.
    provider: InferenceProvider = "kaggle"

    confidence: float = Field(
        default=0.25,
        ge=0.01,
        le=1.0,
    )

    attention_threshold: float | None = Field(
        default=None,
        ge=0.01,
        le=1.0,
    )

    dataset_version_image_id: UUID | None = None


# ============================================================
# INFERENCE JOB RESPONSE
# ============================================================

class InferenceJobResponse(BaseModel):
    model_config = ConfigDict(
        from_attributes=True,
    )

    id: UUID
    image_id: UUID
    created_by_id: UUID | None

    requested_model: str
    provider: InferenceProvider

    confidence: float | None
    attention_threshold: float | None = None
    dataset_version_image_id: UUID | None = None

    status: str
    progress: int
    stage: str

    result_ids: list[str] | None
    error_message: str | None

    started_at: datetime | None
    completed_at: datetime | None
    created_at: datetime
    updated_at: datetime
