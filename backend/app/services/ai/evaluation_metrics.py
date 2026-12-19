from typing import Any

import numpy as np
from scipy.ndimage import binary_erosion, distance_transform_edt


APP_CLASSES = {
    0: "Background",
    1: "Glioma",
    2: "Meningioma",
    3: "Pituitary",
}

TUMOR_CLASS_IDS = (1, 2, 3)

METRIC_NAMES = (
    "dice",
    "iou",
    "precision",
    "recall",
    "specificity",
    "hausdorff_distance",
    "hd95",
)


def _validate_mask(
    mask: np.ndarray,
    name: str,
) -> np.ndarray:
    array = np.asarray(mask)

    if array.ndim != 2:
        raise ValueError(
            f"{name} harus berupa mask 2D. "
            f"Dimensi diterima: {array.shape}"
        )

    if array.size == 0:
        raise ValueError(
            f"{name} tidak boleh kosong."
        )

    if not np.issubdtype(array.dtype, np.integer):
        raise ValueError(
            f"{name} harus menggunakan tipe data integer."
        )

    detected_ids = set(np.unique(array).tolist())
    invalid_ids = detected_ids - set(APP_CLASSES)

    if invalid_ids:
        raise ValueError(
            f"{name} memiliki ID kelas tidak valid: "
            f"{sorted(invalid_ids)}"
        )

    return array.astype(np.uint8, copy=False)


def _validate_pixel_spacing(
    pixel_spacing_yx: tuple[float, float],
) -> tuple[float, float]:
    if (
        not isinstance(pixel_spacing_yx, (tuple, list))
        or len(pixel_spacing_yx) != 2
    ):
        raise ValueError(
            "pixel_spacing_yx harus berisi dua nilai: "
            "(spacing_y, spacing_x)."
        )

    spacing = tuple(
        float(value)
        for value in pixel_spacing_yx
    )

    if any(
        not np.isfinite(value) or value <= 0
        for value in spacing
    ):
        raise ValueError(
            "Pixel spacing harus berupa angka positif dan finite."
        )

    return spacing


def _safe_divide(
    numerator: int,
    denominator: int,
) -> float | None:
    if denominator == 0:
        return None

    return float(numerator / denominator)


def _calculate_surface_distances(
    ground_truth: np.ndarray,
    prediction: np.ndarray,
    pixel_spacing_yx: tuple[float, float] = (1.0, 1.0),
) -> dict[str, Any]:
    """
    Menghitung symmetric Hausdorff Distance dan HD95.

    HD:
        Nilai maksimum dari jarak permukaan dua arah.

    HD95:
        Persentil ke-95 dari gabungan jarak permukaan
        ground truth ke prediction dan sebaliknya.

    Jika salah satu mask kosong, jarak tidak dihitung
    dan status menjelaskan penyebabnya.
    """

    gt = np.asarray(ground_truth, dtype=bool)
    pred = np.asarray(prediction, dtype=bool)

    gt_has_pixels = bool(np.any(gt))
    pred_has_pixels = bool(np.any(pred))

    if not gt_has_pixels and not pred_has_pixels:
        return {
            "hausdorff_distance": None,
            "hd95": None,
            "distance_status": "both_empty",
        }

    if not gt_has_pixels:
        return {
            "hausdorff_distance": None,
            "hd95": None,
            "distance_status": "empty_ground_truth",
        }

    if not pred_has_pixels:
        return {
            "hausdorff_distance": None,
            "hd95": None,
            "distance_status": "empty_prediction",
        }

    structure = np.ones(
        (3, 3),
        dtype=bool,
    )

    gt_surface = gt & ~binary_erosion(
        gt,
        structure=structure,
        border_value=0,
    )

    pred_surface = pred & ~binary_erosion(
        pred,
        structure=structure,
        border_value=0,
    )

    distance_to_prediction = distance_transform_edt(
        ~pred_surface,
        sampling=pixel_spacing_yx,
    )

    distance_to_ground_truth = distance_transform_edt(
        ~gt_surface,
        sampling=pixel_spacing_yx,
    )

    gt_to_pred = distance_to_prediction[gt_surface]
    pred_to_gt = distance_to_ground_truth[pred_surface]

    if gt_to_pred.size == 0 or pred_to_gt.size == 0:
        return {
            "hausdorff_distance": None,
            "hd95": None,
            "distance_status": "invalid_surface",
        }

    symmetric_distances = np.concatenate(
        [gt_to_pred, pred_to_gt]
    )

    hausdorff_distance = max(
        float(np.max(gt_to_pred)),
        float(np.max(pred_to_gt)),
    )

    hd95 = float(
        np.percentile(
            symmetric_distances,
            95,
        )
    )

    return {
        "hausdorff_distance": hausdorff_distance,
        "hd95": hd95,
        "distance_status": "valid",
    }


