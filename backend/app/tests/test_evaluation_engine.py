import uuid
from types import SimpleNamespace

import numpy as np
import pytest

from app.services.ai import evaluation_engine


# ============================================================
# FIXTURES
# ============================================================

@pytest.fixture
def evaluation_image():
    return SimpleNamespace(
        id=uuid.uuid4(),
        width=4,
        height=4,
    )


@pytest.fixture
def ground_truth():
    return SimpleNamespace(
        id=uuid.uuid4(),
        image_id=None,
        model_name="manual",
        result_type="manual",
        version=1,
        mask_path="ground_truth.png",
    )


@pytest.fixture
def attention_prediction(evaluation_image):
    return SimpleNamespace(
        id=uuid.uuid4(),
        image_id=evaluation_image.id,
        model_name="attention_unet",
        result_type="prediction",
        version=1,
        inference_time_ms=125.5,
        confidence=None,
        mask_path="attention.png",
    )


@pytest.fixture
def yolo_prediction(evaluation_image):
    return SimpleNamespace(
        id=uuid.uuid4(),
        image_id=evaluation_image.id,
        model_name="yolo11_seg",
        result_type="prediction",
        version=2,
        inference_time_ms=85.2,
        confidence=0.25,
        mask_path="yolo.png",
    )


@pytest.fixture
def valid_masks():
    ground_truth_mask = np.array(
        [
            [0, 0, 0, 0],
            [0, 1, 1, 0],
            [0, 1, 1, 0],
            [0, 0, 0, 0],
        ],
        dtype=np.uint8,
    )

    prediction_mask = np.array(
        [
            [0, 0, 0, 0],
            [0, 1, 1, 0],
            [0, 1, 2, 0],
            [0, 0, 0, 0],
        ],
        dtype=np.uint8,
    )

    return ground_truth_mask, prediction_mask


# ============================================================
# LOAD STORED MASK TESTS
# ============================================================

def test_load_stored_mask_rejects_missing_dimensions(
    monkeypatch,
):
    result = SimpleNamespace(
        mask_path="mask.png",
    )

    image = SimpleNamespace(
        width=None,
        height=4,
    )

    with pytest.raises(
        ValueError,
        match="Dimensi MRI tidak tersedia",
    ):
        evaluation_engine.load_stored_mask(
            result,
            image,
        )


def test_load_stored_mask_reads_and_validates_file(
    monkeypatch,
):
    result = SimpleNamespace(
        mask_path="mask.png",
    )

    image = SimpleNamespace(
        width=4,
        height=4,
    )

    expected_mask = np.zeros(
        (4, 4),
        dtype=np.uint8,
    )

    monkeypatch.setattr(
        evaluation_engine,
        "read_mask_file",
        lambda path: "encoded-mask",
    )

    def fake_decode(
        encoded,
        expected_width,
        expected_height,
    ):
        assert encoded == "encoded-mask"
        assert expected_width == 4
        assert expected_height == 4

        return expected_mask

    monkeypatch.setattr(
        evaluation_engine,
        "decode_and_validate_mask",
        fake_decode,
    )

    result_mask = evaluation_engine.load_stored_mask(
        result,
        image,
    )

    np.testing.assert_array_equal(
        result_mask,
        expected_mask,
    )


# ============================================================
# EVALUATION VALIDATION TESTS
# ============================================================

def test_evaluate_rejects_invalid_ground_truth_type(
    evaluation_image,
    attention_prediction,
):
    gt = SimpleNamespace(
        id=uuid.uuid4(),
        image_id=evaluation_image.id,
        model_name="manual",
        result_type="prediction",
        version=1,
    )

    with pytest.raises(
        ValueError,
        match="Ground truth harus berupa anotasi manual atau edited",
    ):
        evaluation_engine.evaluate_segmentation_results(
            evaluation_image,
            gt,
            attention_prediction,
        )


def test_evaluate_rejects_non_manual_ground_truth_model(
    evaluation_image,
    attention_prediction,
):
    gt = SimpleNamespace(
        id=uuid.uuid4(),
        image_id=evaluation_image.id,
        model_name="attention_unet",
        result_type="manual",
        version=1,
    )

    with pytest.raises(
        ValueError,
        match="model_name 'manual'",
    ):
        evaluation_engine.evaluate_segmentation_results(
            evaluation_image,
            gt,
            attention_prediction,
        )


