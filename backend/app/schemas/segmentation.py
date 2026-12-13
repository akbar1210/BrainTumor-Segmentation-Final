
from datetime import datetime
from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


ModelName = Literal[
    "attention_unet",
    "yolo11_seg",
    "manual",
    "combined",
]

ResultType = Literal[
    "prediction",
    "manual",
    "edited",
]


class SegmentationCreate(BaseModel):
    image_id: UUID

    # Snapshot dataset asal MRI (opsional).
    dataset_version_image_id: UUID | None = None

    model_name: ModelName
    result_type: ResultType = "prediction"

    mask_png_base64: str = Field(
        min_length=1,
        max_length=20_000_000,
    )

    class_statistics: dict[str, Any] | None = None
    parameters: dict[str, Any] | None = None

    inference_time_ms: float | None = Field(
        default=None,
        ge=0,
    )

    confidence: float | None = Field(
        default=None,
        ge=0,
        le=1,
    )


class SegmentationUpdate(BaseModel):
    mask_png_base64: str = Field(
        min_length=1,
        max_length=20_000_000,
    )

    class_statistics: dict[str, Any] | None = None
    parameters: dict[str, Any] | None = None


class SegmentationResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    image_id: UUID
    created_by_id: UUID | None

    model_name: str
    result_type: str

    class_statistics: dict[str, Any] | None
    parameters: dict[str, Any] | None

    inference_time_ms: float | None
    confidence: float | None

    version: int

    created_at: datetime
    updated_at: datetime


class SegmentationDetailResponse(SegmentationResponse):
    mask_png_base64: str