def _calculate_class_metrics(
    ground_truth: np.ndarray,
    prediction: np.ndarray,
    class_id: int,
    pixel_spacing_yx: tuple[float, float] = (1.0, 1.0),
) -> dict[str, Any]:
    gt_positive = ground_truth == class_id
    pred_positive = prediction == class_id

    tp = int(
        np.count_nonzero(
            gt_positive & pred_positive
        )
    )

    fp = int(
        np.count_nonzero(
            ~gt_positive & pred_positive
        )
    )

    fn = int(
        np.count_nonzero(
            gt_positive & ~pred_positive
        )
    )

    tn = int(
        np.count_nonzero(
            ~gt_positive & ~pred_positive
        )
    )

    dice = _safe_divide(
        2 * tp,
        2 * tp + fp + fn,
    )

    iou = _safe_divide(
        tp,
        tp + fp + fn,
    )

    precision = _safe_divide(
        tp,
        tp + fp,
    )

    recall = _safe_divide(
        tp,
        tp + fn,
    )

    specificity = _safe_divide(
        tn,
        tn + fp,
    )

    surface_metrics = _calculate_surface_distances(
        gt_positive,
        pred_positive,
        pixel_spacing_yx=pixel_spacing_yx,
    )

    return {
        "class_id": class_id,
        "class_name": APP_CLASSES[class_id],

        "dice": dice,
        "iou": iou,
        "precision": precision,
        "recall": recall,
        "specificity": specificity,

        "hausdorff_distance": surface_metrics[
            "hausdorff_distance"
        ],
        "hd95": surface_metrics["hd95"],
        "distance_status": surface_metrics[
            "distance_status"
        ],

        "true_positive": tp,
        "false_positive": fp,
        "false_negative": fn,
        "true_negative": tn,

        "ground_truth_pixels": tp + fn,
        "predicted_pixels": tp + fp,
    }


def _average_metrics(
    class_metrics: list[dict[str, Any]],
) -> dict[str, float | None]:
    averages: dict[str, float | None] = {}

    for metric_name in METRIC_NAMES:
        values = [
            item[metric_name]
            for item in class_metrics
            if item.get(metric_name) is not None
        ]

        averages[metric_name] = (
            float(np.mean(values))
            if values
            else None
        )

    return averages


def _calculate_micro_average(
    class_metrics: list[dict[str, Any]],
) -> dict[str, float | None]:
    tp = sum(
        item["true_positive"]
        for item in class_metrics
    )

    fp = sum(
        item["false_positive"]
        for item in class_metrics
    )

    fn = sum(
        item["false_negative"]
        for item in class_metrics
    )

    return {
        "dice": _safe_divide(
            2 * tp,
            2 * tp + fp + fn,
        ),
        "iou": _safe_divide(
            tp,
            tp + fp + fn,
        ),
        "precision": _safe_divide(
            tp,
            tp + fp,
        ),
        "recall": _safe_divide(
            tp,
            tp + fn,
        ),
    }


def _calculate_confusion_matrix(
    ground_truth: np.ndarray,
    prediction: np.ndarray,
) -> list[list[int]]:
    num_classes = len(APP_CLASSES)

    encoded = (
        ground_truth.ravel() * num_classes
        + prediction.ravel()
    )

    matrix = np.bincount(
        encoded,
        minlength=num_classes * num_classes,
    ).reshape(
        num_classes,
        num_classes,
    )

    return matrix.astype(int).tolist()


