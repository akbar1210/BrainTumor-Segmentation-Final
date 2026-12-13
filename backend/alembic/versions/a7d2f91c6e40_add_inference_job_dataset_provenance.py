"""Add optional dataset snapshot provenance to inference jobs.

Revision ID: a7d2f91c6e40
Revises: f31c8a72d940
"""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "a7d2f91c6e40"
down_revision = "f31c8a72d940"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "inference_jobs",
        sa.Column(
            "dataset_version_image_id",
            postgresql.UUID(as_uuid=True),
            nullable=True,
        ),
    )
    op.create_foreign_key(
        "fk_inference_jobs_dataset_version_image_id",
        "inference_jobs",
        "dataset_version_images",
        ["dataset_version_image_id"],
        ["id"],
        ondelete="SET NULL",
    )
    op.create_index(
        "ix_inference_jobs_dataset_version_image_id",
        "inference_jobs",
        ["dataset_version_image_id"],
    )


def downgrade() -> None:
    op.drop_index(
        "ix_inference_jobs_dataset_version_image_id",
        table_name="inference_jobs",
    )
    op.drop_constraint(
        "fk_inference_jobs_dataset_version_image_id",
        "inference_jobs",
        type_="foreignkey",
    )
    op.drop_column("inference_jobs", "dataset_version_image_id")
