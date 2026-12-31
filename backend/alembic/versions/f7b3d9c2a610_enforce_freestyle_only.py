"""Enforce Freestyle-only inference providers.

Revision ID: f7b3d9c2a610
Revises: 2c6f9a1e4b70
Create Date: 2026-12-30

This migration deliberately does not rewrite historical provider values.
It refuses to apply while any non-Freestyle provider rows remain.
"""

from alembic import op
import sqlalchemy as sa


revision = "f7b3d9c2a610"
down_revision = "2c6f9a1e4b70"
branch_labels = None
depends_on = None


def _count_legacy_rows(table_name: str) -> int:
    bind = op.get_bind()
    statement = sa.text(
        f"SELECT COUNT(*) FROM {table_name} WHERE provider <> :provider"
    )
    return int(
        bind.execute(statement, {"provider": "freestyle"}).scalar_one()
    )


def upgrade() -> None:
    # Preserve all existing rows exactly as they are. If historical records
    # still use Modal/Kaggle (or any other provider), stop and require an
    # explicit data-retention decision before tightening the constraints.
    legacy_jobs = _count_legacy_rows("inference_jobs")
    legacy_workers = _count_legacy_rows("worker_instances")

    if legacy_jobs or legacy_workers:
        raise RuntimeError(
            "Freestyle-only provider migration blocked without changing data. "
            f"Found {legacy_jobs} non-Freestyle inference_jobs rows and "
            f"{legacy_workers} non-Freestyle worker_instances rows. "
            "Review and obtain explicit approval for a historical-data "
            "retention strategy before retrying."
        )

    op.drop_constraint(
        "ck_inference_jobs_provider",
        "inference_jobs",
        type_="check",
    )
    op.create_check_constraint(
        "ck_inference_jobs_provider",
        "inference_jobs",
        "provider = 'freestyle'",
    )

    op.drop_constraint(
        "ck_worker_instances_provider",
        "worker_instances",
        type_="check",
    )
    op.create_check_constraint(
        "ck_worker_instances_provider",
        "worker_instances",
        "provider = 'freestyle'",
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


def downgrade() -> None:
    # Restore the post-2c6f9a1e4b70 accepted provider set without changing
    # any row values. Freestyle remains the default for new records.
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
