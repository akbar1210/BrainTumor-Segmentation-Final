
from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict


class MRIImageResponse(BaseModel):
    id: UUID
    patient_id: UUID
    original_filename: str
    mime_type: str
    file_size: int
    width: int
    height: int
    slice_number: int
    sha256: str | None = None

    image_type: str = "original"
    source_image_id: UUID | None = None
    preprocessing_profile: str | None = None
    preprocessing_metadata: dict | None = None

    created_by_id: UUID | None = None
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class MRIImageListResponse(BaseModel):
    items: list[MRIImageResponse]
    total: int
