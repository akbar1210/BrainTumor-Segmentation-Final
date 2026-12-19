import numpy as np
import pytest

from app.services.ai.evaluation_metrics import (
    APP_CLASSES,
    TUMOR_CLASS_IDS,
    evaluate_binary_foreground_masks,
    evaluate_semantic_masks,
)


def test_class_mapping_is_correct():
    assert APP_CLASSES == {
        0: "Background",
        1: "Glioma",
        2: "Meningioma",
        3: "Pituitary",
    }

    assert TUMOR_CLASS_IDS == (1, 2, 3)


def test_identical_masks_have_perfect_metrics():
    mask = np.array(
        [
            [0, 1],
            [2, 3],
        ],
        dtype=np.uint8,
    )

    result = evaluate_semantic_masks(
        ground_truth=mask,
        prediction=mask.copy(),
    )

    assert result["success"] is True
    assert result["evaluation_type"] == "semantic_segmentation"

    assert result["image"]["width"] == 2
    assert result["image"]["height"] == 2
    assert result["image"]["total_pixels"] == 4

    assert result["pixel_accuracy"] == 1.0
    assert result["correct_pixels"] == 4
    assert result["incorrect_pixels"] == 0

    for item in result["class_metrics"]:
        assert item["dice"] == 1.0
        assert item["iou"] == 1.0
        assert item["precision"] == 1.0
        assert item["recall"] == 1.0
        assert item["specificity"] == 1.0

    # Macro average untuk metrik overlap dan klasifikasi.
    for metric_name in (
        "dice",
        "iou",
        "precision",
        "recall",
        "specificity",
    ):
        assert result["macro_average"][metric_name] == 1.0

    # Jarak batas harus nol jika mask identik.
    assert result["macro_average"]["hausdorff_distance"] == 0.0
    assert result["macro_average"]["hd95"] == 0.0

    # Micro average.
    for metric in result["micro_average"].values():
        assert metric == 1.0


def test_class_metrics_are_calculated_correctly():
    ground_truth = np.array(
        [
            [0, 1],
            [2, 3],
        ],
        dtype=np.uint8,
    )

    prediction = np.array(
        [
            [0, 2],
            [2, 0],
        ],
        dtype=np.uint8,
    )

    result = evaluate_semantic_masks(
        ground_truth,
        prediction,
    )

    metrics = {
        item["class_id"]: item
        for item in result["class_metrics"]
    }

    # Glioma
    glioma = metrics[1]

    assert glioma["true_positive"] == 0
    assert glioma["false_positive"] == 0
    assert glioma["false_negative"] == 1
    assert glioma["true_negative"] == 3

    assert glioma["dice"] == 0.0
    assert glioma["iou"] == 0.0
    assert glioma["precision"] is None
    assert glioma["recall"] == 0.0
    assert glioma["specificity"] == 1.0

    # Meningioma
    meningioma = metrics[2]

    assert meningioma["true_positive"] == 1
    assert meningioma["false_positive"] == 1
    assert meningioma["false_negative"] == 0
    assert meningioma["true_negative"] == 2

    assert meningioma["dice"] == pytest.approx(2 / 3)
    assert meningioma["iou"] == 0.5
    assert meningioma["precision"] == 0.5
    assert meningioma["recall"] == 1.0
    assert meningioma["specificity"] == pytest.approx(2 / 3)

    # Pituitary
    pituitary = metrics[3]

    assert pituitary["true_positive"] == 0
    assert pituitary["false_positive"] == 0
    assert pituitary["false_negative"] == 1
    assert pituitary["true_negative"] == 3

    assert pituitary["dice"] == 0.0
    assert pituitary["iou"] == 0.0
    assert pituitary["precision"] is None
    assert pituitary["recall"] == 0.0
    assert pituitary["specificity"] == 1.0


def test_micro_average_is_correct():
    ground_truth = np.array(
        [
            [0, 1],
            [2, 3],
        ],
        dtype=np.uint8,
    )

    prediction = np.array(
        [
            [0, 2],
            [2, 0],
        ],
        dtype=np.uint8,
    )

    result = evaluate_semantic_masks(
        ground_truth,
        prediction,
    )

    micro = result["micro_average"]

    assert micro["dice"] == pytest.approx(0.4)
    assert micro["iou"] == pytest.approx(0.25)
    assert micro["precision"] == 0.5
    assert micro["recall"] == pytest.approx(1 / 3)


def test_pixel_accuracy_is_correct():
    ground_truth = np.array(
        [
            [0, 1],
            [2, 3],
        ],
        dtype=np.uint8,
    )

    prediction = np.array(
        [
            [0, 2],
            [2, 0],
        ],
        dtype=np.uint8,
    )

    result = evaluate_semantic_masks(
        ground_truth,
        prediction,
    )

    assert result["pixel_accuracy"] == 0.5
    assert result["correct_pixels"] == 2
    assert result["incorrect_pixels"] == 2


def test_confusion_matrix_is_correct():
    ground_truth = np.array(
        [
            [0, 1],
            [2, 3],
        ],
        dtype=np.uint8,
    )

    prediction = np.array(
        [
            [0, 2],
            [2, 0],
        ],
        dtype=np.uint8,
    )

    result = evaluate_semantic_masks(
        ground_truth,
        prediction,
    )

    confusion = result["confusion_matrix"]

    assert confusion["labels"] == [
        "Background",
        "Glioma",
        "Meningioma",
        "Pituitary",
    ]

    assert confusion["row_definition"] == "ground_truth"
    assert confusion["column_definition"] == "prediction"

    assert confusion["rows"] == [
        [1, 0, 0, 0],
        [0, 0, 1, 0],
        [0, 0, 1, 0],
        [1, 0, 0, 0],
    ]


def test_background_is_included_in_pixel_accuracy():
    ground_truth = np.array(
        [
            [0, 0],
            [0, 1],
        ],
        dtype=np.uint8,
    )

    prediction = np.array(
        [
            [0, 0],
            [1, 1],
        ],
        dtype=np.uint8,
    )

    result = evaluate_semantic_masks(
        ground_truth,
        prediction,
    )

    assert result["pixel_accuracy"] == 0.75

    # Hanya tiga kelas tumor yang dievaluasi per kelas.
    assert len(result["class_metrics"]) == 3


def test_absent_class_returns_none_for_undefined_metrics():
    ground_truth = np.zeros(
        (4, 4),
        dtype=np.uint8,
    )

    prediction = np.zeros(
        (4, 4),
        dtype=np.uint8,
    )

    result = evaluate_semantic_masks(
        ground_truth,
        prediction,
    )

    for item in result["class_metrics"]:
        assert item["dice"] is None
        assert item["iou"] is None
        assert item["precision"] is None
        assert item["recall"] is None

        # Tidak ada false positive sehingga specificity = 1.
        assert item["specificity"] == 1.0


def test_mask_with_different_shapes_is_rejected():
    ground_truth = np.zeros(
        (10, 10),
        dtype=np.uint8,
    )

    prediction = np.zeros(
        (8, 8),
        dtype=np.uint8,
    )

    with pytest.raises(
        ValueError,
        match="Ukuran ground truth dan prediction harus sama",
    ):
        evaluate_semantic_masks(
            ground_truth,
            prediction,
        )


@pytest.mark.parametrize(
    "mask",
    [
        np.zeros((4, 4, 3), dtype=np.uint8),
        np.zeros((4, 4, 1), dtype=np.uint8),
    ],
)
def test_non_2d_mask_is_rejected(mask):
    with pytest.raises(
        ValueError,
        match="mask 2D",
    ):
        evaluate_semantic_masks(
            mask,
            np.zeros((4, 4), dtype=np.uint8),
        )


def test_empty_mask_is_rejected():
    ground_truth = np.empty(
        (0, 0),
        dtype=np.uint8,
    )

    prediction = np.empty(
        (0, 0),
        dtype=np.uint8,
    )

    with pytest.raises(
        ValueError,
        match="tidak boleh kosong",
    ):
        evaluate_semantic_masks(
            ground_truth,
            prediction,
        )


def test_float_mask_is_rejected():
    ground_truth = np.zeros(
        (4, 4),
        dtype=np.float32,
    )

    prediction = np.zeros(
        (4, 4),
        dtype=np.uint8,
    )

    with pytest.raises(
        ValueError,
        match="tipe data integer",
    ):
        evaluate_semantic_masks(
            ground_truth,
            prediction,
        )


def test_invalid_class_id_is_rejected():
    ground_truth = np.array(
        [
            [0, 1],
            [2, 4],
        ],
        dtype=np.uint8,
    )

    prediction = np.zeros(
        (2, 2),
        dtype=np.uint8,
    )

    with pytest.raises(
        ValueError,
        match="ID kelas tidak valid",
    ):
        evaluate_semantic_masks(
            ground_truth,
            prediction,
        )


def test_negative_class_id_is_rejected():
    ground_truth = np.array(
        [
            [0, 1],
            [2, -1],
        ],
        dtype=np.int16,
    )

    prediction = np.zeros(
        (2, 2),
        dtype=np.uint8,
    )

    with pytest.raises(
        ValueError,
        match="ID kelas tidak valid",
    ):
        evaluate_semantic_masks(
            ground_truth,
            prediction,
        )


def test_uint16_mask_is_supported():
    ground_truth = np.array(
        [
            [0, 1],
            [2, 3],
        ],
        dtype=np.uint16,
    )

    prediction = ground_truth.copy()

    result = evaluate_semantic_masks(
        ground_truth,
        prediction,
    )

    assert result["success"] is True
    assert result["pixel_accuracy"] == 1.0


def test_image_dimensions_are_reported_correctly():
    ground_truth = np.zeros(
        (12, 20),
        dtype=np.uint8,
    )

    prediction = ground_truth.copy()

    result = evaluate_semantic_masks(
        ground_truth,
        prediction,
    )

    assert result["image"] == {
        "width": 20,
        "height": 12,
        "total_pixels": 240,
    }


def test_all_confusion_matrix_values_are_integers():
    mask = np.array(
        [
            [0, 1],
            [2, 3],
        ],
        dtype=np.uint8,
    )

    result = evaluate_semantic_masks(
        mask,
        mask.copy(),
    )

    for row in result["confusion_matrix"]["rows"]:
        for value in row:
            assert isinstance(value, int)


def test_attention_unet_binary_foreground_does_not_invent_tumor_subtypes():
    ground_truth = np.array(
        [
            [0, 1, 2],
            [0, 0, 3],
        ],
        dtype=np.uint8,
    )
    prediction = np.array(
        [
            [0, 1, 1],
            [0, 0, 0],
        ],
        dtype=np.uint8,
    )

    result = evaluate_binary_foreground_masks(
        ground_truth,
        prediction,
    )

    assert result["evaluation_type"] == "binary_foreground_segmentation"
    assert result["class_mapping"] == {
        "0": "Background",
        "1": "Tumor foreground (binary)",
    }
    assert len(result["class_metrics"]) == 1
    assert (
        result["class_metrics"][0]["class_name"]
        == "Tumor foreground (binary)"
    )
    assert result["class_metrics"][0]["dice"] == pytest.approx(0.8)
    assert result["confusion_matrix"]["labels"] == [
        "Background",
        "Tumor foreground (binary)",
    ]
