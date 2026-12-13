
"""Add MRI preprocessing provenance.

Revision ID: da82c91e5b30
Revises: f4b8c2d91a60
"""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


revision = "da82c91e5b30"
down_revision = "f4b8c2d91a60"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "mri_images",
        sa.Column(
            "image_type",
            sa.String(length=30),
            nullable=False,
            server_default="original",
        ),
    )

    op.add_column(
        "mri_images",
        sa.Column(
            "source_image_id",
            postgresql.UUID(as_uuid=True),
            nullable=True,
        ),
    )

    op.add_column(
        "mri_images",
        sa.Column(
            "preprocessing_profile",
            sa.String(length=50),
            nullable=True,
        ),
    )

    op.add_column(
        "mri_images",
        sa.Column(
            "preprocessing_metadata",
            sa.JSON(),
            nullable=True,
        ),
    )

    op.add_column(
        "mri_images",
        sa.Column(
            "created_by_id",
            postgresql.UUID(as_uuid=True),
            nullable=True,
        ),
    )

    op.create_foreign_key(
        "fk_mri_images_source_image_id",
        "mri_images",
        "mri_images",
        ["source_image_id"],
        ["id"],
        ondelete="SET NULL",
    )

    op.create_foreign_key(
        "fk_mri_images_created_by_id",
        "mri_images",
        "users",
        ["created_by_id"],
        ["id"],
        ondelete="SET NULL",
    )

    op.create_index(
        "ix_mri_images_image_type",
        "mri_images",
        ["image_type"],
    )

    op.create_index(
        "ix_mri_images_source_image_id",
        "mri_images",
        ["source_image_id"],
    )

    op.create_index(
        "ix_mri_images_created_by_id",
        "mri_images",
        ["created_by_id"],
    )

    op.alter_column(
        "mri_images",
        "image_type",
        server_default=None,
    )


def downgrade() -> None:
    op.drop_index(
        "ix_mri_images_created_by_id",
        table_name="mri_images",
    )

    op.drop_index(
        "ix_mri_images_source_image_id",
        table_name="mri_images",
    )

    op.drop_index(
        "ix_mri_images_image_type",
        table_name="mri_images",
    )

    op.drop_constraint(
        "fk_mri_images_created_by_id",
        "mri_images",
        type_="foreignkey",
    )

    op.drop_constraint(
        "fk_mri_images_source_image_id",
        "mri_images",
        type_="foreignkey",
    )

    op.drop_column(
        "mri_images",
        "created_by_id",
    )

    op.drop_column(
        "mri_images",
        "preprocessing_metadata",
    )

    op.drop_column(
        "mri_images",
        "preprocessing_profile",
    )

    op.drop_column(
        "mri_images",
        "source_image_id",
    )

    op.drop_column(
        "mri_images",
        "image_type",
    )
