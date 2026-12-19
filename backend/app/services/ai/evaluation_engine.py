
from typing import Any
from uuid import UUID

import numpy as np
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.segmentation_result import SegmentationResult
from app.models.segmentation_version import SegmentationVersion

from app.services.segmentation_service import (
    decode_and_validate_mask,
    read_mask_file,
)

from app.services.ai.evaluation_metrics import (
    evaluate_binary_foreground_masks,
    evaluate_semantic_masks,
)


PREDICTION_MODELS = {
    "attention_unet",
    "yolo11_seg",
    "combined",
}

GROUND_TRUTH_TYPES = {
    "manual",
    "edited",
}


def _validate_image_dimensions(image) -> None:
    if (
        not image.width
        or not image.height
        or image.width <= 0
        or image.height <= 0
    ):
        raise ValueError(
            "Dimensi MRI tidak tersedia atau tidak valid."
        )


def _validate_result_pair(
    image,
    ground_truth_result,
    prediction_result,
) -> None:
    """
    Memvalidasi ground truth dan prediction sebelum membaca mask.
    """

    if ground_truth_result.result_type not in GROUND_TRUTH_TYPES:
        raise ValueError(
            "Ground truth harus berupa anotasi manual atau edited."
        )

    if ground_truth_result.model_name != "manual":
        raise ValueError(
            "Ground truth harus menggunakan model_name 'manual'."
        )

    if prediction_result.result_type != "prediction":
        raise ValueError(
            "Hasil prediksi harus bertipe prediction."
        )

    if prediction_result.model_name not in PREDICTION_MODELS:
        raise ValueError(
            "Model prediksi tidak didukung."
        )

    if ground_truth_result.image_id != image.id:
        raise ValueError(
            "Ground truth tidak berasal dari MRI yang sedang dievaluasi."
        )

    if prediction_result.image_id != image.id:
        raise ValueError(
            "Prediction tidak berasal dari MRI yang sedang dievaluasi."
        )


def _get_version_snapshot(
    db: Session,
    result: SegmentationResult,
    version_number: int,
) -> SegmentationVersion:
    """
    Mengambil snapshot mask berdasarkan nomor versi tertentu.
    """

    if version_number < 1:
        raise ValueError(
            "Nomor versi segmentasi harus lebih besar dari 0."
        )

    statement = (
        select(SegmentationVersion)
        .where(
            SegmentationVersion.segmentation_result_id == result.id,
            SegmentationVersion.version_number == version_number,
        )
    )

    snapshot = db.scalars(statement).first()

    if snapshot is None:
        raise LookupError(
            f"Snapshot segmentasi versi {version_number} "
            f"tidak ditemukan untuk hasil {result.id}."
        )

    if snapshot.segmentation_result_id != result.id:
        raise ValueError(
            "Snapshot versi tidak sesuai dengan hasil segmentasi."
        )

    return snapshot


def load_stored_mask(
    result,
    image,
    version: SegmentationVersion | None = None,
) -> np.ndarray:
    """
    Membaca dan memvalidasi mask tersimpan.

    Jika version diberikan:
        Menggunakan mask_path dari snapshot historis.

    Jika version tidak diberikan:
        Menggunakan result.mask_path untuk kompatibilitas lama.
    """

    _validate_image_dimensions(image)

    if version is not None:
        if version.segmentation_result_id != result.id:
            raise ValueError(
                "Snapshot versi tidak sesuai dengan hasil segmentasi."
            )

        mask_path = version.mask_path
    else:
        mask_path = result.mask_path

    if not mask_path:
        raise FileNotFoundError(
            "Path file mask tidak tersedia."
        )

    encoded_mask = read_mask_file(mask_path)

    return decode_and_validate_mask(
        encoded=encoded_mask,
        expected_width=image.width,
        expected_height=image.height,
    )