def evaluate_semantic_masks(
    ground_truth: np.ndarray,
    prediction: np.ndarray,
    pixel_spacing_yx: tuple[float, float] = (1.0, 1.0),
) -> dict[str, Any]:
    """
    Mengevaluasi semantic segmentation mask.

    Mask:
        0 Background
        1 Glioma
        2 Meningioma
        3 Pituitary

    pixel_spacing_yx:
        (spacing_y, spacing_x).
        Default (1, 1) menghasilkan satuan pixel.
    """

    gt = _validate_mask(
        ground_truth,
        "Ground truth",
    )

    pred = _validate_mask(
        prediction,
        "Prediction",
    )

    if gt.shape != pred.shape:
        raise ValueError(
            "Ukuran ground truth dan prediction harus sama. "
            f"Ground truth: {gt.shape}, "
            f"Prediction: {pred.shape}"
        )

    spacing = _validate_pixel_spacing(
        pixel_spacing_yx
    )

    class_metrics = [
        _calculate_class_metrics(
            ground_truth=gt,
            prediction=pred,
            class_id=class_id,
            pixel_spacing_yx=spacing,
        )
        for class_id in TUMOR_CLASS_IDS
    ]

    confusion_matrix = _calculate_confusion_matrix(
        gt,
        pred,
    )

    total_pixels = int(gt.size)

    correct_pixels = int(
        np.count_nonzero(gt == pred)
    )

    pixel_accuracy = _safe_divide(
        correct_pixels,
        total_pixels,
    )

    return {
        "success": True,
        "evaluation_type": "semantic_segmentation",

        "image": {
            "width": int(gt.shape[1]),
            "height": int(gt.shape[0]),
            "total_pixels": total_pixels,
        },

        "class_mapping": {
            str(class_id): class_name
            for class_id, class_name in APP_CLASSES.items()
        },

        "surface_distance": {
            "unit": "pixels",
            "method": "symmetric_euclidean_boundary_distance",
            "hd95_percentile": 95,
            "pixel_spacing_yx": list(spacing),
        },

        "class_metrics": class_metrics,

        "macro_average": _average_metrics(
            class_metrics
        ),

        "micro_average": _calculate_micro_average(
            class_metrics
        ),

        "pixel_accuracy": pixel_accuracy,

        "correct_pixels": correct_pixels,
        "incorrect_pixels": (
            total_pixels - correct_pixels
        ),

        "confusion_matrix": {
            "labels": [
                APP_CLASSES[class_id]
                for class_id in APP_CLASSES
            ],
            "rows": confusion_matrix,
            "row_definition": "ground_truth",
            "column_definition": "prediction",
        },
    }


def evaluate_binary_foreground_masks(
    ground_truth: np.ndarray,
    prediction: np.ndarray,
    pixel_spacing_yx: tuple[float, float] = (1.0, 1.0),
) -> dict[str, Any]:
    """Evaluate binary tumor foreground without inventing tumor subtypes.

    Attention U-Net's persisted output is a binary foreground mask. Ground
    truth labels 1/2/3 are therefore collapsed to foreground for this model
    only; class identity metrics remain reserved for semantic predictions.
    """
    gt = _validate_mask(ground_truth, "Ground truth") > 0
    pred = _validate_mask(prediction, "Prediction") > 0

    if gt.shape != pred.shape:
        raise ValueError(
            "Ukuran ground truth dan prediction harus sama. "
            f"Ground truth: {gt.shape}, Prediction: {pred.shape}"
        )

    spacing = _validate_pixel_spacing(pixel_spacing_yx)
    gt_binary = gt.astype(np.uint8)
    pred_binary = pred.astype(np.uint8)
    foreground_metrics = _calculate_class_metrics(
        gt_binary, pred_binary, class_id=1, pixel_spacing_yx=spacing
    )
    foreground_metrics["class_name"] = "Tumor foreground (binary)"

    total_pixels = int(gt_binary.size)
    correct_pixels = int(np.count_nonzero(gt_binary == pred_binary))
    tp = int(np.count_nonzero(gt & pred))
    fp = int(np.count_nonzero(~gt & pred))
    fn = int(np.count_nonzero(gt & ~pred))
    tn = int(np.count_nonzero(~gt & ~pred))
    confusion = [[tn, fp], [fn, tp]]

    return {
        "success": True,
        "evaluation_type": "binary_foreground_segmentation",
        "image": {
            "width": int(gt_binary.shape[1]),
            "height": int(gt_binary.shape[0]),
            "total_pixels": total_pixels,
        },
        "class_mapping": {
            "0": "Background",
            "1": "Tumor foreground (binary)",
        },
        "surface_distance": {
            "unit": "pixels",
            "method": "symmetric_euclidean_boundary_distance",
            "hd95_percentile": 95,
            "pixel_spacing_yx": list(spacing),
        },
        "class_metrics": [foreground_metrics],
        "macro_average": _average_metrics([foreground_metrics]),
        "micro_average": {
            "dice": _safe_divide(2 * tp, 2 * tp + fp + fn),
            "iou": _safe_divide(tp, tp + fp + fn),
            "precision": _safe_divide(tp, tp + fp),
            "recall": _safe_divide(tp, tp + fn),
        },
        "pixel_accuracy": _safe_divide(correct_pixels, total_pixels),
        "correct_pixels": correct_pixels,
        "incorrect_pixels": total_pixels - correct_pixels,
        "confusion_matrix": {
            "labels": ["Background", "Tumor foreground (binary)"],
            "rows": confusion,
            "row_definition": "ground_truth",
            "column_definition": "prediction",
        },
    }
