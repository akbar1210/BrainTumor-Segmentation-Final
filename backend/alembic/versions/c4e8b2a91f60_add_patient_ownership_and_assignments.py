
"""add patient ownership and patient assignments

Revision ID: c4e8b2a91f60
Revises: a2c11ce88560
Create Date: 2026-11-19
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "c4e8b2a91f60"

down_revision: Union[str, Sequence[str], None] = (
    "a2c11ce88560"
)

branch_labels: Union[str, Sequence[str], None] = None

depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # Tambahkan pemilik pasien.
    # Nullable agar data pasien lama tetap aman.
    op.add_column(
        "patients",
        sa.Column(
            "created_by_id",
            sa.UUID(),
            nullable=True,
        ),
    )

    op.create_index(
        "ix_patients_created_by_id",
        "patients",
        ["created_by_id"],
        unique=False,
    )

    op.create_foreign_key(
        "fk_patients_created_by_id_users",
        "patients",
        "users",
        ["created_by_id"],
        ["id"],
        ondelete="SET NULL",
    )

    # Buat tabel penugasan pasien.
    op.create_table(
        "patient_assignments",
        sa.Column(
            "id",
            sa.UUID(),
            nullable=False,
        ),
        sa.Column(
            "patient_id",
            sa.UUID(),
            nullable=False,
        ),
        sa.Column(
            "user_id",
            sa.UUID(),
            nullable=False,
        ),
        sa.Column(
            "assigned_by_id",
            sa.UUID(),
            nullable=True,
        ),
        sa.Column(
            "access_role",
            sa.String(length=20),
            nullable=False,
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "access_role IN ('annotator', 'viewer')",
            name="ck_patient_assignment_access_role",
        ),
        sa.ForeignKeyConstraint(
            ["patient_id"],
            ["patients.id"],
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["assigned_by_id"],
            ["users.id"],
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "patient_id",
            "user_id",
            name="uq_patient_assignment_patient_user",
        ),
    )

    op.create_index(
        "ix_patient_assignments_patient_id",
        "patient_assignments",
        ["patient_id"],
        unique=False,
    )

    op.create_index(
        "ix_patient_assignments_user_id",
        "patient_assignments",
        ["user_id"],
        unique=False,
    )

    op.create_index(
        "ix_patient_assignments_assigned_by_id",
        "patient_assignments",
        ["assigned_by_id"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index(
        "ix_patient_assignments_assigned_by_id",
        table_name="patient_assignments",
    )

    op.drop_index(
        "ix_patient_assignments_user_id",
        table_name="patient_assignments",
    )

    op.drop_index(
        "ix_patient_assignments_patient_id",
        table_name="patient_assignments",
    )

    op.drop_table("patient_assignments")

    op.drop_constraint(
        "fk_patients_created_by_id_users",
        "patients",
        type_="foreignkey",
    )

    op.drop_index(
        "ix_patients_created_by_id",
        table_name="patients",
    )

    op.drop_column(
        "patients",
        "created_by_id",
    )
