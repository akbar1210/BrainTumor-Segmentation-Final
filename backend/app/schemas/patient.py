
import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


class PatientCreate(BaseModel):
    subject_label: str = Field(min_length=2, max_length=150)
    age: int | None = Field(default=None, ge=0, le=120)
    notes: str | None = Field(default=None, max_length=5000)


class PatientUpdate(BaseModel):
    subject_label: str | None = Field(
        default=None,
        min_length=2,
        max_length=150,
    )
    age: int | None = Field(default=None, ge=0, le=120)
    notes: str | None = Field(default=None, max_length=5000)


class PatientResponse(BaseModel):
    id: uuid.UUID
    patient_code: str
    subject_label: str
    age: int | None
    notes: str | None
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)
