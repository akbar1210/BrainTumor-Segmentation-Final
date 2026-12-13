
from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
)


ModelName = Literal[
    "attention_unet",
    "yolo11_seg",
    "manual",
    "combined",
]

ExperimentStatus = Literal[
    "draft",
    "running",
    "completed",
    "archived",
]


class ExperimentCreate(BaseModel):
    name: str = Field(
        min_length=2,
        max_length=160,
    )

    description: str | None = Field(
        default=None,
        max_length=5000,
    )

    objective: str | None = Field(
        default=None,
        max_length=5000,
    )

    status: ExperimentStatus = "draft"

    model_name: ModelName

    model_version: str | None = Field(
        default=None,
        max_length=120,
    )

    model_registry_id: UUID | None = None

    dataset_version_id: UUID | None = None

    model_parameters: dict = Field(
        default_factory=dict,
        alias="model_config",
    )

    preprocessing_config: dict = Field(
        default_factory=dict,
    )

    inference_config: dict = Field(
        default_factory=dict,
    )

    random_seed: int | None = Field(
        default=None,
        ge=0,
        le=2147483647,
    )

    notes: str | None = Field(
        default=None,
        max_length=10000,
    )

    model_config = ConfigDict(
        populate_by_name=True,
    )


class ExperimentUpdate(BaseModel):
    name: str | None = Field(
        default=None,
        min_length=2,
        max_length=160,
    )

    description: str | None = Field(
        default=None,
        max_length=5000,
    )

    objective: str | None = Field(
        default=None,
        max_length=5000,
    )

    status: ExperimentStatus | None = None

    model_name: ModelName | None = None

    model_version: str | None = Field(
        default=None,
        max_length=120,
    )

    model_registry_id: UUID | None = None

    dataset_version_id: UUID | None = None

    model_parameters: dict | None = Field(
        default=None,
        alias="model_config",
    )

    preprocessing_config: dict | None = None

    inference_config: dict | None = None

    random_seed: int | None = Field(
        default=None,
        ge=0,
        le=2147483647,
    )

    notes: str | None = Field(
        default=None,
        max_length=10000,
    )

    model_config = ConfigDict(
        populate_by_name=True,
    )


class ExperimentRunCreate(BaseModel):
    segmentation_result_id: UUID

    evaluation_result_id: UUID | None = None

    notes: str | None = Field(
        default=None,
        max_length=5000,
    )


class ExperimentRunResponse(BaseModel):
    id: UUID
    experiment_id: UUID
    image_id: UUID | None
    segmentation_result_id: UUID | None
    evaluation_result_id: UUID | None
    status: str
    parameters_snapshot: dict
    metrics_snapshot: dict
    inference_time_ms: float | None
    notes: str | None
    created_by_id: UUID | None
    created_at: datetime

    model_config = ConfigDict(
        from_attributes=True,
    )


class ExperimentResponse(BaseModel):
    id: UUID
    name: str
    description: str | None
    objective: str | None
    status: str
    model_name: str
    model_version: str | None
    model_registry_id: UUID | None
    dataset_version_id: UUID | None

    model_parameters: dict = Field(
        validation_alias="model_config",
        serialization_alias="model_config",
    )

    preprocessing_config: dict
    inference_config: dict
    random_seed: int | None
    notes: str | None
    created_by_id: UUID | None
    created_at: datetime
    updated_at: datetime

    runs: list[ExperimentRunResponse] = Field(
        default_factory=list,
    )

    model_config = ConfigDict(
        from_attributes=True,
        populate_by_name=True,
    )
