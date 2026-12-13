
from datetime import date

from pydantic import BaseModel, Field


class ClassAnalyticsSummary(BaseModel):
    class_id: int
    class_name: str
    evaluation_count: int

    avg_dice: float | None = None
    avg_iou: float | None = None
    avg_precision: float | None = None
    avg_recall: float | None = None

    avg_hausdorff_distance: float | None = None
    avg_hd95: float | None = None


class ModelAnalyticsSummary(BaseModel):
    evaluation_count: int
    image_count: int = 0

    avg_dice: float | None = None
    avg_iou: float | None = None
    avg_precision: float | None = None
    avg_recall: float | None = None

    avg_hausdorff_distance: float | None = None
    avg_hd95: float | None = None
    distance_unit: str = "pixels"

    avg_inference_time_ms: float | None = None
    min_inference_time_ms: float | None = None
    max_inference_time_ms: float | None = None
    inference_time_sample_count: int = 0

    classes: list[ClassAnalyticsSummary] = Field(
        default_factory=list
    )


class AnalyticsSummaryResponse(BaseModel):
    total_evaluations: int
    total_model_evaluations: int
    total_images_evaluated: int = 0

    start_date: date | None = None
    end_date: date | None = None

    models: dict[str, ModelAnalyticsSummary]
