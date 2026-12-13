
"""create evaluation results

Revision ID: e91b6c7d4a20
Revises: c4e8b2a91f60
Create Date: 2026-11-20
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "e91b6c7d4a20"

down_revision: Union[str, Sequence[str], None] = (
    "c4e8b2a91f60"
)

branch_labels: Union[str, Sequence[str], None] = None

depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "evaluation_results",

        sa.Column(
            "id",
            sa.UUID(),
            nullable=False,
        ),

        sa.Column(
            "image_id",
            sa.UUID(),
            nullable=False,
        ),

        sa.Column(
            "created_by_id",
            sa.UUID(),
            nullable=True,
        ),

        sa.Column(
            "ground_truth_result_id",
            sa.UUID(),
            nullable=True,
        ),

        sa.Column(
            "ground_truth_version",
            sa.Integer(),
            nullable=False,
        ),

        sa.Column(
            "evaluation_data",
            sa.JSON(),
            nullable=False,
        ),

        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),

        sa.ForeignKeyConstraint(
            ["image_id"],
            ["mri_images.id"],
            ondelete="CASCADE",
        ),

        sa.ForeignKeyConstraint(
            ["created_by_id"],
            ["users.id"],
            ondelete="SET NULL",
        ),

        sa.ForeignKeyConstraint(
            ["ground_truth_result_id"],
            ["segmentation_results.id"],
            ondelete="SET NULL",
        ),

        sa.PrimaryKeyConstraint("id"),
    )

    op.create_index(
        "ix_evaluation_results_image_id",
        "evaluation_results",
        ["image_id"],
        unique=False,
    )

    op.create_index(
        "ix_evaluation_results_created_by_id",
        "evaluation_results",
        ["created_by_id"],
        unique=False,
    )

    op.create_index(
        "ix_evaluation_results_ground_truth_result_id",
        "evaluation_results",
        ["ground_truth_result_id"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index(
        "ix_evaluation_results_ground_truth_result_id",
        table_name="evaluation_results",
    )

    op.drop_index(
        "ix_evaluation_results_created_by_id",
        table_name="evaluation_results",
    )

    op.drop_index(
        "ix_evaluation_results_image_id",
        table_name="evaluation_results",
    )

    op.drop_table("evaluation_results")
