
"""Create dataset versioning and MRI integrity.

Revision ID: f23a8c71d902
Revises: d4f8a21c9b70
"""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


revision = "f23a8c71d902"
down_revision = "d4f8a21c9b70"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # ========================================================
    # MRI SHA-256 CHECKSUM
    # ========================================================

    op.add_column(
        "mri_images",
        sa.Column(
            "sha256",
            sa.String(length=64),
            nullable=True,
        ),
    )

    op.create_index(
        "ix_mri_images_sha256",
        "mri_images",
        ["sha256"],
        unique=False,
    )

    # ========================================================
    # DATASETS
    # ========================================================

    op.create_table(
        "datasets",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            nullable=False,
        ),
        sa.Column(
            "owner_id",
            postgresql.UUID(as_uuid=True),
            nullable=True,
        ),
        sa.Column(
            "name",
            sa.String(length=150),
            nullable=False,
        ),
        sa.Column(
            "description",
            sa.Text(),
            nullable=True,
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["owner_id"],
            ["users.id"],
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id"),
    )

    op.create_index(
        "ix_datasets_owner_id",
        "datasets",
        ["owner_id"],
        unique=False,
    )

    op.create_index(
        "ix_datasets_created_at",
        "datasets",
        ["created_at"],
        unique=False,
    )

    # ========================================================
    # DATASET VERSIONS
    # ========================================================

    op.create_table(
        "dataset_versions",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            nullable=False,
        ),
        sa.Column(
            "dataset_id",
            postgresql.UUID(as_uuid=True),
            nullable=False,
        ),
        sa.Column(
            "version_number",
            sa.Integer(),
            nullable=False,
        ),
        sa.Column(
            "changelog",
            sa.Text(),
            nullable=True,
        ),
        sa.Column(
            "created_by_id",
            postgresql.UUID(as_uuid=True),
            nullable=True,
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["dataset_id"],
            ["datasets.id"],
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["created_by_id"],
            ["users.id"],
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "dataset_id",
            "version_number",
            name="uq_dataset_versions_dataset_version",
        ),
    )

    op.create_index(
        "ix_dataset_versions_dataset_id",
        "dataset_versions",
        ["dataset_id"],
        unique=False,
    )

    op.create_index(
        "ix_dataset_versions_created_by_id",
        "dataset_versions",
        ["created_by_id"],
        unique=False,
    )

    # ========================================================
    # DATASET VERSION IMAGES
    # Historical MRI manifest with immutable references.
    # ========================================================

    op.create_table(
        "dataset_version_images",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            nullable=False,
        ),
        sa.Column(
            "dataset_version_id",
            postgresql.UUID(as_uuid=True),
            nullable=False,
        ),
        sa.Column(
            "image_id",
            postgresql.UUID(as_uuid=True),
            nullable=False,
        ),
        sa.Column(
            "sha256",
            sa.String(length=64),
            nullable=False,
        ),
        sa.Column(
            "original_filename",
            sa.String(length=255),
            nullable=False,
        ),
        sa.Column(
            "file_size",
            sa.Integer(),
            nullable=False,
        ),
        sa.Column(
            "width",
            sa.Integer(),
            nullable=False,
        ),
        sa.Column(
            "height",
            sa.Integer(),
            nullable=False,
        ),
        sa.Column(
            "position",
            sa.Integer(),
            nullable=False,
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["dataset_version_id"],
            ["dataset_versions.id"],
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["image_id"],
            ["mri_images.id"],
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "dataset_version_id",
            "image_id",
            name="uq_dataset_version_images_version_image",
        ),
        sa.UniqueConstraint(
            "dataset_version_id",
            "position",
            name="uq_dataset_version_images_version_position",
        ),
    )

    op.create_index(
        "ix_dataset_version_images_dataset_version_id",
        "dataset_version_images",
        ["dataset_version_id"],
        unique=False,
    )

    op.create_index(
        "ix_dataset_version_images_image_id",
        "dataset_version_images",
        ["image_id"],
        unique=False,
    )


def downgrade() -> None:
    # ========================================================
    # DATASET VERSION IMAGES
    # ========================================================

    op.drop_index(
        "ix_dataset_version_images_image_id",
        table_name="dataset_version_images",
    )

    op.drop_index(
        "ix_dataset_version_images_dataset_version_id",
        table_name="dataset_version_images",
    )

    op.drop_table("dataset_version_images")

    # ========================================================
    # DATASET VERSIONS
    # ========================================================

    op.drop_index(
        "ix_dataset_versions_created_by_id",
        table_name="dataset_versions",
    )

    op.drop_index(
        "ix_dataset_versions_dataset_id",
        table_name="dataset_versions",
    )

    op.drop_table("dataset_versions")

    # ========================================================
    # DATASETS
    # ========================================================

    op.drop_index(
        "ix_datasets_created_at",
        table_name="datasets",
    )

    op.drop_index(
        "ix_datasets_owner_id",
        table_name="datasets",
    )

    op.drop_table("datasets")

    # ========================================================
    # MRI SHA-256 CHECKSUM
    # ========================================================

    op.drop_index(
        "ix_mri_images_sha256",
        table_name="mri_images",
    )

    op.drop_column(
        "mri_images",
        "sha256",
    )