def test_evaluate_rejects_non_prediction_result(
    evaluation_image,
    ground_truth,
    attention_prediction,
):
    ground_truth.image_id = evaluation_image.id

    attention_prediction.result_type = "edited"

    with pytest.raises(
        ValueError,
        match="bertipe prediction",
    ):
        evaluation_engine.evaluate_segmentation_results(
            evaluation_image,
            ground_truth,
            attention_prediction,
        )


def test_evaluate_rejects_unsupported_model(
    evaluation_image,
    ground_truth,
    attention_prediction,
):
    ground_truth.image_id = evaluation_image.id

    attention_prediction.model_name = "manual"

    with pytest.raises(
        ValueError,
        match="Model prediksi tidak didukung",
    ):
        evaluation_engine.evaluate_segmentation_results(
            evaluation_image,
            ground_truth,
            attention_prediction,
        )


def test_evaluate_rejects_ground_truth_from_another_image(
    evaluation_image,
    ground_truth,
    attention_prediction,
):
    ground_truth.image_id = uuid.uuid4()

    with pytest.raises(
        ValueError,
        match="Ground truth tidak berasal dari MRI",
    ):
        evaluation_engine.evaluate_segmentation_results(
            evaluation_image,
            ground_truth,
            attention_prediction,
        )


def test_evaluate_rejects_prediction_from_another_image(
    evaluation_image,
    ground_truth,
    attention_prediction,
):
    ground_truth.image_id = evaluation_image.id

    attention_prediction.image_id = uuid.uuid4()

    with pytest.raises(
        ValueError,
        match="Prediction tidak berasal dari MRI",
    ):
        evaluation_engine.evaluate_segmentation_results(
            evaluation_image,
            ground_truth,
            attention_prediction,
        )


# ============================================================
# ATTENTION U-NET EVALUATION TESTS
# ============================================================

def test_evaluate_attention_unet_success(
    monkeypatch,
    evaluation_image,
    ground_truth,
    attention_prediction,
    valid_masks,
):
    ground_truth.image_id = evaluation_image.id

    gt_mask, pred_mask = valid_masks

    def fake_load(result, image):
        if result.id == ground_truth.id:
            return gt_mask

        return pred_mask

    monkeypatch.setattr(
        evaluation_engine,
        "load_stored_mask",
        fake_load,
    )

    result = evaluation_engine.evaluate_segmentation_results(
        evaluation_image,
        ground_truth,
        attention_prediction,
    )

    assert result["success"] is True
    assert result["image_id"] == str(evaluation_image.id)

    assert result["ground_truth"]["result_id"] == str(
        ground_truth.id
    )

    assert result["prediction"]["result_id"] == str(
        attention_prediction.id
    )

    assert result["prediction"]["model_name"] == "attention_unet"
    assert result["prediction"]["inference_time_ms"] == 125.5

    assert result["metrics"]["success"] is True
    assert result["metrics"]["image"]["width"] == 4
    assert result["metrics"]["image"]["height"] == 4
    assert (
        result["metrics"]["evaluation_type"]
        == "binary_foreground_segmentation"
    )
    assert (
        result["metrics"]["class_metrics"][0]["class_name"]
        == "Tumor foreground (binary)"
    )
    assert (
        result["metrics"]["macro_average"]["dice"]
        == pytest.approx(1.0)
    )


def test_attention_evaluation_collapses_all_tumor_subtypes_to_foreground(
    monkeypatch,
    evaluation_image,
    ground_truth,
    attention_prediction,
):
    ground_truth.image_id = evaluation_image.id
    # Ground truth is Meningioma (2), while Attention emits foreground (1).
    # This is a correct binary foreground match, not a Glioma class match.
    gt_mask = np.array([[0, 2], [2, 0]], dtype=np.uint8)
    pred_mask = np.array([[0, 1], [1, 0]], dtype=np.uint8)
    monkeypatch.setattr(
        evaluation_engine,
        "load_stored_mask",
        lambda result, image: (
            gt_mask if result.id == ground_truth.id else pred_mask
        ),
    )

    result = evaluation_engine.evaluate_segmentation_results(
        evaluation_image, ground_truth, attention_prediction
    )

    metrics = result["metrics"]
    assert metrics["evaluation_type"] == "binary_foreground_segmentation"
    assert (
        metrics["class_metrics"][0]["class_name"]
        == "Tumor foreground (binary)"
    )
    assert metrics["class_metrics"][0]["dice"] == pytest.approx(1.0)
    assert metrics["confusion_matrix"]["labels"] == [
        "Background", "Tumor foreground (binary)"
    ]


