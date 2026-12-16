"""Persist the Attention U-Net foreground probability threshold.

Revision ID: 2f6a9c1d8b40
Revises: 1de0b2af8d0a
"""

from alembic import op
import sqlalchemy as sa


revision = "2f6a9c1d8b40"
down_revision = "1de0b2af8d0a"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "inference_jobs",
        sa.Column("attention_threshold", sa.Float(), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("inference_jobs", "attention_threshold")
