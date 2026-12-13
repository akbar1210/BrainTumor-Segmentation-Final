from uuid import UUID

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.experiment import Experiment, ExperimentRun
from app.models.evaluation_result import EvaluationResult
from app.models.segmentation_result import SegmentationResult
from app.models.dataset_version import DatasetVersion
from app.models.dataset import Dataset
from app.models.user import User

from app.services.access_control import require_mri_access


def _can_read(
    experiment: Experiment,
    user: User,
) -> bool:
    return (
        user.role == "admin"
        or experiment.created_by_id == user.id
    )


def get_experiment(
    db: Session,
    experiment_id: UUID,
    user: User,
) -> Experiment:
    item = db.get(Experiment, experiment_id)

    if item is None or not _can_read(item, user):
        raise HTTPException(
            status_code=404,
            detail="Experiment not found",
        )

    return item


def list_experiments(
    db: Session,
    user: User,
) -> list[Experiment]:
    stmt = select(Experiment).order_by(
        Experiment.created_at.desc()
    )

    if user.role != "admin":
        stmt = stmt.where(
            Experiment.created_by_id == user.id
        )

    return list(db.scalars(stmt).all())


def create_experiment(
    db: Session,
    payload: dict,
    user: User,
) -> Experiment:
    if user.role not in {"admin", "researcher", "examiner"}:
        raise HTTPException(
            status_code=403,
            detail=(
                "Only admin, researcher, or examiner can create "
                "experiments"
            ),
        )

    registry_id = payload.get("model_registry_id")

    if registry_id is not None:
        from app.models.model_registry import ModelRegistry

        registry_entry = db.get(ModelRegistry, registry_id)
        if registry_entry is None:
            raise HTTPException(
                status_code=404,
                detail="Model registry entry not found",
            )
        if not registry_entry.is_active:
            raise HTTPException(
                status_code=409,
                detail=(
                    "Model registry entry is inactive and "
                    "cannot be used for a new experiment"
                ),
            )
        expected_registry_name = {
            "attention_unet": "Attention U-Net",
            "yolo11_seg": "YOLO11-Seg",
        }.get(payload.get("model_name"))
        if (
            expected_registry_name
            and registry_entry.model_name
            != expected_registry_name
        ):
            raise HTTPException(
                status_code=422,
                detail=(
                    "Selected registry entry does not match "
                    "the experiment model."
                ),
            )
        if not expected_registry_name:
            raise HTTPException(
                status_code=422,
                detail=(
                    "Registry links are only supported for "
                    "Attention U-Net or YOLO11-Seg experiments."
                ),
            )

    dataset_version_id = payload.get("dataset_version_id")

    if dataset_version_id is not None:
        version = db.get(
            DatasetVersion,
            dataset_version_id,
        )

        if version is None:
            raise HTTPException(
                status_code=404,
                detail="Dataset version not found",
            )

        dataset = db.get(
            Dataset,
            version.dataset_id,
        )

        if (
            user.role != "admin"
            and dataset
            and dataset.owner_id not in (None, user.id)
        ):
            raise HTTPException(
                status_code=404,
                detail="Dataset version not found",
            )

    values = dict(payload)

    if "model_parameters" in values:
        values["model_config"] = values.pop(
            "model_parameters"
        )

    item = Experiment(
        **values,
        created_by_id=user.id,
    )

    db.add(item)
    db.commit()
    db.refresh(item)

    return item