def _build_result_metadata(
    result,
    version_number: int,
    version_snapshot: SegmentationVersion | None = None,
) -> dict[str, Any]:
    metadata = {
        "result_id": str(result.id),
        "model_name": result.model_name,
        "result_type": result.result_type,
        "version": version_number,
    }

    if version_snapshot is not None:
        metadata["version_id"] = str(
            version_snapshot.id
        )

    if hasattr(result, "inference_time_ms"):
        metadata["inference_time_ms"] = (
            result.inference_time_ms
        )

    if hasattr(result, "confidence"):
        metadata["confidence"] = result.confidence

    return metadata


def _evaluate_loaded_masks(
    image,
    ground_truth_result,
    prediction_result,
    ground_truth_mask: np.ndarray,
    prediction_mask: np.ndarray,
    ground_truth_version: int,
    prediction_version: int,
    ground_truth_snapshot: SegmentationVersion | None = None,
    prediction_snapshot: SegmentationVersion | None = None,
) -> dict[str, Any]:
    """
    Menghitung metrik dari dua mask yang sudah dimuat.
    """

    # Attention U-Net is persisted as binary foreground (0/1), not as
    # Glioma/Meningioma/Pituitary. Compare it against any non-background
    # ground-truth label so class ID 1 is never misreported as Glioma.
    if prediction_result.model_name == "attention_unet":
        metrics = evaluate_binary_foreground_masks(
            ground_truth_mask,
            prediction_mask,
        )
    else:
        metrics = evaluate_semantic_masks(
            ground_truth_mask,
            prediction_mask,
        )

    ground_truth_metadata = _build_result_metadata(
        result=ground_truth_result,
        version_number=ground_truth_version,
        version_snapshot=ground_truth_snapshot,
    )

    prediction_metadata = _build_result_metadata(
        result=prediction_result,
        version_number=prediction_version,
        version_snapshot=prediction_snapshot,
    )

    return {
        "success": True,
        "image_id": str(image.id),
        "ground_truth": ground_truth_metadata,
        "prediction": prediction_metadata,
        "metrics": metrics,
    }


def _resolve_locked_results(
    db: Session,
    results: list,
) -> dict[UUID, SegmentationResult]:
    """
    Mengunci seluruh hasil segmentasi dalam urutan ID konsisten.

    Ini membantu mencegah evaluasi membaca mask_path dan version
    dari keadaan yang berubah di tengah proses.
    """

    result_ids = sorted(
        {result.id for result in results},
        key=str,
    )

    statement = (
        select(SegmentationResult)
        .where(
            SegmentationResult.id.in_(result_ids)
        )
        .order_by(
            SegmentationResult.id
        )
        .with_for_update()
        .execution_options(
            populate_existing=True,
        )
    )

    locked_results = db.scalars(statement).all()

    result_map = {
        result.id: result
        for result in locked_results
    }

    missing_ids = set(result_ids) - set(result_map)

    if missing_ids:
        raise LookupError(
            "Salah satu hasil segmentasi tidak ditemukan."
        )

    return result_map


def _evaluate_with_database(
    db: Session,
    image,
    ground_truth_result,
    prediction_result,
    ground_truth_version: int | None = None,
    prediction_version: int | None = None,
) -> dict[str, Any]:
    """
    Evaluasi satu prediction menggunakan snapshot versi database.
    """

    result_map = _resolve_locked_results(
        db=db,
        results=[
            ground_truth_result,
            prediction_result,
        ],
    )

    ground_truth = result_map[ground_truth_result.id]
    prediction = result_map[prediction_result.id]

    _validate_result_pair(
        image=image,
        ground_truth_result=ground_truth,
        prediction_result=prediction,
    )

    selected_ground_truth_version = (
        ground_truth_version
        if ground_truth_version is not None
        else ground_truth.version
    )

    selected_prediction_version = (
        prediction_version
        if prediction_version is not None
        else prediction.version
    )

    ground_truth_snapshot = _get_version_snapshot(
        db=db,
        result=ground_truth,
        version_number=selected_ground_truth_version,
    )

    prediction_snapshot = _get_version_snapshot(
        db=db,
        result=prediction,
        version_number=selected_prediction_version,
    )

    ground_truth_mask = load_stored_mask(
        ground_truth,
        image,
        ground_truth_snapshot,
    )

    prediction_mask = load_stored_mask(
        prediction,
        image,
        prediction_snapshot,
    )

    return _evaluate_loaded_masks(
        image=image,
        ground_truth_result=ground_truth,
        prediction_result=prediction,
        ground_truth_mask=ground_truth_mask,
        prediction_mask=prediction_mask,
        ground_truth_version=selected_ground_truth_version,
        prediction_version=selected_prediction_version,
        ground_truth_snapshot=ground_truth_snapshot,
        prediction_snapshot=prediction_snapshot,
    )


