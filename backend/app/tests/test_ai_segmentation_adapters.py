import base64
import io

import numpy as np
import pytest
from PIL import Image

from app.services.ai import attention_inference, yolo_inference


def decode_mask(encoded: str) -> np.ndarray:
    raw = base64.b64decode(encoded)
    with Image.open(io.BytesIO(raw)) as image:
        return np.asarray(image.convert("L"))


class FakeAttentionModel:
    def predict(self, tensor, verbose=0):
        output = np.zeros((1, 512, 512, 4), dtype=np.float32)
        output[..., 0] = 0.9
        output[:, 180:330, 180:330, 0] = 0.05
        output[:, 180:330, 180:330, 2] = 0.95
        return output


class FakeBoxes:
    def __init__(self, count=1):
        self.cls = np.array([0], dtype=np.float32)[:count]
        self.conf = np.array([0.91], dtype=np.float32)[:count]
        self.xyxy = np.array([[8, 7, 30, 29]], dtype=np.float32)[:count]

    def __len__(self):
        return len(self.cls)


class FakeMasks:
    def __init__(self, count=1):
        self.data = np.zeros((count, 40, 50), dtype=np.float32)
        if count:
            self.data[:, 8:30, 10:35] = 0.95


class FakeResult:
    def __init__(self, with_detection=True):
        self.boxes = FakeBoxes(1 if with_detection else 0)
        self.masks = FakeMasks(1) if with_detection else None


class FakeYOLOModel:
    def __init__(self, with_detection=True):
        self.result = FakeResult(with_detection)

    def predict(self, **kwargs):
        return [self.result]


def test_attention_unet_returns_original_size_semantic_mask(monkeypatch):
    monkeypatch.setattr(
        attention_inference.ai_model_manager,
        "attention_unet",
        FakeAttentionModel(),
    )
    image = np.zeros((40, 50, 3), dtype=np.uint8)

    result = attention_inference.run_attention_unet(image)
    mask = decode_mask(result["mask"]["data"])

    assert mask.shape == (40, 50)
    assert set(np.unique(mask)).issubset({0, 1})
    assert 1 in np.unique(mask)
    assert result["has_foreground"] is True
    assert result["detected_classes"] == ["Tumor foreground (binary)"]
    assert result["mask"]["label_schema"] == "binary_foreground"
    assert result["diagnostics"]["tta_passes"] == 5
    assert len(result["diagnostics"]["tta_probability_statistics"]) == 5
    assert "probability_statistics" in result["diagnostics"]
    assert "foreground_pixels_before_cleanup" in result["diagnostics"]


def test_yolo11_maps_native_class_ids_to_application_ids(monkeypatch):
    monkeypatch.setattr(
        yolo_inference.ai_model_manager,
        "yolo11",
        FakeYOLOModel(with_detection=True),
    )
    image = np.zeros((40, 50, 3), dtype=np.uint8)

    result = yolo_inference.run_yolo11(image, confidence=0.25)
    mask = decode_mask(result["mask"]["data"])

    assert mask.shape == (40, 50)
    assert set(np.unique(mask)).issubset({0, 1, 2, 3})
    assert 1 in np.unique(mask)
    assert result["instances"][0]["class_id"] == 0
    assert result["instances"][0]["application_class_id"] == 1
    assert result["has_foreground"] is True
    assert result["diagnostics"]["model_task"] is None
    assert result["diagnostics"]["raw_confidence_statistics"][
        "max"
    ] == pytest.approx(0.91)


def test_yolo11_no_detections_returns_explicit_empty_mask(monkeypatch):
    monkeypatch.setattr(
        yolo_inference.ai_model_manager,
        "yolo11",
        FakeYOLOModel(with_detection=False),
    )
    image = np.zeros((40, 50, 3), dtype=np.uint8)

    result = yolo_inference.run_yolo11(image, confidence=0.95)
    mask = decode_mask(result["mask"]["data"])

    assert mask.shape == (40, 50)
    assert np.count_nonzero(mask) == 0
    assert result["has_foreground"] is False
    assert result["instance_count"] == 0
    assert "raw detection" in result["empty_mask_reason"]


def test_attention_unet_threshold_suppresses_low_conf_foreground(
    monkeypatch,
):
    monkeypatch.setattr(
        attention_inference.ai_model_manager,
        "attention_unet",
        FakeAttentionModel(),
    )
    image = np.zeros((40, 50, 3), dtype=np.uint8)

    result = attention_inference.run_attention_unet(image, threshold=0.99)
    mask = decode_mask(result["mask"]["data"])

    assert np.count_nonzero(mask) == 0
    assert result["threshold"] == 0.99
    assert result["has_foreground"] is False


