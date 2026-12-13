
from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict


ReportFormat = Literal["pdf", "csv"]


class ReportExportResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    evaluation_result_id: UUID
    created_by_id: UUID | None
    file_format: ReportFormat
    file_name: str
    created_at: datetime
