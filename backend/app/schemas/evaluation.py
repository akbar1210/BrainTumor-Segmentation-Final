
from datetime import datetime
from typing import Any
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class EvaluationRequest(BaseModel):
    image_id: UUID
    ground_truth_result_id: UUID

    prediction_result_ids: list[UUID] = Field(
        min_length=1,
        max_length=2,
    )

    ground_truth_version: int | None = Field(
        default=None,
        ge=1,
    )

    prediction_versions: dict[UUID, int] = Field(
        default_factory=dict,
    )


class ClassEvaluationResponse(BaseModel):
    class_id: int
    class_name: str

    dice: float | None
    iou: float | None
    precision: float | None
    recall: float | None
    specificity: float | None

    true_positive: int
    false_positive: int
    false_negative: int
    true_negative: int

    ground_truth_pixels: int
    predicted_pixels: int


class EvaluationMetricsResponse(BaseModel):
    success: bool
    evaluation_type: str

    image: dict[str, int]
    class_mapping: dict[str, str]

    class_metrics: list[ClassEvaluationResponse]

    macro_average: dict[str, float | None]
    micro_average: dict[str, float | None]

    pixel_accuracy: float | None
    correct_pixels: int
    incorrect_pixels: int

    confusion_matrix: dict[str, Any]


class EvaluationResultResponse(BaseModel):
    success: bool
    image_id: UUID

    ground_truth: dict[str, Any]
    prediction: dict[str, Any]

    metrics: EvaluationMetricsResponse


class EvaluationRecordResponse(BaseModel):
    model_config = ConfigDict(
        from_attributes=True,
    )

    id: UUID
    image_id: UUID
    created_by_id: UUID | None

    ground_truth_result_id: UUID | None
    ground_truth_version: int

    evaluation_data: dict[str, Any]

    created_at: datetime
