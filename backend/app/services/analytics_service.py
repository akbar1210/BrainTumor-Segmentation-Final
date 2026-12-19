
from collections import defaultdict
from math import isfinite
from typing import Any

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.evaluation_result import EvaluationResult
from app.models.user import User
from app.services.access_control import require_mri_access


MODEL_NAMES = (
    "attention_unet",
    "yolo11_seg",
    "combined",
)

METRIC_NAMES = (
    "dice",
    "iou",
    "precision",
    "recall",
    "hausdorff_distance",
    "hd95",
)

CLASS_NAMES = {
    1: "Glioma",
    2: "Meningioma",
    3: "Pituitary",
}


def _valid_number(value: Any) -> float | None:
    if isinstance(value, bool):
        return None

    if not isinstance(value, (int, float)):
        return None

    result = float(value)

    if not isfinite(result):
        return None

    return result


def _average(values: list[float]) -> float | None:
    if not values:
        return None

    return round(
        sum(values) / len(values),
        6,
    )


def _new_metric_bucket() -> dict[str, list[float]]:
    return {
        metric: []
        for metric in METRIC_NAMES
    }


def _new_model_bucket() -> dict[str, Any]:
    return {
        "evaluation_count": 0,
        "image_ids": set(),
        "metrics": _new_metric_bucket(),
        "inference_times": [],
        "classes": defaultdict(
            lambda: {
                "class_name": "",
                "evaluation_count": 0,
                "metrics": _new_metric_bucket(),
            }
        ),
    }


def _aggregate_model(
    bucket: dict[str, Any],
) -> dict[str, Any]:
    metrics = bucket["metrics"]

    classes = []

    for class_id in sorted(bucket["classes"]):
        class_bucket = bucket["classes"][class_id]
        class_metrics = class_bucket["metrics"]

        classes.append({
            "class_id": class_id,
            "class_name": (
                class_bucket["class_name"]
                or CLASS_NAMES.get(
                    class_id,
                    f"Class {class_id}",
                )
            ),
            "evaluation_count": class_bucket[
                "evaluation_count"
            ],
            "avg_dice": _average(
                class_metrics["dice"]
            ),
            "avg_iou": _average(
                class_metrics["iou"]
            ),
            "avg_precision": _average(
                class_metrics["precision"]
            ),
            "avg_recall": _average(
                class_metrics["recall"]
            ),
            "avg_hausdorff_distance": _average(
                class_metrics["hausdorff_distance"]
            ),
            "avg_hd95": _average(
                class_metrics["hd95"]
            ),
        })

    inference_times = bucket["inference_times"]

    return {
        "evaluation_count": bucket["evaluation_count"],
        "image_count": len(bucket["image_ids"]),

        "avg_dice": _average(metrics["dice"]),
        "avg_iou": _average(metrics["iou"]),
        "avg_precision": _average(metrics["precision"]),
        "avg_recall": _average(metrics["recall"]),

        "avg_hausdorff_distance": _average(
            metrics["hausdorff_distance"]
        ),
        "avg_hd95": _average(metrics["hd95"]),
        "distance_unit": "pixels",

        "avg_inference_time_ms": _average(
            inference_times
        ),
        "min_inference_time_ms": (
            round(min(inference_times), 6)
            if inference_times
            else None
        ),
        "max_inference_time_ms": (
            round(max(inference_times), 6)
            if inference_times
            else None
        ),
        "inference_time_sample_count": len(
            inference_times
        ),

        "classes": classes,
    }


def get_aggregate_analytics(
    db: Session,
    user: User,
    start_datetime=None,
    end_datetime=None,
) -> dict[str, Any]:
    statement = select(
        EvaluationResult
    ).order_by(
        EvaluationResult.created_at.desc()
    )

    if start_datetime is not None:
        statement = statement.where(
            EvaluationResult.created_at >= start_datetime
        )

    if end_datetime is not None:
        statement = statement.where(
            EvaluationResult.created_at < end_datetime
        )

    records = list(
        db.scalars(statement).all()
    )

    buckets = {
        model_name: _new_model_bucket()
        for model_name in MODEL_NAMES
    }

    accessible_evaluation_ids = set()
    accessible_image_ids = set()

    total_model_evaluations = 0

    for record in records:
        try:
            require_mri_access(
                db=db,
                user=user,
                image_id=record.image_id,
                action="read",
            )

        except HTTPException as error:
            if error.status_code in (403, 404):
                continue
            raise

        evaluation_data = record.evaluation_data or {}

        if not isinstance(evaluation_data, dict):
            continue

        if evaluation_data.get("success") is not True:
            continue

        models = evaluation_data.get("models", {})

        if not isinstance(models, dict):
            continue

        record_has_valid_model = False

        for model_name in MODEL_NAMES:
            model_data = models.get(model_name)

            if not isinstance(model_data, dict):
                continue

            if model_data.get("success") is not True:
                continue

            metrics_data = model_data.get("metrics", {})

            if not isinstance(metrics_data, dict):
                continue

            macro_average = metrics_data.get(
                "macro_average",
                {},
            )

            if not isinstance(macro_average, dict):
                macro_average = {}

            bucket = buckets[model_name]

            bucket["evaluation_count"] += 1
            bucket["image_ids"].add(
                str(record.image_id)
            )

            total_model_evaluations += 1
            record_has_valid_model = True

            for metric_name in METRIC_NAMES:
                value = _valid_number(
                    macro_average.get(metric_name)
                )

                if value is not None:
                    bucket["metrics"][metric_name].append(
                        value
                    )

            prediction = model_data.get(
                "prediction",
                {},
            )

            if isinstance(prediction, dict):
                inference_time = _valid_number(
                    prediction.get("inference_time_ms")
                )

                if (
                    inference_time is not None
                    and inference_time >= 0
                ):
                    bucket["inference_times"].append(
                        inference_time
                    )

            class_metrics = metrics_data.get(
                "class_metrics",
                [],
            )

            if not isinstance(class_metrics, list):
                continue

            for class_metric in class_metrics:
                if not isinstance(class_metric, dict):
                    continue

                class_id = class_metric.get("class_id")

                if (
                    not isinstance(class_id, int)
                    or class_id not in CLASS_NAMES
                ):
                    continue

                class_bucket = bucket["classes"][class_id]

                class_bucket["class_name"] = (
                    class_metric.get("class_name")
                    or CLASS_NAMES[class_id]
                )

                class_bucket["evaluation_count"] += 1

                for metric_name in METRIC_NAMES:
                    value = _valid_number(
                        class_metric.get(metric_name)
                    )

                    if value is not None:
                        class_bucket["metrics"][
                            metric_name
                        ].append(value)

        if record_has_valid_model:
            accessible_evaluation_ids.add(record.id)
            accessible_image_ids.add(
                str(record.image_id)
            )

    return {
        "total_evaluations": len(
            accessible_evaluation_ids
        ),
        "total_model_evaluations": (
            total_model_evaluations
        ),
        "total_images_evaluated": len(
            accessible_image_ids
        ),
        "models": {
            model_name: _aggregate_model(bucket)
            for model_name, bucket in buckets.items()
        },
    }
