"""Allow examiner accounts with isolated owner-scoped workspaces.

Revision ID: e8c4f2a91d60
Revises: a7d2f91c6e40
Create Date: 2026-12-13
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "e8c4f2a91d60"
down_revision: Union[str, Sequence[str], None] = "a7d2f91c6e40"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _replace_role_constraint(expression: str) -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    existing = {
        item["name"]
        for item in inspector.get_check_constraints("users")
        if item.get("name")
    }

    if "ck_users_role" in existing:
        op.drop_constraint(
            "ck_users_role",
            "users",
            type_="check",
        )

    op.create_check_constraint(
        "ck_users_role",
        "users",
        expression,
    )


def upgrade() -> None:
    _replace_role_constraint(
        "role IN ('admin', 'researcher', 'examiner', 'annotator', 'viewer')"
    )


def downgrade() -> None:
    _replace_role_constraint(
        "role IN ('admin', 'researcher', 'annotator', 'viewer')"
    )