@pytest.mark.parametrize(
    "ground_truth_type",
    ["manual", "edited"],
)
def test_evaluate_accepts_manual_and_edited_ground_truth(
    monkeypatch,
    evaluation_image,
    ground_truth,
    attention_prediction,
    valid_masks,
    ground_truth_type,
):
    ground_truth.image_id = evaluation_image.id
    ground_truth.result_type = ground_truth_type

    gt_mask, pred_mask = valid_masks

    monkeypatch.setattr(
        evaluation_engine,
        "load_stored_mask",
        lambda result, image: (
            gt_mask
            if result.id == ground_truth.id
            else pred_mask
        ),
    )

    result = evaluation_engine.evaluate_segmentation_results(
        evaluation_image,
        ground_truth,
        attention_prediction,
    )

    assert result["success"] is True
    assert result["ground_truth"]["result_type"] == ground_truth_type


# ============================================================
# MODEL COMPARISON TESTS
# ============================================================

def test_compare_rejects_empty_predictions(
    evaluation_image,
    ground_truth,
):
    with pytest.raises(
        ValueError,
        match="Tidak ada hasil prediksi",
    ):
        evaluation_engine.compare_saved_predictions(
            evaluation_image,
            ground_truth,
            [],
        )


def test_compare_rejects_duplicate_model(
    monkeypatch,
    evaluation_image,
    ground_truth,
    attention_prediction,
    valid_masks,
):
    # Pastikan ground truth berasal dari MRI yang sama.
    ground_truth.image_id = evaluation_image.id

    # Gunakan mask tiruan, bukan file PNG fisik.
    gt_mask, pred_mask = valid_masks

    def fake_load(result, image):
        if result.id == ground_truth.id:
            return gt_mask

        return pred_mask

    monkeypatch.setattr(
        evaluation_engine,
        "load_stored_mask",
        fake_load,
    )

    # Buat prediksi kedua dari model yang sama.
    duplicate = SimpleNamespace(
        **vars(attention_prediction)
    )

    duplicate.id = uuid.uuid4()

    # Perbandingan harus menolak model yang sama.
    with pytest.raises(
        ValueError,
        match="lebih dari satu hasil prediksi",
    ):
        evaluation_engine.compare_saved_predictions(
            evaluation_image,
            ground_truth,
            [
                attention_prediction,
                duplicate,
            ],
        )


def test_compare_attention_and_yolo_success(
    monkeypatch,
    evaluation_image,
    ground_truth,
    attention_prediction,
    yolo_prediction,
    valid_masks,
):
    ground_truth.image_id = evaluation_image.id

    gt_mask, pred_mask = valid_masks

    def fake_load(result, image):
        return (
            gt_mask
            if result.id == ground_truth.id
            else pred_mask
        )

    monkeypatch.setattr(
        evaluation_engine,
        "load_stored_mask",
        fake_load,
    )

    result = evaluation_engine.compare_saved_predictions(
        evaluation_image,
        ground_truth,
        [
            attention_prediction,
            yolo_prediction,
        ],
    )

    assert result["success"] is True
    assert result["evaluation_type"] == "model_comparison"

    assert result["image_id"] == str(evaluation_image.id)

    assert set(result["models"].keys()) == {
        "attention_unet",
        "yolo11_seg",
    }

    attention = result["models"]["attention_unet"]
    yolo = result["models"]["yolo11_seg"]

    assert attention["prediction"]["inference_time_ms"] == 125.5
    assert yolo["prediction"]["inference_time_ms"] == 85.2

    assert attention["metrics"]["success"] is True
    assert yolo["metrics"]["success"] is True


def test_compare_rejects_invalid_second_prediction(
    monkeypatch,
    evaluation_image,
    ground_truth,
    attention_prediction,
    yolo_prediction,
    valid_masks,
):
    ground_truth.image_id = evaluation_image.id

    yolo_prediction.image_id = uuid.uuid4()

    gt_mask, pred_mask = valid_masks

    monkeypatch.setattr(
        evaluation_engine,
        "load_stored_mask",
        lambda result, image: (
            gt_mask
            if result.id == ground_truth.id
            else pred_mask
        ),
    )

    with pytest.raises(
        ValueError,
        match="Prediction tidak berasal dari MRI",
    ):
        evaluation_engine.compare_saved_predictions(
            evaluation_image,
            ground_truth,
            [
                attention_prediction,
                yolo_prediction,
            ],
        )
