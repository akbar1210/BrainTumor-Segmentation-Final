
"""create segmentation review workflow and version history

Revision ID: b7c4d91e2f60
Revises: e91b6c7d4a20
Create Date: 2026-11-21
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "b7c4d91e2f60"

down_revision: Union[str, Sequence[str], None] = (
    "e91b6c7d4a20"
)

branch_labels: Union[str, Sequence[str], None] = None

depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # ==================================================
    # 1. SEGMENTATION REVIEWS
    # ==================================================

    op.create_table(
        "segmentation_reviews",

        sa.Column(
            "id",
            sa.UUID(),
            nullable=False,
        ),

        sa.Column(
            "segmentation_result_id",
            sa.UUID(),
            nullable=False,
        ),

        sa.Column(
            "status",
            sa.String(length=20),
            server_default=sa.text("'pending'"),
            nullable=False,
        ),

        sa.Column(
            "reviewed_version",
            sa.Integer(),
            nullable=True,
        ),

        sa.Column(
            "reviewer_id",
            sa.UUID(),
            nullable=True,
        ),

        sa.Column(
            "reviewer_notes",
            sa.Text(),
            nullable=True,
        ),

        sa.Column(
            "reviewed_at",
            sa.DateTime(timezone=True),
            nullable=True,
        ),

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

        sa.ForeignKeyConstraint(
            ["segmentation_result_id"],
            ["segmentation_results.id"],
            ondelete="CASCADE",
        ),

        sa.ForeignKeyConstraint(
            ["reviewer_id"],
            ["users.id"],
            ondelete="SET NULL",
        ),

        sa.PrimaryKeyConstraint("id"),

        sa.UniqueConstraint(
            "segmentation_result_id",
            name="uq_segmentation_review_result",
        ),

        sa.CheckConstraint(
            "status IN ('pending', 'approved', 'rejected')",
            name="ck_segmentation_reviews_status",
        ),

        sa.CheckConstraint(
            "reviewed_version IS NULL OR reviewed_version > 0",
            name="ck_segmentation_reviews_reviewed_version",
        ),
    )

    op.create_index(
        "ix_segmentation_reviews_reviewer_id",
        "segmentation_reviews",
        ["reviewer_id"],
    )

    # ==================================================
    # 2. SEGMENTATION REVIEW EVENTS
    # ==================================================

    op.create_table(
        "segmentation_review_events",

        sa.Column(
            "id",
            sa.UUID(),
            nullable=False,
        ),

        sa.Column(
            "review_id",
            sa.UUID(),
            nullable=False,
        ),

        sa.Column(
            "actor_id",
            sa.UUID(),
            nullable=True,
        ),

        sa.Column(
            "previous_status",
            sa.String(length=20),
            nullable=True,
        ),

        sa.Column(
            "new_status",
            sa.String(length=20),
            nullable=False,
        ),

        sa.Column(
            "segmentation_version",
            sa.Integer(),
            nullable=False,
        ),

        sa.Column(
            "notes",
            sa.Text(),
            nullable=True,
        ),

        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),

        sa.ForeignKeyConstraint(
            ["review_id"],
            ["segmentation_reviews.id"],
            ondelete="CASCADE",
        ),

        sa.ForeignKeyConstraint(
            ["actor_id"],
            ["users.id"],
            ondelete="SET NULL",
        ),

        sa.PrimaryKeyConstraint("id"),

        sa.CheckConstraint(
            """
            previous_status IS NULL OR
            previous_status IN ('pending', 'approved', 'rejected')
            """,
            name="ck_segmentation_review_events_previous_status",
        ),

        sa.CheckConstraint(
            "new_status IN ('pending', 'approved', 'rejected')",
            name="ck_segmentation_review_events_new_status",
        ),

        sa.CheckConstraint(
            "segmentation_version > 0",
            name="ck_segmentation_review_events_version",
        ),
    )

    op.create_index(
        "ix_segmentation_review_events_review_id",
        "segmentation_review_events",
        ["review_id"],
    )

    op.create_index(
        "ix_segmentation_review_events_actor_id",
        "segmentation_review_events",
        ["actor_id"],
    )

    # ==================================================
    # 3. SEGMENTATION VERSIONS
    # ==================================================

    op.create_table(
        "segmentation_versions",

        sa.Column(
            "id",
            sa.UUID(),
            nullable=False,
        ),

        sa.Column(
            "segmentation_result_id",
            sa.UUID(),
            nullable=False,
        ),

        sa.Column(
            "version_number",
            sa.Integer(),
            nullable=False,
        ),

        sa.Column(
            "mask_path",
            sa.Text(),
            nullable=False,
        ),

        sa.Column(
            "class_statistics",
            sa.JSON(),
            nullable=True,
        ),

        sa.Column(
            "parameters",
            sa.JSON(),
            nullable=True,
        ),

        sa.Column(
            "created_by_id",
            sa.UUID(),
            nullable=True,
        ),

        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),

        sa.ForeignKeyConstraint(
            ["segmentation_result_id"],
            ["segmentation_results.id"],
            ondelete="CASCADE",
        ),

        sa.ForeignKeyConstraint(
            ["created_by_id"],
            ["users.id"],
            ondelete="SET NULL",
        ),

        sa.PrimaryKeyConstraint("id"),

        sa.UniqueConstraint(
            "segmentation_result_id",
            "version_number",
            name="uq_segmentation_version_result_number",
        ),

        sa.CheckConstraint(
            "version_number > 0",
            name="ck_segmentation_versions_number",
        ),
    )

    op.create_index(
        "ix_segmentation_versions_created_by_id",
        "segmentation_versions",
        ["created_by_id"],
    )

    # ==================================================
    # 4. BACKFILL EXISTING SEGMENTATION RESULTS
    # ==================================================

    # Simpan snapshot dari mask yang saat ini masih
    # direferensikan oleh setiap segmentation result.
    #
    # Histori mask lama yang sudah terhapus tidak dapat
    # dipulihkan oleh backfill ini.

    op.execute(
        sa.text(
            """
            INSERT INTO segmentation_versions (
                id,
                segmentation_result_id,
                version_number,
                mask_path,
                class_statistics,
                parameters,
                created_by_id,
                created_at
            )
            SELECT
                gen_random_uuid(),
                id,
                version,
                mask_path,
                class_statistics,
                parameters,
                created_by_id,
                COALESCE(updated_at, created_at, now())
            FROM segmentation_results
            """
        )
    )


def downgrade() -> None:
    # ==================================================
    # 1. DROP SEGMENTATION VERSIONS
    # ==================================================

    op.drop_index(
        "ix_segmentation_versions_created_by_id",
        table_name="segmentation_versions",
    )

    op.drop_table("segmentation_versions")

    # ==================================================
    # 2. DROP SEGMENTATION REVIEW EVENTS
    # ==================================================

    op.drop_index(
        "ix_segmentation_review_events_actor_id",
        table_name="segmentation_review_events",
    )

    op.drop_index(
        "ix_segmentation_review_events_review_id",
        table_name="segmentation_review_events",
    )

    op.drop_table("segmentation_review_events")

    # ==================================================
    # 3. DROP SEGMENTATION REVIEWS
    # ==================================================

    op.drop_index(
        "ix_segmentation_reviews_reviewer_id",
        table_name="segmentation_reviews",
    )

    op.drop_table("segmentation_reviews")
