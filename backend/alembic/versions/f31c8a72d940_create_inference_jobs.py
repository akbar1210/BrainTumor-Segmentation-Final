
"""Create MRI 2D inference jobs.

Revision ID: f31c8a72d940
Revises: da82c91e5b30
"""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


revision = "f31c8a72d940"
down_revision = "da82c91e5b30"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "inference_jobs",

        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            nullable=False,
        ),

        sa.Column(
            "image_id",
            postgresql.UUID(as_uuid=True),
            nullable=False,
        ),

        sa.Column(
            "created_by_id",
            postgresql.UUID(as_uuid=True),
            nullable=True,
        ),

        sa.Column(
            "requested_model",
            sa.String(length=30),
            nullable=False,
        ),

        sa.Column(
            "confidence",
            sa.Float(),
            nullable=True,
        ),

        sa.Column(
            "status",
            sa.String(length=20),
            nullable=False,
            server_default="queued",
        ),

        sa.Column(
            "progress",
            sa.Integer(),
            nullable=False,
            server_default="0",
        ),

        sa.Column(
            "stage",
            sa.String(length=100),
            nullable=False,
            server_default="Waiting for worker",
        ),

        sa.Column(
            "result_ids",
            sa.JSON(),
            nullable=True,
        ),

        sa.Column(
            "error_message",
            sa.Text(),
            nullable=True,
        ),

        sa.Column(
            "started_at",
            sa.DateTime(timezone=True),
            nullable=True,
        ),

        sa.Column(
            "completed_at",
            sa.DateTime(timezone=True),
            nullable=True,
        ),

        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),

        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),

        sa.CheckConstraint(
            "status IN "
            "('queued', 'running', 'completed', 'failed', 'cancelled')",
            name="ck_inference_jobs_status",
        ),

        sa.CheckConstraint(
            "progress >= 0 AND progress <= 100",
            name="ck_inference_jobs_progress",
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

        sa.PrimaryKeyConstraint("id"),
    )

    op.create_index(
        "ix_inference_jobs_image_id",
        "inference_jobs",
        ["image_id"],
    )

    op.create_index(
        "ix_inference_jobs_created_by_id",
        "inference_jobs",
        ["created_by_id"],
    )

    op.create_index(
        "ix_inference_jobs_status",
        "inference_jobs",
        ["status"],
    )

    op.create_index(
        "ix_inference_jobs_status_created_at",
        "inference_jobs",
        ["status", "created_at"],
    )


def downgrade() -> None:
    op.drop_index(
        "ix_inference_jobs_status_created_at",
        table_name="inference_jobs",
    )

    op.drop_index(
        "ix_inference_jobs_status",
        table_name="inference_jobs",
    )

    op.drop_index(
        "ix_inference_jobs_created_by_id",
        table_name="inference_jobs",
    )

    op.drop_index(
        "ix_inference_jobs_image_id",
        table_name="inference_jobs",
    )

    op.drop_table("inference_jobs")
