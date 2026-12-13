
"""Create initial database tables.

Revision ID: 18a3e324716a
Revises:
Create Date: 2026-11-15 22:07:37.385377
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# Revision identifiers used by Alembic.
revision: str = "18a3e324716a"
down_revision: Union[str, Sequence[str], None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Create initial database tables."""

    # Model registry
    op.create_table(
        "model_registry",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("model_name", sa.String(length=150), nullable=False),
        sa.Column("model_type", sa.String(length=50), nullable=False),
        sa.Column("model_format", sa.String(length=20), nullable=False),
        sa.Column("model_path", sa.String(length=1000), nullable=False),
        sa.Column("input_width", sa.Integer(), nullable=False),
        sa.Column("input_height", sa.Integer(), nullable=False),
        sa.Column("input_channels", sa.Integer(), nullable=False),
        sa.Column("preprocessing_config", sa.Text(), nullable=True),
        sa.Column("class_mapping", sa.Text(), nullable=True),
        sa.Column("output_config", sa.Text(), nullable=True),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("id"),
    )

    # Patients
    op.create_table(
        "patients",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("patient_code", sa.String(length=40), nullable=False),
        sa.Column("subject_label", sa.String(length=150), nullable=False),
        sa.Column("age", sa.Integer(), nullable=True),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("id"),
    )

    op.create_index(
        op.f("ix_patients_patient_code"),
        "patients",
        ["patient_code"],
        unique=True,
    )

    # Users
    op.create_table(
        "users",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("full_name", sa.String(length=150), nullable=False),
        sa.Column("email", sa.String(length=255), nullable=False),
        sa.Column("hashed_password", sa.String(length=255), nullable=False),
        sa.Column("role", sa.String(length=30), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("id"),
    )

    op.create_index(
        op.f("ix_users_email"),
        "users",
        ["email"],
        unique=True,
    )

    # MRI studies
    op.create_table(
        "mri_studies",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("image_code", sa.String(length=40), nullable=False),
        sa.Column("patient_id", sa.Uuid(), nullable=False),
        sa.Column(
            "original_filename",
            sa.String(length=255),
            nullable=False,
        ),
        sa.Column(
            "stored_filename",
            sa.String(length=255),
            nullable=False,
        ),
        sa.Column("storage_path", sa.String(length=1000), nullable=False),
        sa.Column("mime_type", sa.String(length=100), nullable=False),
        sa.Column("file_size", sa.BigInteger(), nullable=False),
        sa.Column("width", sa.Integer(), nullable=True),
        sa.Column("height", sa.Integer(), nullable=True),
        sa.Column("modality", sa.String(length=30), nullable=False),
        sa.Column("status", sa.String(length=30), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["patient_id"],
            ["patients.id"],
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("stored_filename"),
    )

    op.create_index(
        op.f("ix_mri_studies_image_code"),
        "mri_studies",
        ["image_code"],
        unique=True,
    )

    op.create_index(
        op.f("ix_mri_studies_patient_id"),
        "mri_studies",
        ["patient_id"],
        unique=False,
    )

    # Inference runs
    op.create_table(
        "inference_runs",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("run_code", sa.String(length=40), nullable=False),
        sa.Column("mri_study_id", sa.Uuid(), nullable=False),
        sa.Column("model_id", sa.Uuid(), nullable=True),
        sa.Column("status", sa.String(length=30), nullable=False),
        sa.Column("inference_time_seconds", sa.Float(), nullable=True),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["model_id"],
            ["model_registry.id"],
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["mri_study_id"],
            ["mri_studies.id"],
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id"),
    )

    op.create_index(
        op.f("ix_inference_runs_mri_study_id"),
        "inference_runs",
        ["mri_study_id"],
        unique=False,
    )

    op.create_index(
        op.f("ix_inference_runs_run_code"),
        "inference_runs",
        ["run_code"],
        unique=True,
    )


def downgrade() -> None:
    """Remove initial database tables."""

    op.drop_index(
        op.f("ix_inference_runs_run_code"),
        table_name="inference_runs",
    )

    op.drop_index(
        op.f("ix_inference_runs_mri_study_id"),
        table_name="inference_runs",
    )

    op.drop_table("inference_runs")

    op.drop_index(
        op.f("ix_mri_studies_patient_id"),
        table_name="mri_studies",
    )

    op.drop_index(
        op.f("ix_mri_studies_image_code"),
        table_name="mri_studies",
    )

    op.drop_table("mri_studies")

    op.drop_index(
        op.f("ix_users_email"),
        table_name="users",
    )

    op.drop_table("users")

    op.drop_index(
        op.f("ix_patients_patient_code"),
        table_name="patients",
    )

    op.drop_table("patients")

    op.drop_table("model_registry")
