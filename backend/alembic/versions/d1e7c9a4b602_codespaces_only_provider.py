"""Make GitHub Codespaces the only inference provider.

Convert legacy provider values while preserving all inference job records.
"""

from alembic import op
import sqlalchemy as sa


revision = "d1e7c9a4b602"
down_revision = "c8d4e6f2a901"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # Preserve job and worker records; change only their provider designation.
    for table_name in ("inference_jobs", "worker_instances"):
        op.execute(
            sa.text(
                f"UPDATE {table_name} "
                "SET provider = 'codespaces' "
                "WHERE provider <> 'codespaces'"
            )
        )

        op.drop_constraint(
            f"ck_{table_name}_provider",
            table_name,
            type_="check",
        )

        op.create_check_constraint(
            f"ck_{table_name}_provider",
            table_name,
            "provider = 'codespaces'",
        )

        op.alter_column(
            table_name,
            "provider",
            existing_type=sa.String(length=20),
            existing_nullable=False,
            server_default=sa.text("'codespaces'"),
        )


def downgrade() -> None:
    # Do not silently change Codespaces records back to a retired provider.
    bind = op.get_bind()

    for table_name in ("inference_jobs", "worker_instances"):
        count = bind.execute(
            sa.text(
                f"SELECT COUNT(*) FROM {table_name} "
                "WHERE provider = 'codespaces'"
            )
        ).scalar_one()

        if count:
            raise RuntimeError(
                f"Cannot downgrade: {table_name} contains "
                f"{count} Codespaces records."
            )

    for table_name in ("inference_jobs", "worker_instances"):
        op.drop_constraint(
            f"ck_{table_name}_provider",
            table_name,
            type_="check",
        )
        op.create_check_constraint(
            f"ck_{table_name}_provider",
            table_name,
            "provider IN ('freestyle', 'codespaces')",
        )
        op.alter_column(
            table_name,
            "provider",
            existing_type=sa.String(length=20),
            existing_nullable=False,
            server_default=sa.text("'codespaces'"),
        )
