
"""add inference job leases

Revision ID: c88bf4b64c31
Revises: 23b7326e3099
"""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


revision = "c88bf4b64c31"
down_revision = "23b7326e3099"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # Add worker ownership to inference jobs.
    op.add_column(
        "inference_jobs",
        sa.Column(
            "worker_id",
            postgresql.UUID(as_uuid=True),
            nullable=True,
        ),
    )

    # Add lease expiration timestamp.
    op.add_column(
        "inference_jobs",
        sa.Column(
            "lease_expires_at",
            sa.DateTime(timezone=True),
            nullable=True,
        ),
    )

    # Track how many times a job has been claimed.
    op.add_column(
        "inference_jobs",
        sa.Column(
            "attempt_count",
            sa.Integer(),
            server_default="0",
            nullable=False,
        ),
    )

    # Link jobs to worker instances.
    op.create_foreign_key(
        "fk_inference_jobs_worker_id_worker_instances",
        "inference_jobs",
        "worker_instances",
        ["worker_id"],
        ["id"],
        ondelete="SET NULL",
    )

    # Prevent negative attempt counts.
    op.create_check_constraint(
        "ck_inference_jobs_attempt_count",
        "inference_jobs",
        "attempt_count >= 0",
    )

    # Index worker ownership lookups.
    op.create_index(
        "ix_inference_jobs_worker_id",
        "inference_jobs",
        ["worker_id"],
    )

    # Index queued and expired job lookups.
    op.create_index(
        "ix_inference_jobs_status_lease_expires_at",
        "inference_jobs",
        ["status", "lease_expires_at"],
    )


def downgrade() -> None:
    # Remove indexes.
    op.drop_index(
        "ix_inference_jobs_status_lease_expires_at",
        table_name="inference_jobs",
    )

    op.drop_index(
        "ix_inference_jobs_worker_id",
        table_name="inference_jobs",
    )

    # Remove constraints.
    op.drop_constraint(
        "ck_inference_jobs_attempt_count",
        "inference_jobs",
        type_="check",
    )

    op.drop_constraint(
        "fk_inference_jobs_worker_id_worker_instances",
        "inference_jobs",
        type_="foreignkey",
    )

    # Remove columns.
    op.drop_column(
        "inference_jobs",
        "attempt_count",
    )

    op.drop_column(
        "inference_jobs",
        "lease_expires_at",
    )

    op.drop_column(
        "inference_jobs",
        "worker_id",
    )