def test_yolo_receives_bgr_when_application_input_is_rgb(monkeypatch):
    model = FakeYOLOModel(with_detection=False)
    captured = {}

    def capture_predict(**kwargs):
        captured["source"] = kwargs["source"].copy()
        return [model.result]

    model.predict = capture_predict
    monkeypatch.setattr(yolo_inference.ai_model_manager, "yolo11", model)

    image = np.zeros((40, 50, 3), dtype=np.uint8)
    image[..., 0] = 220  # RGB red channel
    image[..., 1] = 80
    image[..., 2] = 15

    yolo_inference.run_yolo11(image, confidence=0.25)

    expected_bgr = image[..., ::-1]
    assert np.array_equal(captured["source"], expected_bgr)
    assert captured["source"][0, 0].tolist() == [15, 80, 220]


def test_rgb_to_bgr_does_not_change_grayscale_three_channel_image(
    monkeypatch,
):
    model = FakeYOLOModel(with_detection=False)
    captured = {}

    def capture_predict(**kwargs):
        captured["source"] = kwargs["source"].copy()
        return [model.result]

    model.predict = capture_predict
    monkeypatch.setattr(yolo_inference.ai_model_manager, "yolo11", model)

    gray = np.arange(40 * 50, dtype=np.uint8).reshape(40, 50)
    rgb = np.repeat(gray[..., None], 3, axis=2)
    yolo_inference.run_yolo11(rgb, confidence=0.25)

    assert np.array_equal(captured["source"], rgb)


def test_yolo_rejects_non_uint8_input(monkeypatch):
    monkeypatch.setattr(
        yolo_inference.ai_model_manager,
        "yolo11",
        FakeYOLOModel(with_detection=False),
    )
    image = np.zeros((40, 50, 3), dtype=np.float32)

    try:
        yolo_inference.run_yolo11(image)
    except ValueError as error:
        assert "RGB uint8" in str(error)
    else:
        raise AssertionError("Expected non-uint8 input to be rejected")


def test_adaptive_attention_preprocessing_uses_model_contract():
    from app.services.ai.adaptive_preprocessing import (
        prepare_attention_input,
    )

    image = np.zeros((40, 80, 3), dtype=np.uint8)
    image[..., 0] = 255
    tensor, metadata = prepare_attention_input(image, 512)

    assert tensor.shape == (512, 512, 3)
    assert tensor.dtype == np.float32
    assert float(tensor[..., 0].max()) == 1.0
    assert metadata["channel_order"] == "RGB"
    assert metadata["normalization"].startswith("float32 / 255.0")


def test_adaptive_yolo_preprocessing_converts_rgb_to_bgr_and_keeps_size():
    from app.services.ai.adaptive_preprocessing import prepare_yolo_input

    image = np.zeros((40, 80, 3), dtype=np.uint8)
    image[..., 0] = 220
    image[..., 2] = 15

    bgr, metadata = prepare_yolo_input(image)

    assert bgr.shape == image.shape
    assert bgr.dtype == np.uint8
    assert bgr[0, 0].tolist() == [15, 0, 220]
    assert metadata["model_source_channel_order"] == "BGR"
    assert "Ultralytics" in metadata["resize"]


def test_adaptive_preprocessing_rejects_float_input_without_silent_rescaling():
    from app.services.ai.adaptive_preprocessing import analyze_rgb_input

    image = np.zeros((16, 16, 3), dtype=np.float32)
    try:
        analyze_rgb_input(image)
    except ValueError as error:
        assert "RGB uint8" in str(error)
    else:
        raise AssertionError("Expected unsupported float input to be rejected")


def test_attention_auto_threshold_retains_raw_16bit_probability_map(
    monkeypatch,
):
    from PIL import Image
    monkeypatch.setattr(
        attention_inference.ai_model_manager,
        "attention_unet",
        FakeAttentionModel(),
    )
    image = np.zeros((40, 50, 3), dtype=np.uint8)
    result = attention_inference.run_attention_unet(image, threshold=None)
    raw = base64.b64decode(result["probability_map"]["data"])
    with Image.open(io.BytesIO(raw)) as probability_image:
        probability = np.asarray(probability_image)
    assert probability.shape == (512, 512)
    assert probability.dtype == np.uint16
    assert result["probability_map"]["width"] == 512
    assert result["probability_map"]["height"] == 512
    assert result["threshold_mode"] == "automatic_recommendation"
    assert result["threshold"] == result["recommended_threshold"]
    assert 0.03 <= result["recommended_threshold"] <= 0.95


def test_attention_tta_uses_one_batched_forward_pass(
    monkeypatch,
):
    class BatchAttentionModel:
        def __init__(self):
            self.batch_sizes = []

        def predict(self, tensor, verbose=0):
            self.batch_sizes.append(int(tensor.shape[0]))
            output = np.zeros(
                (tensor.shape[0], 512, 512, 4), dtype=np.float32
            )
            output[..., 0] = 0.9
            output[:, 180:330, 180:330, 0] = 0.05
            output[:, 180:330, 180:330, 2] = 0.95
            return output

    model = BatchAttentionModel()
    monkeypatch.setattr(
        attention_inference.ai_model_manager, "attention_unet", model
    )
    image = np.zeros((40, 50, 3), dtype=np.uint8)

    result = attention_inference.run_attention_unet(image)

    assert result["diagnostics"]["tta_passes"] == 5
    assert model.batch_sizes == [5]