def evaluate_segmentation_results(
    image,
    ground_truth_result,
    prediction_result,
    db: Session | None = None,
    ground_truth_version: int | None = None,
    prediction_version: int | None = None,
) -> dict[str, Any]:
    """
    Mengevaluasi satu hasil prediksi terhadap ground truth.

    Pemanggilan lama:
        evaluate_segmentation_results(
            image,
            ground_truth,
            prediction,
        )

    Pemanggilan version-aware:
        evaluate_segmentation_results(
            image,
            ground_truth,
            prediction,
            db=db,
            ground_truth_version=1,
            prediction_version=2,
        )
    """

    if db is not None:
        return _evaluate_with_database(
            db=db,
            image=image,
            ground_truth_result=ground_truth_result,
            prediction_result=prediction_result,
            ground_truth_version=ground_truth_version,
            prediction_version=prediction_version,
        )

    # Kompatibilitas pemanggilan lama.
    _validate_result_pair(
        image=image,
        ground_truth_result=ground_truth_result,
        prediction_result=prediction_result,
    )

    _validate_image_dimensions(image)

    ground_truth_mask = load_stored_mask(
        ground_truth_result,
        image,
    )

    prediction_mask = load_stored_mask(
        prediction_result,
        image,
    )

    selected_ground_truth_version = (
        ground_truth_version
        if ground_truth_version is not None
        else ground_truth_result.version
    )

    selected_prediction_version = (
        prediction_version
        if prediction_version is not None
        else prediction_result.version
    )

    return _evaluate_loaded_masks(
        image=image,
        ground_truth_result=ground_truth_result,
        prediction_result=prediction_result,
        ground_truth_mask=ground_truth_mask,
        prediction_mask=prediction_mask,
        ground_truth_version=selected_ground_truth_version,
        prediction_version=selected_prediction_version,
    )


