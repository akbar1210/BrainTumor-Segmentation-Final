
from datetime import datetime
from uuid import UUID, uuid4

from sqlalchemy import (
    DateTime,
    ForeignKey,
    Integer,
    JSON,
    func,
)
from sqlalchemy.dialects.postgresql import UUID as PGUUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class EvaluationResult(Base):
    __tablename__ = "evaluation_results"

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

    # Referensi anotasi ground truth.
    # Nullable agar riwayat evaluasi tetap ada jika anotasi dihapus.
    ground_truth_result_id: Mapped[UUID | None] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey(
            "segmentation_results.id",
            ondelete="SET NULL",
        ),
        nullable=True,
        index=True,
    )

    # Versi ground truth saat evaluasi dilakukan.
    ground_truth_version: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
    )

    # Snapshot lengkap hasil evaluasi.
    # Berisi metrik, confusion matrix, identitas model,
    # ID/version prediksi, dan waktu inference.
    evaluation_data: Mapped[dict] = mapped_column(
        JSON,
        nullable=False,
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )
