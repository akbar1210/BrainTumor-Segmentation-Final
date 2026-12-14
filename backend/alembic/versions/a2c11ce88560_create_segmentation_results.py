"""create segmentation results

Revision ID: a2c11ce88560
Revises: 7fe87dd6ac39
Create Date: 2026-11-18 20:01:01.461122

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'a2c11ce88560'
down_revision: Union[str, Sequence[str], None] = '7fe87dd6ac39'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table(
        "segmentation_results",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("image_id", sa.UUID(), nullable=False),
        sa.Column("created_by_id", sa.UUID(), nullable=True),
        sa.Column("model_name", sa.String(length=50), nullable=False),
        sa.Column("result_type", sa.String(length=20), nullable=False),
        sa.Column("mask_path", sa.Text(), nullable=False),
        sa.Column("class_statistics", sa.JSON(), nullable=True),
        sa.Column("parameters", sa.JSON(), nullable=True),
        sa.Column("inference_time_ms", sa.Float(), nullable=True),
        sa.Column("confidence", sa.Float(), nullable=True),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["created_by_id"],
            ["users.id"],
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["image_id"],
            ["mri_images.id"],
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        op.f("ix_segmentation_results_created_by_id"),
        "segmentation_results",
        ["created_by_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_segmentation_results_image_id"),
        "segmentation_results",
        ["image_id"],
        unique=False,
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_index(
        op.f("ix_segmentation_results_image_id"),
        table_name="segmentation_results",
    )
    op.drop_index(
        op.f("ix_segmentation_results_created_by_id"),
        table_name="segmentation_results",
    )
    op.drop_table("segmentation_results")
