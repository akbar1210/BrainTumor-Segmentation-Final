
"""Create report export history.

Revision ID: c9e7a2b4d610
Revises: b7c4d91e2f60
"""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


revision = "c9e7a2b4d610"
down_revision = "b7c4d91e2f60"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "report_exports",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            nullable=False,
        ),
        sa.Column(
            "evaluation_result_id",
            postgresql.UUID(as_uuid=True),
            nullable=False,
        ),
        sa.Column(
            "created_by_id",
            postgresql.UUID(as_uuid=True),
            nullable=True,
        ),
        sa.Column(
            "file_format",
            sa.String(length=10),
            nullable=False,
        ),
        sa.Column(
            "file_name",
            sa.String(length=255),
            nullable=False,
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.CheckConstraint(
            "file_format IN ('pdf', 'csv')",
            name="ck_report_exports_file_format",
        ),
        sa.ForeignKeyConstraint(
            ["evaluation_result_id"],
            ["evaluation_results.id"],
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
        "ix_report_exports_evaluation_result_id",
        "report_exports",
        ["evaluation_result_id"],
    )

    op.create_index(
        "ix_report_exports_created_by_id",
        "report_exports",
        ["created_by_id"],
    )


def downgrade() -> None:
    op.drop_index(
        "ix_report_exports_created_by_id",
        table_name="report_exports",
    )

    op.drop_index(
        "ix_report_exports_evaluation_result_id",
        table_name="report_exports",
    )

    op.drop_table("report_exports")