def update_experiment(
    db: Session,
    item: Experiment,
    payload: dict,
    user: User,
) -> Experiment:
    if (
        user.role not in {"admin", "researcher", "examiner"}
        or (
            user.role != "admin"
            and item.created_by_id != user.id
        )
    ):
        raise HTTPException(
            status_code=403,
            detail="Not allowed to update this experiment",
        )

    if item.status == "archived":
        raise HTTPException(
            status_code=409,
            detail="Archived experiments are read-only",
        )

    registry_id = payload.get("model_registry_id")
    if registry_id is not None:
        from app.models.model_registry import ModelRegistry
        registry_entry = db.get(ModelRegistry, registry_id)
        if (
            registry_entry is None
            or not registry_entry.is_active
        ):
            raise HTTPException(
                status_code=404,
                detail=(
                    "Active model registry entry not found"
                ),
            )
        target_model = payload.get(
            "model_name",
            item.model_name,
        )
        expected_registry_name = {
            "attention_unet": "Attention U-Net",
            "yolo11_seg": "YOLO11-Seg",
        }.get(target_model)
        if (
            not expected_registry_name
            or registry_entry.model_name
            != expected_registry_name
        ):
            raise HTTPException(
                status_code=422,
                detail=(
                    "Selected registry entry does not match "
                    "the experiment model."
                ),
            )

    dataset_version_id = payload.get("dataset_version_id")
    if dataset_version_id is not None:
        version = db.get(
            DatasetVersion,
            dataset_version_id,
        )
        if version is None:
            raise HTTPException(
                status_code=404,
                detail="Dataset version not found",
            )
        dataset = db.get(Dataset, version.dataset_id)
        if (
            user.role != "admin"
            and dataset
            and dataset.owner_id not in (None, user.id)
        ):
            raise HTTPException(
                status_code=404,
                detail="Dataset version not found",
            )

    for key, value in payload.items():
        if key == "model_parameters":
            key = "model_config"

        if (
            value is not None
            or key in {
                "description",
                "objective",
                "model_version",
                "model_registry_id",
                "dataset_version_id",
                "notes",
            }
        ):
            setattr(item, key, value)

    db.commit()
    db.refresh(item)

    return item


def add_experiment_run(
    db: Session,
    item: Experiment,
    segmentation_result_id: UUID,
    evaluation_result_id: UUID | None,
    notes: str | None,
    user: User,
) -> ExperimentRun:
    if (
        user.role not in {"admin", "researcher", "examiner"}
        or (
            user.role != "admin"
            and item.created_by_id != user.id
        )
    ):
        raise HTTPException(
            status_code=403,
            detail=(
                "Not allowed to add runs to this experiment"
            ),
        )

    result = db.get(
        SegmentationResult,
        segmentation_result_id,
    )

    if result is None:
        raise HTTPException(
            status_code=404,
            detail="Segmentation result not found",
        )

    mri = require_mri_access(
        db,
        user,
        result.image_id,
        action="evaluate",
    )

    evaluation = None

    if evaluation_result_id:
        evaluation = db.get(
            EvaluationResult,
            evaluation_result_id,
        )

        if (
            evaluation is None
            or evaluation.image_id != result.image_id
        ):
            raise HTTPException(
                status_code=404,
                detail=(
                    "Evaluation result not found for this image"
                ),
            )

    params = dict(result.parameters or {})

    params.update(
        {
            "model_name": result.model_name,
            "result_version": result.version,
        }
    )

    if item.dataset_version_id:
        params["dataset_version_id"] = str(
            item.dataset_version_id
        )

    metrics = (
        dict(evaluation.evaluation_data)
        if evaluation
        else {}
    )

    run = ExperimentRun(
        experiment_id=item.id,
        image_id=mri.id,
        segmentation_result_id=result.id,
        evaluation_result_id=(
            evaluation.id if evaluation else None
        ),
        status="completed",
        parameters_snapshot=params,
        metrics_snapshot=metrics,
        inference_time_ms=result.inference_time_ms,
        notes=notes,
        created_by_id=user.id,
    )

    db.add(run)
    db.commit()
    db.refresh(run)

    return run


def compare_experiments(
    db: Session,
    ids: list[UUID],
    user: User,
) -> list[dict]:
    if len(ids) < 2 or len(ids) > 10:
        raise HTTPException(
            status_code=422,
            detail="Select between 2 and 10 experiments",
        )

    results = []

    for experiment_id in ids:
        item = get_experiment(
            db,
            experiment_id,
            user,
        )

        runs = db.scalars(
            select(ExperimentRun)
            .where(
                ExperimentRun.experiment_id == item.id
            )
            .order_by(
                ExperimentRun.created_at.desc()
            )
        ).all()

        results.append(
            {
                "experiment": item,
                "runs": list(runs),
            }
        )

    return results
