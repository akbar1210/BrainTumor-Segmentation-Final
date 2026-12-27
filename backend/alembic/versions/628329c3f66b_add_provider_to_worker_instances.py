from alembic import op
import sqlalchemy as sa


# Stable Alembic revision identifier.
revision = "628329c3f66b"

down_revision = "7abf39c669d7"

branch_labels = None
depends_on = None


def upgrade():
    op.add_column(
        "worker_instances",
        sa.Column(
            "provider",
            sa.String(length=20),
            server_default="modal",
            nullable=False,
        ),
    )

    op.create_check_constraint(
        "ck_worker_instances_provider",
        "worker_instances",
        "provider IN ('modal', 'kaggle')",
    )

    op.create_index(
        "ix_worker_instances_provider_status_heartbeat",
        "worker_instances",
        ["provider", "status", "last_heartbeat_at"],
        unique=False,
    )


def downgrade():
    op.drop_index(
        "ix_worker_instances_provider_status_heartbeat",
        table_name="worker_instances",
    )

    op.drop_constraint(
        "ck_worker_instances_provider",
        "worker_instances",
        type_="check",
    )

    op.drop_column(
        "worker_instances",
        "provider",
    )
