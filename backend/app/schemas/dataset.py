
from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class DatasetCreate(BaseModel):
    name: str = Field(min_length=2, max_length=150)

    description: str | None = Field(
        default=None,
        max_length=5000,
    )

    image_ids: list[UUID] = Field(
        min_length=1,
        max_length=500,
    )


class DatasetVersionCreate(BaseModel):
    changelog: str | None = Field(
        default=None,
        max_length=5000,
    )

    image_ids: list[UUID] = Field(
        min_length=1,
        max_length=500,
    )


class DatasetImageResponse(BaseModel):
    id: UUID
    image_id: UUID
    sha256: str
    original_filename: str
    file_size: int
    width: int
    height: int
    position: int
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class DatasetVersionResponse(BaseModel):
    id: UUID
    dataset_id: UUID
    version_number: int
    changelog: str | None
    created_by_id: UUID | None
    created_at: datetime

    images: list[DatasetImageResponse] = Field(
        default_factory=list,
    )

    model_config = ConfigDict(from_attributes=True)


class DatasetResponse(BaseModel):
    id: UUID
    owner_id: UUID | None
    name: str
    description: str | None
    created_at: datetime
    updated_at: datetime

    versions: list[DatasetVersionResponse] = Field(
        default_factory=list,
    )

    model_config = ConfigDict(from_attributes=True)


class DatasetListItem(BaseModel):
    id: UUID
    owner_id: UUID | None
    name: str
    description: str | None
    latest_version_number: int
    image_count: int
    created_at: datetime


class DatasetIntegritySummary(BaseModel):
    total: int = 0
    matched: int = 0
    mismatched: int = 0
    missing: int = 0
    unverifiable: int = 0


class DatasetIntegrityItem(BaseModel):
    image_id: UUID
    original_filename: str
    position: int | None = None

    stored_checksum: str | None = None
    actual_checksum: str | None = None

    status: Literal[
        "matched",
        "mismatched",
        "missing",
        "unverifiable",
    ]

    message: str | None = None


class DatasetIntegrityResponse(BaseModel):
    dataset_id: UUID
    version_id: UUID
    version_number: int
    verified_at: datetime

    integrity_ok: bool

    summary: DatasetIntegritySummary

    files: list[DatasetIntegrityItem] = Field(
        default_factory=list,
    )


class DatasetProvenanceOption(BaseModel):
    """Pilihan snapshot dataset yang memuat satu MRI."""

    id: UUID
    dataset_id: UUID
    dataset_name: str

    dataset_version_id: UUID
    version_number: int

    image_id: UUID
    sha256: str
    original_filename: str
