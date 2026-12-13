
from datetime import datetime
from uuid import UUID, uuid4

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import UUID as PGUUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


VALID_REVIEW_STATUSES = (
    "pending",
    "approved",
    "rejected",
)


class SegmentationReview(Base):
    __tablename__ = "segmentation_reviews"

    __table_args__ = (
        UniqueConstraint(
            "segmentation_result_id",
            name="uq_segmentation_review_result",
        ),
        CheckConstraint(
            "status IN ('pending', 'approved', 'rejected')",
            name="ck_segmentation_reviews_status",
        ),
        CheckConstraint(
            "reviewed_version IS NULL OR reviewed_version > 0",
            name="ck_segmentation_reviews_reviewed_version",
        ),
    )

    id: Mapped[UUID] = mapped_column(
        PGUUID(as_uuid=True),
        primary_key=True,
        default=uuid4,
    )

    segmentation_result_id: Mapped[UUID] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey(
            "segmentation_results.id",
            ondelete="CASCADE",
        ),
        nullable=False,
    )

    # pending, approved, rejected
    status: Mapped[str] = mapped_column(
        String(20),
        nullable=False,
        default="pending",
        server_default="pending",
    )

    # Versi mask yang sudah diperiksa reviewer.
    # Jika versi hasil segmentasi berubah,
    # status efektif kembali menjadi pending.
    reviewed_version: Mapped[int | None] = mapped_column(
        Integer,
        nullable=True,
    )

    reviewer_id: Mapped[UUID | None] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey(
            "users.id",
            ondelete="SET NULL",
        ),
        nullable=True,
        index=True,
    )

    reviewer_notes: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
    )

    reviewed_at: Mapped[datetime | None] = mapped_column(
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


class SegmentationReviewEvent(Base):
    __tablename__ = "segmentation_review_events"

    __table_args__ = (
        CheckConstraint(
            """
            previous_status IS NULL OR
            previous_status IN ('pending', 'approved', 'rejected')
            """,
            name="ck_segmentation_review_events_previous_status",
        ),
        CheckConstraint(
            "new_status IN ('pending', 'approved', 'rejected')",
            name="ck_segmentation_review_events_new_status",
        ),
        CheckConstraint(
            "segmentation_version > 0",
            name="ck_segmentation_review_events_version",
        ),
    )

    id: Mapped[UUID] = mapped_column(
        PGUUID(as_uuid=True),
        primary_key=True,
        default=uuid4,
    )

    review_id: Mapped[UUID] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey(
            "segmentation_reviews.id",
            ondelete="CASCADE",
        ),
        nullable=False,
        index=True,
    )

    actor_id: Mapped[UUID | None] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey(
            "users.id",
            ondelete="SET NULL",
        ),
        nullable=True,
        index=True,
    )

    previous_status: Mapped[str | None] = mapped_column(
        String(20),
        nullable=True,
    )

    new_status: Mapped[str] = mapped_column(
        String(20),
        nullable=False,
    )

    segmentation_version: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
    )

    notes: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )
