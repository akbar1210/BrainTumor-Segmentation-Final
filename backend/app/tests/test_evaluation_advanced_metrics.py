
import numpy as np
import pytest

from app.services.ai.evaluation_metrics import (
    evaluate_semantic_masks,
)


def get_class_metric(result, class_id):
    return next(
        item
        for item in result["class_metrics"]
        if item["class_id"] == class_id
    )


def test_identical_masks_have_zero_surface_distance():
    mask = np.zeros((8, 8), dtype=np.uint8)
    mask[2:5, 2:5] = 1

    result = evaluate_semantic_masks(
        ground_truth=mask,
        prediction=mask.copy(),
    )

    glioma = get_class_metric(result, 1)

    assert glioma["hausdorff_distance"] == 0.0
    assert glioma["hd95"] == 0.0
    assert glioma["distance_status"] == "valid"


def test_shifted_masks_have_positive_surface_distance():
    ground_truth = np.zeros((8, 8), dtype=np.uint8)
    prediction = np.zeros((8, 8), dtype=np.uint8)

    ground_truth[3, 2] = 1
    prediction[3, 3] = 1

    result = evaluate_semantic_masks(
        ground_truth,
        prediction,
    )

    glioma = get_class_metric(result, 1)

    assert glioma["hausdorff_distance"] == pytest.approx(1.0)
    assert glioma["hd95"] == pytest.approx(1.0)
    assert glioma["distance_status"] == "valid"


def test_pixel_spacing_changes_distance_scale():
    ground_truth = np.zeros((8, 8), dtype=np.uint8)
    prediction = np.zeros((8, 8), dtype=np.uint8)

    ground_truth[3, 2] = 1
    prediction[3, 3] = 1

    result = evaluate_semantic_masks(
        ground_truth,
        prediction,
        pixel_spacing_yx=(1.0, 2.0),
    )

    glioma = get_class_metric(result, 1)

    assert glioma["hausdorff_distance"] == pytest.approx(2.0)
    assert glioma["hd95"] == pytest.approx(2.0)


def test_both_empty_class_has_undefined_distance():
    ground_truth = np.zeros((8, 8), dtype=np.uint8)
    prediction = np.zeros((8, 8), dtype=np.uint8)

    result = evaluate_semantic_masks(
        ground_truth,
        prediction,
    )

    glioma = get_class_metric(result, 1)

    assert glioma["hausdorff_distance"] is None
    assert glioma["hd95"] is None
    assert glioma["distance_status"] == "both_empty"


def test_empty_ground_truth_has_undefined_distance():
    ground_truth = np.zeros((8, 8), dtype=np.uint8)
    prediction = np.zeros((8, 8), dtype=np.uint8)

    prediction[3:5, 3:5] = 1

    result = evaluate_semantic_masks(
        ground_truth,
        prediction,
    )

    glioma = get_class_metric(result, 1)

    assert glioma["hausdorff_distance"] is None
    assert glioma["hd95"] is None
    assert glioma["distance_status"] == "empty_ground_truth"


def test_empty_prediction_has_undefined_distance():
    ground_truth = np.zeros((8, 8), dtype=np.uint8)
    prediction = np.zeros((8, 8), dtype=np.uint8)

    ground_truth[3:5, 3:5] = 1

    result = evaluate_semantic_masks(
        ground_truth,
        prediction,
    )

    glioma = get_class_metric(result, 1)

    assert glioma["hausdorff_distance"] is None
    assert glioma["hd95"] is None
    assert glioma["distance_status"] == "empty_prediction"


def test_macro_average_contains_surface_metrics():
    mask = np.zeros((8, 8), dtype=np.uint8)
    mask[2:5, 2:5] = 1

    result = evaluate_semantic_masks(
        mask,
        mask.copy(),
    )

    macro = result["macro_average"]

    assert macro["hausdorff_distance"] == 0.0
    assert macro["hd95"] == 0.0


def test_invalid_pixel_spacing_is_rejected():
    mask = np.zeros((8, 8), dtype=np.uint8)

    with pytest.raises(
        ValueError,
        match="Pixel spacing harus",
    ):
        evaluate_semantic_masks(
            mask,
            mask.copy(),
            pixel_spacing_yx=(1.0, 0.0),
        )
