"""Allow Codespaces as the active inference provider.

Preserve existing Freestyle provider records.
"""

from alembic import op
import sqlalchemy as sa


revision = "c8d4e6f2a901"
down_revision = "f7b3d9c2a610"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # Preserve historical Freestyle rows. Do not rewrite provider values.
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


def downgrade() -> None:
    # Refuse downgrade rather than invalidating Codespaces records.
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
                f"{count} Codespaces provider records."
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
            "provider IN ('freestyle')",
        )
        op.alter_column(
            table_name,
            "provider",
            existing_type=sa.String(length=20),
            existing_nullable=False,
            server_default=sa.text("'freestyle'"),
        )
