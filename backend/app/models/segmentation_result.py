
from datetime import datetime
from uuid import UUID, uuid4

from sqlalchemy import (
    DateTime,
    Float,
    ForeignKey,
    Integer,
    JSON,
    String,
    Text,
    func,
)
from sqlalchemy.dialects.postgresql import UUID as PGUUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class SegmentationResult(Base):
    __tablename__ = "segmentation_results"

    id: Mapped[UUID] = mapped_column(
        PGUUID(as_uuid=True),
        primary_key=True,
        default=uuid4,
    )

    image_id: Mapped[UUID] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("mri_images.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )

    created_by_id: Mapped[UUID | None] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )

    model_name: Mapped[str] = mapped_column(
        String(50),
        nullable=False,
    )

    # prediction, manual, edited
    result_type: Mapped[str] = mapped_column(
        String(20),
        default="prediction",
        nullable=False,
    )

    # Lokasi mask PNG di storage.
    mask_path: Mapped[str] = mapped_column(
        Text,
        nullable=False,
    )

    # Statistik kelas hasil segmentasi.
    class_statistics: Mapped[dict | None] = mapped_column(
        JSON,
        nullable=True,
    )

    # Metadata tambahan, misalnya ukuran gambar dan class mapping.
    parameters: Mapped[dict | None] = mapped_column(
        JSON,
        nullable=True,
    )

    inference_time_ms: Mapped[float | None] = mapped_column(
        Float,
        nullable=True,
    )

    confidence: Mapped[float | None] = mapped_column(
        Float,
        nullable=True,
    )

    version: Mapped[int] = mapped_column(
        Integer,
        default=1,
        nullable=False,
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )

    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )
