
"""Add experiment tracking and reproducibility snapshots."""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


revision = "6a27c9e41b80"
down_revision = "f23a8c71d902"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "experiments",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            primary_key=True,
            nullable=False,
        ),
        sa.Column("name", sa.String(160), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("objective", sa.Text(), nullable=True),
        sa.Column(
            "status",
            sa.String(24),
            server_default="draft",
            nullable=False,
        ),
        sa.Column("model_name", sa.String(60), nullable=False),
        sa.Column("model_version", sa.String(120), nullable=True),
        sa.Column(
            "model_registry_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey(
                "model_registry.id",
                ondelete="SET NULL",
            ),
            nullable=True,
        ),
        sa.Column(
            "dataset_version_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey(
                "dataset_versions.id",
                ondelete="SET NULL",
            ),
            nullable=True,
        ),
        sa.Column("model_config", sa.JSON(), nullable=False),
        sa.Column("preprocessing_config", sa.JSON(), nullable=False),
        sa.Column("inference_config", sa.JSON(), nullable=False),
        sa.Column("random_seed", sa.Integer(), nullable=True),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column(
            "created_by_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey(
                "users.id",
                ondelete="SET NULL",
            ),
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
    )

    op.create_index(
        "ix_experiments_created_by_id",
        "experiments",
        ["created_by_id"],
    )

    op.create_index(
        "ix_experiments_owner_created",
        "experiments",
        ["created_by_id", "created_at"],
    )

    op.create_index(
        "ix_experiments_status",
        "experiments",
        ["status"],
    )

    op.create_table(
        "experiment_runs",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            primary_key=True,
            nullable=False,
        ),
        sa.Column(
            "experiment_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey(
                "experiments.id",
                ondelete="CASCADE",
            ),
            nullable=False,
        ),
        sa.Column(
            "image_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey(
                "mri_images.id",
                ondelete="SET NULL",
            ),
            nullable=True,
        ),
        sa.Column(
            "segmentation_result_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey(
                "segmentation_results.id",
                ondelete="SET NULL",
            ),
            nullable=True,
        ),
        sa.Column(
            "evaluation_result_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey(
                "evaluation_results.id",
                ondelete="SET NULL",
            ),
            nullable=True,
        ),
        sa.Column(
            "status",
            sa.String(24),
            server_default="completed",
            nullable=False,
        ),
        sa.Column(
            "parameters_snapshot",
            sa.JSON(),
            nullable=False,
        ),
        sa.Column(
            "metrics_snapshot",
            sa.JSON(),
            nullable=False,
        ),
        sa.Column(
            "inference_time_ms",
            sa.Float(),
            nullable=True,
        ),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column(
            "created_by_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey(
                "users.id",
                ondelete="SET NULL",
            ),
            nullable=True,
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
    )

    op.create_index(
        "ix_experiment_runs_experiment_id",
        "experiment_runs",
        ["experiment_id"],
    )

    op.create_index(
        "ix_experiment_runs_image_id",
        "experiment_runs",
        ["image_id"],
    )

    op.create_index(
        "ix_experiment_runs_segmentation_result_id",
        "experiment_runs",
        ["segmentation_result_id"],
    )

    op.create_index(
        "ix_experiment_runs_evaluation_result_id",
        "experiment_runs",
        ["evaluation_result_id"],
    )

    op.create_index(
        "ix_experiment_runs_experiment_created",
        "experiment_runs",
        ["experiment_id", "created_at"],
    )


def downgrade() -> None:
    op.drop_index(
        "ix_experiment_runs_experiment_created",
        table_name="experiment_runs",
    )

    op.drop_index(
        "ix_experiment_runs_evaluation_result_id",
        table_name="experiment_runs",
    )

    op.drop_index(
        "ix_experiment_runs_segmentation_result_id",
        table_name="experiment_runs",
    )

    op.drop_index(
        "ix_experiment_runs_image_id",
        table_name="experiment_runs",
    )

    op.drop_index(
        "ix_experiment_runs_experiment_id",
        table_name="experiment_runs",
    )

    op.drop_table("experiment_runs")

    op.drop_index(
        "ix_experiments_status",
        table_name="experiments",
    )

    op.drop_index(
        "ix_experiments_owner_created",
        table_name="experiments",
    )

    op.drop_index(
        "ix_experiments_created_by_id",
        table_name="experiments",
    )

    op.drop_table("experiments")
