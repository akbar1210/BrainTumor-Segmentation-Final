import uuid
from datetime import datetime

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    JSON,
    String,
    Text,
    func,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class InferenceJob(Base):
    __tablename__ = "inference_jobs"

    __table_args__ = (
        CheckConstraint(
            "status IN "
            "('queued', 'running', 'completed', 'failed', 'cancelled')",
            name="ck_inference_jobs_status",
        ),
        CheckConstraint(
            "progress >= 0 AND progress <= 100",
            name="ck_inference_jobs_progress",
        ),
        CheckConstraint(
            "attempt_count >= 0",
            name="ck_inference_jobs_attempt_count",
        ),
        CheckConstraint(
            "provider IN ('freestyle', 'codespaces')",
            name="ck_inference_jobs_provider",
        ),
        Index(
            "ix_inference_jobs_status_created_at",
            "status",
            "created_at",
        ),
        Index(
            "ix_inference_jobs_status_lease_expires_at",
            "status",
            "lease_expires_at",
        ),
        Index(
            "ix_inference_jobs_worker_id",
            "worker_id",
        ),
        Index(
            "ix_inference_jobs_provider_status_created_at",
            "provider",
            "status",
            "created_at",
        ),
    )

    # Primary key
    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
    )

    # MRI image reference
    image_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("mri_images.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )

    # User who created the job
    created_by_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )

    # Requested AI model
    requested_model: Mapped[str] = mapped_column(
        String(30),
        nullable=False,
    )

    confidence: Mapped[float | None] = mapped_column(
        Float,
        nullable=True,
    )

    attention_threshold: Mapped[float | None] = mapped_column(
        Float,
        nullable=True,
    )

    # Dataset provenance
    dataset_version_image_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey(
            "dataset_version_images.id",
            ondelete="SET NULL",
        ),
        nullable=True,
        index=True,
    )

    # Assigned inference provider
    provider: Mapped[str] = mapped_column(
        String(20),
        default="codespaces",
        server_default="codespaces",
        nullable=False,
    )

    # Job status
    status: Mapped[str] = mapped_column(
        String(20),
        default="queued",
        nullable=False,
        index=True,
    )

    progress: Mapped[int] = mapped_column(
        Integer,
        default=0,
        nullable=False,
    )

    stage: Mapped[str] = mapped_column(
        String(100),
        default="Waiting for worker",
        nullable=False,
    )

    # Inference results
    result_ids: Mapped[list[str] | None] = mapped_column(
        JSON,
        nullable=True,
    )

    error_message: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
    )

    # Worker ownership
    worker_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey(
            "worker_instances.id",
            ondelete="SET NULL",
        ),
        nullable=True,
    )

    # Job lease expiration
    lease_expires_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )

    # Number of claim attempts
    attempt_count: Mapped[int] = mapped_column(
        Integer,
        default=0,
        server_default="0",
        nullable=False,
    )

    # Execution timestamps
    started_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )

    completed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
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