def compare_saved_predictions(
    image,
    ground_truth_result,
    predictions,
    db: Session | None = None,
    ground_truth_version: int | None = None,
    prediction_versions: dict[UUID, int] | None = None,
) -> dict[str, Any]:
    """
    Membandingkan satu atau dua model terhadap ground truth.

    Pemanggilan lama:
        compare_saved_predictions(
            image,
            ground_truth,
            predictions,
        )

    Pemanggilan version-aware:
        compare_saved_predictions(
            image,
            ground_truth,
            predictions,
            db=db,
            ground_truth_version=2,
            prediction_versions={
                prediction_id: 1,
            },
        )
    """

    if not predictions:
        raise ValueError(
            "Tidak ada hasil prediksi untuk dibandingkan."
        )

    if len(predictions) > 2:
        raise ValueError(
            "Evaluasi hanya mendukung maksimal dua hasil prediksi."
        )

    prediction_ids = [
        prediction.id
        for prediction in predictions
    ]

    if len(set(prediction_ids)) != len(prediction_ids):
        raise ValueError(
            "ID hasil prediksi tidak boleh duplikat."
        )

    model_names = [
        prediction.model_name
        for prediction in predictions
    ]

    if len(set(model_names)) != len(model_names):
        raise ValueError(
            "Tidak boleh membandingkan lebih dari satu hasil prediksi "
            "dari model yang sama."
        )

    for prediction in predictions:
        _validate_result_pair(
            image=image,
            ground_truth_result=ground_truth_result,
            prediction_result=prediction,
        )

    prediction_versions = prediction_versions or {}

    unknown_version_ids = (
        set(prediction_versions.keys())
        - set(prediction_ids)
    )

    if unknown_version_ids:
        raise ValueError(
            "Versi prediksi diberikan untuk ID yang tidak "
            "terdapat dalam daftar prediksi."
        )

    # --------------------------------------------------
    # Mode kompatibilitas lama: tanpa database.
    # --------------------------------------------------

    if db is None:
        results = {}

        for prediction in predictions:
            results[prediction.model_name] = (
                evaluate_segmentation_results(
                    image=image,
                    ground_truth_result=ground_truth_result,
                    prediction_result=prediction,
                    ground_truth_version=ground_truth_version,
                    prediction_version=prediction_versions.get(
                        prediction.id
                    ),
                )
            )

        selected_ground_truth_version = (
            ground_truth_version
            if ground_truth_version is not None
            else ground_truth_result.version
        )

        return {
            "success": True,
            "evaluation_type": "model_comparison",
            "image_id": str(image.id),
            "ground_truth_result_id": str(
                ground_truth_result.id
            ),
            "ground_truth_version": selected_ground_truth_version,
            "ground_truth": {
                "result_id": str(ground_truth_result.id),
                "version": selected_ground_truth_version,
            },
            "models": results,
        }

    # --------------------------------------------------
    # Mode version-aware: database dan snapshot.
    # --------------------------------------------------

    result_map = _resolve_locked_results(
        db=db,
        results=[
            ground_truth_result,
            *predictions,
        ],
    )

    locked_ground_truth = result_map[
        ground_truth_result.id
    ]

    locked_predictions = [
        result_map[prediction.id]
        for prediction in predictions
    ]

    for prediction in locked_predictions:
        _validate_result_pair(
            image=image,
            ground_truth_result=locked_ground_truth,
            prediction_result=prediction,
        )

    selected_ground_truth_version = (
        ground_truth_version
        if ground_truth_version is not None
        else locked_ground_truth.version
    )

    ground_truth_snapshot = _get_version_snapshot(
        db=db,
        result=locked_ground_truth,
        version_number=selected_ground_truth_version,
    )

    ground_truth_mask = load_stored_mask(
        locked_ground_truth,
        image,
        ground_truth_snapshot,
    )

    results = {}

    for prediction in locked_predictions:
        selected_prediction_version = (
            prediction_versions.get(prediction.id)
            if prediction.id in prediction_versions
            else prediction.version
        )

        prediction_snapshot = _get_version_snapshot(
            db=db,
            result=prediction,
            version_number=selected_prediction_version,
        )

        prediction_mask = load_stored_mask(
            prediction,
            image,
            prediction_snapshot,
        )

        results[prediction.model_name] = (
            _evaluate_loaded_masks(
                image=image,
                ground_truth_result=locked_ground_truth,
                prediction_result=prediction,
                ground_truth_mask=ground_truth_mask,
                prediction_mask=prediction_mask,
                ground_truth_version=selected_ground_truth_version,
                prediction_version=selected_prediction_version,
                ground_truth_snapshot=ground_truth_snapshot,
                prediction_snapshot=prediction_snapshot,
            )
        )

    return {
        "success": True,
        "evaluation_type": "model_comparison",
        "image_id": str(image.id),
        "ground_truth_result_id": str(
            locked_ground_truth.id
        ),
        "ground_truth_version": selected_ground_truth_version,
        "ground_truth": {
            "result_id": str(locked_ground_truth.id),
            "version": selected_ground_truth_version,
            "version_id": str(ground_truth_snapshot.id),
        },
        "models": results,
    }
