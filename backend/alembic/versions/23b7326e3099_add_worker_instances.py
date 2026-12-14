
"""add worker instances

Revision ID: 23b7326e3099
Revises: e8c4f2a91d60
Create Date: 2026-12-14 09:15:20.224033
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# Revision identifiers, used by Alembic.
revision: str = "23b7326e3099"
down_revision: Union[str, Sequence[str], None] = "e8c4f2a91d60"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table(
        "worker_instances",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("worker_name", sa.String(length=150), nullable=False),
        sa.Column("hostname", sa.String(length=255), nullable=False),
        sa.Column("process_id", sa.Integer(), nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column("active_job_id", sa.UUID(), nullable=True),
        sa.Column(
            "last_heartbeat_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "started_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("stopped_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column("model_status", sa.JSON(), nullable=True),
        sa.Column("metadata_json", sa.JSON(), nullable=True),
        sa.PrimaryKeyConstraint("id"),
    )

    op.create_index(
        "ix_worker_instances_status_heartbeat",
        "worker_instances",
        ["status", "last_heartbeat_at"],
        unique=False,
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_index(
        "ix_worker_instances_status_heartbeat",
        table_name="worker_instances",
    )

    op.drop_table("worker_instances")
