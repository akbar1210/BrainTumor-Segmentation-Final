
from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


ReviewStatus = Literal[
    "pending",
    "approved",
    "rejected",
]


class QualityReviewAction(BaseModel):
    status: Literal[
        "approved",
        "rejected",
    ]

    notes: str | None = Field(
        default=None,
        max_length=5000,
    )


class QualityReviewEventResponse(BaseModel):
    model_config = ConfigDict(
        from_attributes=True,
    )

    id: UUID
    actor_id: UUID | None
    previous_status: str | None
    new_status: str
    segmentation_version: int
    notes: str | None
    created_at: datetime


class QualityReviewQueueItem(BaseModel):
    model_config = ConfigDict(
        from_attributes=True,
    )

    result_id: UUID
    image_id: UUID

    patient_code: str
    subject_label: str

    original_filename: str

    model_name: str
    result_type: str

    version: int

    width: int
    height: int

    status: ReviewStatus

    reviewer_id: UUID | None
    reviewer_notes: str | None
    reviewed_at: datetime | None

    created_at: datetime
    updated_at: datetime


class QualityReviewDetail(QualityReviewQueueItem):
    model_config = ConfigDict(
        from_attributes=True,
    )

    events: list[QualityReviewEventResponse] = Field(
        default_factory=list,
    )


class QualityReviewSummary(BaseModel):
    total: int
    pending: int
    approved: int
    rejected: int
