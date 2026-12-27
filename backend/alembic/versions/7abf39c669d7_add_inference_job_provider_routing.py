
"""add inference job provider routing"""

from alembic import op
import sqlalchemy as sa


revision = "7abf39c669d7"
down_revision = "2f6a9c1d8b40"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "inference_jobs",
        sa.Column(
            "provider",
            sa.String(length=20),
            nullable=False,
            server_default="modal",
        ),
    )

    op.create_check_constraint(
        "ck_inference_jobs_provider",
        "inference_jobs",
        "provider IN ('modal', 'kaggle')",
    )

    op.create_index(
        "ix_inference_jobs_provider_status_created_at",
        "inference_jobs",
        ["provider", "status", "created_at"],
    )


def downgrade() -> None:
    op.drop_index(
        "ix_inference_jobs_provider_status_created_at",
        table_name="inference_jobs",
    )

    op.drop_constraint(
        "ck_inference_jobs_provider",
        "inference_jobs",
        type_="check",
    )

    op.drop_column("inference_jobs", "provider")
