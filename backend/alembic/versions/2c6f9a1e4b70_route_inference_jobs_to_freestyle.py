"""route inference jobs to Freestyle VM

Revision ID: 2c6f9a1e4b70
Revises: 153171aa43c0
Create Date: 2026-12-30
"""

from alembic import op
import sqlalchemy as sa


revision = "2c6f9a1e4b70"
down_revision = "153171aa43c0"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # Keep old provider values valid for historical completed/failed records,
    # while allowing new Freestyle jobs and worker heartbeats.
    op.drop_constraint(
        "ck_inference_jobs_provider",
        "inference_jobs",
        type_="check",
    )
    op.create_check_constraint(
        "ck_inference_jobs_provider",
        "inference_jobs",
        "provider IN ('modal', 'kaggle', 'freestyle')",
    )

    op.drop_constraint(
        "ck_worker_instances_provider",
        "worker_instances",
        type_="check",
    )
    op.create_check_constraint(
        "ck_worker_instances_provider",
        "worker_instances",
        "provider IN ('modal', 'kaggle', 'freestyle')",
    )

    op.alter_column(
        "inference_jobs",
        "provider",
        existing_type=sa.String(length=20),
        existing_nullable=False,
        server_default="freestyle",
    )
    op.alter_column(
        "worker_instances",
        "provider",
        existing_type=sa.String(length=20),
        existing_nullable=False,
        server_default="freestyle",
    )

    # Retire legacy worker heartbeats without deleting their history.
    op.execute(
        sa.text(
            """
            UPDATE worker_instances
            SET status = 'stopped',
                stopped_at = COALESCE(stopped_at, now()),
                active_job_id = NULL
            WHERE provider IN ('modal', 'kaggle')
              AND status <> 'stopped'
            """
        )
    )

    # Requeue outstanding work for the only active provider.
    # Existing segmentation rows are retained; the worker's idempotent
    # recovery path can reuse them rather than creating duplicates.
    op.execute(
        sa.text(
            """
            UPDATE inference_jobs
            SET provider = 'freestyle',
                status = 'queued',
                progress = 0,
                stage = 'Queued for Freestyle worker',
                worker_id = NULL,
                lease_expires_at = NULL,
                attempt_count = 0,
                started_at = NULL,
                completed_at = NULL,
                error_message = NULL
            WHERE provider IN ('modal', 'kaggle')
              AND status IN ('queued', 'running')
            """
        )
    )


def downgrade() -> None:
    # Map Freestyle rows back to the legacy Modal provider before restoring
    # the old database constraints. This is a schema rollback, not a worker
    # failover; a legacy Modal deployment would still need to be restored.
    op.execute(
        sa.text(
            "UPDATE inference_jobs SET provider = 'modal' "
            "WHERE provider = 'freestyle'"
        )
    )
    op.execute(
        sa.text(
            "UPDATE worker_instances SET provider = 'modal' "
            "WHERE provider = 'freestyle'"
        )
    )

    op.drop_constraint(
        "ck_inference_jobs_provider",
        "inference_jobs",
        type_="check",
    )
    op.create_check_constraint(
        "ck_inference_jobs_provider",
        "inference_jobs",
        "provider IN ('modal', 'kaggle')",
    )

    op.drop_constraint(
        "ck_worker_instances_provider",
        "worker_instances",
        type_="check",
    )
    op.create_check_constraint(
        "ck_worker_instances_provider",
        "worker_instances",
        "provider IN ('modal', 'kaggle')",
    )

    op.alter_column(
        "inference_jobs",
        "provider",
        existing_type=sa.String(length=20),
        existing_nullable=False,
        server_default="modal",
    )
    op.alter_column(
        "worker_instances",
        "provider",
        existing_type=sa.String(length=20),
        existing_nullable=False,
        server_default="modal",
    )
