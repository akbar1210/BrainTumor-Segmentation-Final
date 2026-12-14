
"""add segmentation inference idempotency

Revision ID: 1de0b2af8d0a
Revises: c88bf4b64c31
Create Date: 2026-12-14 12:56:47.612259
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


# Revision identifiers.
revision: str = "1de0b2af8d0a"
down_revision: Union[str, Sequence[str], None] = "c88bf4b64c31"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Add inference idempotency fields to segmentation results."""

    op.add_column(
        "segmentation_results",
        sa.Column(
            "inference_job_id",
            postgresql.UUID(as_uuid=True),
            nullable=True,
        ),
    )

    op.add_column(
        "segmentation_results",
        sa.Column(
            "model_key",
            sa.String(length=50),
            nullable=True,
        ),
    )

    op.create_foreign_key(
        "fk_segmentation_results_inference_job_id",
        "segmentation_results",
        "inference_jobs",
        ["inference_job_id"],
        ["id"],
        ondelete="SET NULL",
    )

    op.create_unique_constraint(
        "uq_segmentation_results_inference_job_model",
        "segmentation_results",
        ["inference_job_id", "model_key"],
    )


def downgrade() -> None:
    """Remove inference idempotency fields."""

    op.drop_constraint(
        "uq_segmentation_results_inference_job_model",
        "segmentation_results",
        type_="unique",
    )

    op.drop_constraint(
        "fk_segmentation_results_inference_job_id",
        "segmentation_results",
        type_="foreignkey",
    )

    op.drop_column(
        "segmentation_results",
        "model_key",
    )

    op.drop_column(
        "segmentation_results",
        "inference_job_id",
    )
